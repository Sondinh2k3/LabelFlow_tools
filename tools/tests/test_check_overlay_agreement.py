"""check_labels (4B.12), tổng quát hoá 2 layer semantic / 0 vùng (4B.17), plugin VNRoad (4B.18), overlay, agreement."""
import json
import shutil

import numpy as np
import yaml
from PIL import Image

import fixture_vnroad
from conftest import MAU_YAML, TOOLS, anh_mau, ban_xuat_mau, chay
from gia_lap import H, W, anh_ngau_nhien, tao_ban_xuat
from lf import cau_hinh
from lf.chung import doc_csv
from lf.kiem_tra import MauAnh, chay_kiem_tra

VNROAD = TOOLS / "du_an" / "vnroad" / "du_an.yaml"


def du_lieu_mau(tmp_path):
    ex = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\train\a.png", seed=1), anh_mau(r"E:\d\train\b.png", seed=2),
                                 anh_mau(r"E:\d\val\c.png", seed=3), anh_mau(r"E:\d\test\d.png", seed=4)])
    out = tmp_path / "data"
    r = chay("convert_labelflow.py", ex, "--out", out, "--cau-hinh", MAU_YAML, "-j", "1")
    assert r.returncode == 0, r.stdout + r.stderr
    return ex, out


def qc(data):
    r = chay("check_labels.py", data, "-j", "1")
    rows = {x["anh"]: x for x in doc_csv(data / "qc_report.csv")}
    return r, rows


def test_check_sach(tmp_path):
    _, data = du_lieu_mau(tmp_path)
    r, rows = qc(data)
    assert r.returncode == 0, r.stdout + r.stderr
    assert all(rows[f"{n}.png"]["muc"] in ("dat", "canh_bao") for n in "abcd")


def test_check_bat_loi(tmp_path):
    _, goc = du_lieu_mau(tmp_path)

    def ban_sao(ten):
        d = tmp_path / ten
        shutil.copytree(goc, d)
        return d

    d = ban_sao("rgba")                                     # ảnh 4 kênh
    Image.fromarray(anh_ngau_nhien(1, 4)).save(d / "images" / "a.png")
    r, rows = qc(d)
    assert r.returncode == 1 and "RGB 8-bit" in rows["a.png"]["chi_tiet"]

    d = ban_sao("hai_lst")                                  # một tên ở hai .lst
    (d / "list" / "val.lst").write_text((d / "list" / "val.lst").read_text() + "images/a.png masks/a.png vung/a.png\n")
    r, rows = qc(d)
    assert r.returncode == 1 and "hai file .lst" in rows["a.png"]["chi_tiet"]

    d = ban_sao("sha")                                      # sha lệch files.csv
    m = np.array(Image.open(d / "masks" / "b.png"))
    m[0, 0] = 2 if m[0, 0] != 2 else 0
    Image.fromarray(m).save(d / "masks" / "b.png")
    r, rows = qc(d)
    assert r.returncode == 1 and "sha256 không khớp files.csv: masks" in rows["b.png"]["chi_tiet"]

    d = ban_sao("test_trong_train")                         # ảnh test bị đưa vào train.lst
    (d / "list" / "test.lst").write_text("")
    (d / "list" / "train.lst").write_text((d / "list" / "train.lst").read_text()
                                          + "images/d.png masks/d.png vung/d.png\n")
    r, rows = qc(d)
    assert r.returncode == 1 and "tập chỉ đánh giá test" in rows["d.png"]["chi_tiet"]

    d = ban_sao("file_la")                                  # file không có trong .lst
    shutil.copyfile(d / "images" / "a.png", d / "images" / "z.png")
    r, rows = qc(d)
    assert r.returncode == 1 and "không có trong file .lst" in rows["z.png"]["chi_tiet"]


def test_overlay_va_agreement_mau(tmp_path):
    ex, data = du_lieu_mau(tmp_path)
    chay("check_labels.py", data, "-j", "1")
    r = chay("overlay.py", data, "--qc", data / "qc_report.csv", "-j", "1")
    assert r.returncode == 0, r.stderr
    assert len(list((data / "overlay").glob("*.jpg"))) == 4
    r = chay("agreement.py", ex, ex, "--cau-hinh", MAU_YAML)
    assert r.returncode == 0, r.stderr
    assert "masks: trùng 100.00%" in r.stdout and "vung: IoU 100.00%" in r.stdout


# ---------- 4B.17: dự án giả thứ hai, 2 layer semantic, 0 layer vùng ----------

HAI_SEM = {
    "phien_ban_schema": 1,
    "du_an": {"ma": "hai_sem", "ten": "Hai semantic", "phien_ban_nhan": 1},
    "plugin": False, "bo_qua": 255,
    "bo_lop": {
        "a": {"lop": [{"id": 0, "ma": "nen", "mau": "#000000"}, {"id": 1, "ma": "cay", "mau": "#00FF00"},
                      {"id": 2, "ma": "nuoc", "mau": "#0000FF"}]},
        "b": {"lop": [{"id": 0, "ma": "binh_thuong", "mau": "#808080"}, {"id": 1, "ma": "hu_hong", "mau": "#FF0000"}]},
    },
    "layer": [
        {"ten": "lop_phu", "kieu": "semantic", "labelflow": "sem_a", "bo_lop": "a", "chua_to": "bo_qua",
         "bat_buoc": True},
        {"ten": "tinh_trang", "kieu": "semantic", "labelflow": "sem_b", "bo_lop": "b", "chua_to": "binh_thuong",
         "bat_buoc": False},
    ],
    "chia_tap": {"tap": ["huan_luyen", "kiem_dinh"], "cach": "thu_muc", "tap_chi_danh_gia": ["kiem_dinh"]},
    "kiem_tra": [{"ten": "lop_bat_buoc", "layer": "lop_phu", "lop": ["nen"]},
                 {"ten": "ty_le_bo_qua", "layer": "tinh_trang", "nguong": 0.5},
                 {"ten": "so_anh_moi_lop", "layer": "tinh_trang", "lop": ["hu_hong"], "toi_thieu": 1}],
    "overlay": {"to_bo_qua_trong": None},
}
LAYERS_HAI = [
    {"id": "sem_a", "kieu": "semantic", "namespace": "ns_a", "lop": [(0, "nen"), (1, "cay"), (2, "nuoc")]},
    {"id": "sem_b", "kieu": "semantic", "namespace": "ns_b", "lop": [(0, "binh_thuong"), (1, "hu_hong")]},
]


def test_tong_quat_hai_semantic(tmp_path):
    cfg = tmp_path / "du_an_hai" / "du_an.yaml"
    cfg.parent.mkdir()
    cfg.write_text(yaml.safe_dump(HAI_SEM, allow_unicode=True), encoding="utf-8")
    anh = []
    for i, (tap, src) in enumerate([("huan_luyen", r"D:\x\Huan_Luyen\p1.png"), ("huan_luyen", r"D:\x\huan_luyen\p2.png"),
                                    ("kiem_dinh", r"D:\x\kiem_dinh\p3.png")]):
        a = np.zeros((H, W), np.uint8)
        a[:, 20:] = 1
        a[30:, :10] = 2
        b = np.full((H, W), 255, np.uint8)                   # chưa tô -> binh_thuong
        b[5:10, 5:10] = 1
        anh.append({"source": src, "split": "train", "anh": anh_ngau_nhien(i), "masks": {"sem_a": a, "sem_b": b}})
    ex1 = tao_ban_xuat(tmp_path, LAYERS_HAI, anh[:2])
    ex2 = tao_ban_xuat(tmp_path, LAYERS_HAI, anh[2:])
    data = tmp_path / "data"
    r = chay("convert_labelflow.py", ex1, ex2, "--out", data, "--cau-hinh", cfg, "-j", "1")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (data / "list" / "huan_luyen.lst").read_text().split() == [
        "images/p1.png", "lop_phu/p1.png", "tinh_trang/p1.png", "images/p2.png", "lop_phu/p2.png", "tinh_trang/p2.png"]
    t = np.array(Image.open(data / "tinh_trang" / "p3.png"))
    assert t[7, 7] == 1 and t[0, 0] == 0
    r = chay("check_labels.py", data, "-j", "1")
    assert r.returncode == 0, r.stdout + r.stderr
    r = chay("overlay.py", data, "-j", "1")
    assert r.returncode == 0, r.stderr
    r = chay("agreement.py", ex1, ex1, "--cau-hinh", cfg)
    assert r.returncode == 0 and "tinh_trang: trùng 100.00%" in r.stdout, r.stdout + r.stderr
    info = json.loads((data / "dataset_info.json").read_text(encoding="utf-8"))
    assert info["so_anh"] == {"huan_luyen": 2, "kiem_dinh": 1}
    assert set(info["thong_ke"]) == {"lop_phu", "tinh_trang"}


# ---------- 4B.18: plugin VNRoad ----------

def test_plugin_vnroad_khop_mep_va_edge(tmp_path):
    cfg = cau_hinh.nap(VNROAD)
    sem, road = fixture_vnroad.canh(106, "lech_mep")
    mau = MauAnh("x", "train", {"masks": sem, "road": road}, cfg)
    khop = next(m for m in cfg.kiem_tra if m.ten == "vnroad.khop_mep")
    kq = chay_kiem_tra(mau, khop)
    assert kq[0].muc == "canh_bao" and "lệch mép" in kq[0].chi_tiet
    edge = cfg.dau_ra_phu[0]
    e = edge.ham(mau, edge.tham_so)
    assert e.shape == sem.shape and set(np.unique(e)) <= {0, 1, 2, 3} and (e > 0).any()


def test_plugin_vnroad_overlay_va_test_events(tmp_path):
    exports = fixture_vnroad.tao(tmp_path / "xuat")
    data = tmp_path / "data"
    assert chay("convert_labelflow.py", *exports, "--out", data, "--cau-hinh", VNROAD, "--tap-theo-labelflow",
                "-j", "1").returncode == 0
    r = chay("overlay.py", data, "--anh", "VIDA_0611_00001.0.png", "-j", "1")
    assert r.returncode == 0 and (data / "overlay" / "VIDA_0611_00001.0.jpg").is_file(), r.stderr
    events = tmp_path / "test_events.csv"
    events.write_text("obj_id,ghi_chu\nOBJ_1,x\n", encoding="utf-8")
    r = chay(TOOLS / "du_an" / "vnroad" / "test_events.py", exports[0], events)
    assert r.returncode == 0, r.stderr
    assert "hop_bao" in events.read_text(encoding="utf-8-sig")
