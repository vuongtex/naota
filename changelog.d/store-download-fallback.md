---
bump: patch
title: Installing from the store works with a stale saved token
---
## vi
### Sửa lỗi
- **Cài từ Chợ ứng dụng không còn dừng ở bước tải với lỗi 404:** token GitHub đã lưu mà hết hạn thì GitHub trả 404 như thể không có tệp. Giờ Naota hỏi lại một lần không kèm token, vì tệp trong Chợ ứng dụng là công khai.

## en
### Fixed
- **Installing from the store no longer stops at the download step with a 404:** GitHub answers a stale saved token with 404 as if the file were missing. Naota now asks once more without the token, since store files are public.
