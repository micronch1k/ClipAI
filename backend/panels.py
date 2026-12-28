"""Validate a fixed 2x2 call grid. Coordinates are source pixels on a small proxy."""

from statistics import median

import numpy as np


def rails(image):
    # Require continuous near-white or near-black dividers. Ignore flat scenes.
    n = len(image)
    mid = n // 2
    for mask in (image > 220, image < 24):
        lines = mask.mean(axis=1) > 0.74
        if not lines[mid]:
            continue
        edges = np.flatnonzero(np.diff(np.r_[False, lines, False])).reshape(-1, 2)
        center = next((a, b) for a, b in edges if a <= mid < b)
        if center[1] - center[0] > n * 0.04:
            continue
        lo = max((b for a, b in edges if b < n * 0.14), default=0)
        hi = min((a for a, b in edges if a > n * 0.86), default=n)
        if abs(lo + hi - n) > 0.025 * n:
            continue
        return [int(v) for v in (lo, *center, hi)]
    return None


def panel_evidence(img):
    if min(img.shape) < 240:
        return None
    xs, ys = rails(img.T), rails(img)
    if not xs or not ys:
        return None
    h, w = img.shape
    # Preserve embedded high-contrast lower thirds from their original pixels.
    # Scan inwards from each outer edge until the character run ends.
    labels = []
    for y in (ys[1], ys[3]):
        for x, direction in ((xs[0], 1), (xs[3] - 1, -1)):
            band = img[y - round(h * 0.04) : y - 2, x : x + direction * (w // 4) : direction]
            ink = (band > 180).sum(axis=0)
            letters = np.flatnonzero((ink >= 2) & (ink < len(band)))
            stop = 0
            for col in letters:
                if col - stop > w * 0.013 or band[0, col] > 105:
                    break
                stop = int(col)
            labels.append(stop + 4 if stop > w * 0.06 else 0)
    # An interrupted crossing often carries a channel mark.
    center = img[h // 2 - h // 16 : h // 2 + h // 16, w // 2 - w // 32 : w // 2 + w // 32]
    crossing = img[h // 2, w // 2 - 20 : w // 2 + 20]
    mark = bool(np.std(center) > 55 and 0.15 < np.mean(crossing > 220) < 0.8)
    return dict(xs=xs, ys=ys, labels=labels, mark=mark, width=w, height=h)


def wide_reactions(cells, xs, ys, labels, mark, w, h):
    """Use full-width strips for a close lower pair, retaining lateral gestures."""
    crops = []
    for i in (2, 3):
        x0, x1 = xs[2 * (i % 2) : 2 * (i % 2) + 2]
        # Exclude the inner corner when a channel mark straddles both panels.
        inset = round(h * 0.08) if mark else 2
        left, right = (x0 + 2, x1 - inset) if i == 2 else (x0 + inset, x1 - 2)
        width = right - left
        height = width * 170 / 360
        boxes = cells[i]
        top = max(ys[2] + 2, max(y + fh * 0.61 for _, y, _, fh in boxes) - height)
        ceiling = min(y - fh * 0.76 for _, y, _, fh in boxes)
        if top > ceiling or top + height > ys[3] - (h * 0.045 if labels[i] else 2):
            return None
        # Reserve the outer corner for the original name tag.
        margin = (labels[i] + 10) * width / 360
        if any(
            min(x - left - (margin if i == 2 else 0), right - x - (margin if i == 3 else 0)) < fw * 0.56
            for x, _, fw, _ in boxes
        ):
            return None
        crops.append([left / w, top / h, width / w, height / h])
    return crops


def grid_decision(samples):
    if len(samples) < 8 or any(s.get("scene") or not s.get("panels") for s in samples):
        return None
    if any(b["at"] - a["at"] > 500 for a, b in zip(samples, samples[1:])):
        return None
    panels = [s["panels"] for s in samples]
    ref = panels[0]
    w, h = ref["width"], ref["height"]
    xs, ys = ref["xs"], ref["ys"]
    if any(abs(x - y) > 2 for p in panels for key in ("xs", "ys") for x, y in zip(p[key], ref[key])):
        return None
    # A minority of missed frontal detections is normal. Never invent a crop
    # from an empty quadrant, two people in one cell or a changing scene.
    cells = [[] for _ in range(4)]
    for sample in samples:
        occupied = set()
        for x, y, fw, fh in sample["faces"]:
            i = 2 * int(y >= 0.5) + int(x >= 0.5)
            if i in occupied or fw < 0.035:
                return None
            occupied.add(i)
            cells[i].append((x * w, y * h, fw * w, fh * h))
    counts = sorted(len(cell) for cell in cells)
    if counts[0] < max(2, len(samples) * 0.04) or counts[1] < len(samples) * 0.65:
        return None
    labels = [int(median(widths)) for widths in zip(*(p["labels"] for p in panels))]
    if any(labels) and not all(labels):
        return None
    tiles = []
    for i, boxes in enumerate(cells):
        row, col = divmod(i, 2)
        x0, x1 = xs[col * 2 : col * 2 + 2]
        y0, y1 = ys[row * 2 : row * 2 + 2]
        top, bottom = y0 + 2, y1 - 2
        left = min(x - fw * 0.56 for x, y, fw, fh in boxes)
        right = max(x + fw * 0.56 for x, y, fw, fh in boxes)
        if any(y - fh * 0.59 < top or y + fh * 0.59 > bottom for x, y, fw, fh in boxes):
            return None
        center = (left + right) / 2
        if abs(center - (x0 + x1) / 2) > (x1 - x0) * 0.21:
            return None
        label = labels[i]
        if label and abs(center - (x1 if col else x0)) < label + (bottom - top) * 0.5:
            bottom -= round(h * 0.04)
            if any(y + fh * 0.56 > bottom for x, y, fw, fh in boxes):
                return None
        tiles.append(
            dict(
                cx=center, top=top, bottom=bottom, span=right - left, edge=min(center - x0, x1 - center)
            )
        )
    # Give the row with wider faces more lateral room. Keep one fixed frame
    # for every participant, including while they turn away or lean forward.
    limits = [
        min(int((t["bottom"] - t["top"]) * 178 / (t["span"] + 2)) for t in tiles[j : j + 2])
        for j in (0, 2)
    ]
    mark = all(p["mark"] for p in panels)
    wide = wide_reactions(cells, xs, ys, labels, mark, w, h) if limits[1] < 230 else None
    if wide:
        heights = [188 if all(labels) else 206, 170]
        tiles = tiles[:2]
    else:
        total = 490 if all(labels) else 536
        if sum(limits) < total or min(limits) < 196:
            return None
        first = min(limits[0], max(total - limits[1], total // 2)) // 2 * 2
        heights = [first, total - first]
    crops = []
    for i, tile in enumerate(tiles):
        height = tile["bottom"] - tile["top"]
        width = height * 178 / heights[i // 2]
        if width / 2 + 2 > tile["edge"] or width < tile["span"]:
            return None
        crops.append([(tile["cx"] - width / 2) / w, tile["top"] / h, width / w, height / h])
    tags = []
    if all(labels):
        for i, length in enumerate(labels):
            x = xs[3] - length if i % 2 else xs[0] + 1
            y = ys[1 + 2 * (i // 2)] - round(h * 0.041)
            tags.append([x / w, y / h, length / w, (round(h * 0.041) - 1) / h])
    lower = 640 - (344 if wide else heights[1] + (22 if tags else 0))
    return dict(
        crops=crops + (wide or []),
        heights=heights,
        wide=bool(wide),
        caption_y=heights[0] + (22 if tags else 0) + lower,
        tags=tags,
        mark=mark,
        aspect=w / h,
    )


def grid_graph(grid, w, h):
    """One portrait graph for both resolutions. Place captions between the rows."""

    def px(n):
        return 2 * round(n * w / 720)

    tw = px(178)
    top, bottom = (px(v) for v in grid["heights"])
    tag_height = px(22) if grid["tags"] else 0
    lower = h - bottom - tag_height
    layers = []
    for i, rect in enumerate(grid["crops"]):
        if grid["wide"] and i >= 2:
            layers.append((rect, w, bottom, 0, h - bottom if i == 3 else h - 2 * bottom - px(4)))
            continue
        layers.append(
            (rect, tw, top if i < 2 else bottom, w - tw if i % 2 else 0, lower if i >= 2 else 0)
        )
    for i, rect in enumerate(grid["tags"]):
        width = min(px(160), px(rect[2] * grid["aspect"] / rect[3] * 16))
        if grid["wide"] and i >= 2:
            x = px(4) if i == 2 else w - width - px(4)
            layers.append((rect, width, px(16), x, layers[i][4] + bottom - px(20)))
            continue
        x = (w - tw if i % 2 else 0) + (tw - width) // 2
        layers.append((rect, width, px(16), x, (h - tag_height if i >= 2 else top) + px(3)))
    if grid["mark"]:
        size = 0.15
        width = size / grid["aspect"]
        layers.append(
            (
                [(1 - width) / 2, (1 - size) / 2, width, size],
                px(36),
                px(36),
                w // 2 - px(18),
                top - px(38),
            )
        )
    names = "".join(f"[tile{i}]" for i in range(len(layers)))
    graph = [f"split={len(layers)}{names}"]
    for i, ((x, y, rw, rh), width, height, left, upper) in enumerate(layers):
        crop = f"[tile{i}]crop=iw*{rw}:ih*{rh}:iw*{x}:ih*{y},scale={width}:{height}:force_original_aspect_ratio=increase:reset_sar=1,crop={width}:{height},setsar=1"
        if i == 0:
            graph.append(crop + f",pad={w}:{h}:0:0:color=0x101216[base0]")
        else:
            graph.append(crop + f"[part{i}]")
            graph.append(f"[base{i - 1}][part{i}]overlay={left}:{upper}:shortest=1[base{i}]")
    graph.append(f"[base{len(layers) - 1}]setsar=1")
    return ";".join(graph)
