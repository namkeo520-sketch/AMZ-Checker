# AMZ-Checker — Keyword Tracker (trang 1–3)

Khung V1 cho Amazon US, chạy bằng Python 3.12, không cần thư viện ngoài.
Không chỉnh sửa hoặc phụ thuộc vào `amazon_news.py` / workflow tin tức hiện tại.

## Phạm vi

- Nhận một lần quan sát của từng keyword, có đủ trang 1, 2 và 3.
- Ghi ASIN, vị trí trong trang, vị trí quan sát xuyên trang; phân loại organic,
  sponsored hoặc unknown. Không giả định số kết quả cố định mỗi trang.
- Các trường bổ sung có thể thiếu: seller, seller ID, brand, title, hình ảnh, giá USD,
  BSR và danh mục, rating, review count.
- So sánh hai snapshot cùng keyword, cùng thị trường, cùng ngữ cảnh và nguồn.
  Xác định ASIN mới xuất hiện trong phạm vi quan sát, không còn xuất hiện,
  tăng/giảm hạng. ASIN có thể xuất hiện nhiều lần; báo cáo giữ toàn bộ lần xuất
  hiện, phần biến động dùng vị trí quan sát tốt nhất theo từng loại placement.

## Chạy thử (dữ liệu giả lập, KHÔNG phải Amazon thực tế)

Tại thư mục gốc repository:

```bash
python -m unittest discover -s keyword_tracker/tests -v
python -m keyword_tracker.tracker \
  --previous keyword_tracker/examples/previous.json \
  --current keyword_tracker/examples/current.json \
  --output keyword_tracker/output/demo
```

Tạo `results.csv`, `changes.csv`, `summary.json`. Summary có số ASIN
mới xuất hiện và không còn được quan sát (không tính trùng placement). Dùng thư mục output mới
cho mỗi lần chạy.

## Nhập dữ liệu thật

Dùng JSON cùng cấu trúc với example, từ đầu vào do người dùng cung cấp hoặc
nguồn API được cấp phép. Mỗi keyword là một snapshot riêng. `market_context`
là mô tả cố định của bối cảnh tìm kiếm (ví dụ ZIP, kiểu thiết bị, bộ lọc và
sắp xếp). `captured_at` phải chứa múi giờ. Mỗi trang cần khai báo `complete`
chỉ khi xác nhận thu thập đầy đủ kết quả thuộc phạm vi theo dõi.
Trang lỗi hoặc thiếu sẽ bị từ chối, không báo nhầm sản phẩm biến mất.
Trường không có dữ liệu đặt `null`, không tự điền số 0 hay tự suy diễn.
BSR luôn có tên danh mục tương ứng. Giá US dùng USD.

`position` là vị trí do nguồn quan sát cung cấp trên một trang; 
`placement_rank` là thứ hạng trong tập quan sát đã nhập của từng loại
organic/sponsored, KHÔNG cam kết thứ hạng SERP chính xác ngoài tập này.
`rank_change` dương là cải thiện. `newly_observed` nghĩa là lần này thấy
ASIN ở loại placement tương ứng, không đồng nghĩa mới đăng bán.
`not_observed` nghĩa là không thấy trong 3 trang của lần quan sát này, không
đồng nghĩa sản phẩm bị xóa. Trường placement chưa rõ giữ `unknown`.

**Chưa kết nối Amazon trực tiếp.** SP-API catalog không đồng nghĩa với thứ
hạng tìm kiếm trên website. Cần kiểm tra quyền truy cập, khả năng trả kết quả
theo trang và phân loại quảng cáo của nguồn dữ liệu trước khi xây collector.
Không vượt CAPTCHA, truy cập không được phép hoặc lưu thông tin đăng nhập.

## Bảo mật

Repo hiện công khai. Chỉ example giả lập được commit. Dữ liệu thực, watchlist,
kết quả xuất và bí mật đặt trong nơi lưu riêng tư. Hai thư mục
`keyword_tracker/private/` và `keyword_tracker/output/` được bỏ qua bởi Git;
không dùng force-add, không đính kèm chúng dưới dạng artifact công khai.
Không chạy dữ liệu thật trong workflow demo. Production schedule và lưu lịch
sử riêng tư chỉ được cấu hình sau khi xác nhận nguồn, quyền, chi phí và nơi lưu.

Workflow mới chỉ kiểm tra tự động code/fixture, không thu thập Amazon,
không ghi vào main và không thay đổi lịch tin tức.
