"""Hồi quy VNRoad (mục 4A): cùng đầu vào, masks/ road/ edge/ list/ phải giống từng byte với golden
tạo bằng code trước refactor; qc_report giống về nội dung."""
import csv
import filecmp
from pathlib import Path

import fixture_vnroad
from conftest import TESTS, chay
from tao_golden import sha_cay

GOLDEN = TESTS / "golden" / "vnroad"
CONVERT_ARGS = ["-j", "1"]
CHECK_ARGS = ["-j", "1"]


def doc_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def test_dau_vao_khong_doi(tmp_path):
    exports = fixture_vnroad.tao(tmp_path)
    assert sha_cay(exports) == (GOLDEN / "dau_vao.sha256").read_text(encoding="utf-8")


def test_giong_golden(tmp_path):
    exports = fixture_vnroad.tao(tmp_path / "xuat")
    data = tmp_path / "data"
    r = chay("convert_labelflow.py", *exports, "--out", data, *CONVERT_ARGS)
    assert r.returncode == 0, r.stdout + r.stderr
    for name in sorted(p.name for p in (GOLDEN / "list").iterdir()):   # .lst: so theo dòng (CRLF/LF tuỳ hệ)
        assert (data / "list" / name).read_text(encoding="utf-8").splitlines() ==             (GOLDEN / "list" / name).read_text(encoding="utf-8").splitlines(), name
    for sub in ("masks", "road", "edge"):
        names = sorted(p.name for p in (GOLDEN / sub).iterdir())
        assert sorted(p.name for p in (data / sub).iterdir()) == names, sub
        match, mismatch, errors = filecmp.cmpfiles(GOLDEN / sub, data / sub, names, shallow=False)
        assert not mismatch and not errors, (sub, mismatch, errors)
    chay("check_labels.py", data, *CHECK_ARGS)
    gold = {r["anh"]: r for r in doc_csv(GOLDEN / "qc_report.csv")}
    new = {r["anh"]: r for r in doc_csv(data / "qc_report.csv")}
    for name, g in gold.items():
        if name.startswith("(thong ke)"):
            assert new[name]["muc"] == g["muc"] and new[name]["chi_tiet"] == g["chi_tiet"], name
            continue
        n = new[name]
        for col, val in g.items():
            assert n[COT.get(col, col)] == val or col in BO_QUA_SO_SANH, (name, col, n.get(COT.get(col, col)), val)


# cột qc_report cũ -> cột mới (chỉ đổi tên); chi_tiet là câu chữ, so riêng ở test check_labels
COT = {}
BO_QUA_SO_SANH = set()
