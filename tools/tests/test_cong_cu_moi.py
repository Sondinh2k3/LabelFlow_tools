"""kiem_tra_trung_lap (4B.13), kiem_tra_anh (4B.14), tao_du_an."""
import hashlib

import numpy as np
from PIL import Image

from conftest import MAU_YAML, TOOLS, anh_mau, ban_xuat_mau, chay
from gia_lap import anh_ngau_nhien
from lf.chung import doc_csv

VNROAD = TOOLS / "du_an" / "vnroad" / "du_an.yaml"


def anh_tron(seed):
    """Ảnh có cấu trúc (gradient + hình) để dHash ổn định với nén lại."""
    y, x = np.mgrid[0:48, 0:64]
    rng = np.random.default_rng(seed)
    base = (x * rng.uniform(1, 4) + y * rng.uniform(-3, 3)) % 256
    img = np.stack([base, (base * 0.5 + seed * 40) % 256, 255 - base], -1).astype(np.uint8)
    return img


def cay(tmp_path, files):
    for rel, arr in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(arr).save(p)
    return tmp_path


def test_trung_lap_thu_muc_goc(tmp_path):
    a = anh_tron(1)
    goc = cay(tmp_path / "goc", {"train/a.png": a, "val/a_copy.png": a, "train/b.png": anh_ngau_nhien(5),
                                 "val/c.png": anh_ngau_nhien(6), "test/d.png": anh_tron(2)})
    Image.fromarray(a).save(goc / "test" / "a_jpg.jpg", quality=80)      # bản nén lại ở tập test
    r = chay("kiem_tra_trung_lap.py", goc, "--cau-hinh", MAU_YAML)
    assert r.returncode == 0, r.stderr
    rows = doc_csv(goc / "trung_lap.csv")
    pairs = {frozenset((x["anh_1"], x["anh_2"])) for x in rows}
    assert frozenset(("train/a.png", "val/a_copy.png")) in pairs
    assert frozenset(("test/a_jpg.jpg", "train/a.png")) in pairs
    assert not any("b.png" in p or "c.png" in p for pr in pairs for p in pr)   # ảnh ngẫu nhiên không bị báo
    assert chay("kiem_tra_trung_lap.py", goc, "--cau-hinh", MAU_YAML, "--chan").returncode == 1


def test_trung_lap_data(tmp_path):
    a = anh_tron(3)
    ex = ban_xuat_mau(tmp_path, [anh_mau(r"E:\d\train\x.png", seed=1) | {"anh": a},
                                 anh_mau(r"E:\d\val\y.png", seed=2) | {"anh": np.minimum(a, 254) + 1},   # sáng hơn 1 mức
                                 anh_mau(r"E:\d\val\z.png", seed=3)])
    data = tmp_path / "data"
    assert chay("convert_labelflow.py", ex, "--out", data, "--cau-hinh", MAU_YAML, "-j", "1").returncode == 0
    r = chay("kiem_tra_trung_lap.py", data)
    assert r.returncode == 0
    rows = doc_csv(data / "trung_lap.csv")
    assert [(x["anh_1"], x["anh_2"]) for x in rows] == [("images/x.png", "images/y.png")]


def test_kiem_tra_anh_va_sua(tmp_path):
    goc = cay(tmp_path / "goc", {"train/a.png": anh_ngau_nhien(1), "val/a.png": anh_ngau_nhien(2),
                                 "train/B.PNG": anh_ngau_nhien(3), "val/rgba.png": anh_ngau_nhien(4, 4),
                                 "khac/x.png": anh_ngau_nhien(5), "test/t.png": anh_ngau_nhien(6)})
    (goc / "train" / "ghi_chu.txt").write_text("x", encoding="utf-8")
    (goc / "val" / "hong.png").write_bytes(b"not a png")
    truoc = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in goc.rglob("*") if p.is_file()}
    r = chay("kiem_tra_anh.py", goc, "--cau-hinh", MAU_YAML, "--bao-cao", tmp_path / "bc.csv")
    assert r.returncode == 1
    bc = doc_csv(tmp_path / "bc.csv")

    def co(muc, file, chu):
        return any(x["muc"] == muc and x["file"] == file and chu in x["chi_tiet"] for x in bc)
    assert co("chan", "train/a.png", "trùng") or co("chan", "val/a.png", "trùng")
    assert co("canh_bao", "train/B.PNG", "đuôi viết hoa")
    assert co("canh_bao", "val/rgba.png", "RGBA")
    assert co("chan", "khac/x.png", "không nằm trong thư mục tập")
    assert co("chan", "val/hong.png", "ảnh hỏng")
    assert "Nhắc" in r.stdout

    moi = tmp_path / "moi"
    r = chay("kiem_tra_anh.py", goc, "--cau-hinh", MAU_YAML, "--sua", "--ra", moi)
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in goc.rglob("*") if p.is_file()} == truoc
    assert "B.png" in [p.name for p in (moi / "train").iterdir()]      # tên thật (Windows không phân biệt hoa)
    with Image.open(moi / "val" / "rgba.png") as im:
        assert im.mode == "RGB" and im.size == (64, 48)
    assert (moi / "train" / "ghi_chu.txt").read_text(encoding="utf-8") == "x"
    r = chay("kiem_tra_anh.py", goc, "--cau-hinh", MAU_YAML, "--sua", "--ra", goc / "con")
    assert r.returncode != 0 and "ngoài thư mục gốc" in r.stderr


def test_tao_du_an(tmp_path):
    dst = tmp_path / "thu_nghiem"
    r = chay("tao_du_an.py", "moi", "thu_nghiem", "--ra", dst)
    assert r.returncode == 0, r.stderr
    assert "ma: thu_nghiem" in (dst / "du_an.yaml").read_text(encoding="utf-8")
    assert chay("tao_du_an.py", "moi", "thu_nghiem", "--ra", dst).returncode != 0      # không ghi đè
    r = chay("tao_du_an.py", "kiem", dst / "du_an.yaml")
    assert r.returncode == 0 and "hợp lệ" in r.stdout
    (dst / "du_an.yaml").write_text((dst / "du_an.yaml").read_text(encoding="utf-8").replace("#804080", "xanh"),
                                    encoding="utf-8")
    r = chay("tao_du_an.py", "kiem", dst / "du_an.yaml")
    assert r.returncode == 1 and "#RRGGBB" in r.stderr


def test_tao_du_an_labelflow_vnroad():
    r = chay("tao_du_an.py", "labelflow", VNROAD)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.strip().splitlines()
    assert lines == ["mat_duong #804080", "via_he_le #F423E8", "nha_tuong #464646", "ket_cau_co_dinh #FAAA1E",
                     "xe_may_xe_dap #0000E6", "o_to #00008E", "xe_tai_xe_buyt #003C64", "xe_tho_so #770B20",
                     "nguoi #DC143C", "dong_vat #00C8C8", "khac #FFFF00"]
    assert "road_extent" in r.stderr and "cityscapes_semantic" in r.stderr


def test_chia_lo(tmp_path):
    files = {f"{'train' if i < 8 else 'val'}/{i:05d}.png": anh_ngau_nhien(i) for i in range(10)}
    goc = cay(tmp_path / "images", files)
    ra = tmp_path / "batches"
    r = chay("chia_lo.py", goc, "--lo", "lo01", "--nguoi", "an", "binh", "--ra", ra, "--gan-doi", "0.2",
             "--so-anh", "6", "--cau-hinh", MAU_YAML)
    assert r.returncode == 0, r.stderr
    log = doc_csv(ra / "giao_viec.csv")
    assert len({x["ten"] for x in log}) == 6 and sum(x["gan_doi"] == "1" for x in log) == 1
    for x in log:
        assert (ra / f"lo01_{x['nguoi']}" / x["tap"] / f"{x['ten']}.png").is_file()
    doi = next(x["ten"] for x in log if x["gan_doi"] == "1")
    assert {x["nguoi"] for x in log if x["ten"] == doi} == {"an", "binh"}
    r = chay("chia_lo.py", goc, "--lo", "lo02", "--nguoi", "an", "--ra", ra, "--cau-hinh", MAU_YAML)
    log2 = [x for x in doc_csv(ra / "giao_viec.csv") if x["lo"] == "lo02"]
    assert len(log2) == 4 and not ({x["ten"] for x in log2} & {x["ten"] for x in log})   # không giao lại
    assert chay("chia_lo.py", goc, "--lo", "lo02", "--nguoi", "an", "--ra", ra,
                "--cau-hinh", MAU_YAML).returncode != 0
