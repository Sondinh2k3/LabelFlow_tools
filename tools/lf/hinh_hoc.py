"""Hàm hình học dùng chung cho lõi và plugin (thuật toán giữ nguyên từ lf_common.py cũ, đã xoá)."""
from functools import lru_cache

import cv2
import numpy as np

KERNEL3 = np.ones((3, 3), np.uint8)


@lru_cache(maxsize=8)
def disk(r):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def dilate(mask, r):
    return cv2.dilate(mask.astype(np.uint8), disk(r)) > 0


def bbox(mask, pad, shape):
    """Khung chứa mask, nới pad px (cắt vùng xử lý cho nhanh). None nếu mask rỗng."""
    ys, xs = np.flatnonzero(mask.any(axis=1)), np.flatnonzero(mask.any(axis=0))
    if ys.size == 0:
        return None
    return (slice(max(0, ys[0] - pad), min(shape[0], ys[-1] + pad + 1)),
            slice(max(0, xs[0] - pad), min(shape[1], xs[-1] + pad + 1)))


def components(mask):
    """Số vùng liên thông (8 hướng) và bảng thống kê (x, y, w, h, diện tích) của từng vùng."""
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    return n - 1, stats[1:]


def inner_edge(region):
    """Pixel cạnh trong của vùng (gồm cả phần trùng khung ảnh)."""
    p = region.astype(np.uint8)
    return (p == 1) & (cv2.erode(p, KERNEL3, borderType=cv2.BORDER_REPLICATE) == 0)


def region_boundary(region):
    """Pixel cạnh trong của vùng, bỏ phần trùng khung ảnh."""
    boundary = inner_edge(region)
    boundary[:2, :] = boundary[-2:, :] = False
    boundary[:, :2] = boundary[:, -2:] = False
    return boundary


def row_extent(region):
    """Các hàng có vùng và x trái/phải của vùng trên từng hàng đó."""
    rows = np.flatnonzero(region.any(axis=1))
    sub = region[rows]
    left = np.argmax(sub, axis=1)
    right = region.shape[1] - 1 - np.argmax(sub[:, ::-1], axis=1)
    return rows, left, right


def snap_to_frame(region, t):
    """Kéo vùng ra sát khung ảnh ở chỗ nó dừng cách khung <= t px (đỉnh đa giác click hơi lọt vào
    trong ảnh). Trả về (vùng mới, số pixel thêm)."""
    if t <= 0 or not region.any():
        return region, 0
    out = region.copy()
    for p in (out, out.T):                          # theo hàng (trái, phải) rồi theo cột (trên, dưới)
        n = p.shape[1]
        rows, first, last = row_extent(p)
        cols = np.arange(n)[None, :]
        near_first, near_last = first <= t, last >= n - 1 - t
        p[rows[near_first]] |= cols < first[near_first, None]
        p[rows[near_last]] |= cols > last[near_last, None]
    return out, int(out.sum() - region.sum())


def run_lengths(mask):
    """Độ dài đoạn liên tiếp theo hàng ngang chứa mỗi pixel True (0 ở pixel False)."""
    h, w = mask.shape
    pad = np.zeros((h, w + 2), np.int8)
    pad[:, 1:-1] = mask
    d = np.diff(pad, axis=1).ravel()
    lengths = np.flatnonzero(d == -1) - np.flatnonzero(d == 1)
    out = np.zeros(h * w, np.int32)
    out[mask.ravel()] = np.repeat(lengths, lengths)
    return out.reshape(h, w)


def longest_run(flags):
    """(độ dài, vị trí bắt đầu) của đoạn True liên tiếp dài nhất; đoạn đầu tiên nếu bằng nhau."""
    best, best_start, run = 0, None, 0
    for i, f in enumerate(flags):
        run = run + 1 if f else 0
        if run > best:
            best, best_start = run, i - run + 1
    return best, best_start
