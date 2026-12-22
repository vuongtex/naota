---
name: HTML sang Webcake
description: Đổi một trang HTML thành file .pke để mở và sửa tiếp trong Webcake, giữ nguyên màu, cỡ chữ, ảnh và bố cục như bản gốc.
name_en: "HTML to Webcake"
description_en: "Converts an HTML page into a .pke file you can open and keep editing in Webcake, with the original colours, font sizes, images and layout intact."
group: Marketing
---

# Đưa trang HTML vào Webcake (file .pke)

## Khi nào dùng

Người dùng có một trang HTML và muốn sửa tiếp nó trong Webcake. Họ hay nói:

- "chuyển file html này sang webcake", "đổi html thành pke"
- "tạo file webcake từ html", "html to webcake", "convert html sang webcake"
- "làm landing này thành file sửa được trên webcake"
- "bài sales page vừa viết đưa lên webcake"

## Webcake khác HTML ở chỗ nào

Đọc phần này trước, vì nó quyết định cái gì giữ được, cái gì phải dựng lại.

- Một file `.pke` là `base64( MessagePack( envelope ) )`. Bên trong, `envelope.source` là
  **page_source** của trình sửa Webcake, gồm `settings, popup, page, options, cartConfigs`.
- Trang Webcake không chảy theo dòng như HTML. Mỗi phần tử đứng ở một **toạ độ pixel cố định**:
  `top/left/width/height` ghi riêng cho khổ mobile (rộng 420) và khổ desktop (rộng 960).
- Do đó **bố cục được dựng lại**: các section xếp chồng từ trên xuống, trong đó có hàng chia cột.
- **Màu, cỡ chữ, line-height, letter-spacing, ảnh, chữ và thứ tự** thì lấy thẳng từ nguồn. Bộ
  công cụ tính CSS thật của từng phần tử, không đoán bằng mắt. Hãy nói rõ ranh giới này với
  người dùng.
- Trang HTML mà Webcake đã xuất bản thì không còn source để sửa. Phần chữ và ảnh vẫn đọc lại được.

## Bộ công cụ

Các script nằm trong thư mục `tools/`, ngay cạnh file SKILL.md này. Chỉ cần `node`, không phải
cài gói npm nào.

| Script | Việc nó làm | Cách gọi |
|---|---|---|
| `webcake-from-html.js` | HTML ra spec.json. Tính CSS thật (biến `var(--x)`, `clamp()`, `@media`, class, style viết trong thẻ), nhận ra section, tiêu đề, đoạn chữ, ảnh, nút, form, bảng giá, thẻ, hàng nhiều cột, rồi in danh sách cảnh báo | `node tools/webcake-from-html.js trang.html spec.json [--name "Tên trang"]` |
| `webcake-build.js` | spec.json ra .pke, xong tự chạy lint. Có `--check` thì thoát mã 1 khi lint còn lỗi | `node tools/webcake-build.js spec.json out.pke [--check]` |
| `webcake-lint.js` | Soát bố cục (phần tử chồng nhau, tràn khỏi section, khoảng trống thừa) và độ tương phản giữa chữ với nền | `node tools/webcake-lint.js out.pke` |
| `webcake-preview.js` | Vẽ page_source ra HTML tĩnh giống canvas Webcake, để xem trước khi giao | `node tools/webcake-preview.js out.pke previewBase [--debug]` |
| `webcake-pke.js` | Mã hoá và giải mã .pke theo hai chiều | `decode file.pke file.json` hoặc `encode file.json file.pke` |
| `webcake-html.js` | Thư viện đọc HTML và CSS mà các script trên dùng chung. Không gọi trực tiếp | |

Có sẵn hai ví dụ: `examples/salepage-mau-spec.json` là một spec viết tay đúng chuẩn,
`examples/sample.html` là một trang HTML nguồn nhỏ.

## Các bước làm (đủ cả 7 bước)

1. **Lấy HTML nguồn.** Người dùng gửi file `.html` hoặc dán mã. Mã dán vào thì ghi ra một file tạm
   trước đã.
2. **Chuyển tự động:** `node tools/webcake-from-html.js trang.html spec.json`.
   Đọc kỹ mục **"CAN LUU Y"** ở cuối phần in ra. Đó là những thứ không mang sang được: ảnh nằm trên
   máy, svg hay canvas, hiệu ứng hover, CSS nằm ở file ngoài. Không được lờ đi rồi giao file thiếu.
3. **Xem lại spec và sửa tay** chỗ máy không tự biết: `ratio` của ảnh không ghi kích thước,
   section nào nên gộp hay tách, nút nào là nút kêu gọi chính. Bước này để trang **đẹp hơn**.
   Phần **giống bản gốc** thì máy đã làm xong ở bước 2.
4. **Build:** `node tools/webcake-build.js spec.json out.pke`.
5. **Lint phải còn 0 ERROR.** Còn chữ chồng, phần tử tràn, chữ chìm vào nền thì sửa spec và build
   lại. Không giao file đang lỗi. Cảnh báo tương phản thấp cũng nên sửa, vì chữ đó khó đọc thật.
6. **Xem trước:** `node tools/webcake-preview.js out.pke preview`, rồi mở `preview.desktop.html` và
   `preview.mobile.html`. Nếu chụp được màn hình, đặt cạnh trang gốc để so thứ tự section, màu nền
   từng dải, cỡ tiêu đề, chỗ đặt ảnh. Lệch chỗ nào thì sửa spec rồi làm lại từ bước 4.
7. **Giao file:** để `out.pke` cạnh file HTML gốc hoặc trong vault, gắn link markdown để người dùng
   tải. Báo cáo ngắn: có bao nhiêu section, đã soát những gì, nhắc họ "upload lên Webcake để sửa",
   và kể các giới hạn ở cuối tài liệu này.

## Cấu trúc spec.json

```json
{
  "name": "Tên trang",
  "title": "Tiêu đề SEO",
  "description": "Mô tả SEO",
  "font": "Montserrat",
  "favicon": "https://... (không bắt buộc)",
  "extraScript": "JS chạy lúc xem trước và xuất bản, ví dụ đồng hồ đếm ngược",
  "extraCss": "CSS thêm lúc xuất bản",
  "theme": {
    "colors": {
      "ink": "rgba(242,240,232,1)",
      "amber": "rgba(232,168,92,1)",
      "cta": "linear-gradient(...)"
    },
    "text": { "color": "$soft", "size": 16 },
    "heading": { "color": "$ink" },
    "badge": {
      "color": "$amber",
      "bg": "rgba(232,168,92,0.08)",
      "borderColor": "rgba(232,168,92,0.35)"
    },
    "card": {
      "bg": "$cardBg", "borderColor": "$line", "radius": 16,
      "titleColor": "$ink", "textColor": "$soft"
    },
    "button": { "bg": "$cta", "color": "$bg0", "radius": 99, "size": 17 },
    "textMaxWidth": 700,
    "headingMaxWidth": 800,
    "cardMaxWidth": 800
  },
  "sections": [
    {
      "name": "hero",
      "background": "$bg0 hoặc một chuỗi CSS gradient",
      "padTop": 56,
      "gap": 18,
      "padBottom": 56,
      "elements": []
    }
  ]
}
```

**Gọi màu theo tên.** Viết `"$ten"` khi cả giá trị là một màu, hoặc `${ten}` khi màu nằm giữa một
đoạn html dài. Công cụ thay nó bằng `theme.colors.ten`. Tên không có trong bảng màu thì chuỗi giữ
nguyên, nên một chuỗi như "$50" không bị hỏng.

**Giá trị mặc định theo loại.** Mỗi mục `theme.text/heading/badge/card/button/testimonial/priceTable/guarantee/progress/divider/ctaBlock`
là mặc định cho loại phần tử cùng tên. Phần tử chỉ cần ghi trường nào khác mặc định.

### Phần tử đơn

| kind | Trường chính | Ghi chú |
|---|---|---|
| `heading` | `text` (cho phép HTML nội dòng), `size`, `tag` là h1, h2 hay h3, `align`, `kicker`, `lineHeight`, `letterSpacing` | `kicker: "01"` thêm một nhãn tròn nhỏ phía trên |
| `text` | `html`, `size`, `color`, `align`, `maxWidth`, `lineHeight`, `letterSpacing` | Mặc định bó về `textMaxWidth` (khoảng 700) và đặt khối ở giữa |
| `image` | `src`, `ratio` (rộng chia cao), `width` từ 0 tới 1, `widthMobile`, `radius`, `boxShadow` | |
| `button` | `text`, `href` hoặc `scrollTo`, `width`, `bg`, `color`, `radius`, `boxShadow`, `animation` | Quầng sáng lấy theo màu nền. Chữ dài thì nút tự cao lên |
| `badge` | `text`, `align`, `bg`, `color`, `borderColor`, `padX`, `padY` | Chữ dài thì tự giảm cỡ, vẫn dài thì xuống dòng và nhãn cao lên |
| `card` | `icon`, `iconTop`, `title`, `text`, `accent`, `pad`, `align`, `maxWidth` | Hộp nền bo góc, có tiêu đề và mô tả |
| `divider` | `width` từ 0 tới 1, `color`, `thickness` | Đường kẻ mảnh ở giữa |
| `progress` | `value` từ 0 tới 1, `width`, `label`, `fillColor`, `trackColor`, `glow` | Thanh tiến độ |
| `priceTable` | `title`, `rows: [{label, price}]`, `total`, `strike`, `today` | Bảng giá trị, có dòng tổng và dòng giá gạch |
| `testimonial` | `quote`, `author`, `stars` từ 1 tới 5 | Tự nằm trong một thẻ |
| `guarantee` | `icon`, `title`, `text` | Biểu tượng lớn bên trái, chữ bên phải |
| `ctaBlock` | `text`, `href`, `sub`, `arrow`, cộng mọi trường của `button` | Gom mũi tên, nút và dòng chữ phụ thành một khối |
| `spacer` | `height` | |
| `window` | `title`, `lines: [{who: "you\|bot", text}]` | Khung giống cửa sổ chat |
| `form` | `fields`, `submitText`, `submitBg`, `redirect` | Các ô nhập và nút gửi |

Loại nào cũng nhận thêm `customCss`: các khai báo CSS thuần cho riêng phần tử đó, đi vào
`specials.custom_css` của Webcake. Chỉ dùng cho phần **nhìn thấy**: gradient, bóng, bo góc,
filter, transition. **Không** đặt `position/top/left/width/height/display/flex/grid` ở đây. Các
thuộc tính đó đè lên hộp toạ độ cố định của canvas và làm vỡ bố cục, nên công cụ báo lỗi ngay.

### Phần tử bố cục (để trang không chỉ có một cột)

- `row` `{ "gap": 44, "valign": "center", "cols": [ {"w": 0.55, "items": []}, {"w": 0.45, "items": []} ] }`:
  trên desktop các cột đứng cạnh nhau, trên mobile tự xếp dọc.
- `hero` `{ "side": "right|left", "mediaW": 0.4, "media": {một phần tử ảnh hoặc window}, "items": [] }`:
  cách viết ngắn cho kiểu "chữ một bên, hình một bên".
- `cardsRow` `{ "gap": 18, "cards": [ {icon,title,text} ] }`: một hàng thẻ rộng bằng nhau.
- `testimonialRow` `{ "items": [ {quote,author} ] }`: các lời cảm nhận đặt ngang hàng.
- `iconRow` `{ "items": [ {icon, text} ] }`: một hàng biểu tượng, mỗi cái kèm chú thích ngắn.

## Soát độ đẹp trước khi giao

1. **Nền đổi nhịp:** section nền đậm xen section nền nhạt. Nhiều nhất một radial-gradient làm điểm
   nhấn cho hero và một cho khối giá.
2. **Mỗi trang ít nhất 3 kiểu bố cục** (hero hai cột, hàng thẻ, bảng giá, lời cảm nhận...). Không để
   cả trang một cột.
3. **Dòng chữ vừa mắt:** đoạn văn không quá khoảng 90 ký tự một dòng. `textMaxWidth` lo việc này.
4. **Cỡ tiêu đề theo một thang:** ví dụ trên desktop h1 42, h2 31, h3 19. Mobile tự nhân khoảng 0.84.
5. **Khoảng cách là bội số của 8** cho padTop, padBottom, gap. Không cắt mỗi dòng thành một section.
6. **Nút kêu gọi lặp lại 2 đến 3 lần**, cùng màu, cùng độ bo. Nút chính phải nổi nhất trang.
7. **Lint 0 ERROR và đã xem trước cả hai khổ:** không chữ chồng, không hở nền, không chữ chìm.

## Quy tắc khi chuyển

- **Chữ nhấn:** dùng thẻ nội dòng trong html, ví dụ `<span style='font-weight:700;color:${ink};'>...</span>`.
  Giá gạch: `<span style='text-decoration:line-through;'>...</span>`. Xuống dòng bằng `<br>`, không
  lồng thẻ `<p>`.
- **Chữ tô gradient:** `<span style='background:linear-gradient(...);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;'>`.
  Đoạn HTML này nằm trong `specials.text` nên chạy bình thường. Nó không giống `styles.background`,
  là nền của cả khối chữ.
- **Màu:** viết dạng `rgba(r,g,b,a)` hoặc gọi tên `$ten`. Nút nổi bật thì dùng gradient.
- **Ảnh:** Webcake tải ảnh theo đường link công khai. Ảnh trên máy hay ảnh base64 thì phải **báo
  người dùng** tải ảnh lên rồi thay `src`, nếu không ô ảnh sẽ trống. Lint cũng bắt lỗi này.
- **Đo chữ:** công cụ có bảng độ rộng của từng ký tự Montserrat, đo thật trên Chromium, đúng cho cả
  tiếng Việt, chữ hoa, emoji và số. Nó tính cả `line-height`, `letter-spacing`, đoạn span đổi cỡ
  chữ, rồi chừa thêm 1,5% cho chắc. Font khác Montserrat thì kém chính xác hơn, cứ xem trước mà soát.
- **Script và CSS chạy động:** `extraScript` và `extraCss` đi vào mục Cài đặt > HTML/JavaScript của
  Webcake. Chúng **chỉ chạy khi Xem trước hoặc Xuất bản**, không chạy trong trình sửa, nên dặn người
  dùng bấm Xem trước mới thấy.
- **Không dùng ký tự em dash** ở bất cứ đâu (chữ trên trang, spec, báo cáo). Dùng dấu "-".

## Khi cần làm sâu hơn

Muốn tự kiểm soát hết (nhóm lồng nhau, popup, ô radio hay checkbox chọn sản phẩm) thì tự dựng cả
object `source` (`{settings, popup, page, options, cartConfigs}`) đúng cấu trúc node của Webcake,
ghi ra file JSON, rồi chạy:
`node tools/webcake-pke.js encode source.json out.pke` (thêm `--name` và `--owner` nếu cần).

Nếu máy đã nối **Webcake Landing MCP** thì có đường thứ hai: dựng trang thẳng trên tài khoản bằng
`create_page`, `add_section`, `validate_page`. Đường đi qua file `.pke` dùng khi chưa nối MCP, hoặc
khi người dùng muốn có một file để tự tải lên.

## Giới hạn phải nói thẳng với người dùng

- Bố cục được dựng lại theo các section xếp dọc và hàng nhiều cột. Vị trí từng pixel của HTML gốc
  không được chép y hệt.
- Hiệu ứng nền chuyển động (canvas, quả cầu mờ, svg) không mang vào trình sửa được.
- Hiệu ứng `:hover` phải tự thêm lại trong Cài đặt > CSS.
- Ô radio hay checkbox chọn sản phẩm (gắn `product_id`/`variation` của Pancake) không tự tạo được.
  Người dùng thêm trong Webcake sau khi tải file lên.

Nên tải thử file `.pke` lên trước. Lệch chỗ nào thì chỉnh spec rồi build lại.
