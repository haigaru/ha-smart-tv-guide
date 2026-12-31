# Smart TV Guide

Lịch truyền hình Việt Nam cho Home Assistant, tự chuyển kênh TV khi chương trình yêu thích bắt đầu, báo qua loa và điện thoại. Không cần viết automation, cấu hình hoàn toàn bằng giao diện.

[English](README.md)

> **Về dự án này:** Tôi chỉ là người dùng nghiệp dư, không biết lập trình. Ý tưởng đến từ nhu cầu trong nhà, còn toàn bộ mã do [Claude](https://claude.ai) (AI của Anthropic) viết. Bạn cân nhắc điều này khi sử dụng. Rất mong nhận được báo lỗi, góp ý và bản sửa.

## Tính năng

- Lịch hôm nay và ngày mai của các kênh bạn chọn: VTV, HTV, SCTV, QPVN, đài địa phương và nhiều kênh khác
- Chương trình yêu thích theo tên: chọn trong danh sách hoặc gõ tên bất kỳ, kể cả tên phim
- Mỗi mục yêu thích giới hạn được kênh, khung giờ, và bỏ qua khi tên có chữ nhất định
- Mỗi mục chọn được: chuyển kênh TV, đọc loa, báo điện thoại
- Có thể chỉ hoạt động khi có người ở nhà, chỉ chuyển kênh khi có người gần TV, chưa có thì chờ vài phút
- Mất mạng vẫn dùng lịch đã tải

## Cài đặt

**HACS:** ⋮ → Kho lưu trữ tùy chỉnh → thêm `https://github.com/haigaru/ha-smart-tv-guide`, loại **Integration** → tải về → khởi động lại Home Assistant.

**Thủ công:** chép `custom_components/smart_tv_guide` vào thư mục `custom_components` của Home Assistant rồi khởi động lại.

Sau đó vào **Cài đặt → Thiết bị & dịch vụ → Thêm tích hợp → Smart TV Guide**. Để thêm mục yêu thích, mở tích hợp và chọn **Thêm chương trình yêu thích**.

## TV

Danh sách nguồn của TV phải có tên kênh, ví dụ `VTV1`. Nếu TV chỉ bấm được số kênh, [Smart TV Sources](https://github.com/haigaru/ha-smart-tv-sources) có thể thêm kênh thành nguồn. Ô **Nguồn mở trước** dành cho ứng dụng xem TV như TiviMate: ứng dụng được mở trước rồi mới chọn kênh.

## Loa

Chọn loa và bộ đọc TTS. Nếu đã có script thông báo riêng, bạn chọn nó ở ô **Script đọc** để dùng thay. Script nhận hai biến: `message` (nội dung) và `loa` (danh sách loa).

## Các thực thể

| Thực thể | Ý nghĩa |
|---|---|
| Đang chiếu (cảm biến, mỗi kênh một cái) | Chương trình đang chiếu, kèm `title`, `description`, `start` và `stop` |
| Sắp chiếu (cảm biến, mỗi kênh một cái) | Chương trình kế tiếp, cùng các thuộc tính trên |
| Lịch từng kênh | Lịch phát sóng của kênh |
| Yêu thích (lịch) | Các chương trình yêu thích sắp chiếu trên mọi kênh |

## Giới hạn

- Lịch lấy từ [epg.io.vn](https://epg.io.vn), một dịch vụ bên thứ ba. Nguồn sai, chậm hoặc ngừng thì lời nhắc cũng vậy.
- Có hôm nguồn không ghi tên phim, chỉ ghi "Phim truyện". Mục yêu thích đặt theo tên phim sẽ bị sót hôm đó.
- Hai mục yêu thích bắt đầu cùng lúc thì mục thêm trước được chuyển kênh.
- Nếu Home Assistant tắt đúng lúc chương trình bắt đầu thì lượt đó bị bỏ qua.
