"""Tạo tests/golden/vnroad/ bằng code ĐANG có (chạy một lần ở commit đầu, trước refactor, mục 4A).

  python tools/tests/tao_golden.py

Ghi: masks/ road/ edge/ list/ qc_report.csv convert_log.csv và dau_vao.sha256 (sha mọi file đầu vào).
"""
import hashlib
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixture_vnroad  # noqa: E402
from conftest import TESTS, chay  # noqa: E402

OUT = TESTS / "golden" / "vnroad"


def sha_cay(roots):
    lines = []
    for root in roots:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                lines.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {root.name}/{p.relative_to(root).as_posix()}")
    return "\n".join(lines) + "\n"


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        exports = fixture_vnroad.tao(tmp / "xuat")
        data = tmp / "data"
        r = chay("convert_labelflow.py", *exports, "--out", data, "-j", "1")
        print(r.stdout, r.stderr)
        r = chay("check_labels.py", data, "-j", "1")
        print(r.stdout, r.stderr)
        if OUT.exists():
            shutil.rmtree(OUT)
        OUT.mkdir(parents=True)
        for sub in ("masks", "road", "edge", "list"):
            shutil.copytree(data / sub, OUT / sub)
        for f in ("qc_report.csv", "convert_log.csv"):
            shutil.copyfile(data / f, OUT / f)
        (OUT / "dau_vao.sha256").write_text(sha_cay(exports), encoding="utf-8")
    print("Đã ghi", OUT)


if __name__ == "__main__":
    main()
