"""Tìm ảnh gần trùng giữa các tập (rò rỉ do khung hình liền nhau, ảnh chép lại...) bằng dHash 64 bit.

Cách dùng:
  python tools/kiem_tra_trung_lap.py <data_vX | thư mục gốc có các thư mục tập> [--nguong 6] [--chan]
         [--ra trung_lap.csv] [--cau-hinh <du_an.yaml>]

Đầu vào: data_vX/ (đọc list/*.lst) hoặc thư mục gốc chứa ảnh trong các thư mục tập (train/ val/ test/...).
So mọi cặp ảnh thuộc HAI TẬP KHÁC NHAU; ghi các cặp có khoảng cách Hamming <= --nguong vào trung_lap.csv
(mặc định trong thư mục đầu vào). Mã thoát 0; có --chan thì 1 khi tìm thấy cặp nào.
"""
import argparse
import sys
from functools import partial
from itertools import combinations
from pathlib import Path

import numpy as np
from PIL import Image

import lf  # noqa: F401
from lf import cau_hinh, chung
from lf.chia_tap import tap_tu_duong_dan
from lf.du_lieu import doc_lst

DUOI = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


def dhash(path, size=8):
    """dHash 64 bit: ảnh xám (size+1) x size, so từng cặp pixel kề nhau theo hàng."""
    with Image.open(path) as im:
        g = np.asarray(im.convert("L").resize((size + 1, size), Image.BILINEAR), np.int16)
    bits = (g[:, 1:] > g[:, :-1]).ravel()
    return int(np.packbits(bits).view(">u8")[0])


def liet_ke(goc, cfg_path):
    """-> list (tập, đường dẫn tương đối, đường dẫn đầy đủ)."""
    if (goc / "list").is_dir() and any((goc / "list").glob("*.lst")):
        return [(tap, cols[0], goc / cols[0]) for tap, rows in doc_lst(goc).items() for cols in rows]
    taps = cau_hinh.nap(cfg_path).chia_tap["tap"] if cfg_path else ["train", "val", "test"]
    out = []
    for p in sorted(goc.rglob("*")):
        if p.is_file() and p.suffix.lower() in DUOI:
            tap = tap_tu_duong_dan(str(p.relative_to(goc)), taps)
            if tap:
                out.append((tap, p.relative_to(goc).as_posix(), p))
    return out


def cap_gan(ha, hb, nguong, chunk=2048):
    """Các cặp (i, j, hamming) giữa hai mảng hash uint64."""
    out = []
    for s in range(0, len(ha), chunk):
        d = np.bitwise_count(ha[s:s + chunk, None] ^ hb[None, :])
        for i, j in zip(*np.nonzero(d <= nguong)):
            out.append((s + int(i), int(j), int(d[i, j])))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("goc", type=Path)
    ap.add_argument("--nguong", type=int, default=6, help="khoảng cách Hamming tối đa để coi là trùng (0-64)")
    ap.add_argument("--chan", action="store_true", help="mã thoát 1 nếu có cặp trùng")
    ap.add_argument("--ra", type=Path, help="CSV kết quả (mặc định <đầu vào>/trung_lap.csv)")
    cau_hinh.them_tham_so(ap)
    ap.add_argument("-j", "--so-tien-trinh", type=int, default=chung.default_workers(), help="số tiến trình song song")
    args = ap.parse_args()
    cau_hinh.kiem_lop_cu(args)
    cfg_path = args.cau_hinh
    if cfg_path is None:
        for d in (args.goc, Path.cwd()):
            if (d / "du_an.yaml").is_file():
                cfg_path = d / "du_an.yaml"
                break
    items = liet_ke(args.goc, cfg_path)
    hashes = chung.run_parallel(partial(dhash), [p for _, _, p in items], args.so_tien_trinh)
    theo_tap = {}
    for (tap, rel, _), h in zip(items, hashes):
        theo_tap.setdefault(tap, ([], []))
        theo_tap[tap][0].append(rel)
        theo_tap[tap][1].append(h)
    rows = []
    for ta, tb in combinations(sorted(theo_tap), 2):
        ra, ha = theo_tap[ta]
        rb, hb = theo_tap[tb]
        for i, j, d in cap_gan(np.array(ha, np.uint64), np.array(hb, np.uint64), args.nguong):
            rows.append([ra[i], ta, rb[j], tb, d])
    rows.sort(key=lambda r: (r[4], r[0], r[2]))
    out = args.ra or args.goc / "trung_lap.csv"
    chung.ghi_csv(out, ["anh_1", "tap_1", "anh_2", "tap_2", "hamming"], rows)
    print(f"{len(items)} ảnh ({', '.join(f'{t} {len(v[0])}' for t, v in sorted(theo_tap.items()))}); "
          f"{len(rows)} cặp gần trùng giữa hai tập (Hamming <= {args.nguong}) -> {out}")
    for r in rows[:20]:
        print(f"  {r[4]:2d}  {r[0]} ({r[1]})  ~  {r[2]} ({r[3]})")
    sys.exit(1 if rows and args.chan else 0)


if __name__ == "__main__":
    main()
