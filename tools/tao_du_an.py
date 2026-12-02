"""Tạo, kiểm tra gói dự án và in cấu hình cho LabelFlow.

Cách dùng:
  python tools/tao_du_an.py moi <ma> [--ra <thư mục>]   chép tools/du_an/mau/ sang thư mục mới (mặc định tools/du_an/<ma>/)
  python tools/tao_du_an.py kiem <du_an.yaml>           kiểm tra cấu hình, in tóm tắt (mã thoát 1 nếu lỗi)
  python tools/tao_du_an.py labelflow <du_an.yaml>      in danh sách lớp để dán vào "Custom list" khi tạo project
                                                        LabelFlow (mỗi dòng "ma #mau", đúng thứ tự ID) và các layer
                                                        cần có trong profile
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

import lf  # noqa: F401
from lf import cau_hinh

MAU = cau_hinh.TOOLS / "du_an" / "mau"


def moi(args):
    if not cau_hinh.MA_RE.match(args.ma):
        raise SystemExit(f"ma '{args.ma}' sai định dạng (chỉ a-z, 0-9, _)")
    dst = args.ra or cau_hinh.TOOLS / "du_an" / args.ma
    if (dst / "du_an.yaml").exists():
        raise SystemExit(f"{dst / 'du_an.yaml'} đã có; không ghi đè")
    dst.mkdir(parents=True, exist_ok=True)
    for p in MAU.iterdir():
        if p.is_file():
            shutil.copy2(p, dst / p.name)
    y = dst / "du_an.yaml"
    text = y.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^(\s*ma:\s*)mau(\b.*)$", rf"\g<1>{args.ma}\2", text, count=1)
    text = re.sub(r'(?m)^(\s*ten:\s*)"Dự án mẫu"', rf'\1"{args.ma}"', text, count=1)
    y.write_text(text, encoding="utf-8")
    cau_hinh.nap(y)
    print(f"Đã tạo {y}\nTiếp theo: sửa bo_lop và layer, rồi chạy\n"
          f"  python tools/tao_du_an.py kiem {y}\n  python tools/tao_du_an.py labelflow {y}")


def kiem(args):
    try:
        cfg = cau_hinh.nap(args.du_an)
    except cau_hinh.LoiCauHinh as e:
        print(e, file=sys.stderr)
        sys.exit(1)
    print(f"{cfg.duong_dan}: hợp lệ")
    print(f"  dự án: {cfg.ma} — {cfg.ten} (nhãn bản {cfg.phien_ban_nhan}); plugin: "
          + (str(cfg.plugin_path) if cfg.plugin_path else "không") + f"; bo_qua = {cfg.bo_qua}")
    for ten, bl in cfg.bo_lop.items():
        print(f"  bộ lớp {ten}: " + ", ".join(f"{c.id} {c.ma}" for c in bl.lop)
              + (f"; dự trữ: {', '.join(f'{c.id} {c.ma}' for c in bl.du_tru)}" if bl.du_tru else ""))
    for ly in cfg.layer:
        extra = f"bộ lớp {ly.bo_lop.ten}" if ly.bo_lop else f"bám khung {ly.bam_khung_px} px, số vùng {ly.so_vung}"
        print(f"  layer {ly.ten}: {ly.kieu} <- {ly.labelflow}; {extra}" + ("; bắt buộc" if ly.bat_buoc else ""))
    ct = cfg.chia_tap
    print(f"  chia tập: {ct['tap']}, cách {ct['cach'] or '(chọn khi chạy)'}, chỉ đánh giá {ct['tap_chi_danh_gia']}")
    print(f"  .lst: images " + " ".join(ly.ten for ly in cfg.layer))
    print("  kiểm tra: " + (", ".join(f"{m.ten} ({m.muc})" for m in cfg.kiem_tra) or "không"))
    print("  đầu ra phụ: " + (", ".join(f"{d.ten} -> {d.thu_muc}/" for d in cfg.dau_ra_phu) or "không"))


def labelflow(args):
    try:
        cfg = cau_hinh.nap(args.du_an)
    except cau_hinh.LoiCauHinh as e:
        print(e, file=sys.stderr)
        sys.exit(1)
    err = sys.stderr
    if not cfg.semantic:
        print("Dự án không có layer semantic: không cần Custom list.", file=err)
    for k, ly in enumerate(cfg.semantic):
        lop = ly.bo_lop.lop
        ids = [c.id for c in lop]
        if ids != list(range(len(lop))):
            print(f"LỖI: bộ lớp '{ly.bo_lop.ten}' có ID {ids}; LabelFlow đánh ID 0..n-1 theo thứ tự Custom list, "
                  "nên ID phải liên tục từ 0 và đúng thứ tự.", file=err)
            sys.exit(1)
        for c in lop:
            if c.ma.startswith("_") or c.ma.endswith("_") or len(c.ma) > 48 or c.ma == "ignore":
                print(f"Cảnh báo: ma '{c.ma}' sẽ bị LabelFlow đổi stableKey (bỏ '_' đầu/cuối, tối đa 48 ký tự, "
                      "'ignore' là tên dành riêng) -> convert sẽ báo lệch.", file=err)
        if k:
            print(f"\n(Layer semantic thứ {k + 1}: {ly.ten} <- {ly.labelflow}, bộ lớp {ly.bo_lop.ten})", file=err)
        print("\n".join(f"{c.ma} {c.mau}" for c in lop))
        sys.stdout.flush()
    print(f"\nDán {'các' if len(cfg.semantic) == 1 else 'mỗi'} dòng trên vào Custom list khi tạo project "
          f"(mỗi dòng 'ma #mau', ID = thứ tự dòng, bắt đầu từ 0). Lớp Bỏ qua ({cfg.bo_qua}) có sẵn trong app.",
          file=err)
    print("Layer cần có trong profile của project (id trong classes.json):", file=err)
    for ly in cfg.layer:
        print(f"  {ly.labelflow:<24} kiểu {'semantic' if ly.kieu == 'semantic' else 'region'}"
              f"  -> {ly.ten}/", file=err)
    if len(cfg.semantic) > 1:
        print("Lưu ý: LabelFlow hiện dùng một namespace lớp semantic cho mỗi project; dự án nhiều layer semantic "
              "cần profile tương ứng.", file=err)
    for c in (ly.bo_lop.du_tru for ly in cfg.semantic):
        if c:
            print("Lớp dự trữ (KHÔNG thêm vào app): " + ", ".join(f"{x.id} {x.ma}" for x in c), file=err)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="lenh", required=True)
    p = sub.add_parser("moi", help="tạo gói dự án mới từ du_an/mau")
    p.add_argument("ma")
    p.add_argument("--ra", type=Path, help="thư mục đích (mặc định tools/du_an/<ma>)")
    p = sub.add_parser("kiem", help="kiểm tra du_an.yaml")
    p.add_argument("du_an", type=Path)
    p = sub.add_parser("labelflow", help="in Custom list và layer cho LabelFlow")
    p.add_argument("du_an", type=Path)
    args = ap.parse_args()
    {"moi": moi, "kiem": kiem, "labelflow": labelflow}[args.lenh](args)


if __name__ == "__main__":
    main()
