"""Tiện ích chung cho test tools/ (pytest)."""
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
TOOLS = TESTS.parent
sys.path[:0] = [str(TESTS), str(TOOLS)]


def chay(script, *args, cwd=None):
    """Chạy một script trong tools/ như người dùng (tiến trình riêng). Trả về CompletedProcess."""
    path = Path(script) if Path(script).is_absolute() else TOOLS / script
    return subprocess.run([sys.executable, str(path), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=cwd)


@pytest.fixture
def run():
    return chay


# ---------- dự án mẫu (du_an/mau): 3 lớp + 1 vùng ----------
import numpy as np  # noqa: E402
import yaml  # noqa: E402

from gia_lap import H, W, anh_ngau_nhien, tao_ban_xuat  # noqa: E402

MAU_YAML = TOOLS / "du_an" / "mau" / "du_an.yaml"
LAYERS_MAU = [
    {"id": "cityscapes_semantic", "kieu": "semantic", "namespace": "cityscapes",
     "lop": [(0, "nen"), (1, "doi_tuong"), (2, "khac")]},
    {"id": "road_extent", "kieu": "region"},
]


def anh_mau(source, split="train", seed=0, kenh=3, **kw):
    """Một ảnh của dự án mẫu: nền + một đối tượng nằm trong vùng."""
    sem = np.zeros((H, W), np.uint8)
    sem[10 + seed % 5:30, 10:40] = 1
    sem[40:, :8] = 2
    vung = np.zeros((H, W), np.uint8)
    vung[5:35, 5:45] = 1
    return {"source": source, "split": split, "anh": anh_ngau_nhien(1000 + seed, kenh),
            "masks": {"cityscapes_semantic": sem, "road_extent": vung}, **kw}


def ban_xuat_mau(thu_muc, anh, uid=None, layers=None):
    return tao_ban_xuat(thu_muc, layers or LAYERS_MAU, anh, uid=uid)


def cau_hinh_mau(thu_muc, sua=None):
    """Ghi bản sao du_an/mau/du_an.yaml (đã sửa bởi hàm sua(raw)) vào thu_muc. Trả về đường dẫn."""
    raw = yaml.safe_load(MAU_YAML.read_text(encoding="utf-8"))
    if sua:
        sua(raw)
    thu_muc.mkdir(parents=True, exist_ok=True)
    p = thu_muc / "du_an.yaml"
    p.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return p
