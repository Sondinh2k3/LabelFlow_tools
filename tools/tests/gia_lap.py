"""Sinh bản xuất LabelFlow giả (định dạng "Semantic + region PNGs") cho test.

Bố cục giống bản xuất thật (src-tauri/src/export/mod.rs):
  manifest.json, classes.json, images/<split>/<id>.png, masks/<layer_id>/<split>/<id>.png
"""
import hashlib
import json
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

W, H = 64, 48


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def png_bytes(array, mode=None):
    import io
    buf = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(array), mode=mode).save(buf, format="PNG")
    return buf.getvalue()


def anh_ngau_nhien(seed, kenh=3, w=W, h=H):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, (h, w, kenh), dtype=np.uint8) if kenh > 1 else \
        rng.integers(0, 256, (h, w), dtype=np.uint8)


def lop_json(namespace, lop, ignore=True):
    """lop: list (exportId, stableKey). Thêm lớp ignore 255 như app."""
    out = [{"id": f"{namespace}-{e}", "namespace": namespace, "stableKey": k, "exportId": e,
            "displayName": k, "color": "#808080", "isIgnore": False} for e, k in lop]
    if ignore:
        out.append({"id": f"{namespace}-ignore", "namespace": namespace, "stableKey": "ignore", "exportId": 255,
                    "displayName": "Ignore / uncertain", "color": "#808080", "isIgnore": True})
    return out


def tao_ban_xuat(thu_muc, layers, anh, uid=None):
    """Ghi một thư mục xuất giả.

    layers: list dict {id, kieu: semantic|region, namespace?, lop?: [(exportId, stableKey)]}
    anh: list dict {source, split, anh (ndarray), masks: {layer_id: ndarray | None},
                    status='approved', sha=None (mặc định = sha của PNG ảnh), id=None, revision=1}
    Trả về đường dẫn thư mục xuất.
    """
    root = Path(thu_muc) / f"LabelFlow-export-{uid or uuid.uuid4()}"
    root.mkdir(parents=True)
    classes, layer_json = [], []
    for ly in layers:
        ns = ly.get("namespace")
        if ly["kieu"] == "semantic":
            classes += lop_json(ns, ly["lop"])
        layer_json.append({"id": ly["id"], "stableKey": ly["id"], "layerType": ly["kieu"],
                           "displayName": ly["id"], "namespace": ns, "color": "#ffffff"})
    images = []
    for i, a in enumerate(anh):
        mid = a.get("id") or str(uuid.UUID(sha_bytes(f"{root.name}|{i}|{a['source']}".encode())[:32]))
        split = a["split"]
        data = png_bytes(a["anh"])
        (root / "images" / split).mkdir(parents=True, exist_ok=True)
        (root / "images" / split / f"{mid}.png").write_bytes(data)
        for ly in layers:
            m = a["masks"].get(ly["id"])
            if m is None:
                continue
            d = root / "masks" / ly["id"] / split
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{mid}.png").write_bytes(png_bytes(m.astype(np.uint8)))
        h, w = a["anh"].shape[:2]
        images.append({"id": mid, "source": a["source"], "sourceSha256": a.get("sha") or sha_bytes(data),
                       "width": w, "height": h, "split": split, "group": str(Path(a["source"]).parent),
                       "revision": a.get("revision", 1), "reviewStatus": a.get("status", "approved"),
                       "eventLabel": None, "notes": "", "sourceVideo": None})
    manifest = {"formatVersion": 1, "ignoreId": 255, "seed": "s", "trainPercent": 100, "valPercent": 0,
                "images": images, "warnings": [], "checksums": {}}
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    (root / "classes.json").write_text(json.dumps({"id": "gia_lap", "classes": classes, "layers": layer_json},
                                                  indent=1, ensure_ascii=False), encoding="utf-8")
    return root
