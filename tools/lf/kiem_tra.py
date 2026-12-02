"""MauAnh, KetQua và các kiểm tra chung của lõi (check_labels.py).

Kiểm tra khai báo trong du_an.yaml -> kiem_tra: [{ten: ..., <tham số>..., muc: chan|canh_bao|thong_ke}].
Tên có dấu chấm (<ma dự án>.<tên>) là kiểm tra của plugin (plugin.py cạnh du_an.yaml).
Hàm kiểm tra: ham(mau: MauAnh, tham_so: dict) -> list[KetQua]. Tham số tham chiếu lớp đã được bộ nạp
đổi từ ma sang id; tham số layer giữ tên layer (khoá của mau.layer).
"""
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from . import chung, hinh_hoc

BAT_BUOC = object()          # đánh dấu tham số bắt buộc trong bảng THAM_SO
MUC = ("chan", "canh_bao", "thong_ke")


@dataclass
class KetQua:
    muc: str                  # chan | canh_bao | thong_ke
    ten: str                  # tên kiểm tra
    chi_tiet: str = ""
    cot: dict = field(default_factory=dict)   # số liệu ghi thành cột của qc_report.csv


class MauAnh:
    """Một ảnh đã chuyển, đưa cho kiểm tra / đầu ra phụ.

    ten, tap; layer: {layer[].ten: mảng HxW uint8, giá trị đã ở ID dự án}; cau_hinh: CauHinh đã nạp.
    anh (HxWx3 uint8) chỉ đọc từ đĩa khi được dùng tới.
    """

    def __init__(self, ten, tap, layer, cau_hinh, anh=None, duong_dan_anh=None):
        self.ten, self.tap, self.layer, self.cau_hinh = ten, tap, layer, cau_hinh
        self._anh, self._duong_dan_anh = anh, duong_dan_anh

    @property
    def anh(self):
        if self._anh is None and self._duong_dan_anh is not None:
            with Image.open(self._duong_dan_anh) as im:
                self._anh = np.asarray(im.convert("RGB"))
        return self._anh


# ---------- kiểm tra luôn chạy (không cần khai báo) ----------

def kiem_tra_gia_tri(mau):
    """Giá trị hợp lệ theo kiểu layer; số vùng liền của layer vùng (nếu so_vung khai báo)."""
    from .layer import XU_LY_LAYER
    out = []
    cfg = mau.cau_hinh
    for ly in cfg.layer:
        arr = mau.layer[ly.ten]
        bad = chung.present_values(arr) - XU_LY_LAYER[ly.kieu].gia_tri_hop_le(ly, cfg)
        if bad:
            out.append(KetQua("chan", "gia_tri", f"{ly.ten} có giá trị lạ {sorted(bad)}"))
        if ly.kieu == "vung" and ly.so_vung is not None:
            n, _ = hinh_hoc.components(arr == 1)
            ok = n == ly.so_vung
            out.append(KetQua("thong_ke" if ok else "chan", "so_vung",
                              "" if ok else f"có {n} vùng {ly.ten} (cần đúng {ly.so_vung})",
                              {f"so_vung_{ly.ten}": n}))
    return out


# ---------- kiểm tra khai báo ----------

def _lop(cfg, layer, i):
    return cfg.layer_theo_ten[layer].bo_lop.theo_id[i]


def ty_le_bo_qua(mau, ts):
    arr = mau.layer[ts["layer"]]
    share = float((arr == mau.cau_hinh.bo_qua).mean())
    cot = {f"ty_le_bo_qua_{ts['layer']}": f"{share:.4f}"}
    if share > ts["nguong"]:
        return [KetQua(ts["muc"], "ty_le_bo_qua", f"Bỏ qua chiếm {share:.1%} ảnh ({ts['layer']})", cot)]
    return [KetQua("thong_ke", "ty_le_bo_qua", "", cot)]


def lop_bat_buoc(mau, ts):
    present = chung.present_values(mau.layer[ts["layer"]])
    return [KetQua(ts["muc"], "lop_bat_buoc", f"không có pixel {_lop(mau.cau_hinh, ts['layer'], i).ten}")
            for i in ts["lop"] if i not in present]


def bo_qua_trong_vung(mau, ts):
    sem, region = mau.layer[ts["layer"]], mau.layer[ts["vung"]] == 1
    if not region.any():
        return []
    ignore_in = (sem == mau.cau_hinh.bo_qua) & region
    t = ts["bo_vien_px"]
    if t > 0:   # dải hở sát khung ảnh không phải vật quên tô
        ignore_in[:t] = ignore_in[-t:] = False
        ignore_in[:, :t] = ignore_in[:, -t:] = False
    share = ignore_in.sum() / region.sum()
    cot_ty_le, cot_xywh = f"bo_qua_trong_{ts['vung']}", f"bo_qua_lon_nhat_trong_{ts['vung']}_xywh"
    cot = {cot_ty_le: f"{share:.4f}"}
    n_blob, stats = hinh_hoc.components(ignore_in)
    if n_blob:
        x, y, w, h, _ = stats[np.argmax(stats[:, 4])]
        cot[cot_xywh] = f"{x},{y},{w},{h}"
    if share > ts["nguong"]:
        return [KetQua(ts["muc"], "bo_qua_trong_vung",
                       f"Bỏ qua chiếm {share:.1%} vùng {ts['vung']} (quên tô vật/khe hở?), vùng lớn nhất "
                       f"x,y,w,h={cot.get(cot_xywh, '')}", cot)]
    return [KetQua("thong_ke", "bo_qua_trong_vung", "", cot)]


def lop_trong_vung(mau, ts):
    sem, region = mau.layer[ts["layer"]], mau.layer[ts["vung"]] == 1
    c = _lop(mau.cau_hinh, ts["layer"], ts["lop"])
    cls = sem == c.id
    col = f"{c.ma}_trong_{ts['vung']}"
    if not cls.any():
        return [KetQua("thong_ke", "lop_trong_vung", "", {col: ""})]
    inside = (cls & region).sum() / cls.sum()
    cot = {col: f"{inside:.4f}"}
    if inside < ts["nguong"]:
        return [KetQua(ts["muc"], "lop_trong_vung", f"chỉ {inside:.1%} {c.ten} nằm trong vùng {ts['vung']}", cot)]
    return [KetQua("thong_ke", "lop_trong_vung", "", cot)]


def so_anh_moi_lop(mau, ts):
    """Kiểm tra cấp tập dữ liệu: check_labels.py gom kết quả qua tong_hop_so_anh_moi_lop."""
    return []


def tong_hop_so_anh_moi_lop(cfg, ts, co_mat):
    """co_mat: list (tap, tập id có mặt trong layer ts['layer']) của mọi ảnh. Trả về các dòng qc_report.

    Dòng tổng (cột tap rỗng) như bản cũ; thêm một dòng mỗi tập; cảnh báo khi lớp có ở tập đầu (train)
    nhưng vắng hẳn ở tập thứ hai (val)."""
    ly = cfg.layer_theo_ten[ts["layer"]]
    chon = set(ts["lop"]) | set(ts["them"])
    taps = cfg.chia_tap["tap"]
    need, rows = ts["toi_thieu"], []
    for c in ly.bo_lop.lop:
        if c.id not in chon:
            continue
        ten = f"(thong ke) {c.id} {c.ma}"
        dem = {t: sum(1 for tap, s in co_mat if tap == t and c.id in s) for t in taps}
        n = sum(1 for _, s in co_mat if c.id in s)
        rows.append({"anh": ten, "tap": "", "muc": "thong_ke" if n >= need else "thong_ke_thieu",
                     "chi_tiet": f"có mặt trong {n} ảnh" + ("" if n >= need else f", dưới {need}: bổ sung ở vòng sau")})
        for t in taps:
            rows.append({"anh": ten, "tap": t, "muc": "thong_ke", "chi_tiet": f"có mặt trong {dem[t]} ảnh tập {t}"})
        if len(taps) > 1 and dem[taps[0]] and not dem[taps[1]]:
            rows.append({"anh": ten, "tap": taps[1], "muc": "canh_bao",
                         "chi_tiet": f"lớp {c.ma} có ở {taps[0]} ({dem[taps[0]]} ảnh) nhưng vắng hẳn ở {taps[1]}"})
    return rows


# Bảng đăng ký: ten -> (hàm, tham số {tên: (loại, mặc định | BAT_BUOC)}, mức mặc định, cấp tập dữ liệu)
# Loại tham số: layer, layer_semantic, layer_vung, lop, ds_lop, chon_lop, so, so_nguyen, chuoi, bat_ky
KIEM_TRA_LOI = {
    "ty_le_bo_qua": (ty_le_bo_qua, {"layer": ("layer_semantic", BAT_BUOC), "nguong": ("so", BAT_BUOC)},
                     "canh_bao", False),
    "lop_bat_buoc": (lop_bat_buoc, {"layer": ("layer_semantic", BAT_BUOC), "lop": ("ds_lop", BAT_BUOC)},
                     "chan", False),
    "bo_qua_trong_vung": (bo_qua_trong_vung, {"layer": ("layer_semantic", BAT_BUOC),
                                              "vung": ("layer_vung", BAT_BUOC), "nguong": ("so", BAT_BUOC),
                                              "bo_vien_px": ("so_nguyen", 0)}, "canh_bao", False),
    "lop_trong_vung": (lop_trong_vung, {"layer": ("layer_semantic", BAT_BUOC), "vung": ("layer_vung", BAT_BUOC),
                                        "lop": ("lop", BAT_BUOC), "nguong": ("so", BAT_BUOC)}, "canh_bao", False),
    "so_anh_moi_lop": (so_anh_moi_lop, {"layer": ("layer_semantic", BAT_BUOC), "lop": ("chon_lop", BAT_BUOC),
                                        "them": ("ds_lop", ()), "toi_thieu": ("so_nguyen", 30)}, "thong_ke", True),
}


def chay_kiem_tra(mau, muc_cau_hinh):
    """Chạy một mục kiem_tra đã nạp. Mức khai báo (muc) thay mức của các kết quả lỗi."""
    out = muc_cau_hinh.ham(mau, dict(muc_cau_hinh.tham_so, muc=muc_cau_hinh.muc)) or []
    for k in out:
        if k.muc in ("chan", "canh_bao"):
            k.muc = muc_cau_hinh.muc
    return out
