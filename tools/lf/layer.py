"""Xử lý từng kiểu layer — điểm mở rộng của lõi (tools/README.md, mục "Mở rộng").

XU_LY_LAYER = {kieu: bộ xử lý}. Mỗi bộ xử lý có:
  KHOA                         khoá hợp lệ của mục layer[] trong du_an.yaml
  kiem_cau_hinh(ly, cfg, loi)  kiểm tra/giải mục layer (đổi ma -> id), ghi lỗi vào loi
  chuan_bi(ly, classes, cfg)   chuẩn bị theo từng bản xuất (vd. bảng LUT) -> (ctx, lỗi)
  doc(root, img, ly)           đọc nhãn thô của một ảnh từ bản xuất LabelFlow (None nếu thiếu)
  rong(tho)                    nhãn thô "chưa gán" (dùng cho bat_buoc)
  chuyen(tho, ctx, ly, cfg)    -> (mảng đầu ra, ghi chú, lỗi)
  gia_tri_hop_le(ly, cfg)      tập giá trị được phép trong đầu ra (check_labels)
  ghi(out, ly, ten, arr)       ghi đầu ra -> đường dẫn tương đối (cột trong .lst)
Thêm kieu mới (vd. doi_tuong: YOLO/COCO -> labels/<ten>.txt) = thêm một lớp ở đây và một mục trong
XU_LY_LAYER; luồng chia tập, chống rò rỉ, đóng phiên bản không đổi.
"""
from pathlib import Path

import numpy as np

from . import chung, hinh_hoc


def _layer_json(classes_json, ly):
    return next((l for l in classes_json.get("layers", []) if l.get("id") == ly.labelflow), None)


class XuLyLayer:
    KHOA = {"ten", "kieu", "labelflow", "bat_buoc"}
    duoi = ".png"

    def doc(self, root, img, ly):
        arr = chung.read_png(Path(root) / "masks" / ly.labelflow / img["split"] / f"{img['id']}.png")
        return arr

    def duong_dan(self, ly, ten):
        return f"{ly.ten}/{ten}{self.duoi}"

    def ghi(self, out, ly, ten, arr):
        rel = self.duong_dan(ly, ten)
        chung.write_png(Path(out) / rel, arr)
        return rel

    def doc_dau_ra(self, root, ly, ten):
        return chung.read_png(Path(root) / self.duong_dan(ly, ten))


class XuLySemantic(XuLyLayer):
    """Nhãn ngữ nghĩa: mỗi pixel một ID lớp của bo_lop, hoặc bo_qua."""
    KHOA = XuLyLayer.KHOA | {"bo_lop", "chua_to", "doi_id"}

    def kiem_cau_hinh(self, ly, cfg, loi):
        noi = f"layer '{ly.ten}'"
        ly.bo_lop = cfg.bo_lop.get(ly.raw.get("bo_lop"))
        ly.chua_to, ly.doi_id = cfg.bo_qua, {}
        if ly.bo_lop is None:
            loi.append(f"{noi}: bo_lop '{ly.raw.get('bo_lop')}' không tồn tại (có: {sorted(cfg.bo_lop)})")
            return
        ly.chua_to = cfg.giai_gia_tri(ly.raw.get("chua_to", "bo_qua"), ly.bo_lop, loi, f"{noi}.chua_to")
        doi = ly.raw.get("doi_id") or {}
        if not isinstance(doi, dict):
            loi.append(f"{noi}.doi_id phải là bảng exportId -> ma lớp | bo_qua")
            doi = {}
        for k, v in doi.items():
            if not isinstance(k, int) or not 0 <= k <= 255:
                loi.append(f"{noi}.doi_id: khoá {k!r} phải là số 0-255")
                continue
            ly.doi_id[k] = cfg.giai_gia_tri(v, ly.bo_lop, loi, f"{noi}.doi_id[{k}]")

    def chuan_bi(self, ly, classes_json, cfg):
        """Bảng 256 phần tử: ID xuất của LabelFlow -> ID dự án (-1 = giá trị lạ). Đối chiếu stableKey với ma."""
        info = _layer_json(classes_json, ly)
        if info is None:
            return None, [f"classes.json không có layer '{ly.labelflow}' (layer '{ly.ten}')"]
        ns = info.get("namespace")
        names = {c.id: c.ma for c in ly.bo_lop.lop}
        reserve = {c.id: c.ma for c in ly.bo_lop.du_tru}
        lut = np.full(256, -1, np.int16)
        errors, seen = [], set()
        for c in classes_json.get("classes", []):
            if c.get("namespace") != ns:
                continue
            eid = c["exportId"]
            if c.get("isIgnore"):
                lut[eid] = cfg.bo_qua
            elif eid in names:
                if c["stableKey"] != names[eid]:
                    errors.append(f"ID {eid} là '{c['stableKey']}', cần '{names[eid]}'")
                lut[eid] = eid
                seen.add(eid)
            elif eid in ly.doi_id:
                lut[eid] = ly.doi_id[eid]
            elif eid in reserve:
                errors.append(f"lớp thừa ID {eid} '{c['stableKey']}': ID này là lớp dự trữ '{reserve[eid]}' "
                              "(du_tru), chưa được dùng. Xoá lớp trong app hoặc chuyển nó vào bo_lop.lop")
            else:
                errors.append(f"lớp thừa ID {eid} '{c['stableKey']}' (thêm vào layer.doi_id hoặc xoá trong app)")
        missing = sorted(set(names) - seen)
        if missing:
            errors.append(f"thiếu ID {missing}")
        lut[255] = ly.chua_to
        return lut, [f"layer '{ly.ten}': {e}" for e in errors]

    def rong(self, tho):
        return bool((tho == 255).all())

    def chuyen(self, tho, lut, ly, cfg):
        mapped = lut[tho]
        if (mapped < 0).any():
            return None, [], [f"{ly.ten}: giá trị lạ {sorted(chung.present_values(tho[mapped < 0]))}"]
        return mapped.astype(np.uint8), [], []

    def gia_tri_hop_le(self, ly, cfg):
        return set(ly.bo_lop.ids) | {cfg.bo_qua}


class XuLyVung(XuLyLayer):
    """Vùng nhị phân: 1 trong vùng, 0 ngoài (+ bo_qua khi áp mặt nạ cố định)."""
    KHOA = XuLyLayer.KHOA | {"bam_khung_px", "so_vung"}

    def kiem_cau_hinh(self, ly, cfg, loi):
        noi = f"layer '{ly.ten}'"
        ly.bo_lop = None
        ly.bam_khung_px = ly.raw.get("bam_khung_px", 0)
        ly.so_vung = ly.raw.get("so_vung")
        if not isinstance(ly.bam_khung_px, int) or isinstance(ly.bam_khung_px, bool) or ly.bam_khung_px < 0:
            loi.append(f"{noi}.bam_khung_px phải là số nguyên >= 0")
            ly.bam_khung_px = 0
        if ly.so_vung is not None and (not isinstance(ly.so_vung, int) or ly.so_vung < 0):
            loi.append(f"{noi}.so_vung phải là số nguyên >= 0 hoặc null")
            ly.so_vung = None

    def chuan_bi(self, ly, classes_json, cfg):
        if _layer_json(classes_json, ly) is None:
            return None, [f"classes.json không có layer '{ly.labelflow}' (layer '{ly.ten}')"]
        return None, []

    def rong(self, tho):
        return not bool((tho == 1).any())

    def chuyen(self, tho, ctx, ly, cfg):
        if not chung.present_values(tho) <= {0, 1}:
            return None, [], [f"{ly.ten}: {ly.labelflow} không nhị phân"]
        region, added = hinh_hoc.snap_to_frame(tho == 1, ly.bam_khung_px)
        return region.astype(np.uint8), [f"bám khung +{added} px"] if added else [], []

    def gia_tri_hop_le(self, ly, cfg):
        return {0, 1, cfg.bo_qua}


XU_LY_LAYER = {"semantic": XuLySemantic(), "vung": XuLyVung()}
