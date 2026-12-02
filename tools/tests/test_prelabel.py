"""prelabel_mask2former.py: bảng ánh xạ đọc từ du_an.yaml (không cần mô hình)."""
import sys

from conftest import TOOLS, chay
from lf import cau_hinh

sys.path.insert(0, str(TOOLS))
import prelabel_mask2former as pm  # noqa: E402

VNROAD = TOOLS / "du_an" / "vnroad" / "du_an.yaml"


def test_bang_vnroad_giong_ban_cu():
    """Các ca của --tu-kiem bản cũ (RULES viết trong code) vẫn đúng với bảng trong du_an.yaml."""
    cfg = cau_hinh.nap(VNROAD)
    table = pm.build_table(dict(enumerate(pm.VISTAS_12)), cfg.nhan_so_bo["mask2former"])
    expect = {"Road": 0, "Lane Marking - General": 0, "Lane Marking - Crosswalk": 0, "Curb": 1, "Terrain": 1,
              "Building": 2, "Barrier": 3, "Motorcyclist": 4, "Car": 5, "Bus": 6, "Wheeled Slow": 7,
              "Person": 8, "Bird": 9, "Sky": 10, "Pole": 10, "Ego Vehicle": 255, "Car Mount": 255}
    assert {n: int(table[pm.VISTAS_12.index(n)]) for n in expect} == expect


def test_tu_kiem():
    r = chay("prelabel_mask2former.py", "--cau-hinh", VNROAD, "--tu-kiem")
    assert r.returncode == 0 and "TỰ KIỂM TRA: đạt" in r.stdout, r.stdout + r.stderr


def test_de_quy_trung_ten(tmp_path):
    for d in ("train", "val"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "a.png").write_bytes(b"")
    try:
        pm.liet_ke(tmp_path, de_quy=True)
        assert False
    except SystemExit as e:
        assert "Trùng tên" in str(e)
    assert pm.liet_ke(tmp_path, de_quy=False) == []
