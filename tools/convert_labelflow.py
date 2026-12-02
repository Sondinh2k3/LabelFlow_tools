"""Chuyển thư mục xuất của LabelFlow sang bộ dữ liệu có phiên bản (data_vX/) theo du_an.yaml.

Cách dùng:
  python tools/convert_labelflow.py <xuất 1> [<xuất 2> ...] --out <data_vX> --cau-hinh <du_an.yaml>
         (--tap-theo-thu-muc | --bang-csv videos.csv | --tap-theo-labelflow)
         [--chi-duyet] [--ignore-dir <thư mục>] [--ghi-de [--cho-xoa-nhieu]] [--bo-kiem-tien-to] [-j 8]

Đầu vào: thư mục "LabelFlow-export-<uuid>" (Export dataset -> "Semantic + region PNGs"), mỗi người gán một
thư mục; truyền MỌI thư mục trong cùng một lệnh. Không sửa thư mục xuất.

Chia tập (bắt buộc chọn, hoặc đặt chia_tap.cach trong du_an.yaml; tham số dòng lệnh ghi đè):
  --tap-theo-thu-muc     tập = thư mục cha gần nhất của ảnh gốc (images[].source) có tên thuộc chia_tap.tap
  --bang-csv <file>      tập theo bảng CSV (chia_tap.bang_csv; nhóm suy từ tên ảnh). --videos là bí danh
  --tap-theo-labelflow   dùng split của LabelFlow (LabelFlow chia NGẪU NHIÊN theo băm nhóm = thư mục ảnh)

Chặn (ảnh không vào dữ liệu, mã thoát 1): ảnh nhập bằng "Copy into project" (media/<sha256>.<đuôi>), ảnh không
xác định được tập, nhãn lỗi. Dừng trước khi ghi bất kỳ file nào nếu có rò rỉ: cùng ảnh (sha256) ở hai tập,
cùng tên khác ảnh, cùng ảnh nhưng tập khác nhau giữa các bản xuất, một nhóm ở hai tập (bang_csv).
Ảnh gán đôi (cùng tên, cùng ảnh, cùng tập ở hai bản xuất): giữ bản trong thư mục xuất đứng trước.

Đầu ra (<out>/): images/<ten>.png (RGB 8-bit nếu anh.dau_ra = rgb8), <layer>/<ten>.png, <đầu ra phụ>/<ten>.png,
list/<tap>.lst, du_an.yaml [plugin.py], files.csv, dataset_info.json, convert_log.csv.
--out đã có dữ liệu thì dừng (dùng thư mục mới data_vX); --ghi-de để ghi lại: file của ảnh không còn trong lần
xuất này bị xoá (ghi vào log), dừng nếu xoá hơn 5% số ảnh cũ trừ khi có --cho-xoa-nhieu.
"""
import argparse
import datetime
import json
import shutil
import subprocess
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

import lf  # noqa: F401  (console UTF-8)
from lf import cau_hinh, chung
from lf.chia_tap import (doc_bang_csv, la_anh_copy, nhom_tu_ten, stem, tap_theo_tien_to, tap_tu_duong_dan)
from lf.kiem_tra import MauAnh
from lf.xuat import BanXuat

TAM = ".dang_ghi"
NGUONG_XOA = 0.05
FILES_CSV_DAU = ["ten", "tap", "sha256_anh_goc", "sha256_images"]
FILES_CSV_CUOI = ["rong", "cao", "che_do_mau_goc", "thu_muc_xuat", "media_id", "review_status", "revision"]


@lru_cache(maxsize=32)
def camera_mask(path):
    """Mặt nạ Bỏ qua cố định (trắng = bỏ qua); đọc một lần mỗi tiến trình."""
    m = chung.read_png(path)
    return (m if m.ndim == 2 else m[..., 0]) > 0


def ghi_anh(src, dst, dau_ra):
    """Ghi ảnh ra. Trả về (chế độ màu gốc, đã chuyển RGB, ghi chú)."""
    with Image.open(src) as im:
        mode = im.mode
        if dau_ra == "giu_nguyen" or mode == "RGB":
            im.close()
            chung.link_or_copy(src, dst)
            return mode, False, ""
        note = ""
        if mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            alpha = np.asarray(im.convert("RGBA").getchannel("A"))
            n = int((alpha != 255).sum())
            if n:
                note = f"alpha có {n} pixel khác 255, đã bỏ kênh alpha"
        im.convert("RGB").save(dst, format="PNG")
        return mode, True, note


def convert_one(job):
    """Chuyển một ảnh. Trả về dict: log, lst, chan, files, stats, rgb."""
    cfg = cau_hinh.nap_cache(job["cfg"])
    root, img, ten, tap, out = Path(job["root"]), job["img"], job["ten"], job["tap"], Path(job["out"])
    res = {"log": [], "lst": None, "chan": False, "files": None, "stats": {}, "rgb": False}

    def ket(kq, chi_tiet):
        res["log"].append([ten, tap, kq, chi_tiet])
        res["chan"] = kq == "chan"
        return res

    src = root / "images" / img["split"] / f"{img['id']}.png"
    if not src.is_file():
        return ket("chan", "thiếu ảnh trong thư mục xuất")
    raw, errors = {}, []
    for ly in cfg.layer:
        arr = ly.xu_ly.doc(root, img, ly)
        if arr is None:
            errors.append(f"thiếu nhãn layer {ly.ten} ({ly.labelflow}) trong thư mục xuất")
        elif arr.ndim != 2:
            errors.append(f"nhãn layer {ly.ten} không phải ảnh 1 kênh")
        raw[ly.ten] = arr
    if errors:
        return ket("chan", "; ".join(errors))
    for ly in cfg.layer:
        if ly.bat_buoc and ly.xu_ly.rong(raw[ly.ten]):
            return ket("bo", f"chưa có nhãn {ly.ten} ({ly.labelflow}, chưa gán)")
    shape = (img["height"], img["width"])
    sai = {ly.ten: raw[ly.ten].shape for ly in cfg.layer if raw[ly.ten].shape != shape}
    if sai:
        return ket("chan", f"kích thước nhãn {sai} khác ảnh {shape}")

    arrs, notes = {}, []
    for ly in cfg.layer:
        arr, n, e = ly.xu_ly.chuyen(raw[ly.ten], job["ctx"][ly.ten], ly, cfg)
        arrs[ly.ten], notes, errors = arr, notes + n, errors + e
    if errors:
        return ket("chan", "; ".join(errors))
    if job["cam"]:
        fixed = camera_mask(job["cam"])
        if fixed.shape != shape:
            return ket("chan", f"mặt nạ cố định {Path(job['cam']).name} khác kích thước")
        for a in arrs.values():
            a[fixed] = cfg.bo_qua
        notes.append(f"áp {Path(job['cam']).name}")

    mau = MauAnh(ten, tap, arrs, cfg, duong_dan_anh=src)
    phu = {}
    for d in cfg.dau_ra_phu:
        a = d.ham(mau, d.tham_so)
        if a is None or a.shape != shape:
            return ket("chan", f"đầu ra phụ {d.ten} trả về kích thước sai")
        phu[d.thu_muc] = a.astype(np.uint8)
        ghi_chu = getattr(cfg.plugin, f"ghi_chu_{d.ten_ngan}", None)
        if ghi_chu and (g := ghi_chu(phu[d.thu_muc])):
            notes.append(g)

    name = f"{ten}.png"
    mode, rgb, note = ghi_anh(src, out / "images" / name, cfg.anh_dau_ra)
    if rgb:
        notes.append(f"chuyển {mode} -> RGB")
    if note:
        notes.append(note)
    cols = [f"images/{name}"]
    files = {"ten": ten, "tap": tap, "sha256_anh_goc": img.get("sourceSha256", ""),
             "sha256_images": chung.sha256_file(out / "images" / name)}
    for ly in cfg.layer:
        rel = ly.xu_ly.ghi(out, ly, ten, arrs[ly.ten])
        cols.append(rel)
        files[f"sha256_{ly.ten}"] = chung.sha256_file(out / rel)
        if ly.kieu == "semantic":
            res["stats"][ly.ten] = np.bincount(arrs[ly.ten].ravel(), minlength=256)
    for tm, a in phu.items():
        chung.write_png(out / tm / name, a)
        files[f"sha256_{tm}"] = chung.sha256_file(out / tm / name)
    files.update(rong=img["width"], cao=img["height"], che_do_mau_goc=mode, thu_muc_xuat=root.name,
                 media_id=img["id"], review_status=img.get("reviewStatus", ""), revision=img.get("revision", ""))
    res.update(lst=" ".join(cols), files=files, rgb=rgb)
    return ket("ok", "; ".join(notes))


# ---------- chọn ảnh, chia tập, chống rò rỉ (trước khi ghi) ----------

def chon_cach(args, cfg):
    if args.tap_theo_thu_muc:
        return "thu_muc"
    if args.bang_csv:
        return "bang_csv"
    if args.tap_theo_labelflow:
        return "labelflow"
    if cfg.chia_tap["cach"]:
        return cfg.chia_tap["cach"]
    raise SystemExit(
        "Chưa chọn cách chia tập. Chọn MỘT trong ba (hoặc đặt chia_tap.cach trong du_an.yaml):\n"
        "  --tap-theo-thu-muc    tập = thư mục cha của ảnh lúc import (images/train/, images/val/...)\n"
        "  --bang-csv <file>     tập theo bảng CSV (nhóm -> tập), ví dụ videos.csv\n"
        "  --tap-theo-labelflow  dùng split của LabelFlow (chia NGẪU NHIÊN theo băm thư mục, không khuyến nghị)")


def chon_anh(exports, cfg, cach, bang, args):
    """-> (ứng viên, log, số chặn). Ứng viên: dict root, img, ten, tap, nhom, bx."""
    taps = cfg.chia_tap["tap"]
    ung_vien, log, chan = [], [], 0
    for bx in exports:
        for img in bx.images:
            ten, source = stem(img["source"]), img["source"]
            nhom, tap, ly_do = None, None, None
            if la_anh_copy(source):
                ly_do = (f"ảnh nhập bằng \"Copy into project\" ({source}): mất tên và thư mục gốc. Xoá ảnh khỏi "
                         "project và nhập lại ở chế độ linked (mặc định) từ thư mục tập")
            elif cach == "thu_muc":
                tap = tap_tu_duong_dan(source, taps)
                if tap is None:
                    ly_do = f"không xác định được tập: không có thư mục {taps} trong đường dẫn {source}"
            elif cach == "bang_csv":
                nhom = nhom_tu_ten(ten, cfg.chia_tap["bang_csv"]["nhom_tu_ten"])
                row = bang.get(nhom) if nhom else None
                tap = (row or {}).get(cfg.chia_tap["bang_csv"]["cot_tap"], "").strip() or None
                if tap is None:
                    ly_do = f"không xác định được tập: nhóm {nhom!r} không có trong {args.bang_csv}"
                elif tap != img["split"]:
                    log.append([ten, tap, "ghi_chu", f"LabelFlow chia vào {img['split']}, dùng {tap} theo bảng CSV"])
            else:
                tap = img["split"]
                if tap not in taps:
                    ly_do = f"split '{tap}' của LabelFlow không thuộc chia_tap.tap {taps}"
            status = img.get("reviewStatus")
            if status in ("unlabeled", "rejected") or (args.chi_duyet and status != "approved"):
                log.append([ten, tap or "", "bo", f"trạng thái {status}"])
            elif ly_do:
                log.append([ten, tap or "", "chan", ly_do])
                chan += 1
            else:
                ung_vien.append({"bx": bx, "img": img, "ten": ten, "tap": tap, "nhom": nhom})
    return ung_vien, log, chan


def chong_ro_ri(ung_vien):
    """-> (giữ lại, log, lỗi dừng). Kiểm tra trên mọi bản xuất cùng lúc (mục 3.1c)."""
    log, loi = [], []

    def mo_ta(u):
        return f"{u['bx'].ten}: {u['img']['source']} ({u['tap']})"

    theo_sha, theo_ten = defaultdict(list), defaultdict(list)
    for u in ung_vien:
        theo_sha[u["img"].get("sourceSha256")].append(u)
        theo_ten[u["ten"]].append(u)
    for sha, us in theo_sha.items():
        if len({u["tap"] for u in us}) > 1:
            loi.append(f"Rò rỉ: cùng ảnh (sha256 {sha[:12]}…) ở nhiều tập: " + "; ".join(mo_ta(u) for u in us))
    for ten, us in theo_ten.items():
        if len({u["img"].get("sourceSha256") for u in us}) > 1:
            loi.append(f"Trùng tên khác ảnh: '{ten}' (tên ảnh phải duy nhất trên toàn bộ dữ liệu): "
                       + "; ".join(mo_ta(u) for u in us))
        elif len({u["tap"] for u in us}) > 1:
            loi.append(f"Cùng ảnh '{ten}' nhưng tập suy ra khác nhau giữa các bản xuất: "
                       + "; ".join(mo_ta(u) for u in us))
    if loi:
        return [], log, loi
    giu, da_co = [], {}
    for u in ung_vien:
        if u["ten"] in da_co:
            log.append([u["ten"], u["tap"], "bo", f"gán đôi: trùng tên, trùng ảnh với bản trong {da_co[u['ten']]}; "
                        "giữ bản đầu"])
            continue
        da_co[u["ten"]] = u["bx"].ten
        giu.append(u)
    for sha, us in theo_sha.items():
        names = list(dict.fromkeys(u["ten"] for u in us))
        if len(names) > 1:
            for n in names[1:]:
                log.append([n, us[0]["tap"], "canh_bao", f"cùng ảnh (sha256) với '{names[0]}', khác tên; giữ cả hai"])
    return giu, log, loi


def mat_na_co_dinh(u, cfg, bang, ignore_dir):
    if not ignore_dir:
        return None
    cands = []
    if u["nhom"]:
        row = bang.get(u["nhom"]) or {}
        cands += [(row.get(cfg.chia_tap["bang_csv"]["cot_mat_na"]) or "").strip(), f"{u['nhom']}.png"]
    group = u["img"].get("group") or ""
    from lf.chia_tap import tach_duong_dan
    parts = tach_duong_dan(group)
    if parts:
        cands.append(f"{parts[-1]}.png")
    for c in cands:
        if c and (Path(ignore_dir) / c).is_file():
            return str(Path(ignore_dir) / c)
    return None


def git_commit():
    try:
        r = subprocess.run(["git", "-C", str(cau_hinh.TOOLS), "rev-parse", "HEAD"], capture_output=True, text=True,
                           timeout=10)
        return r.stdout.strip() or None if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def co_du_lieu(out):
    return out.is_dir() and (any((out / "images").glob("*.png")) or any((out / "list").glob("*.lst"))
                             or (out / "files.csv").is_file() or (out / "dataset_info.json").is_file())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exports", type=Path, nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    cau_hinh.them_tham_so(ap)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--tap-theo-thu-muc", action="store_true", help="tập = thư mục cha của ảnh gốc")
    g.add_argument("--bang-csv", "--videos", type=Path, dest="bang_csv", help="bảng CSV nhóm -> tập (videos.csv)")
    g.add_argument("--tap-theo-labelflow", action="store_true", help="dùng split của LabelFlow (ngẫu nhiên)")
    ap.add_argument("--ignore-dir", type=Path,
                    help="mặt nạ Bỏ qua cố định (trắng = bỏ qua), áp bo_qua lên mọi layer: <nhóm>.png, cột "
                         "mat_na_bo_qua của bảng CSV, hoặc <thư mục chứa ảnh>.png")
    ap.add_argument("--chi-duyet", action="store_true", help="chỉ lấy ảnh approved")
    ap.add_argument("--ghi-de", action="store_true", help="cho phép ghi vào --out đã có dữ liệu")
    ap.add_argument("--cho-xoa-nhieu", action="store_true", help="cho phép --ghi-de xoá hơn 5%% số ảnh cũ")
    ap.add_argument("--bo-kiem-tien-to", action="store_true", help="không cảnh báo tên lệch quy ước tiền tố")
    ap.add_argument("-j", "--so-tien-trinh", type=int, default=chung.default_workers(), help="số tiến trình song song")
    args = ap.parse_args()
    cau_hinh.kiem_lop_cu(args)
    cfg = cau_hinh.tim(args.cau_hinh, du_lieu=args.exports)
    cach = chon_cach(args, cfg)
    out = args.out
    if co_du_lieu(out) and not args.ghi_de:
        raise SystemExit(f"{out} đã có dữ liệu. Mỗi lần gộp nên ra thư mục mới (vd. data_v2) để giữ phiên bản cũ; "
                         "hoặc thêm --ghi-de để ghi lại (file của ảnh không còn trong lần này sẽ bị xoá).")
    if cach == "labelflow":
        print("Cảnh báo: --tap-theo-labelflow dùng split của LabelFlow, chia NGẪU NHIÊN theo băm thư mục ảnh; "
              "không bảo đảm đúng tập bạn định.")

    # 1. đọc bản xuất, chuẩn bị từng layer (đối chiếu bộ lớp) — lỗi thì dừng, chưa ghi gì
    exports = [BanXuat(p) for p in args.exports]
    ctx, loi = {}, []
    for bx in exports:
        ctx[bx.ten] = {}
        for ly in cfg.layer:
            c, e = ly.xu_ly.chuan_bi(ly, bx.classes, cfg)
            ctx[bx.ten][ly.ten] = c
            loi += [f"{bx.root}: {x}" for x in e]
    bang = {}
    if cach == "bang_csv":
        if not args.bang_csv:
            raise SystemExit("chia_tap.cach = bang_csv: cần --bang-csv <file>")
        bang, e = doc_bang_csv(args.bang_csv, cfg.chia_tap["bang_csv"], cfg.chia_tap["tap"])
        loi += e
    if loi:
        raise SystemExit("Dừng, chưa ghi file nào:\n  " + "\n  ".join(loi))

    # 2. chọn ảnh, chia tập, chống rò rỉ
    ung_vien, log, n_chan = chon_anh(exports, cfg, cach, bang, args)
    giu, log2, loi = chong_ro_ri(ung_vien)
    log += log2
    if loi:
        raise SystemExit(f"Dừng, chưa ghi file nào ({len(loi)} lỗi rò rỉ/trùng lặp):\n  " + "\n  ".join(loi))
    if cfg.chia_tap["tien_to"] and not args.bo_kiem_tien_to:
        for u in giu:
            goi_y = tap_theo_tien_to(u["ten"], cfg.chia_tap["tien_to"])
            if goi_y and goi_y != u["tap"]:
                log.append([u["ten"], u["tap"], "canh_bao", f"tên gợi ý tập {goi_y} (chia_tap.tien_to) nhưng ảnh "
                            f"nằm ở {u['tap']}; kiểm tra lại (tắt bằng --bo-kiem-tien-to)"])

    # 3. chuyển vào thư mục tạm trong --out
    tam = out / TAM
    if tam.exists():
        shutil.rmtree(tam)
    subdirs = ["images"] + [ly.ten for ly in cfg.layer] + [d.thu_muc for d in cfg.dau_ra_phu]
    for sub in subdirs:
        (tam / sub).mkdir(parents=True, exist_ok=True)
    jobs = [{"cfg": str(cfg.duong_dan), "root": str(u["bx"].root), "img": u["img"], "ten": u["ten"], "tap": u["tap"],
             "out": str(tam), "ctx": ctx[u["bx"].ten], "cam": mat_na_co_dinh(u, cfg, bang, args.ignore_dir)}
            for u in giu]
    results = chung.run_parallel(convert_one, jobs, args.so_tien_trinh)
    lists = {t: [] for t in cfg.chia_tap["tap"]}
    files_rows, stats, n_rgb = [], defaultdict(lambda: defaultdict(lambda: np.zeros(256, np.int64))), defaultdict(int)
    co_lop = defaultdict(lambda: defaultdict(lambda: np.zeros(256, np.int64)))
    for job, r in zip(jobs, results):
        log += r["log"]
        n_chan += r["chan"]
        if r["lst"]:
            lists[job["tap"]].append(r["lst"])
            files_rows.append(r["files"])
            n_rgb[job["tap"]] += r["rgb"]
            for ly, cnt in r["stats"].items():
                stats[ly][job["tap"]] += cnt
                co_lop[ly][job["tap"]] += cnt > 0

    # 4. so với dữ liệu cũ: xoá file của ảnh không còn (ghi log), dừng nếu xoá quá nhiều
    moi = {f"{row['ten']}.png" for row in files_rows}
    cu = {p.name for p in (out / "images").glob("*.png")} if (out / "images").is_dir() else set()
    xoa = sorted(cu - moi)
    if cu and len(xoa) > NGUONG_XOA * len(cu) and not args.cho_xoa_nhieu:
        shutil.rmtree(tam)
        raise SystemExit(f"Dừng: lần chạy này sẽ xoá {len(xoa)}/{len(cu)} ảnh cũ trong {out} (> {NGUONG_XOA:.0%}), "
                         "ví dụ " + ", ".join(xoa[:5]) + ". Có thể thiếu một thư mục xuất. Chưa thay đổi dữ liệu cũ. "
                         "Ra thư mục mới (data_vX), hoặc thêm --cho-xoa-nhieu nếu đúng là muốn xoá.")
    for name in xoa:
        for sub in subdirs:
            p = out / sub / name
            if p.is_file():
                p.unlink()
                log.append([name.rsplit(".", 1)[0], "", "xoa", f"{sub}/{name}: không còn trong lần chuyển này"])
    for sub in subdirs:
        (out / sub).mkdir(parents=True, exist_ok=True)
        for p in (tam / sub).iterdir():
            p.replace(out / sub / p.name)
    shutil.rmtree(tam)
    for f in ("qc_report.csv",):
        if (out / f).is_file():
            (out / f).unlink()
            log.append(["", "", "xoa", f"{f} của lần trước (chạy lại check_labels.py)"])

    # 5. danh sách, đóng phiên bản
    (out / "list").mkdir(exist_ok=True)
    for p in (out / "list").glob("*.lst"):
        if p.stem not in lists:
            p.unlink()
            log.append(["", "", "xoa", f"list/{p.name}: tập không còn trong cấu hình"])
    for tap, rows in lists.items():
        with (out / "list" / f"{tap}.lst").open("w", encoding="utf-8", newline="\n") as f:
            f.writelines(r + "\n" for r in sorted(rows))
    shutil.copyfile(cfg.duong_dan, out / "du_an.yaml")
    if cfg.plugin_path:
        shutil.copyfile(cfg.plugin_path, out / "plugin.py")
    header = (FILES_CSV_DAU + [f"sha256_{ly.ten}" for ly in cfg.layer] + [f"sha256_{d.thu_muc}" for d in cfg.dau_ra_phu]
              + FILES_CSV_CUOI)
    chung.ghi_csv(out / "files.csv", header, sorted(files_rows, key=lambda r: r["ten"]))
    so_anh = {t: len(rows) for t, rows in lists.items()}
    thong_ke = {}
    for ly in cfg.semantic:
        thong_ke[ly.ten] = {}
        for t in lists:
            cnt, img_cnt = stats[ly.ten][t], co_lop[ly.ten][t]
            total = max(int(cnt.sum()), 1)
            thong_ke[ly.ten][t] = {
                "so_anh_co_lop": {c.ma: int(img_cnt[c.id]) for c in ly.bo_lop.lop},
                "ty_le_pixel": {**{c.ma: round(float(cnt[c.id]) / total, 6) for c in ly.bo_lop.lop},
                                "bo_qua": round(float(cnt[cfg.bo_qua]) / total, 6)}}
    dung = defaultdict(int)
    for row in files_rows:
        dung[row["thu_muc_xuat"]] += 1
    info = {
        "tao_luc": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "du_an": {"ma": cfg.ma, "ten": cfg.ten, "phien_ban_nhan": cfg.phien_ban_nhan},
        "sha256_du_an_yaml": chung.sha256_file(cfg.duong_dan),
        "sha256_plugin_py": chung.sha256_file(cfg.plugin_path) if cfg.plugin_path else None,
        "tools_git_commit": git_commit(),
        "cach_chia_tap": cach,
        "tham_so": {k: (str(v) if isinstance(v, Path) else [str(x) for x in v] if isinstance(v, list) else v)
                    for k, v in vars(args).items()},
        "nguon": [{"thu_muc": str(bx.root), "sha256_manifest": bx.sha_manifest, "so_anh": len(bx.images),
                   "so_anh_dung": dung[bx.ten]} for bx in exports],
        "layer": [ly.ten for ly in cfg.layer],
        "so_anh": so_anh,
        "thong_ke": thong_ke,
    }
    (out / "dataset_info.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    chung.ghi_csv(out / "convert_log.csv", ["anh", "tap", "ket_qua", "chi_tiet"], log)

    # 6. tóm tắt
    print(f"Dự án {cfg.ma} (nhãn bản {cfg.phien_ban_nhan}), chia tập: {cach} -> {out}")
    print(f"  {'tập':<10}{'ok':>6}{'bo':>6}{'chan':>6}{'canh_bao':>10}{'chuyển RGB':>12}")
    for t in list(lists) + [""]:
        c = {k: sum(1 for r in log if r[1] == t and r[2] == k) for k in ("ok", "bo", "chan", "canh_bao")}
        if t or any(c.values()):
            print(f"  {t or '(không rõ)':<10}{c['ok']:>6}{c['bo']:>6}{c['chan']:>6}{c['canh_bao']:>10}{n_rgb[t]:>12}")
    if xoa:
        print(f"  đã xoá {len(xoa)} ảnh cũ (xem convert_log.csv, ket_qua = xoa)")
    for r in log:
        if r[2] in ("chan", "canh_bao"):
            print(f"  [{r[2]}] {r[0]}: {r[3]}")
    for t in cfg.chia_tap["tap_chi_danh_gia"]:
        if so_anh.get(t):
            print(f"Lưu ý: {so_anh[t]} ảnh thuộc tập {t} — chỉ dùng để đánh giá, không dùng để huấn luyện.")
    sys.exit(1 if n_chan else 0)


if __name__ == "__main__":
    main()
