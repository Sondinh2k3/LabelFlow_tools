"""Nhãn sơ bộ bằng Mask2Former chạy NGOÀI LabelFlow, ánh xạ về bộ lớp của dự án theo du_an.yaml
(nhan_so_bo.mask2former), ghi mỗi ảnh một PNG một kênh TRÙNG TÊN với ảnh. Nhập vào LabelFlow:
Import mask folder -> layer semantic -> ánh xạ giữ nguyên -> chế độ Replace.

Cách dùng (trên máy có GPU):
  pip install torch transformers pillow numpy pyyaml
  python prelabel_mask2former.py --cau-hinh <du_an.yaml> --tu-kiem            # kiểm bảng ánh xạ, không cần mô hình
  python prelabel_mask2former.py <thư mục ảnh> <thư mục ra> --cau-hinh <du_an.yaml> --xem-anh-xa
  python prelabel_mask2former.py <thư mục ảnh> <thư mục ra> --cau-hinh <du_an.yaml> [--model <id/thư mục>] [--fp16]
         [--de-quy] [--bo-qua-da-co]

Bảng ánh xạ: nhan_so_bo.mask2former.anh_xa = {ma lớp dự án | bo_qua: [tên lớp nguồn, viết thường; '*' cuối = tiền
tố]}; lớp nguồn không có trong bảng -> mac_dinh. Chạy --xem-anh-xa trước và đối chiếu từng lớp nguồn.
--de-quy: quét cả thư mục con (vd. images/train, images/val), đầu ra phẳng <tên>.png; dừng nếu trùng tên.
--bo-qua-da-co: bỏ ảnh đã có file ra (chạy tiếp khi bị ngắt).
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image

import lf  # noqa: F401
from lf import cau_hinh

DUOI = {".png", ".jpg", ".jpeg"}
# 66 lớp Mapillary Vistas v1.2, để tự kiểm tra bảng ánh xạ khi chưa có mô hình
VISTAS_12 = ["Bird", "Ground Animal", "Curb", "Fence", "Guard Rail", "Barrier", "Wall", "Bike Lane",
             "Crosswalk - Plain", "Curb Cut", "Parking", "Pedestrian Area", "Rail Track", "Road", "Service Lane",
             "Sidewalk", "Bridge", "Building", "Tunnel", "Person", "Bicyclist", "Motorcyclist", "Other Rider",
             "Lane Marking - Crosswalk", "Lane Marking - General", "Mountain", "Sand", "Sky", "Snow", "Terrain",
             "Vegetation", "Water", "Banner", "Bench", "Bike Rack", "Billboard", "Catch Basin", "CCTV Camera",
             "Fire Hydrant", "Junction Box", "Mailbox", "Manhole", "Phone Booth", "Pothole", "Street Light", "Pole",
             "Traffic Sign Frame", "Utility Pole", "Traffic Light", "Traffic Sign (Back)", "Traffic Sign (Front)",
             "Trash Can", "Bicycle", "Boat", "Bus", "Car", "Caravan", "Motorcycle", "On Rails", "Other Vehicle",
             "Trailer", "Truck", "Wheeled Slow", "Car Mount", "Ego Vehicle", "Unlabeled"]


def khop(key, pattern):
    return key == pattern or (pattern.endswith("*") and key.startswith(pattern[:-1]))


def project_id(name, bang):
    key = name.lower().strip().replace("_", " ")
    for target, names in bang["luat"]:
        if any(khop(key, n) for n in names):
            return target
    return bang["mac_dinh"]


def build_table(id2label, bang):
    table = np.full(256, bang["mac_dinh"], np.uint8)
    for i, name in id2label.items():
        table[int(i)] = project_id(name, bang)
    return table


def ten_dich(cfg, bang, t):
    if t == cfg.bo_qua:
        return "bo_qua"
    return cfg.bo_lop[bang["bo_lop"]].theo_id[t].ma


def show(id2label, table, cfg, bang):
    for i, name in sorted(id2label.items(), key=lambda kv: int(kv[0])):
        t = int(table[int(i)])
        print(f"{int(i):3d} {name:32s} -> {t:3d} {ten_dich(cfg, bang, t)}")


def self_test(cfg, bang):
    """Mỗi tên trong bảng ánh xạ khớp ít nhất một lớp Vistas v1.2; không lớp nào khớp hai đích khác nhau."""
    labels = dict(enumerate(VISTAS_12))
    table = build_table(labels, bang)
    show(labels, table, cfg, bang)
    keys = [n.lower() for n in VISTAS_12]
    loi = []
    for target, names in bang["luat"]:
        for n in names:
            if not any(khop(k, n) for k in keys):
                loi.append(f"'{n}' ({ten_dich(cfg, bang, target)}) không khớp lớp Vistas nào")
    for k in keys:
        dich = {t for t, names in bang["luat"] if any(khop(k, n) for n in names)}
        if len(dich) > 1:
            loi.append(f"'{k}' khớp nhiều đích {sorted(ten_dich(cfg, bang, t) for t in dich)}")
    print("TỰ KIỂM TRA:", "đạt" if not loi else "SAI\n  " + "\n  ".join(loi))
    return not loi


def liet_ke(thu_muc, de_quy):
    it = thu_muc.rglob("*") if de_quy else thu_muc.iterdir()
    files = sorted(p for p in it if p.is_file() and p.suffix.lower() in DUOI)
    seen, trung = {}, []
    for p in files:
        if p.stem in seen:
            trung.append(f"{p.stem}: {seen[p.stem]} và {p}")
        seen.setdefault(p.stem, p)
    if trung:
        raise SystemExit("Trùng tên ảnh (đầu ra phẳng <tên>.png, LabelFlow khớp mặt nạ theo tên):\n  "
                         + "\n  ".join(trung))
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", type=Path, nargs="?")
    ap.add_argument("out", type=Path, nargs="?")
    cau_hinh.them_tham_so(ap)
    ap.add_argument("--model", help="id Hugging Face hoặc thư mục có config.json + model.safetensors "
                                    "(mặc định: nhan_so_bo.mask2former.model)")
    ap.add_argument("--xem-anh-xa", action="store_true", help="in bảng ánh xạ theo config mô hình rồi thoát")
    ap.add_argument("--tu-kiem", action="store_true", help="kiểm tra bảng ánh xạ với 66 lớp Vistas v1.2, không cần mô hình")
    ap.add_argument("--fp16", action="store_true", help="suy luận nửa độ chính xác trên GPU")
    ap.add_argument("--de-quy", action="store_true", help="quét cả thư mục con, đầu ra phẳng <tên>.png")
    ap.add_argument("--bo-qua-da-co", action="store_true", help="bỏ ảnh đã có file ra (chạy tiếp khi bị ngắt)")
    args = ap.parse_args()
    cau_hinh.kiem_lop_cu(args)
    cfg = cau_hinh.tim(args.cau_hinh, du_lieu=[args.images] if args.images else None)
    bang = cfg.nhan_so_bo.get("mask2former")
    if bang is None:
        raise SystemExit(f"{cfg.duong_dan}: chưa có nhan_so_bo.mask2former (xem tools/du_an/mau/du_an.yaml)")
    if args.tu_kiem:
        raise SystemExit(0 if self_test(cfg, bang) else 1)
    if not args.images or not args.out:
        ap.error("cần <thư mục ảnh> <thư mục ra>")
    files = liet_ke(args.images, args.de_quy)
    model_id = args.model or bang["model"]

    import torch
    from transformers import AutoImageProcessor, Mask2FormerForUniversalSegmentation

    processor = AutoImageProcessor.from_pretrained(model_id)
    model = Mask2FormerForUniversalSegmentation.from_pretrained(model_id, use_safetensors=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if args.fp16 and device == "cuda" else torch.float32
    model.to(device, dtype=dtype).eval()
    table = build_table(model.config.id2label, bang)
    if args.xem_anh_xa:
        show(model.config.id2label, table, cfg, bang)
        return

    args.out.mkdir(parents=True, exist_ok=True)
    bo = 0
    for n, path in enumerate(files, 1):
        dst = args.out / f"{path.stem}.png"                                   # trùng tên ảnh
        if args.bo_qua_da_co and dst.is_file():
            bo += 1
            continue
        image = Image.open(path).convert("RGB")
        inputs = processor(images=image, return_tensors="pt").to(device)
        inputs["pixel_values"] = inputs["pixel_values"].to(dtype)
        with torch.no_grad():
            outputs = model(**inputs)
        seg = processor.post_process_semantic_segmentation(outputs, target_sizes=[image.size[::-1]])[0]
        mask = table[seg.cpu().numpy().astype(np.uint8)]
        tmp = dst.with_suffix(".tmp.png")
        Image.fromarray(mask, mode="L").save(tmp)
        tmp.replace(dst)                                                      # ngắt giữa chừng không để file dở
        print(f"[{n}/{len(files)}] {path.name}  lớp: {sorted(np.unique(mask).tolist())}")
    if bo:
        print(f"Bỏ qua {bo} ảnh đã có đầu ra (--bo-qua-da-co)")


if __name__ == "__main__":
    main()
