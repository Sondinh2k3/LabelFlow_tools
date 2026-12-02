"""Kiểm tra bộ dữ liệu đã chuyển (data_vX/), xuất qc_report.csv.

Cách dùng:
  python tools/check_labels.py <data_vX> [--cau-hinh <du_an.yaml>] [--report <data_vX>/qc_report.csv] [-j 8]

Cấu hình mặc định là bản sao đi kèm dữ liệu (<data_vX>/du_an.yaml, cùng plugin.py nếu có).

Luôn chạy (mức chặn):
  - ảnh là RGB 8-bit 3 kênh (khi anh.dau_ra = rgb8); mọi layer cùng kích thước với ảnh
  - layer semantic chỉ chứa ID của bo_lop và bo_qua; layer vùng chỉ chứa 0, 1, bo_qua; so_vung (nếu khai báo)
  - một tên ở hai file .lst; file trong thư mục mà không có trong .lst nào, hoặc ngược lại
  - sha256 không khớp files.csv (nếu có); cùng ảnh (sha256) ở hai tập
  - ảnh thuộc chia_tap.tap_chi_danh_gia (theo files.csv) lại nằm trong .lst của tập huấn luyện
Khai báo trong du_an.yaml -> kiem_tra: kiểm tra lõi (ty_le_bo_qua, lop_bat_buoc, bo_qua_trong_vung,
lop_trong_vung, so_anh_moi_lop) và kiểm tra của plugin (<ma>.<tên>).
Mã thoát 1 nếu có lỗi chặn.
"""
import argparse
import sys
from collections import defaultdict
from functools import partial
from pathlib import Path

import lf  # noqa: F401
from lf import cau_hinh, chung
from lf.du_lieu import doc_lst, ten_tu_dong
from lf.kiem_tra import KetQua, MauAnh, chay_kiem_tra, kiem_tra_gia_tri, tong_hop_so_anh_moi_lop


def check_one(job, root, cfg_path):
    """-> dict: kq (list KetQua), co_mat {layer: set id}, sha_anh."""
    cfg = cau_hinh.nap_cache(cfg_path)
    name, tap, files_row = job
    root = Path(root)
    kq = []
    out = {"kq": kq, "co_mat": {}, "sha_anh": None}
    img_path = root / "images" / f"{name}.png"
    if not img_path.is_file():
        kq.append(KetQua("chan", "file", "thiếu images/" + img_path.name))
        return out
    from PIL import Image
    with Image.open(img_path) as im:
        size, mode = (im.height, im.width), im.mode
    if cfg.anh_dau_ra == "rgb8" and mode != "RGB":
        kq.append(KetQua("chan", "anh_rgb", f"ảnh không phải RGB 8-bit 3 kênh (mode {mode})"))
    out["sha_anh"] = chung.sha256_file(img_path)
    files_check = {"images": (img_path, "sha256_images")}
    arrs = {}
    for ly in cfg.layer:
        rel = ly.xu_ly.duong_dan(ly, name)
        arr = chung.read_png(root / rel)
        if arr is None:
            kq.append(KetQua("chan", "file", f"thiếu {rel}"))
            continue
        if arr.shape != size:
            kq.append(KetQua("chan", "kich_thuoc", f"{ly.ten} {arr.shape} khác ảnh {size}"))
        arrs[ly.ten] = arr
        files_check[ly.ten] = (root / rel, f"sha256_{ly.ten}")
    for d in cfg.dau_ra_phu:
        p = root / d.thu_muc / f"{name}.png"
        if not p.is_file():
            kq.append(KetQua("chan", "file", f"thiếu {d.thu_muc}/{name}.png"))
        else:
            files_check[d.thu_muc] = (p, f"sha256_{d.thu_muc}")
    if files_row is not None:
        lech = [k for k, (p, col) in files_check.items()
                if files_row.get(col) and (out["sha_anh"] if k == "images" else chung.sha256_file(p)) != files_row[col]]
        if lech:
            kq.append(KetQua("chan", "sha256", f"sha256 không khớp files.csv: {', '.join(lech)}"))
    if any(k.muc == "chan" for k in kq):
        return out

    mau = MauAnh(name, tap, arrs, cfg, duong_dan_anh=img_path)
    kq += kiem_tra_gia_tri(mau)
    if any(k.muc == "chan" for k in kq):
        return out
    muc_chan = [m for m in cfg.kiem_tra if not m.tap_hop and m.muc == "chan"]
    for m in muc_chan:
        kq += chay_kiem_tra(mau, m)
    if any(k.muc == "chan" for k in kq):
        return out
    for m in cfg.kiem_tra:
        if not m.tap_hop and m.muc != "chan":
            kq += chay_kiem_tra(mau, m)
    out["co_mat"] = {ly.ten: chung.present_values(arrs[ly.ten]) for ly in cfg.semantic}
    return out


def kiem_cau_truc(root, cfg, lists, files):
    """Kiểm tra cấp bộ dữ liệu: .lst, thư mục, files.csv, tập chỉ đánh giá. -> ({tên: [KetQua]}, {tên: tap})."""
    loi, tap_cua = defaultdict(list), {}
    cot_can = 1 + len(cfg.layer)
    for tap, rows in lists.items():
        if tap not in cfg.chia_tap["tap"]:
            loi[f"(list) {tap}.lst"].append(KetQua("chan", "lst", f"tập '{tap}' không có trong chia_tap.tap"))
        for cols in rows:
            name = ten_tu_dong(cols)
            mong = ["images/" + f"{name}.png"] + [ly.xu_ly.duong_dan(ly, name) for ly in cfg.layer]
            if len(cols) != cot_can or cols != mong:
                loi[name].append(KetQua("chan", "lst", f"dòng trong {tap}.lst không đúng dạng: {' '.join(cols)} "
                                        f"(cần {' '.join(mong)})"))
            if name in tap_cua:
                loi[name].append(KetQua("chan", "lst", f"nằm ở hai file .lst: {tap_cua[name]} và {tap}"))
            else:
                tap_cua[name] = tap
    dirs = ["images"] + [ly.ten for ly in cfg.layer] + [d.thu_muc for d in cfg.dau_ra_phu]
    for sub in dirs:
        for p in (root / sub).glob("*") if (root / sub).is_dir() else []:
            name = p.name.rsplit(".", 1)[0]
            if name not in tap_cua:
                loi[name].append(KetQua("chan", "lst", f"{sub}/{p.name} không có trong file .lst nào"))
    danh_gia, train = set(cfg.chia_tap["tap_chi_danh_gia"]), cfg.chia_tap["tap"][0]
    for name, tap in tap_cua.items():
        row = files.get(name)
        if files and row is None:
            loi[name].append(KetQua("chan", "files_csv", "không có trong files.csv"))
        elif row is not None and row.get("tap") != tap:
            muc_do = "thuộc tập chỉ đánh giá " if row.get("tap") in danh_gia and tap == train else ""
            loi[name].append(KetQua("chan", "tap", f"ảnh {muc_do}{row.get('tap')} (files.csv) lại nằm trong {tap}.lst"))
    for name in set(files) - set(tap_cua):
        loi[name].append(KetQua("chan", "files_csv", "có trong files.csv nhưng không có trong .lst"))
    return loi, tap_cua


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    cau_hinh.them_tham_so(ap)
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("-j", "--so-tien-trinh", type=int, default=chung.default_workers(), help="số tiến trình song song")
    args = ap.parse_args()
    cau_hinh.kiem_lop_cu(args)
    cfg = cau_hinh.tim(args.cau_hinh, du_lieu=[args.root], uu_tien_du_lieu=True)
    root = args.root
    report = args.report or root / "qc_report.csv"
    lists = doc_lst(root)
    files = {r["ten"]: r for r in chung.doc_csv(root / "files.csv")} if (root / "files.csv").is_file() else {}
    loi_ct, tap_cua = kiem_cau_truc(root, cfg, lists, files)

    names = sorted(tap_cua)
    jobs = [(n, tap_cua[n], files.get(n)) for n in names]
    results = chung.run_parallel(partial(check_one, root=str(root), cfg_path=str(cfg.duong_dan)), jobs,
                                 args.so_tien_trinh)
    theo_sha = defaultdict(set)
    for n, r in zip(names, results):
        if r["sha_anh"]:
            theo_sha[r["sha_anh"]].add((n, tap_cua[n]))
    for sha, ns in theo_sha.items():
        if len({t for _, t in ns}) > 1:
            for n, _ in ns:
                loi_ct[n].append(KetQua("chan", "ro_ri", "cùng ảnh (sha256) ở nhiều tập: "
                                        + ", ".join(f"{m} ({t})" for m, t in sorted(ns))))

    rows, cols, blocking, co_mat = [], [], 0, defaultdict(list)
    for n, r in zip(names, results):
        kq = loi_ct.pop(n, []) + r["kq"]
        row = {"anh": f"{n}.png", "tap": tap_cua[n]}
        for k in kq:
            for c, v in k.cot.items():
                if c not in cols:
                    cols.append(c)
                row[c] = v
        muc = "chan" if any(k.muc == "chan" for k in kq) else "canh_bao" if any(
            k.muc == "canh_bao" for k in kq) else "dat"
        blocking += muc == "chan"
        row.update(muc=muc, chi_tiet=" | ".join(k.chi_tiet for k in kq if k.muc in ("chan", "canh_bao")))
        rows.append(row)
        if muc != "chan":
            for ly, s in r["co_mat"].items():
                co_mat[ly].append((tap_cua[n], s))
    for n, kq in sorted(loi_ct.items()):           # file lạ không có trong .lst
        blocking += 1
        rows.append({"anh": n if n.startswith("(") else f"{n}.png", "tap": "", "muc": "chan",
                     "chi_tiet": " | ".join(k.chi_tiet for k in kq)})
    for m in cfg.kiem_tra:
        if m.tap_hop:
            rows += tong_hop_so_anh_moi_lop(cfg, m.tham_so, co_mat[m.tham_so["layer"]])

    chung.ghi_csv(report, ["anh", "tap", "muc"] + cols + ["chi_tiet"], rows)
    counts = {m: sum(1 for r in rows if r["muc"] == m) for m in ("dat", "canh_bao", "chan")}
    print(f"{len(names)} ảnh: đạt {counts['dat']}, cảnh báo {counts['canh_bao']}, chặn {counts['chan']} -> {report}")
    for r in rows:
        if r["muc"] in ("chan", "canh_bao"):
            print(f"  [{r['muc']}] {r['anh']}: {r['chi_tiet']}")
    sys.exit(1 if blocking else 0)


if __name__ == "__main__":
    main()
