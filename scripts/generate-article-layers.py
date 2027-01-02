"""Extract independently animated pieces from the supplied article illustration.

Requires Pillow, NumPy and OpenCV. Coordinates refer to misty-field.jpg.
The original stays untouched. The generated plate and cutouts are used at runtime.
"""
from pathlib import Path
import json

import cv2
import numpy as np
from PIL import Image

ASSETS = Path(__file__).resolve().parents[1] / "src/assets/images/article-scene"
OUT = ASSETS / "layers"
W, H = 1744, 856


def smooth(v):
    v = np.clip(v, 0, 1)
    return v * v * (3 - 2 * v)


def polygon(points, feather=0):
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [np.array(points, np.int32)], 255)
    m = m.astype(np.float32) / 255
    return cv2.GaussianBlur(m, (0, 0), feather) if feather else m


def grabcut(rgb, points, margin=3):
    """Refine a hand-traced silhouette against the local image colors."""
    outline = polygon(points).astype(np.uint8)
    x, y, w, h = cv2.boundingRect(outline)
    x0, y0, x1, y1 = max(0, x-12), max(0, y-12), min(W, x+w+12), min(H, y+h+12)
    roi = np.s_[y0:y1, x0:x1]
    local = outline[roi]
    gc = np.full(local.shape, cv2.GC_BGD, np.uint8)
    gc[local > 0] = cv2.GC_PR_FGD
    core = cv2.erode(local, np.ones((2*margin+1, 2*margin+1), np.uint8))
    gc[core > 0] = cv2.GC_FGD
    cv2.grabCut(rgb[roi][:, :, ::-1].copy(), gc, None, np.zeros((1, 65), np.float64),
                np.zeros((1, 65), np.float64), 4, cv2.GC_INIT_WITH_MASK)
    result = np.zeros((H, W), np.float32)
    result[roi] = cv2.GaussianBlur(np.isin(gc, [cv2.GC_FGD, cv2.GC_PR_FGD]).astype(np.float32), (0, 0), 0.65)
    return result


def reed_mask(rgb, points, feather=0.7):
    """Recover dark reed silhouettes, including the gaps between the plumes."""
    outline = polygon(points)
    broad = cv2.dilate((outline * 255).astype(np.uint8), np.ones((19, 19), np.uint8))
    background = cv2.inpaint(rgb, broad, 12, cv2.INPAINT_TELEA)
    bg = cv2.cvtColor(background, cv2.COLOR_RGB2GRAY).astype(np.float32)
    fg = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    # The foreground is darker than its surroundings. Keep the fine fringe.
    alpha = smooth((bg - fg - 2) / 18)
    alpha *= cv2.GaussianBlur(outline, (0, 0), feather)
    return alpha


def main():
    OUT.mkdir(exist_ok=True)
    rgb = np.asarray(Image.open(ASSETS / "misty-field.jpg").convert("RGB"))
    if rgb.shape[:2] != (H, W):
        raise ValueError("Expected the original 1744 × 856 artwork")

    hair = grabcut(rgb, [(620, 435), (627, 427), (634, 426), (639, 434),
        (643, 451), (645, 480), (643, 511), (641, 542), (638, 572),
        (633, 601), (628, 600), (628, 572), (629, 540), (630, 511),
        (626, 482), (622, 461)], 2)
    cloth = grabcut(rgb, [(588, 526), (610, 521), (620, 540), (616, 568),
        (609, 600), (601, 628), (590, 650), (575, 664), (552, 664),
        (538, 674), (516, 663), (496, 650), (480, 641), (490, 626),
        (510, 607), (531, 586), (552, 562), (570, 543)], 3)
    scarf = grabcut(rgb, [(587, 526), (590, 534), (568, 548), (549, 564),
        (529, 580), (508, 592), (499, 595), (496, 591), (508, 584),
        (523, 570), (542, 551), (563, 536)], 2)
    # The tall foreground plumes have independent pivots at their stems.
    tall = reed_mask(rgb, [(1376, 276), (1400, 267), (1435, 264), (1475, 269),
        (1518, 284), (1555, 306), (1580, 331), (1590, 356), (1606, 379),
        (1620, 400), (1634, 425), (1643, 448), (1665, 495), (1690, 559),
        (1715, 625), (1743, 690), (1743, 720), (1702, 637), (1675, 568),
        (1645, 510), (1623, 482), (1596, 469), (1560, 456), (1520, 447),
        (1503, 445), (1528, 441), (1565, 443), (1602, 451), (1618, 456),
        (1602, 436), (1570, 427), (1530, 422), (1490, 426), (1465, 432),
        (1482, 414), (1515, 401), (1470, 402), (1453, 406), (1463, 388),
        (1506, 379), (1470, 378), (1443, 383), (1454, 367), (1490, 352),
        (1456, 344), (1416, 338), (1396, 333), (1420, 324), (1463, 319),
        (1424, 308), (1402, 313), (1389, 322), (1401, 302), (1434, 291),
        (1402, 285)])
    lower = reed_mask(rgb, [(1426, 520), (1455, 523), (1490, 536), (1530, 552),
        (1573, 578), (1605, 610), (1632, 648), (1656, 690), (1680, 743),
        (1700, 807), (1712, 850), (1687, 854), (1667, 793), (1640, 751),
        (1604, 723), (1570, 698), (1536, 674), (1495, 655), (1465, 645),
        (1492, 646), (1528, 653), (1490, 632), (1454, 621), (1430, 615),
        (1470, 618), (1505, 627), (1470, 606), (1438, 598), (1425, 594),
        (1450, 595), (1495, 606), (1464, 574), (1443, 551)])
    # Fine grass is extracted in short sections along the ridge.
    y, x = np.mgrid[:H, :W].astype(np.float32)
    crest = np.interp(x, [0, 200, 350, 500, 650, 800, 1000, 1200, 1400, 1743],
                         [850, 775, 720, 680, 635, 565, 515, 480, 450, 425])
    band = smooth((y - crest + 25) / 25) * (1 - smooth((y - crest - 28) / 85))
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    closed = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 9)))
    detail = smooth((closed.astype(np.float32) - gray.astype(np.float32) - 2) / 15)
    guard = polygon([(460, 410), (660, 410), (669, 600), (640, 716),
                     (467, 715), (450, 645)], 10)
    grass = band * detail * (1 - guard) * (1 - np.maximum(tall, lower))
    groups = []
    # Short sections pivot near their roots. Slant the boundaries along the
    # grass so neighboring sections do not form a straight moving edge.
    ridge_x = x + (y - crest) * 0.24
    edges = np.linspace(175, 1760, 11)
    for left, right in zip(edges[:-1], edges[1:]):
        groups.append(grass * ((ridge_x >= left) & (ridge_x < right)))

    specs = [
        ("tall-reed", tall, (1715, 685), 2.3, 5.2, -1.1),
        ("lower-reed", lower, (1695, 830), 1.7, 6.1, -2.7),
        ("hair", hair, (632, 439), 1.35, 4.8, -0.8),
        ("cloth", cloth, (597, 535), 1.6, 5.6, -2.0),
        ("scarf", scarf, (581, 532), 2.0, 4.7, -1.4),
    ]
    for i, group in enumerate(groups):
        center = (edges[i] + edges[i + 1]) / 2
        root_y = float(np.interp(center, [0, 350, 650, 1000, 1400, 1743], [850, 720, 635, 515, 450, 425])) + 70
        specs.append((f"field-{i+1}", group, (center, root_y), 0.72 + (i % 3) * 0.12, 5.5 + (i % 4) * 0.6, -i * 0.63))

    # Give overlapping cutouts to the first layer, so each pixel has one owner.
    occupied = np.zeros((H, W), np.float32)
    layers = []
    for name, alpha, pivot, angle, duration, delay in specs:
        alpha = np.clip(alpha * (1 - occupied), 0, 1)
        alpha[alpha < 0.045] = 0
        occupied = np.maximum(occupied, alpha)
        layers.append((name, alpha, pivot, angle, duration, delay))

    removal = cv2.dilate((occupied > 0.045).astype(np.uint8) * 255, np.ones((3, 3), np.uint8))
    plate = cv2.inpaint(rgb, removal, 5, cv2.INPAINT_TELEA)
    Image.fromarray(plate).save(OUT / "plate.webp", lossless=True, method=6)
    manifest = []
    for name, alpha, pivot, angle, duration, delay in layers:
        ys, xs = np.where(alpha > 0)
        if not len(xs):
            continue
        x0, y0 = max(0, int(xs.min())-2), max(0, int(ys.min())-2)
        x1, y1 = min(W, int(xs.max())+3), min(H, int(ys.max())+3)
        a = alpha[y0:y1, x0:x1]
        # Unmatte against the reconstructed plate to reduce bright edge halos.
        original = rgb[y0:y1, x0:x1].astype(np.float32)
        backing = plate[y0:y1, x0:x1].astype(np.float32)
        color = np.clip((original - backing * (1 - a[:, :, None])) / np.maximum(a[:, :, None], 0.001), 0, 255)
        rgba = np.dstack((color, np.round(a * 255))).astype(np.uint8)
        rgba[rgba[:, :, 3] == 0, :3] = 0
        Image.fromarray(rgba).save(OUT / f"{name}.webp", lossless=True, method=6)
        manifest.append(dict(name=name, x=x0, y=y0, width=x1-x0, height=y1-y0,
                             pivotX=pivot[0]-x0, pivotY=pivot[1]-y0,
                             angle=angle, duration=duration, delay=delay))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
