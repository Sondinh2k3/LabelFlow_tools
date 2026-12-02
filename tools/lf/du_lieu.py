"""Đọc thư mục dữ liệu đã chuyển (data_vX/, hợp đồng ở tools/README.md)."""
from pathlib import Path


def doc_lst(root):
    """-> {tap: [list cột của từng dòng]} từ list/*.lst."""
    out = {}
    for lst in sorted((Path(root) / "list").glob("*.lst")):
        out[lst.stem] = [line.split() for line in lst.read_text(encoding="utf-8").splitlines() if line.strip()]
    return out


def ten_tu_dong(cot):
    """Tên ảnh (không đuôi) từ cột images/<ten>.png."""
    name = Path(cot[0]).name
    return name.rsplit(".", 1)[0]
