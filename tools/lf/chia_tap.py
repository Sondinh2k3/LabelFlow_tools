"""Suy tập của ảnh: theo thư mục (đường dẫn gốc lúc import), theo bảng CSV, theo tiền tố tên."""
import csv
import re
from pathlib import Path

HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
_TIEN_TO_WIN = ("\\\\?\\UNC\\", "\\\\?\\", "//?/UNC/", "//?/", "\\??\\")   # \\?\UNC\, \\?\, \??\


def tach_duong_dan(source):
    r"""Các phần của đường dẫn (tách bằng cả \ và /), bỏ tiền tố \\?\ của Windows."""
    s = str(source)
    for p in _TIEN_TO_WIN:
        if s.startswith(p):
            s = s[len(p):]
            break
    return [x for x in re.split(r"[\\/]+", s) if x]


def ten_file(source):
    parts = tach_duong_dan(source)
    return parts[-1] if parts else ""


def stem(source):
    """Tên ảnh gốc không đuôi: VID4_0611_00232.0.png -> VID4_0611_00232.0"""
    name = ten_file(source)
    return name.rsplit(".", 1)[0] if "." in name else name


def tap_tu_duong_dan(source, cac_tap):
    """Tập = thư mục cha GẦN NHẤT của ảnh có tên thuộc cac_tap (không phân biệt hoa/thường).
    Chỉ xét thư mục, không xét tên file. None nếu không xác định được."""
    by_lower = {t.lower(): t for t in cac_tap}
    for part in reversed(tach_duong_dan(source)[:-1]):
        if part.lower() in by_lower:
            return by_lower[part.lower()]
    return None


def la_anh_copy(source):
    """Ảnh nhập bằng "Copy into project": LabelFlow lưu media/<sha256>.<đuôi>, mất tên và thư mục gốc."""
    parts = tach_duong_dan(source)
    if not parts:
        return False
    return bool(HEX64.match(stem(source))) or (len(parts) >= 2 and parts[-2].lower() == "media"
                                               and bool(HEX64.match(parts[-1].split(".")[0])))


def nhom_tu_ten(ten, cach):
    """Nhóm (vd. video) suy từ tên ảnh: tach_cuoi = phần trước '_' cuối; 'regex:<re có (?P<nhom>…)>'."""
    if cach == "tach_cuoi":
        return ten.rsplit("_", 1)[0]
    m = re.search(cach[len("regex:"):], ten)
    return m.group("nhom") if m else None


def tap_theo_tien_to(ten, tien_to):
    """Tập mà quy ước tên gợi ý (chỉ để cảnh báo). None nếu không có quy ước."""
    if not tien_to:
        return None
    for p in sorted((k for k in tien_to if k != "_khac"), key=len, reverse=True):
        if ten.lower().startswith(p.lower()):
            return tien_to[p]
    return tien_to.get("_khac")


def doc_bang_csv(path, bang, cac_tap):
    """-> ({nhóm: dòng}, lỗi). Một nhóm có hai dòng khác tập = rò rỉ."""
    rows, loi = {}, []
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for c in (bang["cot_nhom"], bang["cot_tap"]):
            if c not in (reader.fieldnames or []):
                return {}, [f"{path}: thiếu cột '{c}' (có: {reader.fieldnames})"]
        for r in reader:
            nhom, tap = (r.get(bang["cot_nhom"]) or "").strip(), (r.get(bang["cot_tap"]) or "").strip()
            if not nhom:
                continue
            if tap and tap not in cac_tap:
                loi.append(f"{path}: nhóm {nhom} có tập '{tap}' không thuộc chia_tap.tap {cac_tap}")
            if nhom in rows and (rows[nhom].get(bang["cot_tap"]) or "").strip() != tap:
                loi.append(f"Rò rỉ: nhóm {nhom} nằm ở hai tập trong {path}: "
                           f"{rows[nhom][bang['cot_tap']].strip()} và {tap}")
            rows.setdefault(nhom, r)
    return rows, loi
