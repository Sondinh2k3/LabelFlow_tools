"""Kiểm tra cây ảnh TRƯỚC KHI import vào LabelFlow (ảnh linked bị sửa sau khi import thì app báo
"Linked image changed").

Cách dùng:
  python tools/kiem_tra_anh.py <thư mục ảnh> [--cau-hinh <du_an.yaml>] [--bao-cao kiem_tra_anh.csv]
  python tools/kiem_tra_anh.py <thư mục ảnh> --sua --ra <thư mục mới>

Chặn: ảnh không nằm trong thư mục thuộc chia_tap.tap; tên (stem) trùng trên toàn cây (LabelFlow khớp mặt nạ theo
tên); cùng ảnh (sha256) ở hai tập; ảnh hỏng.
Cảnh báo: đuôi viết hoa; ảnh không phải RGB 8-bit; tên lệch quy ước chia_tap.tien_to.
Thống kê theo tập, kích thước, chế độ màu.
--sua --ra <mới>: chép CẢ CÂY sang thư mục mới, chuyển ảnh về RGB 8-bit và đổi đuôi về chữ thường.
Không sửa tại chỗ. Mã thoát 1 nếu còn lỗi chặn.
"""
import argparse
import shutil
import sys
from collections import Counter, defaultdict
from functools import partial
from pathlib import Path

from PIL import Image

import lf  # noqa: F401
from lf import cau_hinh, chung
from lf.chia_tap import tap_theo_tien_to, tap_tu_duong_dan

DUOI = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


def doc_mot(path):
    """-> (kích thước (w, h) | None, mode | None, sha256, lỗi)."""
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            im.load()
            return im.size, im.mode, chung.sha256_file(path), None
    except Exception as e:  # noqa: BLE001 — mọi lỗi đọc ảnh = ảnh hỏng
        return None, None, chung.sha256_file(path), f"{type(e).__name__}: {e}"


def sua_mot(item, ra):
    """Chép một file sang cây mới; ảnh không RGB thì chuyển, đuôi hoa thì đổi thường. -> ghi chú."""
    src, rel, la_anh, mode = item
    rel = Path(rel)
    dst = Path(ra) / rel.with_name(rel.stem + rel.suffix.lower()) if la_anh else Path(ra) / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    if la_anh and mode not in (None, "RGB"):
        with Image.open(src) as im:
            rgb = im.convert("RGB")
            fmt = im.format
        rgb.save(dst, format=fmt, **({"quality": 95} if fmt == "JPEG" else {}))
        return f"{rel.as_posix()}: {mode} -> RGB"
    shutil.copy2(src, dst)
    return f"{rel.as_posix()}: đổi đuôi" if dst.name != rel.name else ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("goc", type=Path)
    cau_hinh.them_tham_so(ap)
    ap.add_argument("--bao-cao", type=Path, help="ghi danh sách vấn đề ra CSV")
    ap.add_argument("--sua", action="store_true", help="chép cây sang --ra, chuyển RGB, đổi đuôi về chữ thường")
    ap.add_argument("--ra", type=Path, help="thư mục mới cho --sua (chưa tồn tại hoặc rỗng, nằm ngoài thư mục gốc)")
    ap.add_argument("--bo-kiem-tien-to", action="store_true")
    ap.add_argument("-j", "--so-tien-trinh", type=int, default=chung.default_workers(), help="số tiến trình song song")
    args = ap.parse_args()
    cau_hinh.kiem_lop_cu(args)
    cfg = cau_hinh.tim(args.cau_hinh, du_lieu=[args.goc])
    goc = args.goc.resolve()
    if not goc.is_dir():
        raise SystemExit(f"{goc} không phải thư mục")
    if args.sua:
        if not args.ra:
            raise SystemExit("--sua cần --ra <thư mục mới> (không sửa tại chỗ)")
        ra = args.ra.resolve()
        if ra == goc or goc in ra.parents or ra in goc.parents:
            raise SystemExit("--ra phải nằm ngoài thư mục gốc (và không chứa thư mục gốc)")
        if ra.exists() and any(ra.iterdir()):
            raise SystemExit(f"{ra} đã có dữ liệu; chọn thư mục mới")

    taps = cfg.chia_tap["tap"]
    tat_ca = sorted(p for p in goc.rglob("*") if p.is_file())
    anh = [p for p in tat_ca if p.suffix.lower() in DUOI]
    infos = chung.run_parallel(doc_mot, anh, args.so_tien_trinh)
    van_de = []   # (mức, file, chi tiết)
    theo_stem, theo_sha = defaultdict(list), defaultdict(list)
    thong_ke = defaultdict(lambda: {"so": 0, "kich_thuoc": Counter(), "mode": Counter()})
    modes = {}
    for p, (size, mode, sha, loi) in zip(anh, infos):
        rel = p.relative_to(goc).as_posix()
        tap = tap_tu_duong_dan(str(p), taps)
        modes[p] = mode
        if tap is None:
            van_de.append(("chan", rel, f"không nằm trong thư mục tập nào {taps}"))
        if loi:
            van_de.append(("chan", rel, f"ảnh hỏng: {loi}"))
            continue
        theo_stem[p.stem].append(rel)
        theo_sha[sha].append((rel, tap))
        if p.suffix != p.suffix.lower():
            van_de.append(("canh_bao", rel, f"đuôi viết hoa {p.suffix}"))
        if mode != "RGB":
            van_de.append(("canh_bao", rel, f"không phải RGB 8-bit (mode {mode})"))
        goi_y = None if args.bo_kiem_tien_to else tap_theo_tien_to(p.stem, cfg.chia_tap["tien_to"])
        if tap and goi_y and goi_y != tap:
            van_de.append(("canh_bao", rel, f"tên gợi ý tập {goi_y} nhưng nằm ở {tap}"))
        t = thong_ke[tap or "(không rõ)"]
        t["so"] += 1
        t["kich_thuoc"][f"{size[0]}x{size[1]}"] += 1
        t["mode"][mode] += 1
    for s, rels in theo_stem.items():
        if len(rels) > 1:
            van_de.append(("chan", rels[0], f"tên '{s}' trùng: {', '.join(rels)}"))
    for sha, items in theo_sha.items():
        if len({t for _, t in items}) > 1:
            van_de.append(("chan", items[0][0], "cùng ảnh ở nhiều tập: " + ", ".join(f"{r} ({t})" for r, t in items)))

    print(f"{goc}: {len(anh)} ảnh, {len(tat_ca) - len(anh)} file khác")
    for tap, t in sorted(thong_ke.items()):
        print(f"  {tap:<12} {t['so']:>6} ảnh   kích thước: "
              + ", ".join(f"{k} ×{v}" for k, v in t["kich_thuoc"].most_common())
              + "   màu: " + ", ".join(f"{k} ×{v}" for k, v in t["mode"].most_common()))
    for muc, rel, ct in sorted(van_de, key=lambda x: (x[0] != "chan", x[1])):
        print(f"  [{muc}] {rel}: {ct}")
    if args.bao_cao:
        chung.ghi_csv(args.bao_cao, ["muc", "file", "chi_tiet"], [list(v) for v in van_de])
    n_chan = sum(1 for v in van_de if v[0] == "chan")

    if args.sua:
        items = [(p, p.relative_to(goc).as_posix(), p.suffix.lower() in DUOI, modes.get(p)) for p in tat_ca]
        notes = chung.run_parallel(partial(sua_mot, ra=str(ra)), items, args.so_tien_trinh)
        notes = [n for n in notes if n]
        print(f"Đã chép {len(items)} file sang {ra}; sửa {len(notes)} file (thư mục gốc không đổi).")
        for n in notes[:50]:
            print(f"  {n}")
        if n_chan:
            print(f"Còn {n_chan} lỗi chặn (tên trùng, rò rỉ, ảnh ngoài thư mục tập...): --sua không tự sửa các lỗi này.")
        print(f"Chạy lại kiểm tra trên {ra} rồi import thư mục đó (chế độ linked).")
    print("Nhắc: import ở chế độ linked; KHÔNG sửa, đổi tên hay di chuyển ảnh sau khi đã import.")
    sys.exit(1 if n_chan else 0)


if __name__ == "__main__":
    main()
