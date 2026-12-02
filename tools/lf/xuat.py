"""Đọc thư mục xuất của LabelFlow ("Semantic + region PNGs"): manifest.json, classes.json."""
import json
from pathlib import Path

from . import chung


class BanXuat:
    def __init__(self, root):
        self.root = Path(root)
        mf, cl = self.root / "manifest.json", self.root / "classes.json"
        if not mf.is_file() or not cl.is_file():
            raise SystemExit(f"{self.root}: không phải thư mục xuất LabelFlow (thiếu manifest.json/classes.json)")
        self.manifest = json.loads(mf.read_text(encoding="utf-8"))
        self.classes = json.loads(cl.read_text(encoding="utf-8"))
        self.sha_manifest = chung.sha256_file(mf)
        self.images = self.manifest.get("images", [])

    @property
    def ten(self):
        return self.root.name

    def anh(self, img):
        return self.root / "images" / img["split"] / f"{img['id']}.png"
