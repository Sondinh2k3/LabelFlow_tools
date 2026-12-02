"""Độ trùng khớp giữa hai người gán cùng một bộ ảnh (hiệu chuẩn, gán đôi).

Cách dùng:
  python tools/agreement.py <thư mục xuất A> <thư mục xuất B> [--min 0.95] [--cau-hinh <du_an.yaml>]

Hai thư mục xuất LabelFlow từ hai project/hai máy; ảnh được ghép theo SHA-256 của ảnh gốc (sourceSha256).
Với mỗi layer trong du_an.yaml:
  - semantic: tỷ lệ pixel trùng lớp (sau khi đổi về ID dự án), chỉ tính pixel mà CẢ HAI người đều đã tô
    (khác 255 trong bản xuất và khác bo_qua sau khi đổi).
  - vung: IoU.
Ảnh có layer semantic dưới ngưỡng --min được đánh dấu để hai người mở cạnh nhau và thống nhất quy tắc.
"""
import argparse
from pathlib import Path

import numpy as np

import lf  # noqa: F401
from lf import cau_hinh
from lf.chia_tap import ten_file
from lf.xuat import BanXuat


def chuan_bi(bx, cfg):
    ctx, loi = {}, []
    for ly in cfg.layer:
        ctx[ly.ten], e = ly.xu_ly.chuan_bi(ly, bx.classes, cfg)
        loi += e
    if loi:
        raise SystemExit(f"{bx.root}:\n  " + "\n  ".join(loi))
    return ctx


def diem(ly, cfg, a, b, lut_a, lut_b):
    """-> (tử, mẫu) của layer: semantic = (pixel trùng, pixel cả hai đã tô); vung = (giao, hợp)."""
    if ly.kieu == "semantic":
        ma, mb = lut_a[a], lut_b[b]
        scored = (a != 255) & (b != 255) & (ma >= 0) & (mb >= 0) & (ma != cfg.bo_qua) & (mb != cfg.bo_qua)
        return int(((ma == mb) & scored).sum()), int(scored.sum())
    ra, rb = a == 1, b == 1
    return int((ra & rb).sum()), int((ra | rb).sum())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("a", type=Path)
    ap.add_argument("b", type=Path)
    ap.add_argument("--min", type=float, default=0.95, help="đánh dấu ảnh trùng dưới ngưỡng này")
    cau_hinh.them_tham_so(ap)
    args = ap.parse_args()
    cau_hinh.kiem_lop_cu(args)
    cfg = cau_hinh.tim(args.cau_hinh, du_lieu=[args.a, args.b])
    xa, xb = BanXuat(args.a), BanXuat(args.b)
    ca, cb = chuan_bi(xa, cfg), chuan_bi(xb, cfg)
    left = {img["sourceSha256"]: img for img in xa.images}
    right = {img["sourceSha256"]: img for img in xb.images}
    shared = sorted(set(left) & set(right))
    if not shared:
        raise SystemExit("Không có ảnh chung (ghép theo SHA-256 ảnh gốc).")
    tong = {ly.ten: [0, 0] for ly in cfg.layer}
    rows = []
    for sha in shared:
        ia, ib = left[sha], right[sha]
        scores = {}
        for ly in cfg.layer:
            a, b = ly.xu_ly.doc(xa.root, ia, ly), ly.xu_ly.doc(xb.root, ib, ly)
            if a is None or b is None or a.shape != b.shape:
                scores[ly.ten] = None
                continue
            t, m = diem(ly, cfg, a, b, ca.get(ly.ten), cb.get(ly.ten))
            tong[ly.ten][0] += t
            tong[ly.ten][1] += m
            scores[ly.ten] = t / m if m else None
        rows.append((scores, ten_file(ia["source"])))

    def khoa(r):
        sem = [r[0][ly.ten] for ly in cfg.semantic if r[0][ly.ten] is not None]
        return (not sem, min(sem) if sem else 0)

    print(f"{len(shared)} ảnh chung")
    for scores, name in sorted(rows, key=khoa):
        thap = any(scores[ly.ten] is not None and scores[ly.ten] < args.min for ly in cfg.semantic)
        cols = "  ".join(f"{ly.ten} {'IoU ' if ly.kieu == 'vung' else ''}"
                         + ("  n/a " if scores[ly.ten] is None else f"{scores[ly.ten]:6.1%}") for ly in cfg.layer)
        print(f"  {cols}  {name}" + ("  <-- dưới ngưỡng" if thap else ""))
    for ly in cfg.layer:
        t, m = tong[ly.ten]
        if m:
            if ly.kieu == "semantic":
                print(f"{ly.ten}: trùng {t / m:.2%} trên pixel cả hai đã tô (mục tiêu {args.min:.0%})")
            else:
                print(f"{ly.ten}: IoU {t / m:.2%}")


if __name__ == "__main__":
    main()
