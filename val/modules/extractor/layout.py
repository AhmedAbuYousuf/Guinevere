"""Finds the parts of a page that aren't text, so a form can be rebuilt as a form:

- ruled lines (horizontal and vertical), found as long straight runs of dark pixels;
- boxes ("cells") enclosed by those lines, like a form's table of fields;
- tick boxes, small squares;
- pictures (logos, photos, signatures, stamps): whatever ink is left once text and lines are taken out.

Pure numpy. Coordinates in and out are pixels of the full-size page: (x, y, w, h).
"""
from __future__ import annotations

from collections import deque

import numpy as np

GRID = 520          # the long side of the small copy used to find pictures


def _components(mask: np.ndarray) -> list[tuple[int, int, int, int, int]]:
    """Connected areas (8-neighbour) of True cells: (x0, y0, x1, y1, cell count)."""
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    for y, x in np.argwhere(mask):
        if seen[y, x]:
            continue
        seen[y, x] = True
        q = deque([(y, x)])
        x0 = x1 = x
        y0 = y1 = y
        n = 0
        while q:
            cy, cx = q.popleft()
            n += 1
            x0, x1, y0, y1 = min(x0, cx), max(x1, cx), min(y0, cy), max(y1, cy)
            for ny in (cy - 1, cy, cy + 1):
                if ny < 0 or ny >= h:
                    continue
                for nx in (cx - 1, cx, cx + 1):
                    if 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        q.append((ny, nx))
        out.append((int(x0), int(y0), int(x1), int(y1), n))
    return out


def _dilate(mask: np.ndarray, r: int) -> np.ndarray:
    out = mask.copy()
    for _ in range(max(0, r)):
        m = out.copy()
        m[1:, :] |= out[:-1, :]
        m[:-1, :] |= out[1:, :]
        m[:, 1:] |= out[:, :-1]
        m[:, :-1] |= out[:, 1:]
        out = m
    return out


def _runs(row: np.ndarray, min_len: int, gap: int = 3) -> list[tuple[int, int]]:
    """[start, end) runs of True in a 1-D array, small gaps bridged, at least min_len long."""
    idx = np.flatnonzero(row)
    if idx.size == 0:
        return []
    breaks = np.flatnonzero(np.diff(idx) > gap)
    starts = np.concatenate(([idx[0]], idx[breaks + 1]))
    ends = np.concatenate((idx[breaks], [idx[-1]])) + 1
    return [(int(s), int(e)) for s, e in zip(starts, ends) if e - s >= min_len]


def _lines(ink: np.ndarray, min_len: int, max_thick: int) -> tuple[list[tuple], np.ndarray]:
    """Horizontal ruled lines in `ink`: [(x, y, w, h)] and a mask of their pixels."""
    H, W = ink.shape
    # a pixel is on a line if a window of min_len pixels starting there is (nearly) all ink
    c = np.zeros((H, W + 1), np.int32)
    np.cumsum(ink, axis=1, out=c[:, 1:])
    full = (c[:, min_len:] - c[:, :-min_len]) >= int(min_len * 0.95)
    on = np.zeros_like(ink)
    if full.size:
        # spread each window start back over the window it covers
        d = np.zeros((H, W + 1), np.int32)
        d[:, :full.shape[1]] += full
        d[:, min_len:min_len + full.shape[1]] -= full
        on = (np.cumsum(d, axis=1)[:, :W] > 0) & ink
    # join runs on neighbouring rows that overlap into one segment; a thin segment is a line,
    # a thick one is a filled shape (a logo, a dark bar) and isn't
    open_segs: list[list[int]] = []          # [x0, x1, first row, last row]
    done: list[list[int]] = []
    for r in np.flatnonzero(on.any(axis=1)):
        r = int(r)
        still = []
        for sg in open_segs:
            (still if sg[3] >= r - 1 else done).append(sg)
        open_segs = still
        for a, b in _runs(on[r], min_len):
            for sg in open_segs:
                if sg[3] == r - 1 and min(b, sg[1]) - max(a, sg[0]) > 0.5 * min(b - a, sg[1] - sg[0]):
                    sg[0], sg[1], sg[3] = min(sg[0], a), max(sg[1], b), r
                    break
            else:
                open_segs.append([a, b, r, r])
    done += open_segs
    segs = [(x0, y0, x1 - x0, y1 - y0 + 1) for x0, x1, y0, y1 in done if y1 - y0 + 1 <= max_thick]
    mask = np.zeros_like(ink)
    for x, y, w, h in segs:
        mask[max(0, y - 1):y + h + 1, x:x + w] = True
    return segs, mask


def _cells(h: list[tuple], v: list[tuple], tol: int) -> list[tuple]:
    """Boxes enclosed by lines: each pair of neighbouring horizontal lines, split by the vertical lines
    that reach both, where all four sides exist."""
    def h_covers(line, x0, x1):
        x, _y, w, _h = line
        return x <= x0 + tol and x + w >= x1 - tol

    def v_covers(line, y0, y1):
        _x, y, _w, hh = line
        return y <= y0 + tol and y + hh >= y1 - tol

    cells = []
    hs = sorted(h, key=lambda l: l[1])
    for i, top in enumerate(hs):
        for bottom in hs[i + 1:]:
            if bottom[1] - top[1] <= tol * 2:
                continue
            y0, y1 = top[1], bottom[1]
            # vertical lines spanning this band, left to right
            xs = sorted({l[0] for l in v if v_covers(l, y0, y1)})
            for xa, xb in zip(xs, xs[1:]):
                if xb - xa <= tol * 2:
                    continue
                if h_covers(top, xa, xb) and h_covers(bottom, xa, xb):
                    cells.append((xa, y0, xb - xa, y1 - y0))
            if xs:
                break                            # the next line down closes this band's cells
    # keep the smallest boxes when one contains another (a table's outer border)
    out = []
    for c in sorted(cells, key=lambda b: b[2] * b[3]):
        x, y, w, hh = c
        if not any(o[0] >= x - tol and o[1] >= y - tol and o[0] + o[2] <= x + w + tol and o[1] + o[3] <= y + hh + tol
                   for o in out):
            out.append(c)
    return sorted(out, key=lambda b: (b[1], b[0]))


def detect(rgb: np.ndarray, word_boxes: list[tuple[int, int, int, int]]) -> dict:
    """rgb: H x W x 3 uint8. word_boxes: where text was read. Returns {"pictures", "hlines", "vlines",
    "cells", "boxes" (tick boxes: x, y, w, h, ticked)} in full-page pixels."""
    H, W = rgb.shape[:2]
    gray = rgb.mean(axis=2)
    sat = rgb.max(axis=2).astype(np.int16) - rgb.min(axis=2).astype(np.int16)
    bg = np.percentile(gray, 90)
    dark = gray < bg - 40                                  # lines (even light grey ones) and print
    ink = (gray < bg - 45) | ((sat > 60) & (gray < bg - 12))

    text = np.zeros((H, W), bool)
    for x, y, w, h in word_boxes:
        text[max(0, y - 2):y + h + 2, max(0, x - 2):x + w + 2] = True

    # ruled lines: at least 4% of the page long, at most ~0.8% thick
    thick = max(3, int(0.008 * max(H, W)))
    hl, hmask = _lines(dark & ~text, max(20, int(0.04 * W)), thick)
    vl_t, vmask_t = _lines((dark & ~text).T, max(20, int(0.03 * H)), thick)
    vl = [(y, x, hh, w) for x, y, w, hh in vl_t]
    vmask = vmask_t.T
    tol = max(4, int(0.006 * max(H, W)))
    cells = _cells(hl, vl, tol)

    rest_full = ink & ~text & ~hmask & ~vmask
    # tick boxes and pictures on a small copy
    step = max(1, int(np.ceil(max(H, W) / GRID)))
    rest = rest_full[::step, ::step]
    sh, sw = rest.shape
    out = {"pictures": [], "hlines": [], "vlines": [], "cells": cells, "boxes": []}
    big = lambda a, b, c, d: (a * step, b * step, max(1, (c - a + 1) * step), max(1, (d - b + 1) * step))  # noqa: E731

    used_h, used_v = set(), set()
    for c in cells:                                        # lines that are part of a box aren't drawn twice
        for i, l in enumerate(hl):
            if abs(l[1] - c[1]) <= tol or abs(l[1] - (c[1] + c[3])) <= tol:
                if l[0] <= c[0] + tol and l[0] + l[2] >= c[0] + c[2] - tol:
                    used_h.add(i)
        for i, l in enumerate(vl):
            if abs(l[0] - c[0]) <= tol or abs(l[0] - (c[0] + c[2])) <= tol:
                if l[1] <= c[1] + tol and l[1] + l[3] >= c[1] + c[3] - tol:
                    used_v.add(i)
    out["hlines"] = [l for i, l in enumerate(hl) if i not in used_h]
    out["vlines"] = [l for i, l in enumerate(vl) if i not in used_v]

    parts = np.zeros_like(rest)
    for x0, y0, x1, y1, n in _components(rest):
        w, h = x1 - x0 + 1, y1 - y0 + 1
        fill = n / (w * h)
        if 0.010 * sw <= w <= 0.06 * sw and 0.7 <= w / h <= 1.4 and fill < 0.6 and n > 6:
            bx, by, bw, bh = big(x0, y0, x1, y1)
            inner = rest_full[by + bh // 4: by + bh - bh // 4, bx + bw // 4: bx + bw - bw // 4]
            out["boxes"].append((bx, by, bw, bh, bool(inner.size and inner.mean() > 0.12)))
        elif n >= 3:
            parts[y0:y1 + 1, x0:x1 + 1] |= rest[y0:y1 + 1, x0:x1 + 1]

    # pictures: what's left, joined up, big enough to matter, and not a whole block of the form
    joined = _dilate(parts, max(2, int(0.012 * max(sw, sh))))
    words_small = [((x + w / 2) / step, (y + h / 2) / step) for x, y, w, h in word_boxes]
    for x0, y0, x1, y1, _n in _components(joined):
        w, h = x1 - x0 + 1, y1 - y0 + 1
        if w * h < 0.003 * sw * sh or w < 0.03 * sw or h < 0.02 * sh:
            continue
        if w * h > 0.45 * sw * sh:                        # a page frame, a background or a scan's shadow
            continue
        sub = parts[y0:y1 + 1, x0:x1 + 1]
        if sub.mean() < 0.02:
            continue
        inside = sum(1 for cx, cy in words_small if x0 <= cx <= x1 and y0 <= cy <= y1)
        if inside >= 6 and sub.mean() < 0.15:             # sparse marks among lots of text: part of the form, not a picture
            continue
        ys, xs = np.nonzero(sub)
        tx0, ty0, tx1, ty1 = x0 + xs.min(), y0 + ys.min(), x0 + xs.max(), y0 + ys.max()
        if ty1 - ty0 + 1 < 0.015 * sh or tx1 - tx0 + 1 < 0.015 * sw:    # a stray line, not a picture
            continue
        out["pictures"].append(big(max(0, tx0 - 1), max(0, ty0 - 1), min(sw - 1, tx1 + 1), min(sh - 1, ty1 + 1)))
    # a tick box drawn with a double edge is found twice: keep the outer one
    boxes = sorted(out["boxes"], key=lambda b: -(b[2] * b[3]))
    kept = []
    for b in boxes:
        if not any(b[0] >= k[0] - 3 and b[1] >= k[1] - 3 and b[0] + b[2] <= k[0] + k[2] + 3 and b[1] + b[3] <= k[1] + k[3] + 3 for k in kept):
            kept.append(b)
    out["boxes"] = sorted(kept, key=lambda b: (b[1], b[0]))
    out["pictures"].sort(key=lambda b: (b[1] // max(1, H // 20), b[0]))
    out["pictures"] = out["pictures"][:30]
    plain = lambda t: tuple(v if isinstance(v, bool) else int(v) for v in t)  # noqa: E731  (JSON can't take numpy ints)
    return {k: [plain(t) for t in v] for k, v in out.items()}
