"""Extract the winter figure into anchored, independently animated cutouts.

Requires Pillow, NumPy and OpenCV. The original 1747 × 1080 image is preserved.
The static plate retains the foreground plum branches and the distant scenery.
"""
from pathlib import Path
import json

import cv2
import numpy as np
from PIL import Image, ImageFilter

ASSETS = Path(__file__).resolve().parents[1] / "src/assets/images/winter-scene"
OUT = ASSETS / "layers"
W, H = 1747, 1080


def smooth(v):
    v = np.clip(v, 0, 1)
    return v*v*(3-2*v)


def outline(points, feather=1.0):
    mask = np.zeros((H, W), np.uint8)
    cv2.fillPoly(mask, [np.array(points, np.int32)], 255)
    return cv2.GaussianBlur(mask.astype(np.float32)/255, (0, 0), feather)


def main():
    OUT.mkdir(exist_ok=True)
    rgb = np.asarray(Image.open(ASSETS / "source.jpg").convert("RGB"))
    if rgb.shape[:2] != (H, W):
        raise ValueError("Expected the original 1747 × 1080 artwork")
    f = rgb.astype(np.float32)
    r, g, b = f[:, :, 0], f[:, :, 1], f[:, :, 2]
    y, x = np.mgrid[:H, :W].astype(np.float32)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)

    # Follow the ponytail's outer contour. Bright foreground snow and red
    # blossoms crossing the hair stay on the plate.
    tail_outline = outline([(1010, 0), (1110, 0), (1152, 50), (1190, 112),
        (1217, 181), (1245, 240), (1264, 283), (1253, 294), (1227, 276),
        (1241, 360), (1261, 462), (1283, 567), (1308, 670),
        (1338, 777), (1376, 895), (1422, 1002), (1468, 1079),
        (1438, 1079), (1395, 989), (1356, 911), (1387, 1034),
        (1408, 1079), (1022, 1079), (1012, 931), (1005, 794),
        (1004, 646), (1011, 489), (1018, 331), (1019, 188)], 1.4)
    blue = smooth((b-r-8)/19) * smooth((b-g-1)/9)
    snow = smooth((gray-184)/36) * smooth((y-340)/100)
    blossoms = smooth((r-b-4)/24)
    tail = tail_outline * blue * (1-snow) * (1-blossoms)

    # The loose locks below the cheek pivot near the ear. Keep the face,
    # neck and shoulder fixed.
    locks_outline = outline([(771, 385), (801, 372), (834, 382), (865, 400),
        (893, 426), (911, 453), (922, 479), (914, 493), (895, 480),
        (878, 456), (859, 448), (840, 464), (822, 491), (797, 518),
        (775, 537), (757, 548), (742, 552), (756, 535), (773, 511),
        (787, 484), (793, 457), (782, 443), (771, 422)], 1.0)
    locks = locks_outline * smooth((b-r-7)/20) * (1-blossoms)

    # A small portion of the embroidered sleeve is free to lift at the cuff.
    # The soft branch crossing it is left in the foreground.
    sleeve_outline = outline([(300, 731), (329, 727), (372, 745), (419, 774),
        (471, 796), (518, 811), (562, 820), (607, 811), (653, 785),
        (692, 751), (730, 722), (750, 739), (742, 789), (721, 838),
        (691, 896), (657, 952), (619, 996), (564, 1038), (511, 1068),
        (425, 1079), (332, 1079), (290, 1055), (260, 1000),
        (250, 927), (254, 856), (268, 793)], 1.6)
    sleeve = sleeve_outline * smooth((b-r-9)/22) * (1-smooth((gray-178)/40))

    specs = [
        ("ponytail", tail, (1010, 76), 1.05, 6.8, -1.4),
        ("side-locks", locks, (819, 405), 1.9, 5.3, -2.2),
        ("sleeve", sleeve, (770, 641), 1.0, 7.1, -3.0),
    ]
    occupied = np.zeros((H, W), np.float32)
    layers = []
    for name, alpha, pivot, angle, duration, delay in specs:
        alpha = np.clip(alpha * (1-occupied), 0, 1)
        alpha[alpha < .045] = 0
        occupied = np.maximum(occupied, alpha)
        layers.append((name, alpha, pivot, angle, duration, delay))
    removal = cv2.dilate((occupied > .045).astype(np.uint8)*255, np.ones((3, 3), np.uint8))
    plate = cv2.inpaint(rgb, removal, 7, cv2.INPAINT_TELEA)
    Image.fromarray(plate).save(OUT / "plate.webp", "WEBP", quality=96, method=6)

    manifest = []
    for name, alpha, pivot, angle, duration, delay in layers:
        ys, xs = np.where(alpha > 0)
        if not len(xs):
            continue
        x0, y0 = max(0, int(xs.min())-2), max(0, int(ys.min())-2)
        x1, y1 = min(W, int(xs.max())+3), min(H, int(ys.max())+3)
        a = alpha[y0:y1, x0:x1]
        original = rgb[y0:y1, x0:x1].astype(np.float32)
        backing = plate[y0:y1, x0:x1].astype(np.float32)
        color = np.clip((original-backing*(1-a[:, :, None])) / np.maximum(a[:, :, None], .001), 0, 255)
        rgba = np.dstack((color, np.round(a*255))).astype(np.uint8)
        rgba[rgba[:, :, 3] == 0, :3] = 0
        Image.fromarray(rgba).save(OUT / f"{name}.webp", "WEBP", lossless=True, method=6)
        manifest.append(dict(name=name, x=x0, y=y0, width=x1-x0, height=y1-y0,
                             pivotX=pivot[0]-x0, pivotY=pivot[1]-y0, angle=angle,
                             duration=duration, delay=delay))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    backdrop = Image.fromarray(rgb).resize((640, 396), Image.Resampling.LANCZOS)
    backdrop.filter(ImageFilter.GaussianBlur(25)).save(OUT / "backdrop.webp", "WEBP", quality=88, method=6)


if __name__ == "__main__":
    main()
