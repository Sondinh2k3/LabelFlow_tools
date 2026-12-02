"""Chia ảnh cho người gán: mỗi người một thư mục, GIỮ thư mục tập (để --tap-theo-thu-muc đọc lại được).

Cách dùng:
  python tools/chia_lo.py <thư mục ảnh gốc> --lo lo02 --nguoi an binh chi --ra <batches>
         [--so-anh 300] [--gan-doi 0.05] [--chon danh_sach.txt] [--hat-giong 0] [--cau-hinh <du_an.yaml>]

Ảnh gốc nằm trong các thư mục tập (vd. images/train, images/val). Kết quả:
  <batches>/<lo>_<nguoi>/<tap>/<tên gốc>      (chép; mỗi ảnh một người)
  <batches>/giao_viec.csv                      (ghi thêm: lo, nguoi, tap, ten, nguon, gan_doi)
Ảnh đã có trong giao_viec.csv không được giao lại. --gan-doi: tỉ lệ ảnh giao thêm cho người thứ hai (đo độ đồng
thuận bằng agreement.py). --chon: chỉ chia các ảnh có tên (không đuôi) hoặc đường dẫn tương đối trong file.
"""
import argparse
import random
import shutil
from pathlib import Path

import lf  # noqa: F401
from lf import cau_hinh, chung
from lf.chia_tap import tap_tu_duong_dan

DUOI = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
COT = ["lo", "nguoi", "tap", "ten", "nguon", "gan_doi"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("goc", type=Path)
    ap.add_argument("--lo", required=True, help="tên lô, vd. lo02")
    ap.add_argument("--nguoi", nargs="+", required=True, help="tên người gán (a-z, 0-9, _)")
    ap.add_argument("--ra", type=Path, required=True, help="thư mục batches/")
    ap.add_argument("--so-anh", type=int, help="số ảnh tối đa của lô (mặc định: mọi ảnh chưa giao)")
    ap.add_argument("--gan-doi", type=float, default=0.0, help="tỉ lệ ảnh giao cho hai người (0-1)")
    ap.add_argument("--chon", type=Path, help="file danh sách ảnh cần chia (mỗi dòng một tên)")
    ap.add_argument("--hat-giong", type=int, default=0, help="hạt giống ngẫu nhiên")
    cau_hinh.them_tham_so(ap)
    args = ap.parse_args()
    cau_hinh.kiem_lop_cu(args)
    cfg = cau_hinh.tim(args.cau_hinh, du_lieu=[args.goc])
    for n in args.nguoi + [args.lo]:
        if not cau_hinh.MA_RE.match(n):
            raise SystemExit(f"'{n}': tên lô/người chỉ gồm a-z, 0-9, _")
    if len(set(args.nguoi)) != len(args.nguoi):
        raise SystemExit("--nguoi bị trùng")
    if args.gan_doi and len(args.nguoi) < 2:
        raise SystemExit("--gan-doi cần ít nhất hai người")
    if not 0 <= args.gan_doi <= 1:
        raise SystemExit("--gan-doi trong khoảng 0-1")

    goc = args.goc.resolve()
    log_path = args.ra / "giao_viec.csv"
    cu = chung.doc_csv(log_path) if log_path.is_file() else []
    da_giao = {r["ten"] for r in cu}
    if any(r["lo"] == args.lo for r in cu):
        raise SystemExit(f"Lô {args.lo} đã có trong {log_path}; dùng tên lô mới")
    for n in args.nguoi:
        d = args.ra / f"{args.lo}_{n}"
        if d.exists() and any(d.iterdir()):
            raise SystemExit(f"{d} đã có dữ liệu; không ghi đè")
    chon = None
    if args.chon:
        chon = {line.strip().replace("\\", "/") for line in args.chon.read_text(encoding="utf-8").splitlines()
                if line.strip()}

    anh, khong_tap = [], []
    for p in sorted(goc.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in DUOI:
            continue
        rel = p.relative_to(goc).as_posix()
        if chon is not None and p.stem not in chon and rel not in chon:
            continue
        tap = tap_tu_duong_dan(str(p), cfg.chia_tap["tap"])
        if tap is None:
            khong_tap.append(rel)
        elif p.stem not in da_giao:
            anh.append((p, tap))
    if khong_tap:
        print(f"Bỏ {len(khong_tap)} ảnh không nằm trong thư mục tập, vd. {', '.join(khong_tap[:3])}")
    rng = random.Random(args.hat_giong)
    rng.shuffle(anh)
    if args.so_anh is not None:
        anh = anh[:args.so_anh]
    n_doi = round(args.gan_doi * len(anh))
    giao = []
    for i, (p, tap) in enumerate(anh):
        nguoi = args.nguoi[i % len(args.nguoi)]
        giao.append((p, tap, nguoi, 0))
        if i < n_doi:
            khac = [x for x in args.nguoi if x != nguoi]
            giao.append((p, tap, rng.choice(khac), 1))
    rows = []
    for p, tap, nguoi, doi in giao:
        dst = args.ra / f"{args.lo}_{nguoi}" / tap / p.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        rows.append({"lo": args.lo, "nguoi": nguoi, "tap": tap, "ten": p.stem, "nguon": str(p), "gan_doi": doi})
    args.ra.mkdir(parents=True, exist_ok=True)
    chung.ghi_csv(log_path, COT, cu + rows)
    print(f"Lô {args.lo}: {len(anh)} ảnh ({n_doi} gán đôi) -> {args.ra}")
    for n in args.nguoi:
        print(f"  {n}: {sum(1 for r in rows if r['nguoi'] == n)} ảnh")
    print("Nhắc: mỗi người import thư mục của mình ở chế độ linked; không đổi tên hay di chuyển ảnh sau khi import.")


if __name__ == "__main__":
    main()
