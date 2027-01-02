"""Build the rain scene layers from the supplied illustration.

Requires Pillow, NumPy and OpenCV. Run from any directory with python3.
Coordinates refer to the 1920 × 997 source image.
"""
from pathlib import Path
import math

import cv2
import numpy as np
from PIL import Image, ImageDraw
from window_layers import split_windows

ASSETS = Path(__file__).resolve().parents[1] / "src/assets/images/rain-scene"
EYE_BOX = (530, 475, 598, 503)


def polygon_mask(shape, polygons):
    mask = np.zeros(shape, dtype=np.uint8)
    for points in polygons:
        cv2.fillPoly(mask, [np.array(points, dtype=np.int32)], 255)
    return mask


def save_webp(array, name, **options):
    Image.fromarray(array).save(ASSETS / name, "WEBP", **options)


def smoothstep(value):
    value = np.clip(value, 0, 1)
    return value * value * (3 - 2 * value)


def hair_layer(daylight, mask, box, name, amplitude, phase_offset):
    """Warp an isolated RGBA cutout into a 4 × 4 animation atlas."""
    x0, y0, x1, y1 = box
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    alpha = mask[y0:y1, x0:x1].astype(np.float32)
    rgb = daylight[y0:y1, x0:x1].astype(np.float32)
    # Interpolate premultiplied colors so transparent edges stay clean.
    cutout = np.dstack((rgb * alpha[:, :, None], alpha))
    strength = amplitude(yy)
    frames = []
    for frame in range(16):
        phase = 2 * math.pi * frame / 16
        wave = phase_offset + (yy - 480) / 90
        dx = strength * (0.72 * (np.sin(phase + wave) - np.sin(wave)) + 0.28 * np.sin(phase))
        dy = strength * 0.15 * (np.cos(phase + wave) - np.cos(wave))
        moved = cv2.remap(cutout, (xx - x0 - dx).astype(np.float32),
                          (yy - y0 - dy).astype(np.float32), cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_CONSTANT)
        a = np.clip(moved[:, :, 3], 0, 1)
        colors = moved[:, :, :3] / np.maximum(a[:, :, None], 0.00001)
        rgba = np.dstack((np.clip(colors, 0, 255), np.round(a * 255))).astype(np.uint8)
        rgba[rgba[:, :, 3] == 0, :3] = 0
        frames.append(rgba)
    sprite = np.concatenate([np.concatenate(frames[i:i + 4], axis=1)
                             for i in range(0, 16, 4)], axis=0)
    save_webp(sprite, name, lossless=True, method=6)


def fabric_layer(plate, polygons, box, name, amplitude, phase_offset):
    """Cut out fabric and build an anchored 8-frame atlas; return its clean plate.

    The traced regions stay inside the cloth silhouette. Motion fades to zero
    at their edges so windows, roof tiles and the figure remain fixed.
    """
    x0, y0, x1, y1 = box
    local = plate[y0:y1, x0:x1].copy()
    mask = polygon_mask(plate.shape[:2], polygons)[y0:y1, x0:x1]
    padded = cv2.copyMakeBorder(mask, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    distance = cv2.distanceTransform(padded, cv2.DIST_L2, 5)[1:-1, 1:-1]
    alpha = smoothstep(distance / 16).astype(np.float32)
    movement = smoothstep((distance - 8) / 55)
    yy, xx = np.mgrid[0:y1-y0, 0:x1-x0].astype(np.float32)
    # Waves travel across the folds, with pinned edges and little vertical motion.
    wave = phase_offset + xx / 83 + yy / 210
    strength = amplitude * movement * (0.55 + 0.45 * smoothstep(yy / (y1-y0)))
    rgba = np.dstack((local.astype(np.float32) * alpha[:, :, None], alpha))
    frames = []
    for frame in range(8):
        phase = 2 * math.pi * frame / 8
        dx = strength * (np.sin(phase + wave) - np.sin(wave))
        dy = strength * 0.12 * (np.cos(phase + wave) - np.cos(wave))
        moved = cv2.remap(rgba, (xx - dx).astype(np.float32),
                          (yy - dy).astype(np.float32), cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_CONSTANT)
        a = np.clip(moved[:, :, 3], 0, 1)
        colors = moved[:, :, :3] / np.maximum(a[:, :, None], 0.00001)
        result = np.dstack((np.clip(colors, 0, 255), np.round(a * 255))).astype(np.uint8)
        result[result[:, :, 3] == 0, :3] = 0
        frames.append(result)
    atlas = np.concatenate([np.concatenate(frames[i:i+4], axis=1)
                            for i in range(0, 8, 4)], axis=0)
    save_webp(atlas, name, lossless=True, method=6)

    # Fill the hidden interior at low resolution. The feathered edge remains
    # unchanged on the plate and never moves, avoiding exposed inpaint seams.
    core = (alpha >= 0.999).astype(np.uint8) * 255
    small_size = (max(1, (x1-x0)//6), max(1, (y1-y0)//6))
    small = cv2.resize(local, small_size, interpolation=cv2.INTER_AREA)
    small_mask = cv2.resize(core, small_size, interpolation=cv2.INTER_AREA)
    small_mask = cv2.dilate((small_mask > 0).astype(np.uint8) * 255,
                            np.ones((3, 3), np.uint8))
    filled = cv2.inpaint(small, small_mask, 4, cv2.INPAINT_TELEA)
    filled = cv2.resize(filled, (x1-x0, y1-y0), interpolation=cv2.INTER_CUBIC)
    result = plate.copy()
    result[y0:y1, x0:x1][core > 0] = filled[core > 0]
    return result


def main():
    source = np.asarray(Image.open(ASSETS / "source.jpg").convert("RGB"))
    if source.shape[:2] != (997, 1920):
        raise ValueError("The scene coordinates require the original 1920 × 997 image")

    # Lift the shadows and warm the daylight slightly while keeping the blue palette.
    daylight = np.power(source.astype(np.float32) / 255, 0.91) * 255
    daylight = np.clip(daylight * [1.025, 1.015, 1.0] + [2, 2, 1], 0, 255).astype(np.uint8)
    save_webp(daylight, "daylight.webp", quality=94, method=6)

    # Trace the loose hair behind the shoulder. GrabCut separates the dark
    # strands from the umbrella and the gaps between the locks.
    outline = polygon_mask(source.shape[:2], [
        [(510, 448), (531, 439), (531, 458), (519, 481), (515, 508),
         (525, 537), (526, 548), (501, 560), (479, 571), (462, 584),
         (451, 610), (443, 643), (436, 682), (429, 721), (420, 761), (410, 795),
         (408, 796), (388, 786), (372, 770), (361, 750), (362, 724),
         (369, 693), (381, 659), (400, 625), (421, 594), (443, 562),
         (462, 530), (480, 500), (493, 471)],
        [(603, 492), (613, 501), (622, 530), (618, 549), (606, 563),
         (597, 555), (603, 531)],
    ])
    x0, y0, x1, y1 = 345, 430, 635, 805
    roi = np.s_[y0:y1, x0:x1]
    local = outline[roi]
    gc = np.full(local.shape, cv2.GC_BGD, np.uint8)
    gc[local > 0] = cv2.GC_PR_FGD
    core = cv2.erode(local, np.ones((9, 9), np.uint8)) > 0
    luma = daylight[roi].astype(np.float32).mean(axis=2)
    gc[core & (luma < 132)] = cv2.GC_FGD
    gc[(local > 0) & (luma > 174)] = cv2.GC_PR_BGD
    cv2.grabCut(daylight[roi][:, :, ::-1].copy(), gc, None,
                np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64),
                5, cv2.GC_INIT_WITH_MASK)
    hair = np.zeros(source.shape[:2], np.float32)
    hair[roi] = cv2.GaussianBlur(np.isin(gc, [cv2.GC_FGD, cv2.GC_PR_FGD]).astype(np.float32), (0, 0), 0.65)
    # The fringe has a narrower hand-drawn outline to protect the face.
    fringe = polygon_mask(source.shape[:2], [
        [(532, 442), (548, 430), (574, 431), (593, 445), (608, 473),
         (618, 511), (618, 542), (606, 560), (601, 554), (607, 529),
         (603, 498), (597, 478), (588, 460), (583, 470), (581, 488),
         (569, 504), (565, 505), (571, 489), (573, 475), (568, 461),
         (564, 469), (563, 482), (555, 492), (551, 493), (557, 481),
         (557, 468), (553, 455), (546, 464), (539, 479), (535, 484),
         (530, 478), (531, 461)]
    ])
    fringe = cv2.GaussianBlur(fringe, (0, 0), 1.5).astype(np.float32) / 255
    luma = daylight.astype(np.float32).mean(axis=2)
    fringe *= smoothstep((195 - luma) / 35)
    eye_guard = polygon_mask(source.shape[:2], [
        [(534, 477), (561, 477), (561, 497), (534, 497)],
        [(578, 484), (595, 484), (595, 501), (578, 501)],
    ])
    fringe *= 1 - cv2.GaussianBlur(eye_guard, (0, 0), 1.5).astype(np.float32) / 255
    hair *= 1 - fringe
    all_hair = np.maximum(hair, fringe)
    # Remove the cutouts from the plate. The small motions reveal only the
    # reconstructed edges; the original illustration remains available.
    removal = (all_hair > 0.015).astype(np.uint8) * 255
    plate = daylight.copy()
    plate[roi] = cv2.inpaint(daylight[roi], removal[roi], 5, cv2.INPAINT_TELEA)
    # The hanging cloth is behind the figure. Keep the architectural edges,
    # windows, roof and the opening between the folds outside these cutouts.
    plate = fabric_layer(plate, [
        [(825, 493), (1205, 627), (1260, 655), (1285, 730),
         (1280, 880), (1248, 948), (1180, 928), (1090, 897),
         (995, 865), (900, 838), (825, 810)],
        [(1495, 749), (1898, 887), (1919, 900), (1919, 996),
         (1490, 996), (1467, 953), (1455, 899), (1470, 820)],
    ], (810, 480, 1920, 997), "cloth-main.webp", 8.5, 0.4)
    plate = fabric_layer(plate, [
        [(1490, 62), (1570, 36), (1670, 68), (1908, 161),
         (1908, 305), (1740, 255), (1600, 207), (1490, 171)],
    ], (1475, 20, 1920, 325), "cloth-upper.webp", 5.5, 1.8)
    plate = split_windows(plate, daylight, ASSETS)
    save_webp(plate, "scene-plate.webp", quality=94, method=6)
    rows = np.arange(source.shape[0], dtype=np.float32)[:, None]
    back_weight = smoothstep((rows - 550) / 75)
    hair_layer(daylight, hair * back_weight, (335, 535, 550, 815),
               "hair-back.webp", lambda y: np.clip((y - 535) / 255, 0, 1) * 13, 0)
    hair_layer(daylight, hair * (1 - back_weight), (335, 420, 650, 635),
               "hair-middle.webp", lambda y: np.clip((y - 445) / 180, 0, 1) * 6, 0.8)
    hair_layer(daylight, fringe, (515, 420, 635, 575),
               "hair-front.webp", lambda y: np.clip((y - 430) / 120, 0, 1) * 2.8, 1.5)

    # Replace the open eyes with nearby cheek tones and draw the closed lids.
    eyes = polygon_mask(source.shape[:2], [
        [(537, 485), (542, 481), (549, 479), (554, 481), (559, 485),
         (559, 490), (555, 494), (548, 493), (542, 490)],
        [(582, 490), (584, 487), (588, 486), (591, 488), (592, 491),
         (591, 495), (589, 498), (585, 496), (582, 494)],
    ])
    eyes = cv2.dilate(eyes, np.ones((2, 2), np.uint8))
    closed = daylight.copy()
    columns = np.arange(source.shape[1])[None, :]
    rows = np.arange(source.shape[0])[:, None]
    for side, tone in [(columns < 570, (229, 218, 219)),
                       (columns >= 570, (230, 219, 224))]:
        selected = (eyes > 0) & side
        shade = np.clip((rows - 490) * 0.3, -4, 2)
        for channel in range(3):
            skin = np.broadcast_to(tone[channel] + shade, eyes.shape)
            closed[:, :, channel][selected] = skin[selected].astype(np.uint8)
    ex0, ey0, ex1, ey1 = EYE_BOX
    scale = 6
    lines = Image.new("RGBA", ((ex1 - ex0) * scale, (ey1 - ey0) * scale))
    draw = ImageDraw.Draw(lines)

    def curve(points, width):
        points = np.array(points, dtype=np.float32)
        coords = []
        for t in np.linspace(0, 1, 40):
            p = ((1-t)**3 * points[0] + 3*(1-t)**2*t * points[1]
                 + 3*(1-t)*t*t * points[2] + t**3 * points[3])
            coords.append(((p[0] - ex0) * scale, (p[1] - ey0) * scale))
        draw.line(coords, fill=(49, 52, 61, 255), width=round(width * scale), joint="curve")

    curve([(538, 486), (544, 490), (551, 492), (558, 487)], 1.35)
    curve([(582, 491), (585, 495), (589, 497), (591, 491)], 1.05)
    curve([(537, 484.5), (538, 485), (539, 486), (541, 487)], 1.3)
    lines = lines.resize((ex1 - ex0, ey1 - ey0), Image.Resampling.LANCZOS)
    patch = Image.fromarray(closed[ey0:ey1, ex0:ex1]).convert("RGBA")
    patch = Image.alpha_composite(patch, lines)
    feather = cv2.GaussianBlur(cv2.dilate(eyes, np.ones((5, 5), np.uint8)), (0, 0), 1.1)
    patch.putalpha(Image.fromarray(feather[ey0:ey1, ex0:ex1]))
    patch.save(ASSETS / "blink.webp", "WEBP", lossless=True, method=6)


if __name__ == "__main__":
    main()
