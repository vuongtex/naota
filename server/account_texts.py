"""Every sentence the server side of this group can show, one name each.

pick(vi, en) comes from the app and chooses the reader's sentence.
"""

TEXTS = {
    # Refusals, notices and alerts keep the sentences of the released version.
    "need_browser": (
        "Thao tác này phải đăng nhập bằng trình duyệt.",
        "This action requires signing in from a browser."),
    "token_makes_token": (
        "Tạo token phải đăng nhập bằng trình duyệt (không dùng token để tạo token).",
        "Creating a token requires signing in from a browser (a token cannot create another token)."),
    "bad_scope": (
        "Phạm vi token không đúng. Chọn một trong: full, chat, sync.",
        "Unknown token scope. Choose one of: full, chat, sync."),
    "not_saved": (
        "Máy chủ chưa lưu được xuống đĩa. Kiểm tra dung lượng trống rồi thử lại.",
        "The server could not save to disk. Check the free space and try again."),
    "not_read": (
        "Máy chủ chưa đọc được dữ liệu. Thử lại sau ít giây.",
        "The server could not read its data. Try again in a few seconds."),
    "revoke_self": (
        "Đây là thiết bị đang dùng: bấm Đăng xuất.",
        "This is the device you are using: use Log out."),
    "revoke_nothing": (
        "Thiếu thiết bị cần đăng xuất.",
        "No device given."),
    "token_unnamed": (
        "không tên",
        "không tên"),
    "tfa_already_on": (
        "2FA đang bật rồi - tắt trước nếu muốn đổi.",
        "2FA is already on - turn it off first to change it."),
    "tfa_start_again": (
        "Phiên bật 2FA đã hết hạn - bấm Bật lại.",
        "The 2FA setup session expired - click Enable again."),
    "tfa_bad_setup_code": (
        "Mã không đúng. Kiểm tra giờ trên điện thoại rồi nhập mã đang hiện.",
        "Wrong code. Check the time on your phone, then enter the code it shows now."),
    "tfa_off": (
        "2FA chưa bật.",
        "2FA is not on."),
    "tfa_was_off": (
        "2FA vốn đã tắt",
        "2FA was already off"),
    "tfa_bad_password": (
        "Sai mật khẩu.",
        "Wrong password."),
    "tfa_bad_code": (
        "Mã xác thực không đúng.",
        "Wrong verification code."),
    "slow_down": (
        "Quá nhiều lần sai - thử lại sau ít phút.",
        "Too many failed attempts - try again in a few minutes."),
    "ended_one": (
        "one device ({id})",
        "one device ({id})"),
    "ended_others": (
        "all other devices ({n})",
        "all other devices ({n})"),
    "alert_mark": (
        "[Bảo mật]",
        "[Security]"),
    "alert_advice": (
        "Không phải anh/chị? Mở Tài khoản > Bảo mật để đăng xuất thiết bị lạ và đổi mật khẩu.",
        "Not you? Open Account > Security to sign out unknown devices and change the password."),
    "alert_other": (
        "{event}.",
        "{event}."),
    "alert.login_new_network": (
        "Đăng nhập Naota từ một mạng mới.",
        "Naota sign-in from a new network."),
    "alert.login_recovery_code": (
        "Có người đăng nhập Naota bằng MÃ KHÔI PHỤC 2FA.",
        "Someone signed in to Naota with a 2FA RECOVERY CODE."),
    "alert.setup": (
        "Tài khoản quản trị Naota vừa được tạo.",
        "The Naota admin account was just created."),
    "alert.username_changed": (
        "Tên đăng nhập Naota vừa bị đổi.",
        "The Naota username was just changed."),
    "alert.password_changed": (
        "Mật khẩu Naota vừa bị đổi.",
        "The Naota password was just changed."),
    "alert.2fa_enabled": (
        "Xác thực 2 lớp vừa được BẬT.",
        "Two-factor authentication was just turned ON."),
    "alert.2fa_disabled": (
        "Xác thực 2 lớp vừa bị TẮT.",
        "Two-factor authentication was just turned OFF."),
    "alert.2fa_recovery_regenerated": (
        "Bộ mã khôi phục 2FA vừa được tạo lại.",
        "The 2FA recovery codes were just regenerated."),
    "alert.token_created": (
        "Một token API mới vừa được tạo.",
        "A new API token was just created."),
    "alert.login_disabled": (
        "Yêu cầu đăng nhập vừa bị tắt.",
        "The login requirement was just turned off."),
    "alert.env_account_created": (
        "Tài khoản admin được tạo từ biến môi trường.",
        "Admin account created from the environment."),
    "alert.env_account_reset": (
        "Tài khoản admin được đặt lại từ biến môi trường (Redeploy).",
        "Admin account reset from the environment (redeploy)."),
    "alert.env_2fa_reset": (
        "2FA được gỡ bằng NAOTA_RESET_2FA.",
        "2FA removed with NAOTA_RESET_2FA."),
    "alert.auth_changed_outside": (
        "CẢNH BÁO: file cài đặt bị sửa tài khoản từ BÊN NGOÀI Naota. Mọi phiên đã bị đăng xuất.",
        "WARNING: the account in the settings file was changed OUTSIDE Naota. Every session was "
        "signed out."),
    "alert.setup_blocked": (
        "CẢNH BÁO: có người thử tạo tài khoản mới khi mật khẩu của chủ đang bị mất. Naota đã chặn.",
        "WARNING: someone tried to create a new account while the owner's password was missing. Naota "
        "refused."),
    "alert.account_clear_blocked": (
        "CẢNH BÁO: một lần lưu cài đặt định xoá mật khẩu của chủ. Naota đã giữ lại mật khẩu.",
        "WARNING: a settings save tried to erase the owner's password. Naota kept the password."),
    "alert.github_connected": (
        "GitHub vừa được kết nối vào Naota.",
        "GitHub was just connected to Naota."),
    "alert.github_changed": (
        "Tài khoản GitHub của Naota vừa bị đổi sang tài khoản khác.",
        "The GitHub account of Naota was just switched to another account."),
    "alert.github_disconnected": (
        "GitHub vừa bị ngắt khỏi Naota.",
        "GitHub was just disconnected from Naota."),
}


def say(pick, name, **values):
    text = pick(*TEXTS[name])
    return text.format(**values) if values else text


class Refused(Exception):
    """A request turned down: an HTTP status and the name of the sentence."""

    def __init__(self, status, name):
        super().__init__(name)
        self.status, self.name = status, name
