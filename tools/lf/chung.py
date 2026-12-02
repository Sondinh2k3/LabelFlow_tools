"""Đọc ghi file, chạy song song."""
import csv
import hashlib
import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def read_png(path):
    path = Path(path)
    if not path.is_file():
        return None
    with Image.open(path) as im:
        return np.array(im)


def write_png(path, array):
    Image.fromarray(np.ascontiguousarray(array, dtype=np.uint8)).save(path)


def present_values(array):
    """Các giá trị có mặt trong mảng uint8 (bincount nhanh hơn np.unique nhiều lần)."""
    return set(np.flatnonzero(np.bincount(array.ravel(), minlength=256)).tolist())


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def link_or_copy(src, dst):
    """Liên kết cứng (nhanh, không tốn chỗ) nếu cùng ổ; không được thì chép."""
    dst = Path(dst)
    try:
        dst.unlink(missing_ok=True)
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)


def ghi_csv(path, header, rows):
    """CSV UTF-8 có BOM (mở đúng trong Excel). rows: list list hoặc list dict (theo header)."""
    with Path(path).open("w", encoding="utf-8-sig", newline="") as f:
        if rows and isinstance(rows[0], dict):
            w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
            w.writeheader()
        else:
            w = csv.writer(f)
            w.writerow(header)
        w.writerows(rows)


def doc_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def default_workers():
    return max(1, min(8, (os.cpu_count() or 2) - 1))


def run_parallel(fn, items, workers):
    """Như map(fn, items), giữ thứ tự. Ít ảnh thì chạy tuần tự (khởi động tiến trình trên Windows mất ~0,5 s)."""
    items = list(items)
    if workers <= 1 or len(items) < 8:
        return [fn(x) for x in items]
    workers = min(workers, len(items))
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, items, chunksize=max(1, len(items) // (workers * 4))))
