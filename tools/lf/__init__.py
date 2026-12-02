"""Lõi tổng quát của tools/ (không chạy trực tiếp).

  chung     đọc ghi PNG, CSV, sha256, chạy song song
  cau_hinh  nạp và kiểm tra du_an.yaml, nạp plugin
  hinh_hoc  hàm hình học dùng chung (vùng liền, bám khung, cạnh trong)
  xuat      đọc bản xuất LabelFlow
  layer     xử lý theo kiểu layer (semantic, vung) — điểm mở rộng XU_LY_LAYER
  chia_tap  suy tập từ đường dẫn, bảng CSV, tiền tố tên
  kiem_tra  MauAnh, KetQua và các kiểm tra chung
  du_lieu   đọc thư mục dữ liệu đã chuyển (data_vX)
"""
import sys

for _stream in (sys.stdout, sys.stderr):  # console Windows mặc định cp1252, không in được tiếng Việt
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
