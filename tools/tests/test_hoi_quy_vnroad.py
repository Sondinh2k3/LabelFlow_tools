"""Hồi quy VNRoad (mục 4A): cùng đầu vào và --tap-theo-labelflow, masks/ road/ edge/ phải giống từng byte với
golden tạo bằng code trước refactor (commit bước 1); .lst giống từng dòng; qc_report giống về nội dung."""
import filecmp
import json
import shutil

import fixture_vnroad
from conftest import TESTS, TOOLS, chay
from lf.chung import doc_csv
from tao_golden import sha_cay

GOLDEN = TESTS / "golden" / "vnroad"
VNROAD = TOOLS / "du_an" / "vnroad" / "du_an.yaml"
CONVERT_ARGS = ["--cau-hinh", VNROAD, "--tap-theo-labelflow", "-j", "1"]

# cột qc_report cũ -> cột mới (lõi không còn tên riêng VNRoad: "long_duong" -> tên layer vùng "road")
COT = {"bo_qua_trong_long_duong": "bo_qua_trong_road",
       "vung_bo_qua_lon_nhat_xywh": "bo_qua_lon_nhat_trong_road_xywh",
       "mat_duong_trong_long_duong": "mat_duong_trong_road",
       "so_vung_long_duong": "so_vung_road"}
# chi_tiet của kiểm tra lõi đổi câu chữ ("Road Extent" -> "vùng road"); so riêng phần của plugin bên dưới
KHONG_SO = {"chi_tiet"}


def test_dau_vao_khong_doi(tmp_path):
    exports = fixture_vnroad.tao(tmp_path)
    assert sha_cay(exports) == (GOLDEN / "dau_vao.sha256").read_text(encoding="utf-8")


def chuyen(tmp_path):
    exports = fixture_vnroad.tao(tmp_path / "xuat")
    data = tmp_path / "data"
    r = chay("convert_labelflow.py", *exports, "--out", data, *CONVERT_ARGS)
    assert r.returncode == 0, r.stdout + r.stderr
    return exports, data


def test_giong_golden(tmp_path):
    _, data = chuyen(tmp_path)
    for name in sorted(p.name for p in (GOLDEN / "list").iterdir()):   # .lst: so theo dòng (CRLF/LF tuỳ hệ)
        new = (data / "list" / name).read_text(encoding="utf-8").splitlines()
        assert new == (GOLDEN / "list" / name).read_text(encoding="utf-8").splitlines(), name
    for sub in ("masks", "road", "edge"):
        names = sorted(p.name for p in (GOLDEN / sub).iterdir())
        assert sorted(p.name for p in (data / sub).iterdir()) == names, sub
        _, mismatch, errors = filecmp.cmpfiles(GOLDEN / sub, data / sub, names, shallow=False)
        assert not mismatch and not errors, (sub, mismatch, errors)

    r = chay("check_labels.py", data, "-j", "1")       # cấu hình lấy từ data/du_an.yaml
    assert r.returncode == 1, r.stdout + r.stderr       # golden có 2 ảnh chặn
    gold = {(x["anh"], x["tap"]): x for x in doc_csv(GOLDEN / "qc_report.csv")}
    new = {(x["anh"], x["tap"]): x for x in doc_csv(data / "qc_report.csv")}
    for key, g in gold.items():
        n = new[key]
        for col, val in g.items():
            if col not in KHONG_SO:
                assert n[COT.get(col, col)] == val, (key, col, n[COT.get(col, col)], val)
        if key[0].startswith("(thong ke)"):
            assert n["chi_tiet"] == g["chi_tiet"], key
        else:   # cảnh báo của plugin giữ nguyên câu chữ
            for part in g["chi_tiet"].split(" | "):
                if part.startswith(("lệch mép", "dải Khác")) or "hàng có khe" in part:
                    assert part in n["chi_tiet"], (key, part)


def test_dong_phien_ban(tmp_path):
    _, data = chuyen(tmp_path)
    assert (data / "du_an.yaml").is_file() and (data / "plugin.py").is_file()
    info = json.loads((data / "dataset_info.json").read_text(encoding="utf-8"))
    assert info["so_anh"] == {"train": 5, "val": 3, "test": 1}
    assert info["du_an"]["ma"] == "vnroad" and info["cach_chia_tap"] == "labelflow"
    log = doc_csv(data / "convert_log.csv")
    assert any(x["ket_qua"] == "bo" and "gán đôi" in x["chi_tiet"] for x in log)


def test_lop_11_gio_bi_bao_loi(tmp_path):
    """Ngoại lệ có chủ đích duy nhất: lớp ID 11 trong bản xuất giờ là lỗi (đã bỏ doi_id {11: 255})."""
    exports = fixture_vnroad.tao(tmp_path / "xuat")
    for ex in exports:
        p = ex / "classes.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["classes"].append({"id": "c-11", "namespace": "cityscapes", "stableKey": "bo_qua", "exportId": 11,
                             "displayName": "bo_qua", "color": "#000000", "isIgnore": False})
        p.write_text(json.dumps(d), encoding="utf-8")
    r = chay("convert_labelflow.py", *exports, "--out", tmp_path / "data", *CONVERT_ARGS)
    assert r.returncode != 0
    assert "lớp thừa ID 11" in r.stdout + r.stderr and "vat_tam_kiem_soat" in r.stdout + r.stderr
    assert not (tmp_path / "data").exists()
    shutil.rmtree(tmp_path / "xuat")
