"""Bộ nạp du_an.yaml (mục 4B.16, 4B.18): mỗi lỗi ở mục 2.3 có một ca, báo đủ nhiều lỗi trong một lần."""
import pytest
import yaml

from conftest import TOOLS
from lf import cau_hinh

MAU = TOOLS / "du_an" / "mau" / "du_an.yaml"
VNROAD = TOOLS / "du_an" / "vnroad" / "du_an.yaml"


def raw_mau():
    return yaml.safe_load(MAU.read_text(encoding="utf-8"))


def nap_raw(tmp_path, raw, plugin=None):
    p = tmp_path / "du_an.yaml"
    p.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")
    if plugin is not None:
        (tmp_path / "plugin.py").write_text(plugin, encoding="utf-8")
    return cau_hinh.nap(p)


def loi(tmp_path, raw, plugin=None):
    with pytest.raises(cau_hinh.LoiCauHinh) as e:
        nap_raw(tmp_path, raw, plugin)
    return e.value.loi


def test_hai_goi_co_san_nap_duoc():
    v = cau_hinh.nap(VNROAD)
    assert [ly.ten for ly in v.layer] == ["masks", "road"]
    assert v.layer[0].doi_id == {}
    assert [c.id for c in v.bo_lop["chinh"].du_tru] == [11, 12]
    assert v.id_lop("khac") == 10
    edge = v.dau_ra_phu[0]
    assert edge.tham_so["lop_che"] == [4, 5, 6, 7, 8, 9, 10]
    m = cau_hinh.nap(MAU)
    assert m.plugin is None and len(m.bo_lop["chinh"].lop) == 3


def sua(fn):
    raw = raw_mau()
    fn(raw)
    return raw


CA = {
    "id_trung": (lambda r: r["bo_lop"]["chinh"]["lop"][1].update(id=0), "ID trùng"),
    "ma_trung": (lambda r: r["bo_lop"]["chinh"]["lop"][1].update(ma="nen"), "ma trùng"),
    "ma_sai": (lambda r: r["bo_lop"]["chinh"]["lop"][1].update(ma="Doi-Tuong"), "sai định dạng"),
    "id_bo_qua": (lambda r: r["bo_lop"]["chinh"]["lop"][1].update(id=255), "trùng giá trị bo_qua"),
    "id_du_tru": (lambda r: r["bo_lop"]["chinh"].update(du_tru=[{"id": 2, "ma": "x", "mau": "#000000"}]),
                  "trùng giữa lop và du_tru"),
    "mau_sai": (lambda r: r["bo_lop"]["chinh"]["lop"][0].update(mau="#12345"), "#RRGGBB"),
    "ma_khong_co": (lambda r: r["kiem_tra"][1].update(lop=["khong_co"]), "ma 'khong_co'"),
    "bo_lop_khong_co": (lambda r: r["layer"][0].update(bo_lop="phu"), "bo_lop 'phu'"),
    "layer_khong_co": (lambda r: r["kiem_tra"][2].update(vung="khong_co"), "layer 'khong_co'"),
    "kieu_sai": (lambda r: r["layer"][1].update(kieu="doi_tuong"), "kieu 'doi_tuong'"),
    "kiem_tra_la": (lambda r: r["kiem_tra"].append({"ten": "khong_co"}), "danh sách đăng ký"),
    "plugin_khong_nap": (lambda r: r["kiem_tra"].append({"ten": "mau.khop_mep"}), "cần plugin"),
    "dau_ra_phu_la": (lambda r: r.update(dau_ra_phu=[{"ten": "mau.edge", "thu_muc": "edge"}]), "cần plugin"),
    "tap_rong": (lambda r: r["chia_tap"].update(tap=[]), "chia_tap.tap: rỗng"),
    "tap_trung": (lambda r: r["chia_tap"].update(tap=["train", "val", "train"]), "trùng tên"),
    "tham_so_go_sai": (lambda r: r["kiem_tra"][0].update(nguongg=0.3), "tham số không khai báo 'nguongg'"),
    "chua_to_sai": (lambda r: r["layer"][0].update(chua_to="khong_co"), "chua_to"),
    "schema": (lambda r: r.update(phien_ban_schema=2), "phien_ban_schema"),
}


@pytest.mark.parametrize("ten", CA)
def test_tung_loi(tmp_path, ten):
    fn, msg = CA[ten]
    errs = loi(tmp_path, sua(fn))
    assert any(msg in e for e in errs), errs


def test_bao_du_nhieu_loi_mot_lan(tmp_path):
    def nhieu(r):
        for k in ("id_trung", "mau_sai", "kieu_sai", "tap_rong", "tham_so_go_sai", "kiem_tra_la"):
            CA[k][0](r)
    errs = loi(tmp_path, sua(nhieu))
    for k in ("id_trung", "mau_sai", "kieu_sai", "tap_rong", "tham_so_go_sai", "kiem_tra_la"):
        assert any(CA[k][1] in e for e in errs), (k, errs)


PLUGIN = """
from lf.kiem_tra import KetQua
def co(mau, ts):
    return []
KIEM_TRA = {"co": co}
DAU_RA_PHU = {}
THAM_SO = {"co": {"a"}}
"""


def test_plugin_ten_khong_ton_tai(tmp_path):
    def f(r):
        r["plugin"] = True
        r["kiem_tra"] = [{"ten": "mau.co", "a": 1}, {"ten": "mau.khong_co"}, {"ten": "khac.co"},
                         {"ten": "mau.co", "b": 2}]
    errs = loi(tmp_path, sua(f), PLUGIN)
    assert any("không định nghĩa 'khong_co'" in e for e in errs), errs
    assert any("tiền tố plugin" in e for e in errs), errs
    assert any("'b'" in e for e in errs), errs
    assert len(errs) == 3


def test_plugin_hop_le(tmp_path):
    raw = sua(lambda r: r.update(plugin=True, kiem_tra=[{"ten": "mau.co", "a": 1}]))
    cfg = nap_raw(tmp_path, raw, PLUGIN)
    assert cfg.kiem_tra[0].tham_so == {"a": 1} and cfg.kiem_tra[0].plugin


def test_thieu_plugin_py(tmp_path):
    errs = loi(tmp_path, sua(lambda r: r.update(plugin=True)))
    assert any("plugin.py" in e for e in errs)


def test_gop_thieu_lop(tmp_path):
    raw = sua(lambda r: r.update(gop={"g": {"bo_lop": "chinh", "ten": ["a", "b"], "anh_xa": {"nen": 0, "khac": 1}}}))
    errs = loi(tmp_path, raw)
    assert any("thiếu lớp ['doi_tuong']" in e for e in errs), errs

