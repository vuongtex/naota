# Giấy phép của phần mềm bên thứ ba

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/third-party-licenses.md)*

NAOTA do Hoàng Ngọc Vương làm ra và giữ quyền ([LICENSE](../LICENSE)), trừ các phần của người khác, mỗi phần giữ giấy phép riêng. Trang này liệt kê những phần đó mà chúng tôi biết: tên, giấy phép, nằm ở đâu, và NAOTA phải làm gì để đúng giấy phép. Thấy thiếu gì, bạn báo ở GitHub Issues để chúng tôi bổ sung. Kiểm ngày 23/12/2026, đọc từ thông tin đi kèm từng gói (metadata, tệp LICENSE) và trang chính thức của tác giả.

Có ba nhóm, khác nhau ở chỗ **ai mang phần mềm đó tới máy của bạn**:

- **NAOTA mang theo**: nằm sẵn trong kho mã hoặc trong ảnh Docker công khai. Phải đúng giấy phép phát lại.
- **Máy của bạn tự tải** từ nguồn chính thức lúc cài hoặc lúc chạy (pip, npm, script của hãng). NAOTA không phát lại các thứ này. Bạn dùng chúng theo điều khoản của chính hãng.
- **Không được phát lại**: Claude Code và vài gói trong Kho. NAOTA không mang theo bản nào; máy của bạn tải thẳng từ hãng, có màn hình đồng ý giấy phép khi cần.

## 1. Nằm sẵn trong kho mã NAOTA

| Thành phần | Giấy phép | Ghi chú |
|---|---|---|
| Alpine.js, force-graph, three.js, xterm.js, biểu tượng Tabler và Lucide, logo nhà cung cấp | MIT, ISC, CC0 | Danh sách đủ kèm dòng bản quyền: [dashboard/vendor/LICENSES.md](../dashboard/vendor/LICENSES.md) |
| Phông Be Vietnam Pro, Montserrat, Oswald | SIL OFL 1.1 | `dashboard/fonts/OFL.txt` |
| Từ điển phát âm CMUdict | BSD-2-Clause kiểu CMU | `server/data_phien_am/LICENSE-cmudict` |
| Một số phần mã chuyển thể từ Hermes Agent (Nous Research) | MIT | Đang có trong mã. Danh sách từng tệp: [NOTICE](../third_party/hermes-agent/NOTICE.md) |
| Một số phần mã chuyển thể từ Harness2 (Google Research) | Apache-2.0 | Có trong các bản tới 1.174.0. Đã bỏ hoặc viết lại, còn vài nhãn ngắn mà dữ liệu đã lưu cần tới: [NOTICE](../third_party/harness2/NOTICE.md) |
| Một số phần mã chuyển thể từ OpenMuse | MIT | Có trong các bản tới 1.174.0, đã viết lại: [NOTICE](../third_party/openmuse/NOTICE.md) |
| KaTeX, Mermaid (tải từ CDN khi vẽ công thức, sơ đồ) | MIT | Không nằm trong kho, trình duyệt tải lúc chạy |
| turndown 7.2.0, turndown-plugin-gfm 1.0.2 (tải từ CDN khi lưu ghi chú từ khung soạn thảo trực quan) | MIT, Copyright (c) 2017 Dom Christie | Không nằm trong kho, trình duyệt tải lúc chạy |

## 2. Trong ảnh Docker `ghcr.io/vuongtex/naota`

| Thành phần | Giấy phép | Phát lại được? | NAOTA đã làm gì |
|---|---|---|---|
| Debian (ảnh gốc `python:3.12-slim`), gồm bash, coreutils, thư viện C | Nhiều loại: GPL-2/3, LGPL, MIT... | Được | Giữ nguyên tệp bản quyền trong `/usr/share/doc/<gói>/copyright` |
| Python 3.12 | PSF-2.0 | Được | Có sẵn trong ảnh gốc |
| ca-certificates | MPL-2.0 (dữ liệu), GPL-2+ | Được | Như trên |
| curl | Giấy phép curl (kiểu MIT) | Được | Như trên |
| **git** | **GPL-2.0** | Được, kèm lời hứa cấp mã nguồn | [third_party/debian/README.md](../third_party/debian/README.md) |
| ripgrep | Unlicense hoặc MIT | Được | Không cần thêm gì |
| tini | MIT | Được | Như trên |
| **FFmpeg** (bản Debian dựng kèm x264, x265...) | **GPL-2.0 trở lên** | Được, kèm lời hứa cấp mã nguồn | NAOTA chỉ chạy nó như một chương trình riêng, không gộp mã. Lời hứa ở third_party/debian |
| Thư viện, phông chữ cho Chromium (`playwright install-deps`) | LGPL, MPL, MIT, OFL, GPL có ngoại lệ phông | Được | Như các gói Debian khác |
| Node.js 22 | MIT, kèm OpenSSL, V8, ICU | Được | Ảnh chép thêm `/usr/local/share/doc/node/LICENSE` |
| npm | Artistic-2.0, các gói con ISC, MIT, BSD | Được | Thư mục npm chép nguyên, giấy phép còn đủ |
| **Codex CLI** `@openai/codex` (cả binary Linux) | **Apache-2.0** | Được, phải kèm giấy phép và NOTICE | Gói npm không có hai tệp này, nên NAOTA để sẵn ở [third_party/openai-codex](../third_party/openai-codex/README.md) |
| zsh nằm trong gói Codex | Giấy phép Zsh (kiểu MIT) | Được | `third_party/openai-codex/zsh-LICENCE.txt` |
| bubblewrap (`bwrap`) nằm trong gói Codex | **LGPL-2.0 trở lên** | Được, kèm nguồn | Đường tới mã nguồn ở third_party/openai-codex |
| Các gói Python (mục 4) | Xem mục 4 | Được | Mỗi gói giữ tệp giấy phép trong `site-packages/*.dist-info` |

**Claude Code không còn trong ảnh, tính từ bản 1.175.0.** Xem mục 3. Các ảnh từ 1.174.0 trở về trước dựng khi Claude Code còn được cài sẵn.

## 3. Không được phát lại: máy của bạn tải thẳng từ hãng

| Thành phần | Giấy phép | Cách NAOTA làm |
|---|---|---|
| **Claude Code** (`@anthropic-ai/claude-code`) | Độc quyền của Anthropic, "All rights reserved", dùng theo Commercial Terms | Không có trong ảnh Docker. Lần khởi động đầu, container tự cài từ gói npm chính thức của Anthropic vào `/data`; npm không ra được thì lấy từ `downloads.claude.ai`, cũng của Anthropic. Bản mới tải riêng một chỗ, chạy thử được rồi mới thay bản đang dùng. Thẻ Claude Code trên trang Chọn Models báo "đang cài". Ảnh vẫn ghim một số bản như trước. Mất mạng thì bản đã cài vẫn chạy. Cài trên máy thường (Windows, macOS, Linux) thì bộ cài chạy `npm install -g` trên máy của bạn |
| Bản Claude Code giấu trong gói pip `claude-agent-sdk` (`_bundled/claude`) | Độc quyền của Anthropic | Ảnh Docker xoá thư mục `_bundled` ngay sau khi cài. Naota luôn đưa cho SDK đường tới Claude Code đã cài trên máy |
| Antigravity CLI (`agy`), Grok Build (`grok`) | Điều khoản riêng của Google, xAI | Container và bộ cài tự tải bằng script của chính hãng |
| Gói Kho **GitNexus** | PolyForm Noncommercial 1.0.0: chỉ dùng phi thương mại | Kho không chứa file. Khi bạn bấm Cài: đọc cảnh báo, tick đồng ý, máy bạn tải từ GitHub của tác giả |
| Gói Kho **Remotion** | Remotion License: công ty trên 3 người phải mua giấy phép công ty | Như trên, tải từ GitHub của Remotion |
| Plugin **claude-security** | Độc quyền của Anthropic, chỉ dùng cùng sản phẩm của Anthropic | Tick đồng ý, rồi Claude Code trên máy bạn tự cài từ kho plugin chính thức của Anthropic |

Cách Kho làm việc này: tệp kê khai của gói có hai mục `license_terms` (điều khoản, có bản Việt và Anh) và `fetch` (nguồn chính thức, máy chủ chỉ nhận mã commit đủ 40 ký tự). Không tick thì máy chủ từ chối cài. Mã ở `server/pack_fetch.py`.

## 4. Gói Python (requirements.txt)

Đọc từ metadata của 67 gói cài mới ngày 22/12/2026 (Python 3.11, Windows). Trên ảnh Docker (Linux) không có pywin32, có thêm uvloop (MIT hoặc Apache-2.0).

| Gói | Bản | Giấy phép |
|---|---|---|
| aiohappyeyeballs | 2.7.1 | PSF-2.0 |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT |
| aiosignal | 1.4.0 | Apache-2.0 |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| certifi | 2026.11.20 | **MPL-2.0** |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.3 | MIT |
| claude-agent-sdk | 0.2.202 | MIT (phần Python). Bản Claude Code đi kèm: độc quyền, xem mục 3 |
| click | 8.5.1 | BSD-3-Clause |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| **edge-tts** | 7.4.2 | **LGPL-3.0-only** (tệp srt.py: MIT) |
| et_xmlfile | 2.0.0 | MIT |
| fastapi | 0.141.1 | MIT |
| frozenlist | 1.8.0 | Apache-2.0 |
| gpsoauth | 3.0.1 | MIT |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httptools | 0.9.0 | MIT |
| httpx | 0.27.2 | BSD-3-Clause |
| httpx-sse | 0.4.3 | MIT |
| idna | 3.22 | BSD-3-Clause |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| lxml | 6.2.1 | BSD-3-Clause (wheel có thể kèm libiconv, LGPL-2.1) |
| mcp | 1.30.0 | MIT |
| multidict | 7.3.0 | Apache-2.0 |
| openpyxl | 3.1.5 | MIT |
| packaging | 26.2 | Apache-2.0 OR BSD-2-Clause |
| pillow | 13.0.0 | MIT-CMU (thư viện kèm theo đều giấy phép mở dễ dãi) |
| pip | 24.0 | MIT |
| propcache | 0.5.4 | Apache-2.0 |
| pycparser | 3.12 | BSD-3-Clause |
| pycryptodomex | 3.24.2 | BSD-2-Clause và phần thuộc phạm vi công cộng |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| PyJWT | 2.15.1 | MIT |
| pypdf | 6.21.4 | BSD-3-Clause |
| python-docx | 1.2.0 | MIT |
| python-dotenv | 1.2.2 | BSD-3-Clause |
| python-multipart | 0.0.31 | Apache-2.0 |
| python-pptx | 1.0.2 | MIT |
| pywin32 (chỉ Windows) | 312 | PSF-2.0 |
| PyYAML | 6.0.5 | MIT |
| referencing | 0.37.0 | MIT |
| requests | 2.34.2 | Apache-2.0 |
| rpds-py | 2026.9.1 | MIT |
| segno | 1.6.6 | BSD-3-Clause |
| setuptools | 65.5.0 | MIT |
| sniffio | 1.3.1 | MIT OR Apache-2.0 |
| sse-starlette | 2.4.1 | BSD-3-Clause |
| starlette | 1.6.0 | BSD-3-Clause |
| tabulate | 0.10.0 | MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| urllib3 | 2.8.1 | MIT |
| uv | 0.14.0 | MIT OR Apache-2.0 |
| uvicorn | 0.51.0 | BSD-3-Clause |
| watchfiles | 1.3.0 | MIT |
| websockets | 13.1 | BSD-3-Clause |
| xlsxwriter | 3.3.7 | BSD-2-Clause |
| yarl | 1.25.1 | Apache-2.0 |
| yt-dlp | 2026.12.12 | Unlicense |

**Không có gói nào theo GPL hay AGPL.**

## 5. Những gói cần lưu ý, và NAOTA làm gì

- **edge-tts (LGPL-3.0).** NAOTA gọi nó bằng `import` như một gói pip riêng, không chép, không sửa mã của nó (`server/routes/voice.py`, `server/stt_upgrade.py`, `server/voice_note.py`). Với LGPL như vậy là được dùng trong phần mềm đóng, với bốn điều kiện NAOTA đã giữ:
  1. Kèm giấy phép: tệp LGPL-3.0 và GPL-3.0 nằm sẵn trong `site-packages/edge_tts-*.dist-info/licenses/`, cộng trang này.
  2. Thư viện đứng riêng, ai cũng thay được bằng bản khác (`pip install edge-tts==...`).
  3. Mã nguồn: bản đúng số trên PyPI (https://pypi.org/project/edge-tts/) và https://github.com/rany2/edge-tts.
  4. [LICENSE](../LICENSE) của NAOTA ghi rõ không cấm sửa hay thay thư viện LGPL.
  Không cần tách edge-tts ra tiến trình riêng. Lưu ý khác, không phải chuyện giấy phép: edge-tts dùng dịch vụ đọc của Microsoft Edge không có tài liệu chính thức, nên có thể ngừng chạy bất cứ lúc nào.
- **certifi (MPL-2.0).** Dùng nguyên bản, không sửa tệp nào. Mã nguồn ở PyPI.
- **lxml** có thể kèm libiconv (LGPL-2.1) trong wheel. Dùng nguyên bản qua python-docx, python-pptx, thay được bằng gói khác.
- **yt-dlp** (Unlicense) phải cài đúng tên trần. Bản `yt-dlp[default]` kéo theo mutagen (GPL-2.0), nên requirements.txt có dòng nhắc.
- **git, FFmpeg và các gói GPL, LGPL khác trong ảnh Docker** chỉ chạy như chương trình riêng. Lời hứa cấp mã nguồn và danh sách gói của từng ảnh: [third_party/debian/README.md](../third_party/debian/README.md).

## 6. Máy của bạn tự tải lúc cài hoặc lúc chạy (NAOTA không phát lại)

- Bộ cài Windows (`Naota-Setup.exe`, dựng bằng Inno Setup, giấy phép Inno Setup) và macOS (`.dmg`) chỉ chứa script và biểu tượng của NAOTA. Git for Windows (GPL-2), Python (PSF), Node.js (MIT), uv (MIT/Apache-2.0) và các gói pip, npm đều do máy của bạn tải từ trang chính thức.
- Trình duyệt Chromium cho Playwright (BSD-3), cloudflared (Apache-2.0): tải khi bạn bật tính năng đó.
- Các kết nối MCP chạy bằng `npx` hoặc `uvx` (mcp-server-gsc, workspace-mcp, google-ads-mcp, @playwright/mcp...): tải khi bạn nối nguồn đó, mỗi cái theo giấy phép của nó (MIT hoặc Apache-2.0).
- Gói trong Kho NAOTA: mỗi gói ghi giấy phép riêng trên trang Kho.
