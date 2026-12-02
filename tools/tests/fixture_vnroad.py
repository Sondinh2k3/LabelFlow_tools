"""Kịch bản bản xuất VNRoad cố định cho test hồi quy (mục 4A).

KHÔNG sửa file này sau khi đã tạo golden: tests/golden/vnroad/dau_vao.sha256 ghi sha của mọi file đầu vào
để phát hiện thay đổi ngoài ý muốn.
"""
import cv2
import numpy as np

from gia_lap import H, W, anh_ngau_nhien, tao_ban_xuat

MA = ["mat_duong", "via_he_le", "nha_tuong", "ket_cau_co_dinh", "xe_may_xe_dap", "o_to", "xe_tai_xe_buyt",
      "xe_tho_so", "nguoi", "dong_vat", "khac"]
LAYERS = [
    {"id": "candidate_objects", "kieu": "instance", "namespace": "candidate"},
    {"id": "cityscapes_semantic", "kieu": "semantic", "namespace": "cityscapes", "lop": list(enumerate(MA))},
    {"id": "road_extent", "kieu": "region"},
    {"id": "traffic_exclusion", "kieu": "region"},
]


def poly(points):
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [np.array(points, np.int32)], 1)
    return m


def canh(seed, kieu="thuong"):
    """Trả về (semantic, road_extent) 64x48 theo kiểu ca."""
    rng = np.random.default_rng(seed)
    d = int(rng.integers(-2, 3))
    pts = [(5 + d, 46), (58 + d, 46), (40, 12), (24, 12)]
    road = poly(pts)
    sem = np.full((H, W), 255, np.uint8)
    sem[:12] = 2                                   # nhà phía trên
    sem[12:, :] = 1                                # vỉa hè hai bên
    sem[road == 1] = 0                             # mặt đường trùng vùng
    sem[30:38, 3:14] = 5                           # ô tô đè cạnh trái
    sem[20:26, 30:34] = 4                          # xe máy trong lòng đường
    sem[12:14, :] = 255                            # khe chưa tô giữa nhà và đường
    if kieu == "lo_hong":                          # vùng quên tô lớn trong lòng đường
        sem[28:40, 22:42] = 255
    elif kieu == "dai_khac":                       # dải Khác mảnh dọc cạnh trái
        r = poly([(3 + d, 46), (8 + d, 46), (26, 12), (23, 12)])
        sem[(r == 1) & (sem != 5)] = 10
    elif kieu == "lech_mep":                       # vỉa hè lấn vào trong vùng 4-5 px
        inner = cv2.erode(road, np.ones((3, 3), np.uint8), iterations=5)
        sem[(road == 1) & (inner == 0) & (sem == 0)] = 1
    elif kieu == "hai_vung":                       # hai vùng Road Extent rời nhau
        road = poly([(4, 46), (20, 46), (16, 20), (10, 20)]) | poly([(40, 46), (60, 46), (54, 20), (46, 20)])
        sem[12:, :] = 1
        sem[road == 1] = 0
    elif kieu == "khong_mat_duong":
        sem[sem == 0] = 10
    elif kieu == "chua_to":
        sem[:] = 255
    elif kieu == "khe_mep":                        # khe 255 rộng 5 px giữa vỉa hè và mặt đường
        outer = cv2.dilate(road, np.ones((3, 3), np.uint8), iterations=5)
        sem[(outer == 1) & (road == 0) & (np.arange(W)[None, :] < 32)] = 255
    return sem, road


def tao(thu_muc):
    """Hai bản xuất VNRoad; bản 2 có một ảnh gán đôi (trùng tên, trùng sha)."""
    ca = [  # (tên, split, kiểu, trạng thái)
        ("VIDA_0611_00001.0", "train", "thuong", "approved"),
        ("VIDA_0611_00002.0", "train", "lo_hong", "approved"),
        ("VIDA_0611_00003.0", "train", "dai_khac", "approved"),
        ("VIDA_0611_00004.0", "train", "chua_to", "approved"),
        ("VIDA_0611_00005.0", "train", "thuong", "unlabeled"),
        ("VIDA_0611_00006.0", "train", "khe_mep", "approved"),
        ("VIDB_0611_00001.0", "val", "lech_mep", "approved"),
        ("VIDB_0611_00002.0", "val", "hai_vung", "approved"),
        ("VIDB_0611_00003.0", "val", "khong_mat_duong", "approved"),
        ("VIDC_0611_00001.0", "test", "thuong", "approved"),
    ]
    anh = []
    for i, (ten, split, kieu, status) in enumerate(ca):
        sem, road = canh(100 + i, kieu)
        anh.append({"source": f"E:\\vnroad\\batches\\lo1\\{ten}.png", "split": split, "status": status,
                    "anh": anh_ngau_nhien(i), "masks": {"cityscapes_semantic": sem, "road_extent": road,
                                                        "traffic_exclusion": np.zeros((H, W), np.uint8)}})
    a = tao_ban_xuat(thu_muc, LAYERS, anh, uid="aaaaaaaa-0000-4000-8000-000000000001")
    dup = dict(anh[0])
    sem2, road2 = canh(999, "lo_hong")                 # người thứ hai gán khác, phải bị bỏ (giữ bản đầu)
    dup["masks"] = {"cityscapes_semantic": sem2, "road_extent": road2,
                    "traffic_exclusion": np.zeros((H, W), np.uint8)}
    extra_sem, extra_road = canh(200, "thuong")
    extra = {"source": "E:\\vnroad\\batches\\lo2\\VIDA_0611_00010.0.png", "split": "train",
             "anh": anh_ngau_nhien(50), "masks": {"cityscapes_semantic": extra_sem, "road_extent": extra_road,
                                                  "traffic_exclusion": np.zeros((H, W), np.uint8)}}
    b = tao_ban_xuat(thu_muc, LAYERS, [dup, extra], uid="bbbbbbbb-0000-4000-8000-000000000002")
    return [a, b]
