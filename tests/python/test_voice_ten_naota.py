"""Gọi "Naota" mà máy nghe ra "Naôta": Naota vẫn biết người dùng đang gọi chính mình.

Từng có lúc lớp sửa tên ở cửa WebSocket bị gỡ đúng lúc AI bị cấm viết lại câu, còn bộ não giọng
được dặn "đừng đoán tên người". Hệ quả: Naota trả lời "anh nói là Naôta" và bong bóng chat cũng
giữ chữ "Naôta". File này khoá ba chỗ cùng lúc:

1. lớp sửa tất định `speech_words.fix_names` (chỉ sửa khi người nói gọi Naota, không sửa người thứ ba);
2. cửa WebSocket gọi lớp đó TRƯỚC khi lưu tin vào phiên, và báo kèm chữ thô;
3. lời dặn của bộ não giọng và của bộ não chính: hiểu câu theo ngữ cảnh.
"""

import os
import sys
import unittest

from _paths import main_family_source  # noqa: E402  (main.py và các module tách ra từ nó)

_SERVER_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'server'
)
if _SERVER_DIR not in sys.path:
    sys.path.insert(0, _SERVER_DIR)

import speech_words  # noqa: E402
import voice_brain  # noqa: E402

# Câu nghe từ mic -> câu Naota phải lưu. Cặp giống hệt nhau nghĩa là "để yên".
CAU_MIC = {
    'Ok bây giờ giọng nói chắc là tốt rồi đúng không Naôta': (
        'Ok bây giờ giọng nói chắc là tốt rồi đúng không Naota'
    ),
    'Naôta ơi': 'Naota ơi',
    # Nhắc tới người khác tên Naôta: không phải gọi Naota.
    'nhắn cho Naôta là mai họp': 'nhắn cho Naôta là mai họp',
    # Câu không có tên nào.
    'Em phải trả lời vâng': 'Em phải trả lời vâng',
}

# Bản AI đề nghị viết lại mà Naota NHẬN: chỉ đổi cách nghe sai một tên riêng.
VIET_LAI_NHAN = {
    'mở trang mô đồ': 'mở trang Models',
    'mở web kếch': 'mở Webcake',
    'chạy quảng cáo trên phây búc': 'chạy quảng cáo trên Facebook',
}

# Bản viết lại Naota phải BỎ, vì nó đổi nghĩa câu (người, ngày, kênh, phủ định, số tiền).
VIET_LAI_BO = {
    'Em phải trả lời vâng': 'Em phải trở thành Vân',
    'nhắn khách mai họp': 'nhắn sếp mốt họp',
    'gửi email cho khách': 'gửi Zalo cho khách',
    'Đừng gửi tin cho khách': 'Gửi tin cho khách',
    'chuyển 500 nghìn': 'chuyển 5 triệu',
}


class GoiTenNaotaQuaMic(unittest.TestCase):
    def test_lop_sua_ten_chi_sua_khi_goi_naota(self):
        tu_vung = speech_words.rule_words({})
        for nghe, mong in CAU_MIC.items():
            with self.subTest(nghe=nghe):
                self.assertEqual(speech_words.fix_names(nghe, tu_vung), mong)

    def test_cua_websocket_sua_truoc_roi_moi_luu(self):
        ma = main_family_source()
        cho_sua = ma.find('fixed = await speech_host.repaired(speech, vocabulary)')
        cho_luu = ma.find(
            'store.append_message(conv_sid, "user", user_message, client_msg_id=client_msg or None)'
        )
        self.assertGreater(cho_sua, 0, 'tin từ mic phải qua lớp sửa tên ở cửa WebSocket')
        self.assertGreater(cho_luu, cho_sua, 'sửa xong mới được lưu tin vào phiên')
        self.assertIn('"raw": raw_speech', ma, 'bong bóng phải nhận cả chữ thô, không sửa ngầm')

    def test_bo_nao_giong_doc_cau_theo_ngu_canh(self):
        loi_dan = voice_brain.SYSTEM_PROMPT
        self.assertIn('HIỂU CÂU THEO NGỮ CẢNH', loi_dan)
        self.assertIn("không nói người dùng đã nói 'Nauta'", loi_dan)
        self.assertNotIn('NGUYÊN VĂN', voice_brain.GHI_CHU_TAT_LOC)

    def test_bo_nao_chinh_cung_duoc_dan(self):
        import channel_context

        khoi_kenh = channel_context.build_channel_block('dashboard')
        self.assertIn('SPEECH RECOGNITION', khoi_kenh)

    def test_rao_chan_ban_viet_lai(self):
        for goc, de_nghi in VIET_LAI_NHAN.items():
            with self.subTest(nhan=goc):
                self.assertEqual(voice_brain.safe_transcript_rewrite(goc, de_nghi), de_nghi)
        for goc, de_nghi in VIET_LAI_BO.items():
            with self.subTest(bo=goc):
                self.assertEqual(voice_brain.safe_transcript_rewrite(goc, de_nghi), goc)


if __name__ == '__main__':
    unittest.main()
