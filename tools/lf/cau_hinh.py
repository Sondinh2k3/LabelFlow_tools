"""Nạp và kiểm tra du_an.yaml (phien_ban_schema: 1), nạp plugin.py cạnh file.

Mọi lỗi được gom lại và báo cùng lúc (LoiCauHinh.loi). Tham chiếu lớp trong cấu hình dùng `ma`;
bộ nạp đổi sang `id` và báo lỗi nếu `ma` không tồn tại. Xem tools/du_an/mau/du_an.yaml.
"""
import importlib.util
import re
import sys
from functools import lru_cache
from pathlib import Path

import yaml

from .kiem_tra import BAT_BUOC, KIEM_TRA_LOI, MUC

PHIEN_BAN_SCHEMA = 1
TOOLS = Path(__file__).resolve().parent.parent
MA_RE = re.compile(r"^[a-z0-9_]+$")
MAU_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
TEN_THU_MUC_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
KHOA_GOC = {"phien_ban_schema", "du_an", "plugin", "bo_qua", "bo_lop", "layer", "chia_tap", "anh", "kiem_tra",
            "dau_ra_phu", "gop", "overlay", "nhan_so_bo"}
KHOA_LOP = {"id", "ma", "ten", "mau", "thuoc_tinh"}
KHOA_CHIA_TAP = {"tap", "cach", "tap_chi_danh_gia", "tien_to", "bang_csv"}
CACH_CHIA = ("thu_muc", "bang_csv", "labelflow")
THU_MUC_DANH_RIENG = {"images", "list", "overlay"}


class LoiCauHinh(Exception):
    def __init__(self, duong_dan, loi):
        self.duong_dan, self.loi = duong_dan, loi
        super().__init__(f"{duong_dan}: {len(loi)} lỗi cấu hình\n  - " + "\n  - ".join(loi))


class Lop:
    def __init__(self, id, ma, ten, mau, thuoc_tinh):
        self.id, self.ma, self.ten, self.mau, self.thuoc_tinh = id, ma, ten, mau, thuoc_tinh

    def __repr__(self):
        return f"Lop({self.id}, {self.ma})"


class BoLop:
    def __init__(self, ten, lop, du_tru):
        self.ten, self.lop, self.du_tru = ten, lop, du_tru
        self.ids = [c.id for c in lop]
        self.theo_ma = {c.ma: c for c in lop}
        self.theo_id = {c.id: c for c in lop}

    def id(self, ma):
        return self.theo_ma[ma].id


class Layer:
    """Một mục layer[]: ten, kieu, labelflow, bat_buoc, raw + thuộc tính riêng của kiểu (bo_lop, chua_to…)."""

    def __init__(self, raw):
        self.raw = raw
        self.ten, self.kieu, self.labelflow = raw.get("ten"), raw.get("kieu"), raw.get("labelflow")
        self.bat_buoc = bool(raw.get("bat_buoc", False))
        self.bo_lop = None

    @property
    def xu_ly(self):
        from .layer import XU_LY_LAYER
        return XU_LY_LAYER[self.kieu]

    def __repr__(self):
        return f"Layer({self.ten}, {self.kieu})"


class Muc:
    """Một mục kiem_tra hoặc dau_ra_phu đã giải: ten, ham, tham_so (đã đổi ma -> id), muc, thu_muc."""

    def __init__(self, ten, ham, tham_so, muc=None, tap_hop=False, thu_muc=None, plugin=False):
        self.ten, self.ham, self.tham_so, self.muc = ten, ham, tham_so, muc
        self.tap_hop, self.thu_muc, self.plugin = tap_hop, thu_muc, plugin

    @property
    def ten_ngan(self):
        return self.ten.split(".", 1)[-1]


class CauHinh:
    def __init__(self, duong_dan):
        self.duong_dan = Path(duong_dan).resolve()
        self.thu_muc = self.duong_dan.parent
        self.plugin_path = None
        self.plugin = None

    # ----- tra cứu -----
    @property
    def semantic(self):
        return [ly for ly in self.layer if ly.kieu == "semantic"]

    @property
    def vung(self):
        return [ly for ly in self.layer if ly.kieu == "vung"]

    def id_lop(self, ma, bo_lop=None):
        """ID của lớp `ma` trong bo_lop (mặc định bộ lớp của layer semantic đầu tiên)."""
        bl = self.bo_lop[bo_lop] if bo_lop else self.semantic[0].bo_lop
        return bl.id(ma)

    def giai_gia_tri(self, v, bo_lop, loi, noi):
        """'bo_qua' -> bo_qua; ma lớp -> id. Lỗi thì ghi vào loi và trả về bo_qua."""
        if v == "bo_qua":
            return self.bo_qua
        if isinstance(v, str) and v in bo_lop.theo_ma:
            return bo_lop.theo_ma[v].id
        loi.append(f"{noi}: '{v}' không phải ma lớp của bộ lớp '{bo_lop.ten}' hoặc bo_qua")
        return self.bo_qua

    def lut_gop(self, ten):
        """Bảng 256 phần tử: ID lớp -> ID sau gộp; bo_qua giữ bo_qua."""
        import numpy as np
        g = self.gop[ten]
        lut = np.full(256, self.bo_qua, np.uint8)
        for i, j in g["bang"].items():
            lut[i] = j
        return lut


# ---------- kiểm tra từng phần ----------

def _la_so_nguyen(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _la_so(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _khoa_la(d, hop_le, noi, loi):
    for k in d:
        if k not in hop_le:
            loi.append(f"{noi}: khoá lạ '{k}' (hợp lệ: {', '.join(sorted(hop_le))})")


def _nap_bo_lop(raw, cfg, loi):
    out = {}
    if not isinstance(raw, dict) or not raw:
        loi.append("bo_lop: cần ít nhất một bộ lớp (bo_lop: {<tên>: {lop: [...]}})")
        return out
    for ten, bl in raw.items():
        noi = f"bo_lop.{ten}"
        if not isinstance(bl, dict) or not isinstance(bl.get("lop"), list) or not bl["lop"]:
            loi.append(f"{noi}: cần danh sách lop không rỗng")
            continue
        _khoa_la(bl, {"lop", "du_tru"}, noi, loi)
        nhom = {}
        for phan in ("lop", "du_tru"):
            ds = bl.get(phan) or []
            if not isinstance(ds, list):
                loi.append(f"{noi}.{phan}: phải là danh sách")
                ds = []
            nhom[phan] = []
            for i, c in enumerate(ds):
                n = f"{noi}.{phan}[{i}]"
                if not isinstance(c, dict):
                    loi.append(f"{n}: phải là bảng {{id, ma, ten, mau}}")
                    continue
                _khoa_la(c, KHOA_LOP, n, loi)
                cid, ma, mau = c.get("id"), c.get("ma"), c.get("mau")
                if not _la_so_nguyen(cid) or not 0 <= cid <= 255:
                    loi.append(f"{n}: id {cid!r} phải là số nguyên 0-255")
                elif cid == cfg.bo_qua:
                    loi.append(f"{n}: id {cid} trùng giá trị bo_qua ({cfg.bo_qua})")
                if not isinstance(ma, str) or not MA_RE.match(ma):
                    loi.append(f"{n}: ma {ma!r} sai định dạng (chỉ a-z, 0-9, _)")
                if not isinstance(mau, str) or not MAU_RE.match(mau):
                    loi.append(f"{n}: mau {mau!r} phải dạng #RRGGBB")
                tt = c.get("thuoc_tinh") or {}
                if not isinstance(tt, dict):
                    loi.append(f"{n}: thuoc_tinh phải là bảng")
                    tt = {}
                nhom[phan].append(Lop(cid, ma, str(c.get("ten", ma)), mau, tt))
        tat_ca = nhom["lop"] + nhom["du_tru"]
        for thuoc, ten_thuoc in (("id", "ID"), ("ma", "ma")):
            gap = {}
            for c in tat_ca:
                gap.setdefault(getattr(c, thuoc), []).append(c)
            for v, cs in gap.items():
                if len(cs) > 1 and v is not None:
                    o_lop = [c for c in cs if c in nhom["lop"]]
                    o_dt = [c for c in cs if c in nhom["du_tru"]]
                    if o_lop and o_dt and thuoc == "id":
                        loi.append(f"{noi}: ID {v} trùng giữa lop và du_tru")
                    else:
                        loi.append(f"{noi}: {ten_thuoc} trùng {v!r}")
        out[ten] = BoLop(ten, nhom["lop"], nhom["du_tru"])
    return out


def _nap_layer(raw, cfg, loi):
    from .layer import XU_LY_LAYER
    out = []
    if not isinstance(raw, list) or not raw:
        loi.append("layer: cần danh sách không rỗng")
        return out
    ten_da_co = set()
    for i, r in enumerate(raw):
        noi = f"layer[{i}]"
        if not isinstance(r, dict):
            loi.append(f"{noi}: phải là bảng")
            continue
        ly = Layer(r)
        if not isinstance(ly.ten, str) or not TEN_THU_MUC_RE.match(ly.ten) or ly.ten in THU_MUC_DANH_RIENG:
            loi.append(f"{noi}: ten {ly.ten!r} không hợp lệ (tên thư mục, khác {sorted(THU_MUC_DANH_RIENG)})")
        elif ly.ten in ten_da_co:
            loi.append(f"{noi}: ten '{ly.ten}' trùng")
        ten_da_co.add(ly.ten)
        if not isinstance(ly.labelflow, str) or not ly.labelflow:
            loi.append(f"{noi}: thiếu labelflow (id layer trong classes.json)")
        if ly.kieu not in XU_LY_LAYER:
            loi.append(f"{noi}: kieu {ly.kieu!r} không hỗ trợ (hợp lệ: {', '.join(XU_LY_LAYER)})")
            continue
        _khoa_la(r, XU_LY_LAYER[ly.kieu].KHOA, noi, loi)
        XU_LY_LAYER[ly.kieu].kiem_cau_hinh(ly, cfg, loi)
        out.append(ly)
    return out


def _nap_chia_tap(raw, loi):
    if not isinstance(raw, dict):
        loi.append("chia_tap: thiếu (cần ít nhất chia_tap.tap)")
        return {"tap": [], "cach": None, "tap_chi_danh_gia": [], "tien_to": {}, "bang_csv": {}}
    _khoa_la(raw, KHOA_CHIA_TAP, "chia_tap", loi)
    tap = raw.get("tap")
    if not isinstance(tap, list) or not tap:
        loi.append("chia_tap.tap: rỗng (cần danh sách tên tập, vd. [train, val, test])")
        tap = []
    elif not all(isinstance(t, str) and TEN_THU_MUC_RE.match(t) for t in tap):
        loi.append(f"chia_tap.tap: tên tập không hợp lệ {tap}")
    elif len({t.lower() for t in tap}) != len(tap):
        loi.append(f"chia_tap.tap: trùng tên {tap}")
    cach = raw.get("cach")
    if cach is not None and cach not in CACH_CHIA:
        loi.append(f"chia_tap.cach {cach!r} không hợp lệ (hợp lệ: {', '.join(CACH_CHIA)})")
    danh_gia = raw.get("tap_chi_danh_gia") or []
    for t in danh_gia:
        if t not in tap:
            loi.append(f"chia_tap.tap_chi_danh_gia: '{t}' không có trong chia_tap.tap")
    tien_to = raw.get("tien_to") or {}
    if not isinstance(tien_to, dict):
        loi.append("chia_tap.tien_to phải là bảng tiền tố -> tập")
        tien_to = {}
    for k, v in tien_to.items():
        if v not in tap:
            loi.append(f"chia_tap.tien_to['{k}']: tập '{v}' không có trong chia_tap.tap")
    bang = raw.get("bang_csv") or {}
    if not isinstance(bang, dict):
        loi.append("chia_tap.bang_csv phải là bảng")
        bang = {}
    _khoa_la(bang, {"cot_nhom", "cot_tap", "nhom_tu_ten", "cot_mat_na"}, "chia_tap.bang_csv", loi)
    bang = {"cot_nhom": "video_id", "cot_tap": "tap", "nhom_tu_ten": "tach_cuoi", "cot_mat_na": "mat_na_bo_qua",
            **bang}
    ntt = bang["nhom_tu_ten"]
    if isinstance(ntt, dict) and set(ntt) == {"regex"}:
        ntt = "regex:" + str(ntt["regex"])
    if ntt != "tach_cuoi":
        if not isinstance(ntt, str) or not ntt.startswith("regex:"):
            loi.append("chia_tap.bang_csv.nhom_tu_ten: tach_cuoi | {regex: \"...(?P<nhom>...)...\"}")
        else:
            try:
                if "nhom" not in re.compile(ntt[6:]).groupindex:
                    loi.append("chia_tap.bang_csv.nhom_tu_ten: regex cần nhóm (?P<nhom>...)")
            except re.error as e:
                loi.append(f"chia_tap.bang_csv.nhom_tu_ten: regex lỗi: {e}")
    bang["nhom_tu_ten"] = ntt
    return {"tap": tap, "cach": cach, "tap_chi_danh_gia": list(danh_gia), "tien_to": dict(tien_to),
            "bang_csv": bang}


def _chuan_hoa_tham_so(spec):
    """THAM_SO của plugin: set tên | dict tên -> loại | dict tên -> (loại, mặc định)."""
    if isinstance(spec, (set, frozenset, list, tuple)):
        return {k: ("bat_ky", None) for k in spec}
    out = {}
    for k, v in (spec or {}).items():
        out[k] = v if isinstance(v, tuple) else (v, None)
    return out


def _giai_tham_so(item, spec, khoa_chung, cfg, noi, loi):
    """Kiểm tra và giải tham số của một mục kiem_tra / dau_ra_phu theo spec."""
    out = {}
    for k in item:
        if k not in spec and k not in khoa_chung:
            hop_le = sorted(set(spec) | khoa_chung)
            loi.append(f"{noi}: tham số không khai báo '{k}' (hợp lệ: {', '.join(hop_le)})")
    # layer trước (để biết bộ lớp khi giải ma)
    thu_tu = sorted(spec, key=lambda k: not spec[k][0].startswith("layer"))
    bo_lop = cfg.semantic[0].bo_lop if cfg.semantic else None
    for k in thu_tu:
        loai, mac_dinh = spec[k]
        if k not in item:
            if mac_dinh is BAT_BUOC:
                loi.append(f"{noi}: thiếu tham số bắt buộc '{k}'")
            else:
                out[k] = list(mac_dinh) if isinstance(mac_dinh, tuple) else mac_dinh
            continue
        v = item[k]
        if loai.startswith("layer"):
            ly = cfg.layer_theo_ten.get(v)
            kieu_can = {"layer_semantic": "semantic", "layer_vung": "vung"}.get(loai)
            if ly is None:
                loi.append(f"{noi}.{k}: layer '{v}' không tồn tại (có: {', '.join(cfg.layer_theo_ten)})")
            elif kieu_can and ly.kieu != kieu_can:
                loi.append(f"{noi}.{k}: layer '{v}' là kiểu {ly.kieu}, cần {kieu_can}")
            elif k == "layer" and ly.bo_lop is not None:
                bo_lop = ly.bo_lop
            out[k] = v
        elif loai in ("lop", "ds_lop", "chon_lop"):
            if bo_lop is None:
                loi.append(f"{noi}.{k}: không có layer semantic để tra ma lớp")
                continue
            if loai == "chon_lop" and isinstance(v, dict):
                if set(v) != {"thuoc_tinh"}:
                    loi.append(f"{noi}.{k}: dạng {{thuoc_tinh: <tên>}} hoặc danh sách ma")
                    continue
                out[k] = [c.id for c in bo_lop.lop if c.thuoc_tinh.get(v["thuoc_tinh"])]
                continue
            ds = [v] if loai == "lop" else v
            if not isinstance(ds, list) or (loai == "lop" and not isinstance(v, str)):
                loi.append(f"{noi}.{k}: cần {'một ma lớp' if loai == 'lop' else 'danh sách ma lớp'}")
                continue
            ids = []
            for ma in ds:
                if ma in bo_lop.theo_ma:
                    ids.append(bo_lop.theo_ma[ma].id)
                else:
                    loi.append(f"{noi}.{k}: ma '{ma}' không có trong bộ lớp '{bo_lop.ten}'")
            out[k] = ids[0] if loai == "lop" and ids else ids
        elif loai == "so" and not _la_so(v) or loai == "so_nguyen" and not _la_so_nguyen(v):
            loi.append(f"{noi}.{k}: {v!r} phải là {'số nguyên' if loai == 'so_nguyen' else 'số'}")
        elif loai == "chuoi" and not isinstance(v, str):
            loi.append(f"{noi}.{k}: {v!r} phải là chuỗi")
        else:
            out[k] = v
    return out


def _tim_ham(ten, bang_loi, ten_bang_plugin, cfg, noi, loi):
    """-> (ham, spec, mặc định muc, tap_hop, la_plugin) hoặc None."""
    if not isinstance(ten, str) or not ten:
        loi.append(f"{noi}: thiếu ten")
        return None
    if "." not in ten:
        if ten in bang_loi:
            return (*bang_loi[ten], False)
        loi.append(f"{noi}: '{ten}' không có trong danh sách đăng ký của lõi ({', '.join(bang_loi) or 'trống'})")
        return None
    tien_to, ngan = ten.split(".", 1)
    if tien_to != cfg.ma:
        loi.append(f"{noi}: '{ten}': tiền tố plugin phải là du_an.ma ('{cfg.ma}')")
        return None
    if cfg.plugin is None:
        loi.append(f"{noi}: '{ten}' cần plugin nhưng dự án không nạp plugin (plugin: true và plugin.py cạnh "
                   "du_an.yaml)")
        return None
    bang = getattr(cfg.plugin, ten_bang_plugin, {}) or {}
    if ngan not in bang:
        loi.append(f"{noi}: plugin không định nghĩa '{ngan}' trong {ten_bang_plugin} "
                   f"(có: {', '.join(bang) or 'trống'})")
        return None
    spec = _chuan_hoa_tham_so((getattr(cfg.plugin, "THAM_SO", {}) or {}).get(ngan, set()))
    return bang[ngan], spec, "canh_bao", False, True


def _nap_plugin(cfg, loi):
    path = cfg.thu_muc / "plugin.py"
    if not path.is_file():
        loi.append(f"plugin: true nhưng không có {path}")
        return
    try:
        name = f"lf_plugin_{cfg.ma or 'du_an'}"
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    except Exception as e:  # noqa: BLE001 — báo lỗi plugin như lỗi cấu hình
        loi.append(f"plugin.py lỗi khi nạp: {type(e).__name__}: {e}")
        return
    cfg.plugin, cfg.plugin_path = mod, path


def _nap_kiem_tra(raw, cfg, loi):
    out = []
    for i, item in enumerate(raw or []):
        noi = f"kiem_tra[{i}]"
        if not isinstance(item, dict):
            loi.append(f"{noi}: phải là bảng {{ten: ..., ...}}")
            continue
        found = _tim_ham(item.get("ten"), KIEM_TRA_LOI, "KIEM_TRA", cfg, f"{noi} ({item.get('ten')})", loi)
        if not found:
            continue
        ham, spec, muc_md, tap_hop, la_plugin = found
        muc = item.get("muc", muc_md)
        if muc not in MUC:
            loi.append(f"{noi}: muc {muc!r} không hợp lệ ({', '.join(MUC)})")
        ts = _giai_tham_so(item, spec, {"ten", "muc"}, cfg, f"{noi} ({item['ten']})", loi)
        out.append(Muc(item["ten"], ham, ts, muc, tap_hop, plugin=la_plugin))
    return out


def _nap_dau_ra_phu(raw, cfg, loi):
    out, thu_muc = [], {ly.ten for ly in cfg.layer} | THU_MUC_DANH_RIENG
    for i, item in enumerate(raw or []):
        noi = f"dau_ra_phu[{i}]"
        if not isinstance(item, dict):
            loi.append(f"{noi}: phải là bảng")
            continue
        found = _tim_ham(item.get("ten"), {}, "DAU_RA_PHU", cfg, f"{noi} ({item.get('ten')})", loi)
        tm = item.get("thu_muc")
        if not isinstance(tm, str) or not TEN_THU_MUC_RE.match(tm):
            loi.append(f"{noi}: thiếu thu_muc hợp lệ")
        elif tm in thu_muc:
            loi.append(f"{noi}: thu_muc '{tm}' trùng thư mục khác của đầu ra")
        thu_muc.add(tm)
        if not found:
            continue
        ham, spec, *_ = found
        ts = _giai_tham_so(item, spec, {"ten", "thu_muc"}, cfg, f"{noi} ({item['ten']})", loi)
        out.append(Muc(item["ten"], ham, ts, thu_muc=tm, plugin=True))
    return out


def _nap_gop(raw, cfg, loi):
    out = {}
    for ten, g in (raw or {}).items():
        noi = f"gop.{ten}"
        if not isinstance(g, dict):
            loi.append(f"{noi}: phải là bảng {{bo_lop, ten, anh_xa}}")
            continue
        _khoa_la(g, {"bo_lop", "ten", "anh_xa"}, noi, loi)
        bl = cfg.bo_lop.get(g.get("bo_lop"))
        if bl is None:
            loi.append(f"{noi}: bo_lop '{g.get('bo_lop')}' không tồn tại")
            continue
        names = g.get("ten") or []
        bang = {}
        for ma, j in (g.get("anh_xa") or {}).items():
            if ma not in bl.theo_ma:
                loi.append(f"{noi}.anh_xa: ma '{ma}' không có trong bộ lớp '{bl.ten}'")
            elif not _la_so_nguyen(j) or not 0 <= j < len(names):
                loi.append(f"{noi}.anh_xa['{ma}']: {j!r} phải là chỉ số trong gop.ten (0-{len(names) - 1})")
            else:
                bang[bl.theo_ma[ma].id] = j
        thieu = [c.ma for c in bl.lop if c.id not in bang]
        if thieu:
            loi.append(f"{noi}.anh_xa: thiếu lớp {thieu}")
        out[ten] = {"bo_lop": bl.ten, "ten": list(names), "bang": bang}
    return out


def _nap_nhan_so_bo(raw, cfg, loi):
    out = {}
    for ten, m in (raw or {}).items():
        noi = f"nhan_so_bo.{ten}"
        if not isinstance(m, dict):
            loi.append(f"{noi}: phải là bảng")
            continue
        _khoa_la(m, {"model", "bo_lop", "mac_dinh", "anh_xa"}, noi, loi)
        bl = cfg.bo_lop.get(m.get("bo_lop"))
        if bl is None:
            loi.append(f"{noi}: bo_lop '{m.get('bo_lop')}' không tồn tại")
            continue
        mac_dinh = cfg.giai_gia_tri(m.get("mac_dinh", "bo_qua"), bl, loi, f"{noi}.mac_dinh")
        luat = []
        for ma, names in (m.get("anh_xa") or {}).items():
            dich = cfg.giai_gia_tri(ma, bl, loi, f"{noi}.anh_xa")
            if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
                loi.append(f"{noi}.anh_xa['{ma}']: cần danh sách tên lớp nguồn")
                continue
            luat.append((dich, [n.lower().strip() for n in names]))
        out[ten] = {"model": m.get("model"), "bo_lop": bl.ten, "mac_dinh": mac_dinh, "luat": luat}
    return out


# ---------- nạp ----------

def nap(path):
    """Nạp du_an.yaml -> CauHinh. Có lỗi thì ném LoiCauHinh chứa MỌI lỗi tìm thấy."""
    path = Path(path)
    cfg = CauHinh(path)
    loi = []
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise LoiCauHinh(path, [f"không đọc được file: {e}"]) from None
    if not isinstance(raw, dict):
        raise LoiCauHinh(path, ["file phải là bảng YAML"])
    cfg.raw = raw
    _khoa_la(raw, KHOA_GOC, "(gốc)", loi)
    if raw.get("phien_ban_schema") != PHIEN_BAN_SCHEMA:
        loi.append(f"phien_ban_schema = {raw.get('phien_ban_schema')!r}, công cụ này đọc {PHIEN_BAN_SCHEMA}")
    du_an = raw.get("du_an") or {}
    cfg.ma, cfg.ten = du_an.get("ma"), str(du_an.get("ten", du_an.get("ma")))
    cfg.phien_ban_nhan = du_an.get("phien_ban_nhan")
    if not isinstance(cfg.ma, str) or not MA_RE.match(cfg.ma):
        loi.append(f"du_an.ma {cfg.ma!r} sai định dạng (chỉ a-z, 0-9, _)")
    _khoa_la(du_an, {"ma", "ten", "phien_ban_nhan"}, "du_an", loi)
    cfg.bo_qua = raw.get("bo_qua", 255)
    if not _la_so_nguyen(cfg.bo_qua) or not 0 <= cfg.bo_qua <= 255:
        loi.append(f"bo_qua {cfg.bo_qua!r} phải là số 0-255")
        cfg.bo_qua = 255
    if raw.get("plugin"):
        _nap_plugin(cfg, loi)
    cfg.bo_lop = _nap_bo_lop(raw.get("bo_lop"), cfg, loi)
    cfg.layer = _nap_layer(raw.get("layer"), cfg, loi)
    cfg.layer_theo_ten = {ly.ten: ly for ly in cfg.layer}
    cfg.chia_tap = _nap_chia_tap(raw.get("chia_tap"), loi)
    anh = raw.get("anh") or {}
    _khoa_la(anh, {"dau_ra"}, "anh", loi)
    cfg.anh_dau_ra = anh.get("dau_ra", "rgb8")
    if cfg.anh_dau_ra not in ("rgb8", "giu_nguyen"):
        loi.append(f"anh.dau_ra {cfg.anh_dau_ra!r} không hợp lệ (rgb8 | giu_nguyen)")
    cfg.kiem_tra = _nap_kiem_tra(raw.get("kiem_tra"), cfg, loi)
    cfg.dau_ra_phu = _nap_dau_ra_phu(raw.get("dau_ra_phu"), cfg, loi)
    cfg.gop = _nap_gop(raw.get("gop"), cfg, loi)
    ov = raw.get("overlay") or {}
    _khoa_la(ov, {"to_bo_qua_trong"}, "overlay", loi)
    cfg.overlay_vung = ov.get("to_bo_qua_trong")
    if cfg.overlay_vung is not None and getattr(cfg.layer_theo_ten.get(cfg.overlay_vung), "kieu", None) != "vung":
        loi.append(f"overlay.to_bo_qua_trong: '{cfg.overlay_vung}' không phải layer vùng")
    cfg.nhan_so_bo = _nap_nhan_so_bo(raw.get("nhan_so_bo"), cfg, loi)
    if loi:
        raise LoiCauHinh(path, loi)
    return cfg


@lru_cache(maxsize=4)
def nap_cache(path):
    """Nạp một lần mỗi tiến trình (tiến trình con nhận đường dẫn, không nhận đối tượng có module plugin)."""
    return nap(path)


def nap_hoac_thoat(path):
    try:
        return nap_cache(str(Path(path).resolve()))
    except LoiCauHinh as e:
        raise SystemExit(str(e)) from None


def danh_sach_du_an():
    return sorted((TOOLS / "du_an").glob("*/du_an.yaml"))


def tim(chi_dinh=None, du_lieu=None, uu_tien_du_lieu=False):
    """Tìm du_an.yaml: --cau-hinh; rồi thư mục hiện tại và thư mục dữ liệu đầu vào (mục 2.2).
    uu_tien_du_lieu: với thư mục dữ liệu đã chuyển (check_labels, overlay), bản sao cấu hình đi kèm dữ liệu
    được dùng trước thư mục hiện tại."""
    if chi_dinh:
        return nap_hoac_thoat(chi_dinh)
    cho = [Path.cwd()] + [Path(d) for d in (du_lieu or [])]
    if uu_tien_du_lieu:
        cho = cho[1:] + cho[:1]
    for d in cho:
        if (d / "du_an.yaml").is_file():
            return nap_hoac_thoat(d / "du_an.yaml")
    ds = "\n".join(f"  --cau-hinh {p}" for p in danh_sach_du_an())
    raise SystemExit("Không tìm thấy du_an.yaml (thư mục hiện tại"
                     + (", thư mục dữ liệu" if du_lieu else "") + "). Truyền --cau-hinh, ví dụ:\n" + ds)


def them_tham_so(ap):
    """Thêm --cau-hinh và chặn --lop cũ cho một ArgumentParser."""
    import argparse
    ap.add_argument("--cau-hinh", type=Path, help="đường dẫn du_an.yaml (mặc định: tìm trong thư mục hiện tại/dữ liệu)")
    ap.add_argument("--lop", type=Path, help=argparse.SUPPRESS)


def kiem_lop_cu(args):
    if getattr(args, "lop", None):
        raise SystemExit("--lop (tools/lop.yaml) đã bỏ: dùng --cau-hinh <du_an.yaml>, "
                         "ví dụ --cau-hinh tools/du_an/vnroad/du_an.yaml")
