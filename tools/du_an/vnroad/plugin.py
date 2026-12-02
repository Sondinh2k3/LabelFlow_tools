"""Plugin VNRoad: kiểm tra mép đường, dải Khác và đầu ra phụ edge/ (thuật toán giữ nguyên từ lf_common.py cũ).

Gọi trong du_an.yaml: vnroad.khop_mep, vnroad.khe_mep, vnroad.dai_khac (kiem_tra), vnroad.edge (dau_ra_phu).
Mọi hàm nhận (mau: MauAnh, tham_so: dict). Tham số layer/vung bỏ trống = layer semantic/vùng đầu tiên.
"""
import cv2
import numpy as np

from lf.hinh_hoc import bbox, dilate, inner_edge, longest_run, region_boundary, row_extent, run_lengths
from lf.kiem_tra import BAT_BUOC, KetQua

# Giá trị trong edge/: 0 không phải cạnh; 1 cạnh nhìn thấy (phía trong là Mặt đường);
# 2 cạnh bị che (phía trong là xe, người, động vật, Khác); 3 cạnh không xác định
# (phía trong là Vỉa hè, Nhà, Kết cấu hoặc Bỏ qua: thường là đa giác lệch mép).
EDGE_NHIN_THAY, EDGE_BI_CHE, EDGE_KHONG_RO = 1, 2, 3
MAU_EDGE = {EDGE_NHIN_THAY: (0, 230, 255), EDGE_BI_CHE: (255, 230, 0), EDGE_KHONG_RO: (255, 40, 40)}

polygon_boundary = region_boundary   # tên cũ


def _ids(cfg, layer):
    bl = cfg.layer_theo_ten[layer].bo_lop
    return bl.id("mat_duong"), bl.id("via_he_le"), bl.id("nha_tuong"), bl.id("khac")


def _sem_poly(mau, ts):
    layer = ts.get("layer") or next(ly.ten for ly in mau.cau_hinh.layer if ly.kieu == "semantic")
    vung = ts.get("vung") or next(ly.ten for ly in mau.cau_hinh.layer if ly.kieu == "vung")
    return layer, mau.layer[layer], mau.layer[vung] == 1


# ---------- thuật toán ----------

def edge_map(sem, poly, occluders, radius=4, mat_duong=0):
    """edge/: phân loại từng pixel cạnh đa giác theo cái nhìn thấy ngay phía trong (bán kính radius)."""
    out = np.zeros(sem.shape, np.uint8)
    box = bbox(poly, radius + 2, sem.shape)
    if box is None:
        return out
    s, p = sem[box], poly[box]
    boundary = polygon_boundary(poly)[box]
    road_near = dilate((s == mat_duong) & p, radius)
    occ_near = dilate(np.isin(s, occluders) & p, radius)
    o = out[box]
    o[boundary & road_near] = EDGE_NHIN_THAY
    o[boundary & ~road_near & occ_near] = EDGE_BI_CHE
    o[boundary & ~road_near & ~occ_near] = EDGE_KHONG_RO
    return out


def edge_mismatch(sem, poly, tol, ignore=255, max_seam=3, wide_seam=80, mat_duong=0, via_he=1, nha=2):
    """Khớp mép (Hướng dẫn v3 §6.2). Trên mỗi hàng của Road Extent, tìm biên nhìn thấy
    Vỉa hè/Nhà -> Mặt đường ở nửa trái (Mặt đường -> Vỉa hè/Nhà ở nửa phải): hai lớp kề nhau hoặc
    cách nhau khe chưa tô (255) <= max_seam px. Đo khoảng cách VUÔNG GÓC (distance transform) từ biên đó
    tới cạnh Road Extent (đo theo hàng ngang phóng đại nhiều lần ở cạnh xiên thoải). Một hàng có nhiều
    biên (miệng ngõ...) thì lấy biên gần cạnh cùng bên nhất. Bỏ phía mà vùng chạm khung ảnh.
    Hàng có khe 255 rộng hơn (<= wide_seam px) không đo được mép: đếm riêng là "mép có khe".
    Tính cho mọi hàng cùng lúc (không lặp theo hàng). Trả về dict: checked, bad, median, seam_rows, rows."""
    rows, left, right = row_extent(poly)
    result = {"checked": 0, "bad": 0, "median": 0.0, "seam_rows": 0, "rows": int(rows.size)}
    if rows.size == 0:
        return result
    W = sem.shape[1]
    sub = sem[rows].ravel()
    idx = np.flatnonzero(sub != ignore)                    # pixel có nhãn, theo thứ tự hàng rồi cột
    vals, r = sub[idx], idx // W
    # chỉ giữ cặp pixel có nhãn liên tiếp, cùng hàng, KHÁC lớp (biên chỉ có ở đó) -> mảng nhỏ
    pair = np.flatnonzero((vals[1:] != vals[:-1]) & (r[1:] == r[:-1]))
    rr, c0, c1 = r[pair], idx[pair] - r[pair] * W, idx[pair + 1] - r[pair] * W
    a, b = vals[pair], vals[pair + 1]
    gap = c1 - c0 - 1                                      # số pixel 255 giữa hai pixel đó
    mid = (c0 + c1 + 1) / 2                                # vị trí biên = giữa khe
    middle = (left[rr] + right[rr]) / 2
    side_a, side_b = (a == via_he) | (a == nha), (b == via_he) | (b == nha)
    to_edge = cv2.distanceTransform((~inner_edge(poly)).astype(np.uint8), cv2.DIST_L2, 5)
    dists, seam = [], 0
    for trans, target in ((side_a & (b == mat_duong) & (mid < middle) & (left[rr] > 1), left[rr]),
                          ((a == mat_duong) & side_b & (mid >= middle) & (right[rr] < W - 2), right[rr])):
        narrow = trans & (gap <= max_seam)
        xs = np.clip(np.rint(mid[narrow]).astype(int), 0, W - 1)
        ys = rr[narrow]
        order = np.lexsort((np.abs(xs - target[narrow]), ys))   # theo hàng, rồi biên gần cạnh nhất
        pick = order[np.unique(ys[order], return_index=True)[1]]
        dists.append(to_edge[rows[ys[pick]], xs[pick]].astype(np.float64))
        seam += np.setdiff1d(rr[trans & (gap <= wide_seam)], ys).size
    d = np.concatenate(dists)
    result.update(checked=int(d.size), bad=int((d > tol).sum()),
                  median=float(np.median(d)) if d.size else 0.0, seam_rows=int(seam))
    return result


def khac_strip(sem, poly, max_width_share, khac=10):
    """Dải Khác mảnh sát cạnh Road Extent, chạy dài theo mép (dấu hiệu gán nhầm lề, rãnh thành Khác).
    Một hàng "có dải" khi pixel Khác đầu tiên trong cửa sổ ±3 px quanh cạnh thuộc đoạn Khác ngang
    không rộng quá max_width_share bề rộng vùng trên hàng đó (tối thiểu 2 px).
    Trả về (số hàng liên tiếp dài nhất có dải, số hàng của vùng đường, hàng bắt đầu, bên)."""
    rows, left, right = row_extent(poly)
    if rows.size == 0:
        return 0, 0, None, None
    W = sem.shape[1]
    is_khac = sem == khac
    runs = run_lengths(is_khac)
    limit = np.maximum(2, (max_width_share * (right - left + 1)).astype(int))
    offsets = np.arange(-3, 4)
    best = (0, None, None)
    for side, edge in (("trai", left), ("phai", right)):
        xs = edge[:, None] + offsets
        valid = (xs >= 0) & (xs < W)
        xs = np.clip(xs, 0, W - 1)
        hit_win = is_khac[rows[:, None], xs] & valid
        x0 = xs[np.arange(rows.size), np.argmax(hit_win, axis=1)]
        hit = hit_win.any(axis=1) & (runs[rows, x0] <= limit)
        run, start = longest_run(hit.tolist())
        if run > best[0]:
            best = (run, int(rows[start]), side)
    return best[0], int(rows.size), best[1], best[2]


# ---------- kiểm tra (check_labels.py) ----------

def _mismatch(mau, ts, tol):
    layer, sem, poly = _sem_poly(mau, ts)
    cache = mau.__dict__.setdefault("_vnroad", {})
    key = (layer, ts.get("vung"), tol)
    if key not in cache:
        md, vh, nha, _ = _ids(mau.cau_hinh, layer)
        cache[key] = edge_mismatch(sem, poly, tol, mau.cau_hinh.bo_qua, mat_duong=md, via_he=vh, nha=nha)
    return cache[key]


def khop_mep(mau, ts):
    m = _mismatch(mau, ts, ts["lech_px"])
    if not m["checked"]:
        return [KetQua("thong_ke", "khop_mep", "", {"lech_mep_ty_le_hang": "khong_co_mep"})]
    ratio = m["bad"] / m["checked"]
    cot = {"lech_mep_ty_le_hang": f"{ratio:.4f}", "lech_mep_trung_vi_px": f"{m['median']:.1f}"}
    if ratio > ts["ty_le_hang"]:
        return [KetQua(ts["muc"], "khop_mep", f"lệch mép > {ts['lech_px']} px ở {ratio:.0%} số hàng có mép nhìn "
                       f"thấy ({m['checked']} lượt đo, trung vị {m['median']:.0f} px)", cot)]
    return [KetQua("thong_ke", "khop_mep", "", cot)]


def khe_mep(mau, ts):
    m = _mismatch(mau, ts, 3)
    cot = {"mep_co_khe_hang": m["seam_rows"]}
    if m["seam_rows"] > ts["ty_le_hang"] * m["rows"]:
        return [KetQua(ts["muc"], "khe_mep", f"{m['seam_rows']} hàng có khe chưa tô (255) giữa Mặt đường và "
                       "Vỉa hè/Nhà: không đo được khớp mép, tô kín khe", cot)]
    return [KetQua("thong_ke", "khe_mep", "", cot)]


def dai_khac(mau, ts):
    layer, sem, poly = _sem_poly(mau, ts)
    run, height, start, side = khac_strip(sem, poly, ts["be_rong"], khac=_ids(mau.cau_hinh, layer)[3])
    cot = {"dai_khac_ty_le_chieu_cao": f"{run / height:.4f}" if height else ""}
    if height and run / height > ts["chieu_dai"]:
        return [KetQua(ts["muc"], "dai_khac", f"dải Khác mảnh dọc mép {side} dài {run / height:.0%} chiều cao "
                       f"đường từ hàng {start} (lề, rãnh gán nhầm Khác?)", cot)]
    return [KetQua("thong_ke", "dai_khac", "", cot)]


# ---------- đầu ra phụ (convert_labelflow.py) ----------

def edge(mau, ts):
    layer, sem, poly = _sem_poly(mau, ts)
    return edge_map(sem, poly, ts["lop_che"], ts["ban_kinh"], mat_duong=_ids(mau.cau_hinh, layer)[0])


def ghi_chu_edge(arr):
    """Ghi chú cho convert_log.csv."""
    n = int((arr > 0).sum())
    return f"cạnh bị che {(arr == EDGE_BI_CHE).sum() / n:.0%}" if n else ""


def ve_edge(rgb, arr):
    """overlay.py: vẽ edge/ lên ảnh; trả về (ảnh, chú giải [(màu, nhãn)])."""
    out = rgb.copy()
    for value, color in MAU_EDGE.items():
        out[dilate(arr == value, 2)] = color
    return out, [(MAU_EDGE[1], "cạnh thấy"), (MAU_EDGE[2], "cạnh bị che"), (MAU_EDGE[3], "cạnh không rõ")]


_VUNG = {"layer": ("layer_semantic", None), "vung": ("layer_vung", None)}
KIEM_TRA = {"khop_mep": khop_mep, "khe_mep": khe_mep, "dai_khac": dai_khac}
DAU_RA_PHU = {"edge": edge}
THAM_SO = {
    "khop_mep": {**_VUNG, "lech_px": ("so", 3), "ty_le_hang": ("so", 0.10)},
    "khe_mep": {**_VUNG, "ty_le_hang": ("so", 0.10)},
    "dai_khac": {**_VUNG, "chieu_dai": ("so", 0.3333), "be_rong": ("so", 0.05)},
    "edge": {**_VUNG, "ban_kinh": ("so_nguyen", 4), "lop_che": ("ds_lop", BAT_BUOC)},
}
