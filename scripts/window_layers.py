"""Separate the two open window leaves from the home illustration."""
import cv2
import numpy as np
from PIL import Image


def polygon(shape, points):
    mask = np.zeros(shape, np.uint8)
    cv2.fillPoly(mask, [np.array(points, np.int32)], 255)
    return mask


def smoothstep(value):
    value = np.clip(value, 0, 1)
    return value * value * (3 - 2 * value)


def window_masks(image):
    shape = image.shape[:2]
    # The lattice openings remain part of the stationary room behind the leaves.
    specs = [
        ("window-left.webp", (895, 0, 1110, 520),
         [(905, 0), (1104, 0), (1094, 418), (921, 511), (906, 499)],
         [(945, 100), (1063, 20), (1060, 327), (944, 392)]),
        ("window-right.webp", (1250, 45, 1485, 640),
         [(1261, 130), (1444, 51), (1464, 59), (1476, 565), (1261, 635)],
         [(1287, 218), (1422, 170), (1433, 469), (1289, 521)]),
    ]
    rgb = image.astype(np.float32)
    brightness = rgb.mean(axis=2)
    for name, box, outer, opening in specs:
        alpha = polygon(shape, outer).astype(np.float32) / 255
        inside = polygon(shape, opening) > 0
        if name == "window-left.webp":
            # The room is dark, while the leaf's wooden lattice is lighter.
            wood = smoothstep((brightness - 69) / 15)
            alpha[inside] *= wood[inside]
        else:
            # Trace the foreground lattice. The diagonal lines in the room
            # behind it must not travel with this leaf.
            bars = np.zeros(shape, np.uint8)
            strokes = [
                ([(1290, 301), (1343, 277), (1343, 238)], 7),
                ([(1312, 470), (1312, 248), (1413, 200), (1418, 440)], 11),
                ([(1312, 472), (1418, 440)], 10),
                ([(1339, 190), (1339, 276)], 5),
                ([(1392, 171), (1392, 255), (1425, 241)], 6),
                ([(1392, 211), (1414, 201)], 6),
                ([(1290, 445), (1338, 427), (1338, 463)], 7),
                ([(1338, 427), (1346, 431), (1346, 489)], 6),
                ([(1393, 487), (1393, 402), (1428, 389)], 7),
                ([(1393, 402), (1401, 407), (1401, 450)], 5),
            ]
            for points, width in strokes:
                cv2.polylines(bars, [np.array(points, np.int32)], False, 255, width, cv2.LINE_AA)
            alpha[inside] *= bars[inside].astype(np.float32) / 255
        alpha = cv2.GaussianBlur(alpha, (0, 0), 0.55)
        yield name, box, alpha


def split_windows(plate, illustration, assets):
    result = plate.copy()
    for name, box, alpha in window_masks(illustration):
        x0, y0, x1, y1 = box
        region = np.s_[y0:y1, x0:x1]
        a = alpha[region]
        rgba = np.dstack((illustration[region], np.round(a * 255).astype(np.uint8)))
        rgba[rgba[:, :, 3] == 0, :3] = 0
        Image.fromarray(rgba).save(assets / name, "WEBP", lossless=True, method=6)
        # Fill only the leaf and its antialiased edge. The surrounding frame
        # and the scenery seen through the lattice are kept in place.
        removal = cv2.dilate((a > 0.03).astype(np.uint8) * 255, np.ones((3, 3), np.uint8))
        result[region] = cv2.inpaint(result[region], removal, 5, cv2.INPAINT_TELEA)
    return result
