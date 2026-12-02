"""tap_tu_duong_dan, nhận diện Copy into project, tiền tố (mục 4B.1)."""
import pytest

from lf.chia_tap import la_anh_copy, nhom_tu_ten, stem, tap_theo_tien_to, tap_tu_duong_dan

TAP = ["train", "val", "test"]


@pytest.mark.parametrize("source, tap", [
    (r"E:\a\val\x.png", "val"),
    (r"\\?\E:\a\Train\x.png", "train"),
    ("a/b/test/c/x.png", "test"),
    ("x.png", None),
    ("train_dir/x.png", None),
    (r"E:\train\lo\val\x.png", "val"),
    (r"E:\a\b\train.png", None),                 # tên file không tính
    ("//?/E:/a/VAL/x.png", "val"),
])
def test_tap_tu_duong_dan(source, tap):
    assert tap_tu_duong_dan(source, TAP) == tap


def test_tap_tuy_y():
    taps = ["huan_luyen", "kiem_dinh"]
    assert tap_tu_duong_dan(r"D:\du_lieu\Kiem_Dinh\anh_01.png", taps) == "kiem_dinh"
    assert tap_tu_duong_dan(r"D:\du_lieu\val\anh_01.png", taps) is None


def test_copy_into_project():
    h = "ab" * 32
    assert la_anh_copy(f"media/{h}.png")
    assert la_anh_copy(rf"E:\p\.labelflow\media\{h}.jpg")
    assert not la_anh_copy(r"E:\a\train\VID_0001.png")


def test_stem_nhom_tien_to():
    assert stem(r"E:\a\VID4_0611_00232.0.png") == "VID4_0611_00232.0"
    assert nhom_tu_ten("VID4_0611_00232.0", "tach_cuoi") == "VID4_0611"
    assert nhom_tu_ten("cam3-17", r"regex:^(?P<nhom>cam\d+)-") == "cam3"
    tt = {"val_": "val", "test_": "test", "_khac": "train"}
    assert tap_theo_tien_to("val_00001", tt) == "val"
    assert tap_theo_tien_to("00001", tt) == "train"
    assert tap_theo_tien_to("x", {}) is None
