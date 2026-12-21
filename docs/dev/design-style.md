# Phong cách giao diện của Naota: đọc file này trước khi vẽ màn nào

Nguồn của file: các lần sửa giao diện ở bản nguồn từ 28/06 tới 15/11/2026 (lấy từ commit,
`CHANGELOG.md` và chú thích trong mã), được đưa về NAOTA ở bản 1.43.0. Câu nào nằm trong ngoặc kép là
nguyên lời của chủ bản nguồn lúc yêu cầu sửa.

**Khi file này nói ngược luật của NAOTA thì theo NAOTA.** Cụ thể:
- Không tự ý bỏ tính năng. Muốn bỏ bất kỳ nút, dòng hay hiệu ứng nào cũng phải hỏi chủ NAOTA trước.
  Thanh trên cùng của NAOTA vẫn giữ nút Lịch sử và nút reset. Mục 11 có ghi bản nguồn đã bỏ hai nút
  đó, nhưng NAOTA không làm theo.
- Thanh bên, tên các trang và màu thương hiệu của NAOTA giữ nguyên như hiện tại.

Phạm vi: dashboard (`dashboard/`), trang HTML của các gói trong kho `naota-store`, và mọi trang HTML
làm ra cho chủ xem. Những luật cứng đã có test thì nằm ở `docs/quy-uoc-dev.md`. File này chỉ trỏ sang,
không chép lại.

Hai luật trong file đụng nhau thì luật có ngày mới hơn được giữ (xem mục 11).

---

## 0. Kiểm trước khi gửi

Việc nào có giao diện thì đi hết danh sách này rồi mới báo xong:

1. **Màn mới hay vẽ lại một màn:** đã có bản HTML cho chủ duyệt chưa? Bản đó phải dựng từ HTML sẵn có
   của Naota, không vẽ lại từ số không. Chỉ bỏ qua bước này khi chủ bảo làm thẳng.
2. **Chụp ảnh thật:** cả khổ điện thoại 390px lẫn máy tính, cả giao diện sáng lẫn tối. Không được tràn
   ngang. Không chữ nào bị cắt, bị đè hay nằm chồng lên ảnh.
3. **Kích cỡ:** chữ để đọc từ 16px trở lên. Ô nhập 16px, để iPhone không tự phóng to. Vùng bấm từ 44px
   trở lên.
4. **Gọn:** không lặp tiêu đề trang. Câu giải thích dài quá khoảng 100 ký tự thì cất vào nút (i).
5. **Thẳng hàng:** cả trang chung một mép trái, khoảng cách đều nhau, không thứ gì dính vào nhau.
6. **Nhấn mạnh:** chỉ in đậm thứ quan trọng. Icon đã đủ nghĩa thì bỏ chữ.
7. **Icon:** dùng bộ Lucide. Không dùng emoji, trừ 6 emoji để thả cảm xúc. Logo của hãng phải là logo
   thật.
8. **Chữ:** mọi chữ đi qua `t("...")` hoặc `localefmt.chu(...)`. Không có ký tự gạch ngang dài.
9. **Đồng bộ:** sửa khung chat thì sửa luôn cho mọi màn có khung chat, trong cùng một PR.
10. **Không làm rơi mất gì:** sửa chỗ này nhưng không được xoá nút, icon hay chức năng đang có ở chỗ
    khác.

---

## 1. Gu chung

- **Gọn, không phí chỗ.** Lời chủ: "Phải biết tiết kiệm không gian chứ em" (01/11). Thứ gì không cần
  thì bỏ: nút "làm xong" khi đã có dấu tích, nút loa, nút like, chuông, chỉ số thừa, dòng ghi chú.
- **Vuông vắn, đều đặn, thẳng hàng.** Lời chủ: "Anh hơi OCD với các bố cục, anh cần kiểu gọn gàng,
  vuông vức, đều nhau, thuận mắt. Em rất thường xuyên cho kiểu bay mỗi nơi một chỗ" (04/11).
- **Bấm ít.** Việc chính phải xong trong nhiều nhất 3 lần chạm. Dùng popup thay vì mở trang mới, kéo
  thả thay vì bày nhiều nút.
- **Bắt chước app người dùng đã quen,** đừng nghĩ ra kiểu lạ:
  - app Claude cho khung chat, chip và bảng chọn model, gợi ý câu trả lời bấm Tab;
  - Zalo cho nhắn tin và thả cảm xúc;
  - Facebook cho bình luận mở popup và ảnh bìa;
  - Skool cho phần đầu trang cộng đồng.
- **Ngay trong Naota, trang Nhiệm vụ là mẫu để theo.** Các trang Webhook, Link chia sẻ, GitHub, Models
  đều đã được làm lại "giống phong cách trang nhiệm vụ".
- **Đẹp, mới, mượt.** Chủ từng chê thẳng font "xấu và trông không được hiện đại", nét "răng cưa", icon
  "méo". Icon nào đang đẹp thì giữ lại ("nhớ giữ icon đẹp đấy nhé").
- **Màn rộng thì dùng hết bề ngang** (câu trả lời rộng tới 100ch), nhưng không được lỏng lẻo hay bắt
  cuộn ngang.
- **Sáng và rõ** thay vì tông ấm kiểu giấy cũ (chủ chọn hướng "Sáng và rõ" ngày 09/11).

## 2. Chữ

- **Font:** dashboard dùng Be Vietnam Pro, tự đặt trên máy chủ ở `dashboard/fonts/`, khai báo trong
  biến `--font` của `style.css`. Montserrat chỉ dùng cho chữ thương hiệu "NAOTA". Nút và ô nhập đều dùng
  font của app, không để trình duyệt tự chọn font.
- **Cỡ chữ để đọc:** thấp nhất là 16px (chữ chat, thẻ, nút, và mọi thứ trên điện thoại). Khung chat
  16px, giãn dòng 1.75. Thân bài trên trang của gói dùng 17px.
- **Ngoại lệ cho chữ phụ ở chỗ hẹp:** thanh bên, menu thư mục, cột việc, nhãn Node/Link được dùng
  12-14px. Chủ đã chê 16px là "to quá" ở mấy chỗ này (22/09, 16/10, 26/10). Đừng cố nhét 16px vào chỗ
  chật.
- **Độ dài dòng:** câu trả lời rộng tới 100ch.
- **In đậm** chỉ dành cho việc quan trọng hoặc đã quá hạn. Lời chủ: "cái nào cũng in đậm không thể hiện
  được sức nặng" (04/11).
- **Con số:** có dấu tách hàng nghìn, chỉ viết "K" khi từ 10k trở lên, viết gọn kiểu "3,8 ngày".
- **Chữ phải hiện đủ:** không cắt cụt tên, không đè lên ảnh, không có chữ nằm trên ảnh bìa làm che
  mất tên.

## 3. Điện thoại đi trước

Chủ thử trên iPhone, iPad và bản app thêm ra màn hình chính, và hay gửi ảnh chụp màn hình.

- **Khổ điện thoại:** từ 860px trở xuống thì thanh bên thành ngăn kéo, nội dung còn một cột. Không xếp
  kiểu hai hàng hai ô, vì "nhìn trên điện thoại rất khó" (15/09).
- **Bảng chọn, "xem thêm", nút (i):** trên máy tính là popup mở sát chỗ vừa bấm, trên điện thoại là
  bảng kéo từ dưới lên. Riêng trang Models dùng bảng kéo lên ở mọi cỡ màn (05/11).
- **Không có gì chỉ hiện ra khi rê chuột.** Trên điện thoại thì dùng nút luôn hiện, menu "..." hoặc
  nhấn giữ.
- **Sắp xếp bằng kéo thả;** trên điện thoại thì nhấn giữ rồi kéo. Không dùng mũi tên lên xuống (05/11).
- **Phần kỹ thuật:**
  - vùng bấm 44px;
  - ô nhập 16px;
  - chừa vùng an toàn bằng `env(safe-area-inset-*)`;
  - chiều cao màn hình tính bằng `100dvh`;
  - không có cuộn ngang;
  - bàn phím bật lên không được che ô nhập.
- **Lúc nào cũng có lối ra:** có nút đóng; nút Back đóng được ảnh, PDF, popup. Nút nổi không được che
  dòng cuối cùng.
- **Điện thoại làm giống máy tính** khi được ("làm giống bản máy tính luôn"). Chỉ ẩn trên điện thoại
  những thứ thật sự thừa ở đó ("chỉ ẩn ở điện thoại thôi, đừng ẩn ở máy tính").
- **Các nút chọn ở khung chat (22/11, thay cho luật 11/11):** trên điện thoại, model, mức suy nghĩ và
  vòng hạn mức là 3 nút tách riêng giống máy tính, chữ 13px để hiện đủ tên. Lời chủ: "ở điện thoại có
  đủ không gian để hiển thị để ấn thành 3 nút trên máy tính rồi, với cho text nhỏ hơn một chút ở điện
  thoại để có thêm thông tin". Bấm nút nào thì bảng kéo lên chỉ có phần của nút đó. Chữ trong bảng là
  15px (ô tìm vẫn 16px).
- **Khung chat kiểu Claude (21/11, sửa ngày 22/11):** trên máy tính, trong khung chỉ có một hàng gồm nút
  +, ô chữ, nút ghi âm và nút gửi. Chữ và các nút thẳng cùng một đường giữa ("text khởi đầu ngang hàng
  và ở giữa luôn nút + với các nút cho gọn"). Trên điện thoại thì hai dòng: ô chữ chiếm trọn dòng trên;
  dòng dưới có nút + bên trái, ghi âm và gửi bên phải ("ở điện thoại đẩy lên dòng bên trên thì sẽ phù
  hợp hơn"). Áp cho cả chat chính, Nhóm và Hội thoại. Bên dưới khung, ở ngoài viền, phía bên phải là
  model, mức suy nghĩ và vòng hạn mức.
- **Thư mục và repo nằm trong khay phía trên khung chat (22/11, thay cho luật 21/11):** lời chủ "đưa
  folder và repo github lên khung trên kiểu như này sẽ dễ nhìn hơn trên điện thoại" (kèm ảnh chụp app
  Claude). Thư mục đang ghim và repo nằm trong một khay xám dính vào mép trên của khung, hẹp hơn khung
  một chút, bo tròn hai góc trên. Chưa ghim gì thì khay ẩn. Khay có hàng riêng, nên trên điện thoại ghim
  cả hai vẫn thấy đủ tên (bỏ kiểu chỉ còn icon của ngày 21/11). Tên dài thì cắt bằng "…", nút X lúc nào
  cũng còn. Trang Nhóm vốn để chip thư mục và repo ngay trên ô nhập, nên giữ như cũ.
- **Viên ghim dưới khung chat có nút X (21/11):** lời chủ "cho anh nút x rõ ràng khi ghim ở khung chat
  cũng như ở trên mục lựa chọn". Viên thư mục và viên repo đi thành một nhóm: bấm tên thì mở bảng chọn,
  bấm nút X ở cuối thì bỏ ghim ngay trong một lần chạm. Nút X luôn hiện (nền tròn nhạt), không đợi rê
  chuột, kể cả khi hai viên chỉ còn icon. Trang Nhóm làm theo cùng kiểu.
- **Nút mục lục "≡ n/m" không được che tin nhắn.** Trên điện thoại nó đứng ở một hàng nhãn có sẵn: cạnh
  nút phóng to ở màn Naota, cuối thanh của trang Trò chuyện, cuối hàng tên cộng sự ở trang Cộng sự. Màn
  nào có khung chat mới thì chừa chỗ cho nó ở hàng đầu (`chat-marks.js`, `choNut`).
- **Nút cài app:** trong menu luôn có nút "Cài lên điện thoại"; cài rồi thì nút ẩn đi.

## 4. Màu, chế độ sáng và tối

- **Mặc định là giao diện sáng,** bất kể giờ nào. Lời chủ: "đừng để mặc định giao diện tối nữa" (05/11).
  Chế độ tối và chế độ tự đổi theo giờ chỉ là lựa chọn của người dùng (`localStorage["naota.theme"]`,
  `dashboard/theme.js`).
- **Màu chỉ được lấy từ biến trong `dashboard/style.css`,** không viết mã màu trực tiếp
  (`tests/python/test_theme_tokens.py`). Các màu chính:
  - màu nhấn cam `--accent`: #e85d1f ở chế độ sáng, #ff7a3c ở chế độ tối;
  - nền cam đặc dưới chữ trắng `--accent-solid`: #c2410c ở chế độ sáng;
  - màu tím phụ `--accent2`.
- **Nút phải nhìn rõ:** có viền, đủ độ tương phản chuẩn AA (chủ nói "nhiều nút vẫn hơi mờ", 25/10). Nút
  đứng cạnh ô nhập thì cao bằng ô nhập (`--ctl-h`).
- **Màu báo trạng thái:**
  - đỏ là đang cần bạn;
  - xanh dương là đang làm;
  - cam là đang chờ;
  - xanh lá là đã xong;
  - vàng hổ phách là model dự phòng đang chạy thay.
- **Tách nhóm bằng nền nhạt.** Lời chủ: "trắng tinh hết là dễ nhìn lẫn lộn" (04/11).
- **Thẻ có nền đặc, không trong suốt** (16/10).
- **Logo của hãng phải là logo thật,** nền trong suốt, to bằng logo đứng cạnh, nhìn rõ cả khi giao diện
  tối. Logo nào file gốc có nền trắng (như Zalo) thì cắt nền cho trong suốt và cắt sát viền
  (`logos/zalo-mark.png`). Không đặt logo trên ô trắng, không tự vẽ một hình na ná.
- **Mỗi bộ icon dùng một tông màu.**

## 5. Bố cục và độ dày đặc

- **Không lặp tiêu đề trang.** Phần tổng quan đầu trang chỉ cao một hàng. Luật đầy đủ nằm ở
  `docs/quy-uoc-dev.md`, mục "Tiêu đề trang chỉ có một lần".
- **Cả trang chung một mép trái.** Mục không có dấu sao vẫn thẳng hàng với mục có sao, không bị thụt
  vào.
- **Góc bo lồng nhau phải song song:** góc bên trong bằng góc bên ngoài trừ đi khoảng đệm. Trên điện
  thoại đừng bo tròn quá. Khung chat và thẻ lớn bo 24px.
- **Khoảng cách đều nhau,** không để thứ gì dính sát vào chữ (chủ nói "margin các thứ đang dính hết vào
  nhau", 05/11).
- **Hàng tóm tắt chỉ hiện con số,** chi tiết thì mở trong popup. Danh sách dài thì mỗi trang 20 mục, có
  ô tìm.
- **Ảnh, file, link của một cuộc chat làm giống Zalo.** Lời chủ ngày 19/11: "phần file với link trong
  nhóm cần phân trang ... zalo nó làm xem tất cả này xong ấn vào thì nó vào kho lưu trữ". Bảng Thông tin
  chỉ hiện vài mục mới nhất (6 ảnh, 3 file, 3 link) và một nút "Xem tất cả". Bấm vào thì "Kho lưu trữ"
  mở ra ngay trong bảng đó, có nút quay lại, các tab Ảnh/File/Link kèm số lượng, ô tìm, xếp theo ngày
  (ảnh xếp theo tháng) và có phân trang. Mẫu nằm ở tab Thông tin của trang Nhóm (`teams.js`,
  `assetsHtml`).
- **Sửa một đoạn chữ thì mở khung rộng, không dùng `prompt()` của trình duyệt.** Lời chủ ngày 19/11:
  "popup làm lại khi sửa để mở rộng ra dễ sửa". Mọi chỗ dùng chung `NaotaTextEdit.open(...)`
  (`dashboard/text-edit-dialog.js`): ô chữ tự giãn, có đếm ký tự, lựa chọn dạng chip, Ctrl+Enter để
  lưu; trên điện thoại là bảng kéo lên. Với danh sách dài, nút Thêm nằm cạnh ô tìm ở trên đầu, không
  nằm cuối danh sách.
- **Nội dung chi tiết thì mở popup, không thả xuống,** và popup đứng yên cho tới khi người dùng tự đóng.
  Danh sách ngắn, đơn giản thì mở ngay tại chỗ, không cần popup (07/11).
- **File (HTML, .md, PDF) mở ngay trong khung,** bấm thêm mới phóng ra toàn màn hình.
- **Phó nhóm phải nổi bật trong danh sách thành viên team.** Lời chủ ngày 18/11: "tag phó nhóm trong
  cài đặt team nổi bật lên một chút vì phó nhóm sẽ điều phối toàn bộ team". Phó nhóm đứng ngay dưới
  trưởng nhóm, có nền màu nhấn nhạt, viền trái màu nhấn và huy hiệu "Phó nhóm" có ngôi sao. Ảnh và chữ
  vẫn thẳng mép trái với các hàng khác.
- **Đã có cột lọc thì danh sách không chia nhóm thêm lần nữa.** Lời chủ ngày 20/11 ở trang Công cụ: "phần
  tất cả ấy không cần chia ra thành 3 phần mà thêm tag vào là được rồi, vì đã phân lại ở sidebar rồi
  mà". Mục Tất cả là một danh sách liền, xếp theo tên. Nguồn của mỗi dòng là một tag nhỏ; loại mặc định
  (có sẵn) thì không cần tag.
- **Nhiều người cùng làm thì gộp vào một hàng.** Lời chủ ngày 24/11 khi xem trang Nhóm trên iPhone:
  "làm sao thiển thị mấy icon có trên 1 hàng sát sát nhau và hiện chữ đang làm việc thôi ... muốn show
  ra lại ấn nút mũi tên đi lên để show". Từ hai người trở lên thì ảnh xếp chồng sát nhau, một câu đếm
  ("3 cộng sự đang làm việc") và một mũi tên lên ở cuối hàng. Bấm vào mới xổ danh sách từng người lên
  phía trên. Chỉ một người thì giữ một dòng có tên. Mẫu ở `teams.js`, `typingHtml`.
- **Trên điện thoại, khung trang bám theo chiều cao đo được, không bám `bottom: 0`.** Cùng ảnh ngày
  24/11, chủ hỏi "khoảng trắng ở dưới dài thế". `.cview` dùng `--app-h` giống khung chat chính, nên ô
  nhập luôn nằm sát vạch Home.
- **Mọi cột lịch sử dùng chung một khuôn project** (một cộng sự làm được nhiều dự án). Tab Lịch sử của
  cộng sự có đúng thanh project của trang Trò chuyện (cùng bảng chọn, cùng menu "...", cùng nút tạo),
  không dựng một bản thứ hai. Mỗi cột nhớ riêng project đang chọn, và số đếm là của chính danh sách đó.
  Khung chat của cộng sự hiện chip project ở thanh trên, cạnh nút mở cột phải. Lịch sử của quy trình thì
  không có project.
- **Tiêu đề nhóm trong danh sách không được trông giống một dòng mục.** Tiêu đề là một dải nền nhạt, có
  khoảng trống phía trên, tên in đậm kèm số mục. Ô tích "chọn cả nhóm" nằm ở mép phải, còn ô tích của
  từng mục nằm ở mép trái.
- **Hội thoại bình luận ghi tên khách.** Mỗi bình luận hiện tên người viết. Bên dưới mỗi bình luận là
  hàng nút **Trả lời** và **Nhắn riêng**, lúc nào cũng hiện. Nhắn riêng thì mở chat riêng với khách,
  không ghi vào hội thoại bình luận.
- **Bàn với cộng sự ngay bên cạnh việc đang làm.** Cột phải có hai tab đặt ở chỗ tiêu đề cũ (Thông tin,
  Bàn với Agent), và đầu cuộc chat có một nút mở nhanh. Tab chat rộng hơn tab thông tin. Những gì Agent
  đề xuất (tin gửi khách, bài học) hiện thành thẻ có nút; người bấm vẫn là chủ.
- **Đặt chỗ theo cách dùng:** thứ hay bấm ở trên, thứ nguy hiểm ở cuối. Khung viết bài và khung bình
  luận ghim ở chỗ dễ với tới.

## 6. Nút, icon và điều khiển

- **Dùng icon thay chữ** khi icon đủ nghĩa, không thêm chữ giải thích cho icon. Lời chủ: "icon lửa và số
  12 là được" (04/11).
- **Có từ 3 hành động trở xuống thì bày thẳng 3 icon,** không gom vào "...". Nhiều hơn thì dùng một nút
  "..." cho cả hàng. Hàng trong danh sách hội thoại cũng dùng một nút "..." như app Claude.
- **Nút hành động trong khung chat chỉ có icon.** Lời chủ ngày 27/11 ở khung chat Chatbot: "nút Naota
  soạn và nút gửi thì không cần ghi text, chỉ cần giữ icon ... hover vào thì hiển thị". Tên nút để trong
  `title` (hiện khi rê chuột) và `aria-label`, ở mọi cỡ màn hình. Khung chat chính và trang Nhóm vốn đã
  làm như vậy.
- **Con số đứng bên phải icon của nó.**
- **Bộ icon:** Lucide (`dashboard/icons.js`), cộng thêm hai icon riêng của Naota (ngôi sao linh vật và
  mạng nơ-ron). Biểu tượng của Naota là ngôi sao.
- **Trong danh sách:**
  - bỏ một mục bằng nút X;
  - đổi chỗ bằng kéo;
  - không có mũi tên lên xuống;
  - không có nút con mắt để ẩn hiện.
- **Danh sách chọn nhiều mục phải chống bấm nhầm (21/11, bảng chọn repo).** Lời chủ: "tìm xem khi thao
  tác có dễ bị chọn nhầm không". Mục đã chọn là một dòng KHÔNG bấm vào được, chỉ nút X ở cuối dòng mới
  bỏ được nó. Mục chưa chọn có dấu cộng, chạm một lần là thêm. Không dùng kiểu "chạm cả dòng để bật tắt
  dấu tích": dấu tích dễ bị hiểu là chỉ chọn một, và lỡ tay chạm một lần là mất mục. Thêm và bỏ là hai
  yêu cầu riêng, cái này lỗi thì không được làm hỏng cái kia.
- **Việc bị chặn vì có thể mất dữ liệu thì hỏi ngay trên dòng đó,** với hai nút: giữ lại, hoặc vẫn làm
  (màu đỏ, nói rõ sẽ mất gì). Không để một câu lỗi ở cuối bảng rồi người dùng hết đường xoay xở.
- **Ô tích có tác dụng ngay,** không bắt bấm thêm nút Lưu.
- **Ít lựa chọn thì dùng nút tròn (radio),** đừng dùng hộp thả xuống.
- **Nút nguy hiểm** (ngắt, xoá, chạy lại) đứng tách riêng, ở cuối, màu đỏ, không đặt sát những nút hay
  bấm như nút Chép.
- **Gợi ý nhỏ thì làm nhỏ:** mũi tên gợi ý chỉ là một dấu ">" nhỏ ngay sau chữ, không làm thành nút
  tròn (13/11).
- **Thao tác trên tin nhắn** xếp thành một hàng bên dưới bong bóng. Thả cảm xúc kiểu Zalo nằm ở góc bong
  bóng.
- **Cảm xúc người khác thả thì hiện giống Zalo:** một viên nhỏ nằm trên mép dưới của bong bóng, gần góc
  phải. Trong viên là các emoji đã thả (nhiều nhất đứng đầu, tối đa 3), rồi tới tổng số. Không in tên
  lên viên. Rê chuột (trên điện thoại là chạm) thì mở một thẻ trơn, mỗi dòng một emoji kèm tên người
  thả. Nếu góc bong bóng có nút Thích của chủ thì viên đứng sát bên trái nút đó.
- **Thẻ nào đang chờ bạn cũng phải trả lời được, không chỉ có mấy nút cố định** (17/11 với thẻ duyệt,
  19/11 với việc nhóm dừng giữa chừng: phải trả lời và trao đổi lại được). Cạnh nút quyết định có nút
  **Trả lời**, mở ô gõ ngay trên thẻ: chọn kiểu trả lời (làm tiếp, hỏi lại...), có gợi ý bấm nhanh,
  Ctrl+Enter để gửi, Esc để đóng. Câu trả lời hiện vào khung chat, phía trên có trích lý do. Dùng chung
  khung `.tm-ap-rp` của thẻ duyệt.

## 7. Câu chữ trên màn hình

- **Tiếng Việt như nói chuyện,** không thuật ngữ khó, không viết tắt lạ. Mô tả thì "ngắn gọn dễ hiểu
  thôi".
- **Dùng từ trung tính,** không gắn với một nghề nào. Lời chủ: "đừng có dùng tiền, đơn, đăng bài, nó cá
  nhân hoá với anh quá" (05/08).
- **Những tên gọi đã chốt:**
  - Cộng sự (không gọi là trợ lý);
  - trong team, **Trưởng nhóm** là bạn, tức người tạo team; **Phó nhóm** là cộng sự dẫn dắt team
    (không gọi là "điều phối", 17/11);
  - Mạng nơ-ron (không gọi là đồ thị);
  - Node, Link;
  - Tags;
  - "Của Naota" và "Của tôi";
  - Claude, Codex, Grok (không viết chữ CLI hay tên nội bộ);
  - Tài khoản bot;
  - **Naota soạn** là tên nút và chế độ để Naota viết sẵn câu trả lời cho khách (không gọi là "A.I.
    soạn"; lời chủ ngày 19/11: "đổi luôn chữ A.I. Soạn thành Naota Soạn").
- **Đặt tên theo lợi ích người dùng thấy được** ("Tiết kiệm token", chứ không gọi là "Chẩn đoán").
- **Xưng hô theo người dùng.** Chủ là "anh", đừng gọi là "chị".
- **Ngôn ngữ giao diện:** chỉ tiếng Việt và tiếng Anh, qua i18n (`docs/quy-uoc-dev.md`, mục "Chữ hiện
  lên màn hình").
- **Không dùng ký tự gạch ngang dài,** cả em dash lẫn en dash.
- **Báo lỗi:**
  - một câu bình thường nói chuyện gì đã xảy ra và cần làm gì;
  - không hiện JSON hay mã lỗi trần;
  - không bắt chủ làm việc mà chủ không tự sửa được.
- **Không im lặng:** nút bị ẩn thì phải nói vì sao; lỗi không được tự biến mất sau vài giây.
- **Thẻ "Cần bạn" phải nói việc cần làm và có nút để làm việc đó.** Ghi cách gỡ, đừng ghi tình trạng máy.
  Nút mở đúng chỗ cần sửa, và nút Thử lại phải chạy thật. Nút chỉ hiện khi bấm vào có ý nghĩa, và mang
  tên theo việc người dùng nhờ ("Nhờ kiểm tra lại"). Việc kẹt ở chỗ Naota không tự gỡ được thì sau vài
  ngày tự đóng kèm một tin báo, không nằm mãi trên màn hình.
- **Thẻ "Cần bạn" mở đầu bằng quyết định** (tab Công việc của cộng sự). Dòng đầu gọi tên việc phải làm
  ("Trả lời để chạy tiếp", "Nhận kết quả hay sửa lại", "Duyệt kết quả", "Cho phép làm thật") kèm đã chờ
  bao lâu. Thân thẻ kể ai nói gì (nguyên câu hỏi của cộng sự, từng chỗ máy tự kiểm thấy chưa đạt), rồi
  tới "Đã làm", để quyết được mà không cần mở việc ra. Nút giải quyết nằm ngay trên thẻ, với một nút
  chính nền cam đặc. Nút Mở và Huỷ việc ở chân thẻ, Huỷ đứng cuối và màu đỏ. Không lặp nhãn trạng thái
  mà tiêu đề khu đã nói, không có chip vai mặc định, không ghi tên cộng sự trong tab của chính cộng sự
  đó, đường dẫn file rút gọn thành tên file. Mẫu ở `dashboard/agent-jobs.js`, `askHtml`.
- **Thẻ "Đang chờ" nói rõ chờ cái gì** (tab Công việc của cộng sự). Không có nhãn trạng thái màu (tiêu
  đề khu đã nói rồi), viền xám vì chưa cần người dùng. Dòng lý do gọi tên việc đang chắn phía trước nếu
  có; chân thẻ ghi đã vào hàng bao lâu. Việc sẽ không tự chạy (khi AI tự vận hành đang tắt) thì không
  được trông như đang chờ bình thường: viền cam, nói rõ lý do, có nút gỡ ngay trên thẻ. Mẫu ở
  `dashboard/agent-jobs.js`, `waitHtml`.
- **Không để lộ dấu vết máy móc cho khách,** để khách thấy như có người thật đang trả lời.

## 8. Giải thích, hướng dẫn và trang trống

- **Giải thích dài thì vào nút (i).** Đây là luật cứng có test, ghi ở `docs/quy-uoc-dev.md`, mục "Chữ
  giải thích gập vào nút (i)". Bấm (i) thì popup mở cạnh nút; trên điện thoại là bảng kéo lên.
- **Giao diện tốt thì không cần ghi chú.** Chỉ để ngoài một câu ngắn khi có nguy cơ mất tiền hay mất dữ
  liệu.
- **Hướng dẫn từng bước:**
  - mỗi bước có số trong vòng tròn;
  - mỗi bước một câu;
  - chia tab theo nền tảng (ví dụ ChatGPT, Claude, Khác);
  - nói rõ dán vào đâu, không chỉ đưa ra một nút Chép.
- **Trang trống:** hiện nút tạo mới, hoặc gợi ý việc nên làm, chứ không chỉ một câu "chưa có gì".
- **Việc chạy nền phải nhìn thấy được nhưng gọn:**
  - một viên thuốc có popup;
  - khối công cụ đóng sẵn;
  - không đổ danh sách nhắc việc vào khung chat.
- **Báo câu trả lời mới tuỳ theo nơi đang xem** (chủ chốt ngày 16/11/2026). Cuộc chat nào có câu trả lời
  chưa đọc thì có chấm đỏ. Thanh chọn dự án và các dòng trong bộ chọn chỉ báo đỏ cho dự án KHÁC đang có
  câu trả lời chưa đọc. Dự án đang xem thì dùng chấm đỏ ở từng chat, không báo lặp ở thư mục. Mở một
  dự án không làm các chat trong đó thành đã đọc.
- **Chuông chỉ giữ những gì cần bạn; câu trả lời thì là chấm đỏ trên menu.** Chủ chốt ngày 19/11/2026:
  "câu trả lời của cộng sự, của trò chuyện và của team ... không cần thiết phải có những thông báo đấy,
  mình chỉ cần một dấu chấm đỏ ở bên phía menu". Câu trả lời nằm trong cuộc chat đã có chấm đỏ riêng
  (Trò chuyện, Cộng sự, Team) thì không vào chuông. Mục đó trên menu có chấm đỏ
  (`dashboard/rail-unread.js`), và nhóm menu đang gập cũng có chấm. Chuông chỉ còn: câu hỏi, xin duyệt,
  nhắc hẹn do chủ tự đặt, lỗi chủ phải sửa, và lần chạy tự báo có chuyện cần chủ ra tay. Việc chạy theo
  lịch mà trót lọt thì không báo. Tiêu đề thông báo nói KẾT QUẢ trong một dòng ngắn, không kể lại việc
  đang làm ("Em kiểm tra..."), và dòng dưới không lặp lại tiêu đề.
- **Thông báo trên điện thoại: cả hai dòng phải có ích.** Dòng 1 là kết quả kèm con số. Dòng 2 là việc
  chủ cần làm, không có thì để trống. Với câu trả lời chat, dòng 1 là tên cuộc chat, không dùng chữ
  "Naota". Chỉ rung khi chủ phải làm gì đó, việc đó gấp và chủ chưa biết. Tin đáng xem mà không gấp thì
  vào bản tin gộp. Mỗi ngày có giới hạn số lần rung (`server/push_policy.py`).
- **Dòng trạng thái trên cùng, kiểu điện thoại:** tận dụng thanh trống trên cùng để hiện tin gần nhất,
  giống thanh trạng thái của điện thoại, thật tối giản. Khoảng giữa thanh trên cùng (`#statusLine`,
  `dashboard/status-line.js`) có ba lớp:
  - **việc chạy ngầm** kéo dài hết dòng, nền xám nhạt, chỉ chấm xanh là có màu, thời gian chạy nằm ở mép
    phải. Việc bị kẹt có nền vàng và tam giác cảnh báo thay cho chấm, không gắn nhãn "chưa chạy". Bấm
    vào thì danh sách thả xuống, rộng bằng viên (tối đa 760px), mỗi việc một dòng;
  - **tin mới** trượt xuống phủ kín dòng, chỉ có chữ (không nhãn loại, không nút Mở), hiện 8 giây (trên
    điện thoại là 6 giây và phủ cả nút menu, chuông). Rê chuột vào thì tin đứng yên. Chỉ hiện tin cần
    chủ; kết quả của hội thoại đang mở thì không hiện; từ 3 tin trở lên thì gộp thành một dòng;
  - **lịch hẹn sắp tới** đếm ngược từ lúc nhắc tới lúc bắt đầu; khi đó việc ngầm lùi thành chip bên phải.
  Chỉ dùng màu khi cần chủ (vàng là kẹt, cam là tin mới và lịch hẹn). Bình thường thì giữ tông trầm.
- **Chuông chỉ là một biểu tượng ở mọi độ rộng màn,** số chưa đọc nổi ở góc trên.
- **Chuông là một danh sách với một nút lọc** (thay cho luật hai tab và "Đọc tất cả theo tab"; trên điện
  thoại hiện được nhiều chữ hơn). Tin chia theo Hôm nay, Hôm qua, Trước đó. Có bốn loại, mỗi loại một
  chấm màu nhỏ: đỏ là cần bạn, xanh lá là kết quả, xanh dương là nhắc hẹn, tím là tin từ Naota (có thẻ
  nền tím nhạt riêng). Mỗi tin là MỘT cột: một dòng nhỏ (chấm, loại, giờ, chấm cam chưa đọc, nút ⋯), rồi
  tới tiêu đề và mô tả, mỗi phần tối đa hai dòng, chạy hết bề ngang. Không có ô icon to, không có cột giờ
  bên phải. Các việc phụ (đã đọc, có ích, không cần báo, xoá) nằm trong nút ⋯; tin cần bạn có nút chính
  ngay trên thẻ. Bộ lọc bớt tin Naota Core và phần cài đặt bộ lọc nằm ở cuối menu lọc. "Đọc hết" chỉ đọc
  đúng loại đang xem. Mẫu ở `dashboard/bell-panel.js`.
- **Tạo động lực:** trang Nhiệm vụ có chuỗi ngày, sao, và gợi ý việc khi trống (kiểu trò chơi, 04/11).

## 9. Trang HTML của gói trong Naota Store

Trang mẫu là trang của gói `naota.gate` 2.2.2 (`packs/naota.gate/plugins/naota-gate/plugin.py`, hàm
`_trang_cai_dat`). Thứ tự các phần trên trang:

1. trạng thái: sẵn sàng, hoặc báo lỗi kèm cách sửa;
2. việc chính, với một nút lớn;
3. cài đặt dạng thẻ chọn;
4. danh sách, mỗi dòng có nút riêng;
5. phần ít dùng thì thu gọn lại;
6. vùng nguy hiểm đặt cuối cùng, viền đỏ.

Mọi lời giải thích nằm sau nút (i), đóng sẵn.

- Thân chữ 17px, thấp nhất 16px. Nút cao 48px. Không tràn ngang ở khổ 390px. Chụp ảnh cả chế độ sáng
  lẫn tối.
- JS của trang viết thành chuỗi thường và đọc đường dẫn từ một khối JSON, để khỏi phải nhân đôi dấu
  ngoặc trong f-string.
- **Chế độ sáng tối, màu và font đi theo dashboard** (từ `naota.gate` 2.2.2):
  - một đoạn script trong `<head>` đọc `localStorage["naota.theme"]`, tính giống hệt đoạn đầu của
    `dashboard/index.html`; người dùng chưa chọn thì là sáng;
  - màu lấy theo biến của `dashboard/style.css`;
  - font Be Vietnam Pro tải từ `/static/fonts/fonts.css`, mở được cả khi chưa đăng nhập.

  Trang của gói mới thì chép `_JS_GIAO_DIEN` và `_CSS` từ gói đó. Không dùng `prefers-color-scheme`.

## 10. Làm thiết kế cùng chủ

- **Xem kỹ ảnh chụp chủ gửi,** vì đó chính là bản mô tả lỗi.
- **Tự soi lỗi trước:** liệt kê những chỗ chưa ổn của màn hiện tại, rồi mới đề xuất. Chủ hay giao việc
  kiểu "tự phản biện và thiết kế lại".
- **Duyệt trước rồi mới viết mã:** màn mới hay vẽ lại thì làm bản HTML cho chủ duyệt trước. Lời chủ:
  "quên không bảo em thiết kế html trước đã, rồi mới code" (05/11). Dựng từ HTML sẵn có của Naota, không
  vẽ lại từ đầu.
- **Gửi ảnh trước và sau** ở khổ điện thoại, kèm danh sách ngắn những gì đã đổi.
- **Không vẽ lại thứ đã có.** Lời chủ: "độ sâu suy nghĩ có thiết kế rồi mà đừng thiết kế lại nó nữa".
  Có rồi thì dùng lại, đừng chép nguyên một bản sao.
- **Sửa một màn thì soát mọi màn giống nó** ("Rà lại luôn tất cả màn") và sửa cùng một lúc.
- **Báo cáo ngắn, đọc vừa màn điện thoại.** Chủ quyết nhanh ("merge luôn"). Có đường sửa đơn giản hơn
  thì bỏ mã đi (như lần vệt mờ trên iOS ngày 09/11).

## 11. Những lần chủ đổi ý: lần mới nhất được giữ

| Chuyện gì | Lúc trước | Hiện giờ |
|---|---|---|
| Giao diện mặc định | tối, sau đó tự đổi theo giờ 06:00-18:00 | **luôn sáng, mọi giờ** (05/11) |
| Bề ngang câu trả lời | 76 ký tự, sau đó 72 | **tới 100ch** (09/11) |
| Cách trả lời trong chat | như văn nói, không có bảng | **trình bày cho mắt dễ đọc**, có bảng khi cần so sánh (09/08) |
| Thả cảm xúc | 6 nút kèm bảng chọn lý do | **một nút like kiểu Zalo**, bỏ bảng lý do |
| Cảm xúc của trợ lý | chip "emoji + tên" dưới bong bóng | **viên emoji kèm số kiểu Zalo**, tên hiện trong thẻ khi rê chuột |
| Menu linh vật | mũi tên và nút con mắt | **kéo thả, mục nào cũng có nút X** (05/11) |
| Linh vật trên điện thoại | 150px | **100px** |
| Chữ nút "Cho sao" ở thanh bên | 16px | **13px** (16px là to quá) |
| Xưng hô mặc định | bạn/mình | **theo cách người dùng xưng** (14/09) |
| Ngôn ngữ giao diện | có cả tiếng Đức | **chỉ tiếng Việt và tiếng Anh** (08/11) |
| Sao ưu tiên | 3 sao mỗi ngày | **1 sao** |
| Dải công cụ cạnh nút chọn model | bỏ hẳn | **chỉ còn 3 công cụ dùng gần nhất** |
| Tên vai trong team | trưởng nhóm, sau đó là điều phối | **phó nhóm** cho cộng sự dẫn team, **trưởng nhóm** là bạn (17/11) |
| Model, mức suy nghĩ, hạn mức ở khung chat trên điện thoại | gộp vào một viên, mở ra một bảng có cả ba (11/11) | **3 nút riêng giống máy tính, nút nào mở bảng của nút đó, chữ nhỏ hơn** (22/11) |
| Khung chat trên điện thoại | một hàng gồm +, ô chữ, ghi âm, gửi (21/11) | **hai dòng: ô chữ ở trên; dưới là + bên trái, ghi âm và gửi bên phải**; máy tính vẫn một hàng (22/11) |
| Chip repo GitHub ở khung chat | trong hàng nút, rồi thành một dải trên khung, rồi xuống dưới khung bên trái (21/11) | **khay xám dính trên mép khung, chung với thư mục ghim, hiện đủ tên cả trên điện thoại** (22/11) |
| Bảng chọn repo | chạm cả dòng để bật tắt dấu tích | **dòng đã chọn có nút X, dòng chưa chọn có dấu cộng**; viên dưới khung chat cũng có nút X (21/11) |
| Viên việc chạy ngầm ở chat chính | một viên một dòng nằm trên khung nhập (15/10) | **dòng trạng thái trên cùng, kéo hết dòng, có ở mọi trang** (29/11) |
| Chuông thông báo | hai tab Của tôi, Tin tức cộng tab Bộ lọc; "Đọc tất cả" lúc đầu đọc cả hai tab, sau đó theo từng tab (29/11) | **một danh sách có nút lọc, "Đọc hết" theo loại đang xem** (29/11) |
| Việc team đang chờ bạn trong khung chat | thẻ dài ở đầu khung chat | **viên thuốc một dòng trên khung nhập**, giống việc nền ở chat chính, tự ẩn khi bạn đã nhắn sau lúc việc dừng (17/11) |

## 12. Lời chủ theo từng ngày

Dùng để tra nhanh khi gặp lại một chuyện cũ. Bản đầy đủ nằm trong commit và PR tương ứng.

- **31/07**, về phần mô tả: "các phần mô tả không cần thiết phải dài đến thế, ngắn gọn dễ hiểu thôi".
- **05/08**, về từ ngữ: "đừng có dùng tiền, đơn, đăng bài, nó cá nhân hoá với anh quá".
- **06/08**, khung brain thì "quá bé không thấy gì cả".
- **07/08**, về giãn dòng: "muốn xuống cách dòng nhiều hơn chứ đọc khó quá".
- **15/09**, về bố cục điện thoại: "hai hàng hai ô nhìn trên điện thoại rất khó".
- **18/10**, về lời giải thích: "có quá nhiều dòng giải thích, anh muốn các dòng giải thích đấy gọn lại
  trong chữ (i)".
- **25/10**, về nút: "nhiều nút vẫn hơi mờ".
- **27/10**, về trang team: "uxui nhìn điện thoại trong phần team loạn lắm".
- **29/10**, về nút (i): "phải hiện popup chứ không phải hiện tooltip bên dưới".
- **01/11**, ba ý:
  - về tiêu đề: "đừng lặp lại tiêu đề, thật tốn diện tích hiển thị";
  - về popup: "popup lên chứ không drop xuống";
  - về phạm vi sửa: "Rà lại luôn tất cả màn".
- **04/11**, bốn ý:
  - về bố cục: "anh hơi OCD với các bố cục";
  - về góc bo: "đường bo với đường của chấm tròn phải đều nhau kiểu song song";
  - về in đậm: "cái nào cũng in đậm không thể hiện được sức nặng";
  - về nền: "trắng tinh hết là dễ nhìn lẫn lộn".
- **05/11**, năm ý:
  - về chế độ màu: "giao diện sáng là màn mặc định";
  - về sắp xếp: "kéo lên kéo xuống được chứ không phải mũi tên";
  - về cách làm: "quên không bảo em thiết kế html trước đã";
  - về logo: "cần có logo đúng của các nhà cung cấp";
  - về khung chat: "từ lần sau các thay đổi về giao diện khung chat là phải rà soát lại toàn bộ các màn
    khác".
- **06/11**, về nút: "các button làm thành icon như phong cách trang nhiệm vụ"; còn nút lịch sử và
  reset thì "không cần thiết" nên bỏ.
- **07/11**, dòng vai trò màu xám thì "vừa xấu vừa không đọc được thông tin gì cả".
- **09/11**, ba ý:
  - về bề ngang: "anh muốn kéo rộng ra để tận dụng màn hình";
  - về điện thoại: "làm giống bản máy tính luôn";
  - về icon: "nhớ giữ icon đẹp đấy nhé".
- **10/11**, hai ý:
  - về sắp xếp: "chỉ cần nhấn giữ kéo thả thôi sao phải khổ nhiều nút vậy";
  - về ảnh: "làm 1 ảnh to rồi thêm slide ở cuối".
- **11/11**, điện thoại thì "gọn hơn"; trang quản trị gói thì "ôi nhìn admin gói này trông kinh khủng
  quá, tự phản biện và thiết kế lại".
- **13/11**, hai ý:
  - về tab: "không cần hiện chữ tab đâu em, và nhớ phải giữ lại các nút khác";
  - về mũi tên: "mũi tên nhỏ theo kiểu > thôi".
- **14/11**, popup chọn model thì "bị nhảy lên trên khá xa với khung".
- **15/11**, hai ý:
  - về hướng dẫn: "các phần thông tin hướng dẫn làm gọn lại nút i và các bước nhìn dễ đọc";
  - về cách làm: "tự phản biện lại ux ui trang này rồi thiết kế lại".
- **16/11**, hai ý:
  - về việc của team: "cải tiến phần việc của team giống trải nghiệm của trang nhiệm vụ ... ux ui có
    nhiều icon ít button";
  - về việc đã xong: "click vào việc đã hoàn thành thì phải có 1 tóm tắt những gì đã làm".
- **17/11**, năm ý:
  - về thông tin việc: "các thông tin này có thể co gọn lại và để xuống dưới giống như việc kanban nền
    chạy";
  - về tên vai: "chữ điều phối đổi thành phó nhóm và người tạo ra nhóm mặc định là trưởng nhóm";
  - về thông báo: "khi đã nhắn ở khung chat xử lý vấn đề thông báo rồi thì phải tự tắt cái thông báo đó
    đi";
  - về tag: "mấy cái phần chia việc với Làm này cũng cần làm kiểu tag trông cho đẹp, chia việc trên 1
    dòng thôi";
  - về thứ tự tab: "thứ tự sẽ là Việc, thông tin, rồi mới đến team" (chưa có việc thì mở tab Thông tin).
- **21/11**, về repo GitHub: "ở phần github repo cho anh nút x rõ ràng khi ghim ở khung chat cũng như ở
  trên mục lựa chọn, tìm xem khi thao tác có dễ bị chọn nhầm không".
- **22/11**, ba lần góp ý:
  - chữ gợi ý ô chat nằm cùng hàng với nút + và ghi âm thì "không phù hợp ... ở điện thoại đẩy lên dòng
    bên trên thì sẽ phù hợp hơn"; thông báo có link dài thì "bị tràn viền";
  - khung Effort thì "đang bị lệch"; điện thoại thì "có đủ không gian để hiển thị để ấn thành 3 nút trên
    máy tính rồi";
  - về khay: "anh muốn đổi lại đưa folder và repo github lên khung trên kiểu như này sẽ dễ nhìn hơn trên
    điện thoại".
- **27/11**, nút "Naota soạn" và "Gửi" ở khung chat Chatbot thì "không cần phải ghi text, chỉ cần giữ
  icon thôi ... hover vào thì hiển thị cái thông tin chức năng lên là được".
- **09/12**, thẻ "Cần bạn" mở đầu bằng quyết định và giải quyết được ngay trên thẻ; thẻ "Đang chờ" nói
  rõ chờ cái gì, và gỡ được khi AI tự vận hành đang tắt.
