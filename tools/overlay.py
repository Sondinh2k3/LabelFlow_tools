"""Vẽ nhãn chồng lên ảnh để duyệt nhanh.

Cách dùng:
  python tools/overlay.py <data_vX> [--cau-hinh <du_an.yaml>] [--out <data_vX>/overlay]
                          [--qc <data_vX>/qc_report.csv --chi-loi] [--anh <tên>.png ...] [--rong 1600] [--do-mo 0.45] [-j 8]

Mỗi ảnh ra một JPG gồm hai khung trên-dưới:
  trên: ảnh gốc + màu lớp của layer semantic đầu tiên (theo bo_lop) + viền mọi layer vùng
        + đầu ra phụ nếu plugin có hàm ve_<tên> (VNRoad: cạnh nhìn thấy / bị che / không rõ)
  dưới: ảnh gốc + vùng Bỏ qua NẰM TRONG layer vùng overlay.to_bo_qua_trong tô hồng đậm (chỗ quên tô / khe hở),
        Bỏ qua ngoài vùng đó tô xám
Có --qc thì ghi mức kiểm tra và chi tiết cảnh báo lên đầu ảnh.
Thư mục ra mặc định (<data_vX>/overlay) được xoá JPG cũ trước khi vẽ, để không lẫn ảnh của lần trước.
"""
import argparse
from functools import partial
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import lf  # noqa: F401
from lf import cau_hinh, chung, hinh_hoc

PINK, GREY, VIEN = (255, 0, 200), (128, 128, 128), (255, 255, 255)   # viền vùng trắng (plugin vẽ đè màu riêng)


def font(size):
    for f in ("C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default()


def blend(base, mask, color, alpha):
    """Trộn màu vào các pixel của mask. color: (r, g, b) hoặc ảnh màu cùng kích thước base."""
    color = np.asarray(color, np.uint8)
    if color.ndim == 1:
        color = np.broadcast_to(color, base.shape)
    mixed = cv2.addWeighted(base, 1 - alpha, np.ascontiguousarray(color), alpha, 0)
    return np.where(mask[..., None], mixed, base)


def palette(bo_lop):
    """Bảng màu 256 x 3 theo ID lớp; kèm mặt nạ ID có màu."""
    lut, co = np.zeros((256, 3), np.uint8), np.zeros(256, bool)
    for c in bo_lop.lop:
        lut[c.id], co[c.id] = chung.hex_rgb(c.mau), True
    return lut, co


def ve_vien_va_phu(img, cfg, arrs, phu):
    for ly in cfg.vung:
        img[hinh_hoc.dilate(hinh_hoc.region_boundary(arrs[ly.ten] == 1), 1)] = VIEN
    chu_giai = []
    for d in cfg.dau_ra_phu:
        ve = getattr(cfg.plugin, f"ve_{d.ten_ngan}", None)
        if ve is not None and phu.get(d.thu_muc) is not None:
            img, cg = ve(img, phu[d.thu_muc])
            chu_giai += cg
    return img, chu_giai


def render(name, root, out, cfg_path, alpha, width, qc):
    cfg = cau_hinh.nap_cache(cfg_path)
    draw(root, name, cfg, alpha, width, qc.get(name)).save(out / (Path(name).stem + ".jpg"), quality=88)


def draw(root, name, cfg, alpha, width, qc_row):
    root = Path(root)
    rgb = np.asarray(Image.open(root / "images" / name).convert("RGB"))
    ten = Path(name).stem
    arrs = {ly.ten: ly.xu_ly.doc_dau_ra(root, ly, ten) for ly in cfg.layer}
    phu = {d.thu_muc: chung.read_png(root / d.thu_muc / name) for d in cfg.dau_ra_phu}
    sem_ly = cfg.semantic[0] if cfg.semantic else None
    top = rgb
    if sem_ly is not None and arrs[sem_ly.ten] is not None:
        lut, co = palette(sem_ly.bo_lop)
        sem = arrs[sem_ly.ten]
        top = blend(rgb, co[sem], lut[sem], alpha)
    top, chu_giai = ve_vien_va_phu(top.copy(), cfg, arrs, phu)
    bottom = rgb
    share = None
    if sem_ly is not None and arrs[sem_ly.ten] is not None:
        ignore = arrs[sem_ly.ten] == cfg.bo_qua
        vung = arrs.get(cfg.overlay_vung) if cfg.overlay_vung else None
        if vung is not None:
            region = vung == 1
            bottom = blend(rgb, ignore & ~region, GREY, 0.6)
            bottom = blend(bottom, ignore & region, PINK, 0.9)
            share = (qc_row or {}).get(f"bo_qua_trong_{cfg.overlay_vung}")   # cùng số với qc_report
            share = float(share) if share else (ignore & region).sum() / max(region.sum(), 1)
        else:
            bottom = blend(rgb, ignore, PINK, 0.7)
    bottom, _ = ve_vien_va_phu(bottom.copy(), cfg, arrs, phu)

    scale = width / rgb.shape[1]
    h = int(rgb.shape[0] * scale)
    panels = [Image.fromarray(p).resize((width, h), Image.BILINEAR) for p in (top, bottom)]
    f = font(max(14, width // 80))
    header_lines = [name + (f"   Bỏ qua trong {cfg.overlay_vung}: {share:.2%}" if share is not None else "")]
    if qc_row:
        header_lines.append(f"QC: {qc_row['muc']}  {qc_row['chi_tiet']}"[:220])
    legend_h = f.size * 2 + 16
    header_h = (f.size + 6) * len(header_lines) + 8
    canvas = Image.new("RGB", (width, header_h + 2 * h + legend_h), (20, 20, 20))
    d = ImageDraw.Draw(canvas)
    for i, line in enumerate(header_lines):
        color = (255, 120, 120) if i and qc_row and qc_row["muc"] != "dat" else (240, 240, 240)
        d.text((8, 4 + i * (f.size + 6)), line, fill=color, font=f)
    canvas.paste(panels[0], (0, header_h))
    canvas.paste(panels[1], (0, header_h + h))
    x, y = 8, header_h + 2 * h + 6
    items = [(c.mau, f"{c.id} {c.ten}") for c in (sem_ly.bo_lop.lop if sem_ly else [])]
    items += [(PINK, f"{cfg.bo_qua} trong {cfg.overlay_vung}" if cfg.overlay_vung else f"{cfg.bo_qua} Bỏ qua")]
    items += [(VIEN, f"viền {ly.ten}") for ly in cfg.vung] + chu_giai
    for color, label in items:
        color = chung.hex_rgb(color) if isinstance(color, str) else color
        tw = d.textlength(label, font=f)
        if x + tw + 30 > width:
            x, y = 8, y + f.size + 4
        d.rectangle([x, y + 2, x + f.size, y + f.size + 2], fill=color, outline=(255, 255, 255))
        d.text((x + f.size + 4, y), label, fill=(240, 240, 240), font=f)
        x += int(tw) + f.size + 18
    return canvas


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--out", type=Path)
    cau_hinh.them_tham_so(ap)
    ap.add_argument("--qc", type=Path, help="qc_report.csv để ghi kết quả kiểm tra lên ảnh")
    ap.add_argument("--chi-loi", action="store_true", help="chỉ vẽ ảnh có cảnh báo hoặc lỗi trong --qc")
    ap.add_argument("--anh", nargs="*", help="chỉ vẽ các ảnh này")
    ap.add_argument("--rong", type=int, default=1600)
    ap.add_argument("--do-mo", type=float, default=0.45)
    ap.add_argument("-j", "--so-tien-trinh", type=int, default=chung.default_workers(), help="số tiến trình song song")
    args = ap.parse_args()
    cau_hinh.kiem_lop_cu(args)
    cfg = cau_hinh.tim(args.cau_hinh, du_lieu=[args.root], uu_tien_du_lieu=True)
    out = args.out or args.root / "overlay"
    out.mkdir(parents=True, exist_ok=True)
    if not args.out and not args.anh:
        for old in out.glob("*.jpg"):
            old.unlink()
    qc = {}
    if args.qc and args.qc.is_file():
        qc = {r["anh"]: r for r in chung.doc_csv(args.qc) if not r["anh"].startswith("(")}
    names = sorted(p.name for p in (args.root / "images").glob("*.png"))
    if args.anh:
        names = [n for n in names if n in set(args.anh)]
    if args.chi_loi:
        names = [n for n in names if qc.get(n, {}).get("muc") in ("canh_bao", "chan")]
    chung.run_parallel(partial(render, root=args.root, out=out, cfg_path=str(cfg.duong_dan), alpha=args.do_mo,
                               width=args.rong, qc=qc), names, args.so_tien_trinh)
    print(f"Đã vẽ {len(names)} ảnh -> {out}")


if __name__ == "__main__":
    main()
