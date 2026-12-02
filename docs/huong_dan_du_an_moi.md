# Dựng một bài toán gán nhãn mới trên LabelFlow

Dành cho: trưởng nhóm / kỹ sư ML bắt đầu một bài toán mới (bộ lớp mới). Không cần sửa code trong `tools/`: mỗi bài toán là một **gói dự án** (`du_an.yaml`, tuỳ chọn `plugin.py`). Chi tiết schema và script: `tools/README.md`.

## 1. Tạo gói dự án

```
python tools\tao_du_an.py moi <ma>                  :: vd. moi thu_nghiem -> tools\du_an\thu_nghiem\du_an.yaml
python tools\tao_du_an.py moi <ma> --ra E:\du_an_X  :: hoặc đặt ngoài repo
```

`<ma>` chỉ gồm `a-z 0-9 _`. File tạo ra là bản sao của mẫu `tools/du_an/mau/du_an.yaml` (có chú thích từng khoá).

## 2. Sửa lớp và layer trong `du_an.yaml`

- `bo_lop.chinh.lop`: mỗi lớp `{id, ma, ten, mau: "#RRGGBB"}`. **ID liên tục từ 0, đúng thứ tự** (LabelFlow đánh ID theo thứ tự dòng). Lớp định thêm sau: đưa vào `du_tru` để giữ chỗ ID.
- `layer`: layer `semantic` đọc `cityscapes_semantic`; layer `vung` (tuỳ chọn) đọc một layer region của profile, vd. `road_extent` (profile _Road Encroachment_). Bỏ layer vùng nếu không cần, và bỏ các kiểm tra/overlay tham chiếu tới nó.
- `chia_tap.tap` (tên thư mục tập), `kiem_tra` (ngưỡng), `overlay`.
- Kiểm tra: `python tools\tao_du_an.py kiem <du_an.yaml>` — báo mọi lỗi một lần (màu sai, ma trùng, tham số gõ sai…).

## 3. Tạo project LabelFlow với đúng bộ lớp

```
python tools\tao_du_an.py labelflow <du_an.yaml>
```

Lệnh in mỗi lớp một dòng `ma #mau` theo thứ tự ID và danh sách layer cần có. Trong LabelFlow: Home → chọn profile có đủ các layer đó → **Semantic classes → Custom list** → dán các dòng → **Create project**. Mỗi người gán một project. Sau khi bắt đầu gán, không xoá hay đổi thứ tự lớp.

## 4. Chuẩn bị ảnh, kiểm tra, import linked

1. Chia ảnh **trước khi gán** vào thư mục tập: `images\train\`, `images\val\`, `images\test\` (chia theo nguồn/video để không rò rỉ). Tên ảnh duy nhất trên toàn bộ dữ liệu.
2. Kiểm tra (và sửa sang thư mục mới nếu cần):

   ```
   python tools\kiem_tra_anh.py E:\X\images --cau-hinh <du_an.yaml>
   python tools\kiem_tra_anh.py E:\X\images --cau-hinh <du_an.yaml> --sua --ra E:\X\images_v2
   python tools\kiem_tra_trung_lap.py E:\X\images --cau-hinh <du_an.yaml>
   ```

3. Chia lô cho người gán (giữ thư mục tập): `python tools\chia_lo.py E:\X\images --lo lo01 --nguoi an binh --ra E:\X\batches --cau-hinh <du_an.yaml>`.
4. Mỗi người **Import folder** thư mục lô của mình, **chế độ linked** (KHÔNG bật _Copy into project_). **Không đổi tên, di chuyển hay sửa ảnh sau khi import.**

## 5. Gán nhãn, xuất, tạo bộ dữ liệu

1. Gán, duyệt (**Approve**). **Export dataset** → _Semantic + region PNGs_, _Approved images only_, Train 100 %.
2. Gộp mọi bản xuất, mỗi lần ra thư mục mới:

   ```
   python tools\convert_labelflow.py <xuất_1> <xuất_2> ... --out E:\X\data_v1 --cau-hinh <du_an.yaml> --tap-theo-thu-muc --chi-duyet
   python tools\check_labels.py E:\X\data_v1
   python tools\overlay.py E:\X\data_v1 --qc E:\X\data_v1\qc_report.csv --chi-loi
   ```

3. Đọc `convert_log.csv` và `qc_report.csv`; ảnh `chan`/`canh_bao` trả người gán sửa, xuất lại, gộp lại ra `data_v2`. Huấn luyện đọc `data_vX/list/<tap>.lst`; ghi kèm `dataset_info.json` với checkpoint.

Cần kiểm tra riêng cho bài toán (vd. hình học đặc thù) hoặc đầu ra phụ: viết `plugin.py` cạnh `du_an.yaml` (mục "Viết plugin" trong `tools/README.md`; ví dụ đầy đủ: `tools/du_an/vnroad/plugin.py`).
