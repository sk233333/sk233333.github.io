"""Make layered animation assets from the supplied autumn illustration.

Requires Pillow, NumPy and OpenCV. All coordinates use the 1930 × 1080 source.
The background is repaired once, so the artwork itself never needs to warp.
"""
from pathlib import Path
import json
import random

import cv2
import numpy as np
from PIL import Image, ImageFilter

ASSETS = Path(__file__).resolve().parents[1] / "src/assets/images/autumn-scene"
OUT = ASSETS / "layers"
W, H = 1930, 1080


def smooth(v):
    v = np.clip(v, 0, 1)
    return v * v * (3 - 2 * v)


def polygon(points):
    result = np.zeros((H, W), np.uint8)
    cv2.fillPoly(result, [np.array(points, np.int32)], 255)
    return result


def soften(mask, amount=0.7):
    return cv2.GaussianBlur(mask.astype(np.float32) / 255, (0, 0), amount)


def traced(rgb, points, margin=3):
    outline = polygon(points)
    x, y, w, h = cv2.boundingRect(outline)
    x0, y0, x1, y1 = max(0, x-10), max(0, y-10), min(W, x+w+10), min(H, y+h+10)
    roi = np.s_[y0:y1, x0:x1]
    local = outline[roi]
    gc = np.full(local.shape, cv2.GC_BGD, np.uint8)
    gc[local > 0] = cv2.GC_PR_FGD
    core = cv2.erode(local, np.ones((2*margin+1, 2*margin+1), np.uint8))
    gc[core > 0] = cv2.GC_FGD
    cv2.grabCut(rgb[roi][:, :, ::-1].copy(), gc, None, np.zeros((1, 65), np.float64),
                np.zeros((1, 65), np.float64), 4, cv2.GC_INIT_WITH_MASK)
    result = np.zeros((H, W), np.float32)
    result[roi] = cv2.GaussianBlur(np.isin(gc, [cv2.GC_FGD, cv2.GC_PR_FGD]).astype(np.float32), (0, 0), 0.7)
    return result


def line_mask(paths, width):
    m = np.zeros((H, W), np.uint8)
    for path in paths:
        cv2.polylines(m, [np.array(path, np.int32)], False, 255, width, cv2.LINE_AA)
    return soften(m, 0.65)


def save_cutout(rgb, plate, alpha, path):
    ys, xs = np.where(alpha > 0.035)
    if not len(xs):
        return None
    x0, y0 = max(0, int(xs.min())-2), max(0, int(ys.min())-2)
    x1, y1 = min(W, int(xs.max())+3), min(H, int(ys.max())+3)
    a = alpha[y0:y1, x0:x1]
    original = rgb[y0:y1, x0:x1].astype(np.float32)
    backing = plate[y0:y1, x0:x1].astype(np.float32)
    color = np.clip((original - backing * (1-a[:, :, None])) / np.maximum(a[:, :, None], 0.001), 0, 255)
    rgba = np.dstack((color, np.round(a*255))).astype(np.uint8)
    rgba[rgba[:, :, 3] == 0, :3] = 0
    Image.fromarray(rgba).save(path, "WEBP", lossless=True, method=6)
    return (x0, y0, x1-x0, y1-y0)


def main():
    OUT.mkdir(exist_ok=True)
    rgb = np.asarray(Image.open(ASSETS / "source.jpg").convert("RGB"))
    if rgb.shape[:2] != (H, W):
        raise ValueError("Expected the original 1930 × 1080 illustration")

    ponytail = traced(rgb, [(309, 254), (324, 232), (350, 219), (381, 211),
        (415, 211), (447, 218), (464, 225), (446, 211), (420, 199),
        (389, 186), (411, 188), (451, 201), (490, 219), (519, 243),
        (540, 270), (558, 297), (579, 315), (605, 325), (633, 327),
        (659, 318), (674, 315), (678, 328), (666, 343), (651, 360),
        (626, 371), (595, 371), (565, 363), (536, 348), (509, 326),
        (489, 300), (470, 271), (449, 250), (425, 239), (414, 240),
        (423, 253), (409, 250), (387, 238), (362, 235), (339, 240)], 2)
    coat = traced(rgb, [(700, 432), (765, 429), (782, 447), (777, 492),
        (772, 530), (781, 577), (792, 623), (800, 672), (784, 691),
        (758, 697), (736, 691), (716, 701), (689, 700), (658, 692),
        (628, 679), (599, 662), (572, 641), (548, 618), (526, 594),
        (511, 567), (499, 542), (491, 515), (491, 496), (506, 489),
        (542, 481), (578, 471), (617, 462), (657, 447)], 4)
    right_hair = traced(rgb, [(1004, 548), (1027, 536), (1055, 535),
        (1083, 542), (1110, 557), (1137, 568), (1163, 571), (1190, 564),
        (1210, 552), (1231, 536), (1246, 524), (1263, 511),
        (1268, 495), (1254, 486), (1233, 489), (1217, 499),
        (1209, 511), (1215, 495), (1233, 484), (1256, 483),
        (1275, 493), (1287, 514), (1288, 535), (1300, 543),
        (1321, 555), (1327, 581), (1304, 600), (1275, 626),
        (1246, 652), (1219, 678), (1186, 705), (1152, 720),
        (1124, 713), (1103, 694), (1081, 677), (1056, 664),
        (1041, 648), (1064, 633), (1089, 625), (1062, 619),
        (1038, 621), (1021, 635), (1026, 614), (1044, 599),
        (1070, 594), (1054, 578), (1032, 561)], 2)
    right_coat = traced(rgb, [(1232, 666), (1282, 666), (1304, 693),
        (1287, 722), (1255, 748), (1216, 773), (1172, 799),
        (1126, 821), (1081, 831), (1053, 818), (1037, 790),
        (1032, 754), (1035, 724), (1048, 717), (1075, 722),
        (1112, 729), (1155, 720), (1192, 699)], 4)
    f = rgb.astype(np.float32)
    red = smooth((f[:, :, 0] - np.maximum(f[:, :, 1]*1.38, f[:, :, 2]*1.25) - 9) / 35)
    upper_ribbon = red * line_mask([
        [(1310, 594), (1285, 614), (1255, 630), (1215, 640), (1170, 642),
         (1135, 647), (1105, 658), (1081, 675), (1077, 692), (1085, 698)],
        [(1295, 610), (1260, 633), (1220, 637), (1180, 628), (1150, 608), (1130, 590)],
    ], 24)
    lower_ribbon = red * line_mask([
        [(1304, 736), (1272, 765), (1238, 793), (1195, 817), (1145, 832),
         (1092, 838), (1051, 844), (1017, 857), (1003, 876), (1014, 888),
         (1045, 896), (1084, 893), (1130, 879), (1177, 857), (1223, 829), (1260, 792)],
    ], 23)
    specs = [
        ("left-ponytail", ponytail, (667, 325), 1.9, 5.8, -1.2),
        ("left-coat", coat, (710, 438), 1.25, 6.5, -2.7),
        ("right-hair", right_hair, (1285, 585), 1.6, 5.1, -0.7),
        ("right-coat", right_coat, (1260, 685), 1.5, 6.0, -2.0),
        ("upper-ribbon", upper_ribbon, (1305, 600), 2.0, 4.7, -1.4),
        ("lower-ribbon", lower_ribbon, (1280, 745), 1.7, 5.5, -3.1),
    ]
    occupied = np.zeros((H, W), np.float32)
    layers = []
    for name, alpha, pivot, angle, duration, delay in specs:
        alpha = np.clip(alpha * (1-occupied), 0, 1)
        alpha[alpha < 0.045] = 0
        occupied = np.maximum(occupied, alpha)
        layers.append((name, alpha, pivot, angle, duration, delay))

    # Isolated colored leaves against the sky become individual sprites.
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    y, x = np.mgrid[:H, :W]
    sky = ((y < 180) | ((x > 995) & (y < 475)) | ((x < 290) & (y < 440)))
    color = (hsv[:, :, 1] > 105) & (hsv[:, :, 2] > 95)
    color &= (f[:, :, 0] > f[:, :, 1]*1.10) & (f[:, :, 1] > f[:, :, 2]*1.13)
    binary = (sky & color & (occupied < 0.01)).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    candidates = []
    for label in range(1, count):
        bx, by, bw, bh, area = stats[label]
        if 18 <= area <= 2200 and 4 <= bw <= 85 and 4 <= bh <= 85:
            candidates.append(label)
    rng = random.Random(42)
    rng.shuffle(candidates)
    chosen = candidates[:75]
    leaf_alpha = np.zeros((H, W), np.float32)
    leaf_items = []
    for label in chosen:
        bx, by, bw, bh, _ = stats[label]
        x0, y0, x1, y1 = max(0, bx-3), max(0, by-3), min(W, bx+bw+3), min(H, by+bh+3)
        local = (labels[y0:y1, x0:x1] == label).astype(np.float32)
        local = cv2.GaussianBlur(local, (0, 0), 0.6)
        leaf_alpha[y0:y1, x0:x1] = np.maximum(leaf_alpha[y0:y1, x0:x1], local)
        leaf_items.append((x0, y0, x1-x0, y1-y0, local))

    occupied = np.maximum(occupied, leaf_alpha)
    removal = cv2.dilate((occupied > 0.045).astype(np.uint8)*255, np.ones((3, 3), np.uint8))
    plate = cv2.inpaint(rgb, removal, 5, cv2.INPAINT_TELEA)
    Image.fromarray(plate).save(OUT / "plate.webp", "WEBP", quality=95, method=6)
    manifest = {"layers": [], "leaves": [], "atlasWidth": 1024, "atlasHeight": 1024}
    for name, alpha, pivot, angle, duration, delay in layers:
        box = save_cutout(rgb, plate, alpha, OUT / f"{name}.webp")
        if not box:
            continue
        bx, by, bw, bh = box
        manifest["layers"].append(dict(name=name, x=bx, y=by, width=bw, height=bh,
            pivotX=pivot[0]-bx, pivotY=pivot[1]-by, angle=angle, duration=duration, delay=delay))

    atlas = Image.new("RGBA", (1024, 1024))
    ax, ay, row_height = 3, 3, 0
    for x0, y0, bw, bh, a in leaf_items:
        if ax + bw + 3 > atlas.width:
            ax, ay, row_height = 3, ay + row_height + 6, 0
        if ay + bh + 3 > atlas.height:
            raise ValueError("Leaf atlas is full")
        orig = rgb[y0:y0+bh, x0:x0+bw].astype(np.float32)
        bg = plate[y0:y0+bh, x0:x0+bw].astype(np.float32)
        color = np.clip((orig-bg*(1-a[:, :, None]))/np.maximum(a[:, :, None], .001), 0, 255)
        rgba = np.dstack((color, np.round(a*255))).astype(np.uint8)
        rgba[rgba[:, :, 3] == 0, :3] = 0
        atlas.paste(Image.fromarray(rgba), (ax, ay))
        manifest["leaves"].append(dict(x=int(x0), y=int(y0), width=int(bw), height=int(bh), atlasX=int(ax), atlasY=int(ay)))
        ax += bw + 6
        row_height = max(row_height, bh)
    atlas.save(OUT / "leaves.webp", "WEBP", lossless=True, method=6)
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    # A softly blurred extension fills wide banner margins without stretching art.
    backdrop = Image.fromarray(rgb).resize((640, 358), Image.Resampling.LANCZOS)
    backdrop = backdrop.filter(ImageFilter.GaussianBlur(26))
    backdrop.save(OUT / "backdrop.webp", "WEBP", quality=88, method=6)


if __name__ == "__main__":
    main()
