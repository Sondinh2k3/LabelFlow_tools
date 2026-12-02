"""convert_labelflow.py với dự án mẫu (mục 4B.2-11, 15)."""
import json

import numpy as np
from PIL import Image

from conftest import MAU_YAML, anh_mau, ban_xuat_mau, cau_hinh_mau, chay
from lf.chung import doc_csv, sha256_file


def convert(exports, out, *args, cfg=MAU_YAML):
    return chay("convert_labelflow.py", *exports, "--out", out, "--cau-hinh", cfg, "-j", "1", *args)


def lst(out, tap):
    p = out / "list" / f"{tap}.lst"
    return [line.split()[0] for line in p.read_text(encoding="utf-8").splitlines()] if p.is_file() else []


def log(out):
    return doc_csv(out / "convert_log.csv")


def test_tap_theo_thu_muc_khong_tin_split(tmp_path):
    ex = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\val\v1.png", split="train", seed=1),
                                 anh_mau(r"E:\d\train\t1.png", split="val", seed=2),
                                 anh_mau(r"E:\d\Test\x1.png", split="train", seed=3)])
    out = tmp_path / "data"
    r = convert([ex], out, "--tap-theo-thu-muc")
    assert r.returncode == 0, r.stdout + r.stderr
    assert lst(out, "val") == ["images/v1.png"] and lst(out, "train") == ["images/t1.png"]
    assert lst(out, "test") == ["images/x1.png"]
    assert "chỉ dùng để đánh giá" in r.stdout


def test_khong_co_cach_chia_tap(tmp_path):
    cfg = cau_hinh_mau(tmp_path / "cfg", lambda raw: raw["chia_tap"].pop("cach"))
    ex = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\val\v1.png")])
    out = tmp_path / "data"
    r = convert([ex], out, cfg=cfg)
    assert r.returncode != 0 and "--tap-theo-thu-muc" in r.stderr
    assert not out.exists()


def test_chan_copy_into_project(tmp_path):
    h = "c" * 64
    ex = ban_xuat_mau(tmp_path, [anh_mau(f"media/{h}.png"), anh_mau(r"E:\d\train\ok.png", seed=2)])
    out = tmp_path / "data"
    r = convert([ex], out, "--tap-theo-thu-muc")
    assert r.returncode == 1
    assert lst(out, "train") == ["images/ok.png"]
    assert any(x["ket_qua"] == "chan" and "Copy into project" in x["chi_tiet"] for x in log(out))


def test_chan_anh_khong_xac_dinh_tap(tmp_path):
    ex = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\lo1\a.png")])
    out = tmp_path / "data"
    r = convert([ex], out, "--tap-theo-thu-muc")
    assert r.returncode == 1 and "không xác định được tập" in r.stdout


def test_cung_sha_hai_tap(tmp_path):
    a = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\train\a.png", seed=5)])
    b = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\val\b.png", seed=5)])      # cùng ảnh, khác tên, khác tập
    out = tmp_path / "data"
    r = convert([a, b], out, "--tap-theo-thu-muc")
    assert r.returncode != 0 and "Rò rỉ" in r.stderr
    assert not out.exists()


def test_cung_ten_khac_sha(tmp_path):
    a = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\train\a.png", seed=1)])
    b = ban_xuat_mau(tmp_path, [anh_mau(r"E:\khac\train\a.png", seed=2)])
    out = tmp_path / "data"
    r = convert([a, b], out, "--tap-theo-thu-muc")
    assert r.returncode != 0 and "Trùng tên khác ảnh" in r.stderr
    assert not out.exists()


def test_cung_ten_cung_sha_khac_tap(tmp_path):
    a = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\train\a.png", seed=1)])
    b = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d2\val\a.png", seed=1)])
    r = convert([a, b], tmp_path / "data", "--tap-theo-thu-muc")
    assert r.returncode != 0 and not (tmp_path / "data").exists()


def test_gan_doi_giu_ban_dau(tmp_path):
    first = anh_mau(r"E:\d\train\a.png", seed=1)
    second = anh_mau(r"E:\d\train\a.png", seed=1)
    second["masks"] = dict(second["masks"], cityscapes_semantic=np.full_like(first["masks"]["cityscapes_semantic"], 2))
    a = ban_xuat_mau(tmp_path, [first])
    b = ban_xuat_mau(tmp_path, [second])
    out = tmp_path / "data"
    r = convert([a, b], out, "--tap-theo-thu-muc")
    assert r.returncode == 0, r.stdout + r.stderr
    m = np.array(Image.open(out / "masks" / "a.png"))
    assert (m == first["masks"]["cityscapes_semantic"]).all()
    assert any(x["ket_qua"] == "bo" and "gán đôi" in x["chi_tiet"] for x in log(out))


def test_cung_sha_khac_ten_cung_tap_canh_bao(tmp_path):
    ex = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\train\a.png", seed=1), anh_mau(r"E:\d\train\b.png", seed=1)])
    out = tmp_path / "data"
    r = convert([ex], out, "--tap-theo-thu-muc")
    assert r.returncode == 0
    assert sorted(lst(out, "train")) == ["images/a.png", "images/b.png"]
    assert any(x["ket_qua"] == "canh_bao" and "khác tên" in x["chi_tiet"] for x in log(out))


def test_rgba_thanh_rgb(tmp_path):
    a = anh_mau(r"E:\d\train\rgba.png", kenh=4)
    a["anh"][0, 0, 3] = 10
    ex = ban_xuat_mau(tmp_path, [a, anh_mau(r"E:\d\train\rgb.png", seed=3)])
    out = tmp_path / "data"
    r = convert([ex], out, "--tap-theo-thu-muc")
    assert r.returncode == 0, r.stdout + r.stderr
    with Image.open(out / "images" / "rgba.png") as im:
        assert im.mode == "RGB" and im.size == (64, 48)
        assert (np.array(im) == a["anh"][..., :3]).all()
    row = next(x for x in log(out) if x["anh"] == "rgba")
    assert "RGBA -> RGB" in row["chi_tiet"] and "alpha" in row["chi_tiet"]
    files = {x["ten"]: x for x in doc_csv(out / "files.csv")}
    assert files["rgba"]["che_do_mau_goc"] == "RGBA" and files["rgb"]["che_do_mau_goc"] == "RGB"


def test_khong_tu_xoa(tmp_path):
    anh = [anh_mau(rf"E:\d\train\a{i:02d}.png", seed=i) for i in range(20)]
    a = ban_xuat_mau(tmp_path, anh[:19])
    b = ban_xuat_mau(tmp_path, anh[19:])
    out = tmp_path / "data"
    assert convert([a, b], out, "--tap-theo-thu-muc").returncode == 0
    r = convert([a, b], out, "--tap-theo-thu-muc")
    assert r.returncode != 0 and "đã có dữ liệu" in r.stderr
    # bỏ bản xuất a (19/20 ảnh) -> xoá 95% -> dừng, dữ liệu cũ còn nguyên
    r = convert([b], out, "--tap-theo-thu-muc", "--ghi-de")
    assert r.returncode != 0 and "xoá 19/20" in r.stderr
    assert len(list((out / "images").glob("*.png"))) == 20 and len(lst(out, "train")) == 20
    assert not (out / ".dang_ghi").exists()
    # bỏ 1/20 = 5% -> được phép, ghi log từng file bị xoá
    a2 = ban_xuat_mau(tmp_path, anh[1:19])
    r = convert([a2, b], out, "--tap-theo-thu-muc", "--ghi-de")
    assert r.returncode == 0, r.stdout + r.stderr
    xoa = [x for x in log(out) if x["ket_qua"] == "xoa"]
    assert {x["chi_tiet"].split(":")[0] for x in xoa} == {"images/a00.png", "masks/a00.png", "vung/a00.png"}
    assert not (out / "images" / "a00.png").exists()
    # --cho-xoa-nhieu
    r = convert([b], out, "--tap-theo-thu-muc", "--ghi-de", "--cho-xoa-nhieu")
    assert r.returncode == 0 and lst(out, "train") == ["images/a19.png"]


def test_lop_du_tru_bi_chan(tmp_path):
    cfg = cau_hinh_mau(tmp_path / "cfg", lambda raw: raw["bo_lop"]["chinh"].update(
        du_tru=[{"id": 3, "ma": "lop_sau", "mau": "#123456"}]))
    layers = [dict(l) for l in __import__("conftest").LAYERS_MAU]
    layers[0]["lop"] = layers[0]["lop"] + [(3, "lop_sau")]
    ex = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\train\a.png")], layers=layers)
    r = convert([ex], tmp_path / "data", cfg=cfg)
    assert r.returncode != 0 and "lớp thừa ID 3" in r.stderr and "du_tru" in r.stderr
    assert not (tmp_path / "data").exists()


def test_files_csv_dataset_info(tmp_path):
    ex = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\train\a.png", seed=1), anh_mau(r"E:\d\train\b.png", seed=2),
                                 anh_mau(r"E:\d\val\c.png", seed=3)])
    out = tmp_path / "data"
    assert convert([ex], out, "--tap-theo-thu-muc").returncode == 0
    rows = doc_csv(out / "files.csv")
    assert [x["ten"] for x in rows] == ["a", "b", "c"]
    for x in rows:
        assert x["sha256_images"] == sha256_file(out / "images" / f"{x['ten']}.png")
        assert x["sha256_masks"] == sha256_file(out / "masks" / f"{x['ten']}.png")
        assert x["sha256_vung"] == sha256_file(out / "vung" / f"{x['ten']}.png")
    info = json.loads((out / "dataset_info.json").read_text(encoding="utf-8"))
    assert info["so_anh"] == {"train": 2, "val": 1, "test": 0}
    assert info["cach_chia_tap"] == "thu_muc" and info["du_an"]["ma"] == "mau"
    assert info["thong_ke"]["masks"]["train"]["so_anh_co_lop"] == {"nen": 2, "doi_tuong": 2, "khac": 2}
    assert info["nguon"][0]["so_anh_dung"] == 3 and len(info["nguon"][0]["sha256_manifest"]) == 64
    assert (out / "du_an.yaml").is_file() and not (out / "plugin.py").exists()


def test_bang_csv(tmp_path):
    ex = ban_xuat_mau(tmp_path, [anh_mau(r"E:\b\VID1_001.png", seed=1), anh_mau(r"E:\b\VID2_001.png", seed=2)])
    csv_ok = tmp_path / "videos.csv"
    csv_ok.write_text("video_id,tap\nVID1,train\nVID2,val\n", encoding="utf-8")
    out = tmp_path / "data"
    r = convert([ex], out, "--videos", csv_ok)
    assert r.returncode == 0, r.stdout + r.stderr
    assert lst(out, "train") == ["images/VID1_001.png"] and lst(out, "val") == ["images/VID2_001.png"]
    csv_bad = tmp_path / "bad.csv"
    csv_bad.write_text("video_id,tap\nVID1,train\nVID2,val\nVID1,val\n", encoding="utf-8")
    r = convert([ex], tmp_path / "data2", "--bang-csv", csv_bad)
    assert r.returncode != 0 and "Rò rỉ: nhóm VID1" in r.stderr and not (tmp_path / "data2").exists()
    # ảnh cùng nội dung ở hai nhóm khác tập -> rò rỉ theo sha
    ex2 = ban_xuat_mau(tmp_path, [anh_mau(r"E:\b\VID1_002.png", seed=7), anh_mau(r"E:\b\VID2_002.png", seed=7)])
    r = convert([ex2], tmp_path / "data3", "--bang-csv", csv_ok)
    assert r.returncode != 0 and "Rò rỉ" in r.stderr


def test_tien_to(tmp_path):
    cfg = cau_hinh_mau(tmp_path / "cfg", lambda raw: raw["chia_tap"].update(
        tien_to={"val_": "val", "test_": "test", "_khac": "train"}))
    ex = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\train\val_001.png", seed=1),
                                 anh_mau(r"E:\d\val\val_002.png", seed=2)])
    out = tmp_path / "data"
    r = convert([ex], out, cfg=cfg)
    assert r.returncode == 0
    warn = [x for x in log(out) if x["ket_qua"] == "canh_bao"]
    assert [x["anh"] for x in warn] == ["val_001"]
    r = convert([ex], tmp_path / "data2", "--bo-kiem-tien-to", cfg=cfg)
    assert not [x for x in log(tmp_path / "data2") if x["ket_qua"] == "canh_bao"]


def test_lop_cu_bi_bao(tmp_path):
    r = chay("convert_labelflow.py", tmp_path, "--out", tmp_path / "o", "--lop", "tools/lop.yaml")
    assert r.returncode != 0 and "--cau-hinh" in r.stderr
