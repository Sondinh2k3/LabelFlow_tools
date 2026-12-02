# tools/ — bộ công cụ dữ liệu cho LabelFlow

Biến các bản xuất LabelFlow (nhiều người gán) thành **bộ dữ liệu có phiên bản** (`data_vX/`), kiểm tra chất lượng nhãn và chặn rò rỉ giữa các tập. Lõi tổng quát, dùng được cho mọi bài toán gán nhãn; phần riêng của từng bài toán nằm trong **gói dự án**. VNRoad (dị vật lòng đường) là gói đầu tiên: `du_an/vnroad/`.

Bài toán mới: tạo một thư mục chứa `du_an.yaml`, **không sửa code của lõi** — xem [`docs/huong_dan_du_an_moi.md`](../docs/huong_dan_du_an_moi.md).

## Cài đặt

```
python -m venv .venv
.venv\Scripts\python -m pip install -r tools\requirements.txt
```

`prelabel_mask2former.py` cần thêm `torch transformers` (máy có GPU). Chạy test: xem mục [Test](#test).

## Gói dự án

```
du_an/<ma>/
  du_an.yaml      bộ lớp, layer, cách chia tập, kiểm tra, đầu ra phụ, bảng gộp, nhãn sơ bộ
  plugin.py       (tuỳ chọn) kiểm tra và đầu ra riêng của dự án
```

Gói có thể nằm ngoài repo (vd. `E:\du_an_X\du_an.yaml`); `plugin.py` luôn nằm **cạnh** `du_an.yaml`.

Mọi script nhận `--cau-hinh <du_an.yaml>`. Không truyền thì tìm `du_an.yaml` trong thư mục hiện tại, rồi trong thư mục dữ liệu đầu vào (`check_labels.py`, `overlay.py` ưu tiên bản sao đi kèm `data_vX/`). Không thấy thì dừng và liệt kê các `tools/du_an/*/du_an.yaml`. Tham số cũ `--lop` đã bỏ.

### Schema `du_an.yaml` (`phien_ban_schema: 1`)

Mẫu có chú thích đầy đủ từng khoá: **[`du_an/mau/du_an.yaml`](du_an/mau/du_an.yaml)** (3 lớp + 1 vùng, không plugin). Gói thật: [`du_an/vnroad/du_an.yaml`](du_an/vnroad/du_an.yaml).

| Khoá                     | Nội dung                                                                                                                                                                                                                                                     |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `phien_ban_schema`       | 1                                                                                                                                                                                                                                                            |
| `du_an`                  | `ma` (`[a-z0-9_]`, cũng là tiền tố plugin), `ten`, `phien_ban_nhan` (ghi vào `dataset_info.json`)                                                                                                                                                            |
| `plugin`                 | `true` → nạp `plugin.py` cạnh file                                                                                                                                                                                                                           |
| `bo_qua`                 | giá trị Bỏ qua chung (mặc định 255)                                                                                                                                                                                                                          |
| `bo_lop.<tên>`           | `lop: [{id, ma, ten, mau: "#RRGGBB", thuoc_tinh: {...}}]`, `du_tru: [...]` (ID giữ chỗ, gặp trong bản xuất là lỗi)                                                                                                                                           |
| `layer[]`                | thứ tự = cột `.lst`. Chung: `ten` (thư mục ra), `kieu` (`semantic` \| `vung`), `labelflow` (id layer trong `classes.json`), `bat_buoc`. Semantic: `bo_lop`, `chua_to` (`bo_qua` \| ma), `doi_id` ({exportId: ma \| bo_qua}). Vùng: `bam_khung_px`, `so_vung` |
| `chia_tap`               | `tap`, `cach` (`thu_muc` \| `bang_csv` \| `labelflow`), `tap_chi_danh_gia`, `tien_to`, `bang_csv` (`cot_nhom`, `cot_tap`, `nhom_tu_ten`)                                                                                                                     |
| `anh`                    | `dau_ra`: `rgb8` (mặc định) \| `giu_nguyen`                                                                                                                                                                                                                  |
| `kiem_tra[]`             | `{ten, <tham số>, muc}` — lõi hoặc `<ma>.<tên>` của plugin                                                                                                                                                                                                   |
| `dau_ra_phu[]`           | `{ten: <ma>.<tên>, thu_muc, <tham số>}` — do plugin tính, không vào `.lst`                                                                                                                                                                                   |
| `gop.<tên>`              | `{bo_lop, ten: [...], anh_xa: {ma: chỉ số}}` — bộ lớp gộp cho thí nghiệm                                                                                                                                                                                     |
| `overlay`                | `to_bo_qua_trong: <layer vùng>`                                                                                                                                                                                                                              |
| `nhan_so_bo.mask2former` | `model`, `bo_lop`, `mac_dinh`, `anh_xa: {ma \| bo_qua: [tên lớp nguồn; '*' cuối = tiền tố]}`                                                                                                                                                                 |

Tham chiếu lớp **luôn bằng `ma`**, bộ nạp đổi sang `id`. Bộ nạp báo **mọi** lỗi cùng lúc: ID/ma trùng hoặc sai định dạng, ID trùng `bo_qua` hoặc trùng giữa `lop` và `du_tru`, màu sai, tham chiếu `ma`/`bo_lop`/`layer` không tồn tại, `kieu` lạ, tên kiểm tra/đầu ra phụ chưa đăng ký, `tap` rỗng/trùng, tham số không khai báo (gõ sai). Kiểm tra nhanh: `python tools/tao_du_an.py kiem <du_an.yaml>`.

## Luồng chuẩn

```
:: 0. Dự án mới (một lần): tạo gói, in Custom list cho LabelFlow
python tools\tao_du_an.py moi <ma>
python tools\tao_du_an.py labelflow tools\du_an\<ma>\du_an.yaml

:: 1. Trước khi import: ảnh chia sẵn vào images\train\ val\ test\ ; kiểm tra, sửa sang thư mục mới, chia lô
python tools\kiem_tra_anh.py E:\X\images --cau-hinh <du_an.yaml> [--sua --ra E:\X\images_v2]
python tools\kiem_tra_trung_lap.py E:\X\images --cau-hinh <du_an.yaml>
python tools\chia_lo.py E:\X\images --lo lo01 --nguoi an binh --ra E:\X\batches --gan-doi 0.05 --cau-hinh <du_an.yaml>

:: 2. LabelFlow: mỗi người một project, Import folder (LINKED) thư mục lô của mình, gán, duyệt,
::    Export dataset -> "Semantic + region PNGs", Approved only, Train 100 %

:: 3. Gộp mọi bản xuất -> thư mục MỚI cho mỗi lần gộp
python tools\convert_labelflow.py <xuất_1> <xuất_2> ... --out E:\X\data_v1 --cau-hinh <du_an.yaml> --tap-theo-thu-muc --chi-duyet
python tools\check_labels.py E:\X\data_v1
python tools\kiem_tra_trung_lap.py E:\X\data_v1
python tools\overlay.py E:\X\data_v1 --qc E:\X\data_v1\qc_report.csv --chi-loi
```

Hai yêu cầu bắt buộc với người gán: **import ở chế độ linked** (không bật _Copy into project_) và **không đổi tên, di chuyển hay sửa ảnh sau khi import**. Tập của ảnh = thư mục cha gần nhất của ảnh lúc import có tên thuộc `chia_tap.tap`. LabelFlow tự chia tập lại **ngẫu nhiên** khi xuất (`images[].split`), nên script không dùng giá trị đó trừ khi chọn `--tap-theo-labelflow`.

## Các script

| Script                        | Việc                                                                                                                                                                                                                                                                                                         |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `convert_labelflow.py`        | Bản xuất LabelFlow → `data_vX/` (xem dưới). Chọn cách chia tập: `--tap-theo-thu-muc` \| `--bang-csv <csv>` (bí danh `--videos`) \| `--tap-theo-labelflow`; không chọn và cấu hình không có `chia_tap.cach` thì dừng. `--chi-duyet`, `--ignore-dir`, `--ghi-de`, `--cho-xoa-nhieu`, `--bo-kiem-tien-to`, `-j` |
| `check_labels.py`             | Kiểm tra `data_vX/` → `qc_report.csv` (mã thoát 1 nếu có lỗi chặn)                                                                                                                                                                                                                                           |
| `overlay.py`                  | Ảnh chồng nhãn để duyệt nhanh (màu theo bộ lớp của layer semantic đầu tiên, viền layer vùng, Bỏ qua trong vùng tô hồng)                                                                                                                                                                                      |
| `agreement.py`                | Độ trùng khớp giữa hai người gán: semantic = tỷ lệ pixel trùng trên pixel cả hai đã tô; vùng = IoU. Ghép ảnh theo `sourceSha256`                                                                                                                                                                             |
| `kiem_tra_anh.py`             | Chạy **trước khi import**: chặn ảnh ngoài thư mục tập, tên trùng, cùng ảnh ở hai tập, ảnh hỏng; cảnh báo đuôi hoa, không phải RGB, lệch tiền tố; thống kê. `--sua --ra <mới>` chép cả cây, chuyển RGB, đổi đuôi chữ thường (không sửa tại chỗ)                                                               |
| `kiem_tra_trung_lap.py`       | dHash 64 bit, so mọi cặp tập khác nhau → `trung_lap.csv` (Hamming ≤ `--nguong`, mặc định 6). `--chan` → mã thoát 1. Đầu vào `data_vX/` hoặc thư mục gốc có các thư mục tập                                                                                                                                   |
| `chia_lo.py`                  | Chia ảnh cho người gán: `batches/<lo>_<nguoi>/<tap>/<tên gốc>`, `giao_viec.csv`, `--gan-doi`, `--chon`, `--hat-giong`; không giao lại ảnh đã giao                                                                                                                                                            |
| `prelabel_mask2former.py`     | Nhãn sơ bộ Mask2Former ngoài app, bảng ánh xạ trong `nhan_so_bo.mask2former`. `--tu-kiem`, `--xem-anh-xa`, `--de-quy`, `--bo-qua-da-co`                                                                                                                                                                      |
| `tao_du_an.py`                | `moi <ma> [--ra]` chép `du_an/mau/`; `kiem <yaml>` kiểm tra và tóm tắt; `labelflow <yaml>` in Custom list (`ma #mau` theo thứ tự ID) và layer cần có                                                                                                                                                         |
| `lf/`                         | Lõi (không chạy trực tiếp): `cau_hinh`, `layer`, `kiem_tra`, `chia_tap`, `xuat`, `du_lieu`, `hinh_hoc`, `chung`                                                                                                                                                                                              |
| `du_an/vnroad/test_events.py` | (VNRoad) điền `hop_bao`, `muc_chiem`… cho `test_events.csv` của video test                                                                                                                                                                                                                                   |

Các script nặng chạy song song khi có từ 8 ảnh (`-j`, mặc định tối đa 8; `-j 1` chạy tuần tự).

### `convert_labelflow.py`: an toàn dữ liệu

- **Chặn ảnh** (không vào dữ liệu, ghi lý do vào `convert_log.csv`, mã thoát 1): ảnh nhập bằng _Copy into project_ (`media/<sha256>.<đuôi>`), không xác định được tập, nhãn lỗi (giá trị lạ, layer vùng không nhị phân, sai kích thước).
- **Dừng trước khi ghi bất kỳ file nào**: bộ lớp trong `classes.json` không khớp `bo_lop` (sai tên, thiếu ID, lớp thừa, lớp dự trữ); cùng ảnh (`sourceSha256`) ở hai tập; cùng tên khác ảnh; cùng ảnh nhưng tập khác nhau giữa các bản xuất; một nhóm ở hai tập trong bảng CSV.
- **Cảnh báo, vẫn giữ**: cùng ảnh khác tên cùng tập; tên lệch quy ước `chia_tap.tien_to`.
- **Gán đôi** (cùng tên, cùng ảnh, cùng tập ở hai bản xuất): giữ bản ở thư mục xuất đứng trước, ghi log.
- **Không tự xoá dữ liệu**: `--out` đã có dữ liệu thì dừng (dùng thư mục mới). `--ghi-de`: ghi vào thư mục tạm `<out>/.dang_ghi` rồi mới thay; file của ảnh không còn được xoá và ghi log (`ket_qua = xoa`); dừng, giữ nguyên dữ liệu cũ, nếu xoá hơn 5% số ảnh cũ trừ khi có `--cho-xoa-nhieu`.
- **Ảnh RGB**: với `anh.dau_ra: rgb8`, ảnh xuất đã là RGB 8-bit thì liên kết cứng (khác ổ thì chép); khác (RGBA, xám, bảng màu) thì chuyển RGB, ghi chú nếu alpha có pixel khác 255. Không đổi kích thước.
- **Bỏ ảnh** chưa gán (`unlabeled`, `rejected`, layer `bat_buoc` chưa có nhãn); `--chi-duyet` chỉ lấy `approved`.
- `--ignore-dir`: mặt nạ cố định (trắng = Bỏ qua) áp `bo_qua` lên **mọi layer**; tên `<nhóm>.png` hoặc cột `mat_na_bo_qua` (bảng CSV), hoặc `<thư mục chứa ảnh>.png`.

## Hợp đồng đầu ra (`data_vX/`)

```
data_vX/
  images/<ten>.png                RGB 8-bit, kích thước gốc
  <layer.ten>/<ten>.png           mỗi layer một thư mục, 1 kênh uint8 (semantic: ID lớp | bo_qua; vùng: 0/1 | bo_qua)
  <dau_ra_phu.thu_muc>/<ten>.png  đầu ra phụ của plugin (không vào .lst)
  list/<tap>.lst                  "images/<ten>.png <layer1>/<ten>.png <layer2>/<ten>.png …" (thứ tự = layer[])
  du_an.yaml  [plugin.py]         bản sao cấu hình dùng để tạo
  files.csv                       ten, tap, sha256_anh_goc, sha256_images, sha256_<layer>…, sha256_<đầu ra phụ>…,
                                  rong, cao, che_do_mau_goc, thu_muc_xuat, media_id, review_status, revision
  dataset_info.json               tao_luc, du_an, sha256 du_an.yaml/plugin.py, tools_git_commit, cach_chia_tap,
                                  tham_so, nguon (thư mục xuất + sha256 manifest + số ảnh), so_anh, thong_ke
  convert_log.csv  qc_report.csv
```

Bất biến (`check_labels.py` kiểm được hết):

1. Mỗi `<ten>` có đủ file ở mọi thư mục, cùng kích thước, và nằm trong **đúng một** file `.lst`.
2. Không có hai ảnh cùng sha256 ở hai tập khác nhau.
3. Giá trị layer: semantic chỉ ID của `bo_lop` và `bo_qua`; vùng chỉ {0, 1, `bo_qua`}.
4. `tools/` không bao giờ resize hay crop. Việc đó thuộc data loader lúc huấn luyện (nhãn dùng nearest, phần đệm dùng `bo_qua`).
5. Tập trong `tap_chi_danh_gia` chỉ dùng để đánh giá.
6. Mỗi lần gộp tạo thư mục mới; `dataset_info.json` là bằng chứng model nào được train trên dữ liệu nào.

VNRoad: `images/ masks/ road/ edge/`, `.lst` 3 cột `images masks road` — giống định dạng trước khi tổng quát hoá (test hồi quy so từng byte).

### Kiểm tra trong `check_labels.py`

**Luôn chạy** (mức chặn): ảnh RGB 8-bit 3 kênh (khi `rgb8`); mọi layer cùng kích thước với ảnh; giá trị layer hợp lệ; `so_vung` của layer vùng (nếu khai báo); một tên ở hai `.lst`; file trong thư mục mà không có trong `.lst` nào và ngược lại; sha256 lệch `files.csv`; cùng ảnh ở hai tập; ảnh thuộc `tap_chi_danh_gia` (theo `files.csv`) lại nằm trong `.lst` khác (vd. ảnh test trong `train.lst`).

**Khai báo trong `kiem_tra`** (lõi):

| Tên                 | Tham số                                                              | Mặc định `muc` | Cột `qc_report`                                                                                                   |
| ------------------- | -------------------------------------------------------------------- | -------------- | ----------------------------------------------------------------------------------------------------------------- |
| `ty_le_bo_qua`      | `layer`, `nguong`                                                    | canh_bao       | `ty_le_bo_qua_<layer>`                                                                                            |
| `lop_bat_buoc`      | `layer`, `lop: [ma…]`                                                | chan           | —                                                                                                                 |
| `bo_qua_trong_vung` | `layer`, `vung`, `nguong`, `bo_vien_px` (0)                          | canh_bao       | `bo_qua_trong_<vung>`, `bo_qua_lon_nhat_trong_<vung>_xywh`                                                        |
| `lop_trong_vung`    | `layer`, `vung`, `lop: ma`, `nguong`                                 | canh_bao       | `<ma>_trong_<vung>`                                                                                               |
| `so_anh_moi_lop`    | `layer`, `lop: [ma…] \| {thuoc_tinh: tên}`, `them`, `toi_thieu` (30) | thong_ke       | dòng `(thong ke) <id> <ma>`: tổng, từng tập; cảnh báo lớp có ở tập đầu (train) nhưng vắng hẳn ở tập thứ hai (val) |

Ảnh có lỗi chặn (kiểm tra luôn chạy, hoặc kiểm tra khai báo `muc: chan`) thì không chạy các kiểm tra còn lại. Plugin VNRoad thêm `vnroad.khop_mep`, `vnroad.khe_mep`, `vnroad.dai_khac` (cột `lech_mep_ty_le_hang`, `lech_mep_trung_vi_px`, `mep_co_khe_hang`, `dai_khac_ty_le_chieu_cao`) và đầu ra phụ `vnroad.edge` (`edge/`: 1 cạnh nhìn thấy, 2 bị che, 3 không xác định).

## Viết plugin

`plugin.py` cạnh `du_an.yaml`, nạp bằng `importlib` (không entry point, không package pip). Khai báo:

```python
from lf.kiem_tra import BAT_BUOC, KetQua

def khop_mep(mau, tham_so):            # mau: MauAnh(ten, tap, anh HxWx3, layer {ten: HxW uint8}, cau_hinh)
    ...                                # tham_so: đã giải (ma -> id), có thêm 'muc'
    return [KetQua("canh_bao", "khop_mep", "chi tiết", {"cot_qc": "0.12"})]   # muc: chan | canh_bao | thong_ke

def edge(mau, tham_so):
    return mang_HxW_uint8              # ghi vào <out>/<thu_muc>/<ten>.png

KIEM_TRA = {"khop_mep": khop_mep}      # gọi trong du_an.yaml: <ma>.khop_mep
DAU_RA_PHU = {"edge": edge}            # gọi: <ma>.edge
THAM_SO = {                            # tham số hợp lệ (bộ nạp báo lỗi tham số lạ)
    "khop_mep": {"lech_px", "ty_le_hang"},                         # tập tên: giữ nguyên giá trị
    "edge": {"ban_kinh": ("so_nguyen", 4), "lop_che": ("ds_lop", BAT_BUOC)},  # hoặc {tên: (loại, mặc định)}
}
# tuỳ chọn: ghi_chu_<tên>(arr) -> str cho convert_log.csv; ve_<tên>(rgb, arr) -> (rgb, [(màu, nhãn)]) cho overlay.py
```

Loại tham số: `layer`, `layer_semantic`, `layer_vung` (giữ tên layer), `lop` (ma → id), `ds_lop` (danh sách ma → id), `chon_lop` (danh sách ma hoặc `{thuoc_tinh: tên}`), `so`, `so_nguyen`, `chuoi`, `bat_ky`. Ma lớp được tra trong bộ lớp của tham số `layer` (nếu có), không thì của layer semantic đầu tiên. Plugin import được mọi module trong `lf/` (`lf.hinh_hoc` có vùng liền, cạnh trong, bám khung…). Plugin được chép vào `data_vX/` cùng `du_an.yaml` để `check_labels.py` chạy lại đúng như lúc tạo.

## Mở rộng

Phần xử lý layer là bảng đăng ký theo `kieu` trong `lf/layer.py`:

```python
XU_LY_LAYER = {"semantic": XuLySemantic(), "vung": XuLyVung()}
```

Mỗi bộ xử lý có: `KHOA` (khoá hợp lệ trong `layer[]`), `kiem_cau_hinh` (kiểm tra/giải cấu hình), `chuan_bi` (theo từng bản xuất, vd. LUT từ `classes.json`), `doc` (đọc nhãn thô từ bản xuất), `rong` (chưa gán, cho `bat_buoc`), `chuyen` (→ mảng đầu ra, ghi chú, lỗi), `gia_tri_hop_le` (cho `check_labels`), `ghi`/`duong_dan` (file đầu ra, cột `.lst`).

Thêm `kieu: doi_tuong` (bbox/polygon) về sau: một lớp `XuLyDoiTuong` đọc nhãn YOLO/COCO từ bản xuất LabelFlow (`labels/<split>/<media_id>.txt` hoặc JSON COCO), chuyển ID lớp theo `bo_lop`, ghi `labels/<ten>.txt` (`duoi = ".txt"`), kiểm tra toạ độ trong khung ảnh — rồi thêm một mục vào `XU_LY_LAYER`. Luồng chia tập, chống rò rỉ, không tự xoá, đóng phiên bản (`files.csv`, `dataset_info.json`) và `.lst` **không đổi**. Các chỗ đang giả định mảng ảnh (vd. `MauAnh.layer`, thống kê semantic) chỉ áp cho `semantic`/`vung`; kiểu mới cần `gia_tri_hop_le`/kiểm tra riêng tương ứng. Hiện **chưa cài** `doi_tuong`.

## Test

```
python -m pip install -r tools\requirements.txt -r tools\requirements-dev.txt
python -m pytest tools\tests
```

- `tests/gia_lap.py` sinh bản xuất LabelFlow giả (manifest, classes, ảnh và mask 64×48) từ cấu hình bất kỳ.
- `tests/golden/vnroad/` tạo bằng code **trước** khi tổng quát hoá (`tests/tao_golden.py`, commit đầu); `test_hoi_quy_vnroad.py` đòi `masks/ road/ edge/` giống từng byte, `.lst` giống từng dòng, `qc_report` giống nội dung (cột đổi tên `*_long_duong` → `*_road`). Ngoại lệ có chủ đích: lớp ID 11 giờ bị báo lỗi (đã bỏ `doi_id: {11: 255}`).
- Test còn lại dùng dự án mẫu `du_an/mau` và một dự án 2 layer semantic / 0 layer vùng.
