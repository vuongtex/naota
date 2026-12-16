---
bump: patch
title: Windows no longer pops "Can not find script file" every minute after Naota is removed or moved
---
## vi
### Sửa lỗi
- **Hết cửa sổ "Can not find script file ... naota-watchdog.vbs" bật lên mỗi phút trên Windows.** Gỡ Naota giờ xoá luôn tác vụ canh server trong Task Scheduler. Tác vụ cũ hoặc đang trỏ vào thư mục cũ được Naota tự đăng ký lại khi khởi động, và nếu tệp chạy bị mất (xoá thư mục, phần mềm diệt virus cách ly) thì Windows lặng lẽ bỏ qua thay vì hiện hộp lỗi.

## en
### Fixed
- **No more "Can not find script file ... naota-watchdog.vbs" box every minute on Windows.** Uninstalling Naota now also removes its watchdog task in Task Scheduler. An old task, or one pointing at a folder Naota no longer runs from, is registered again when Naota starts, and if the runner script goes missing (folder deleted, antivirus quarantine) Windows skips it quietly instead of showing an error box.
