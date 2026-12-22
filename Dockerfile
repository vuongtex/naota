# syntax=docker/dockerfile:1
# Ảnh Docker của NAOTA.
# Bên trong: server FastAPI chạy bằng uvicorn, cộng Codex CLI. Claude Code cài lúc khởi động (xem dưới).
# Mã trong ảnh chỉ đọc, không đổi khi chạy. Thứ gì thay đổi đều nằm trên volume: /data,
# /brains và hai thư mục đăng nhập CLI trong thư mục nhà của user naota.

# ---- Bước 1: lấy Node 22 LTS ----
# Ghim đúng một bản vá, không dùng `node:22` trần: thẻ trần có thể lấy từ bộ đệm build của
# GitHub, cũ hơn cả bản vá bảo mật mới nhất. 22.23.4 là đợt vá bảo mật Node.js ngày 2026-10-21
# (CVE-2026-111497, lỗi Brotli chạy mã từ xa, kèm chín lỗi khác).
# Đổi số này thì đổi luôn PATCHED trong server/node_security.py; có test so hai chỗ với nhau.
FROM node:22.23.4-bookworm-slim AS node_source

# ---- Bước 2: ảnh chạy thật ----
FROM python:3.12-slim

# Nhãn OCI chuẩn. Docker Manager của Hostinger và kho ảnh đọc chúng để điền cột Guide (tài liệu,
# hướng dẫn nhanh, mã nguồn), nên tất cả trỏ về tài liệu trên GitHub.
LABEL org.opencontainers.image.title="NAOTA" \
      org.opencontainers.image.description="AI operating layer: chat + voice + second brain + tự động hoá, xây trên CLI của nhà cung cấp AI (Claude Code, ChatGPT/Codex)." \
      org.opencontainers.image.licenses="LicenseRef-Proprietary" \
      org.opencontainers.image.authors="Hoàng Ngọc Vương" \
      org.opencontainers.image.vendor="vuong.ai" \
      org.opencontainers.image.url="https://github.com/vuongtex/naota" \
      org.opencontainers.image.source="https://github.com/vuongtex/naota" \
      org.opencontainers.image.documentation="https://github.com/vuongtex/naota/blob/main/docs/README.md" \
      com.hostinger.documentation="https://github.com/vuongtex/naota/blob/main/docs/README.md" \
      com.hostinger.quickstart="https://github.com/vuongtex/naota/blob/main/QUICKSTART.md"

# Python in log ngay, không ghi .pyc khi chạy, pip không giữ bộ đệm và không đi hỏi bản mới.
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

# Gói Debian, mỗi gói một việc:
#   ca-certificates: TLS cho mọi kết nối ra ngoài
#   curl, git: các CLI và công cụ của chúng gọi tới
#   ripgrep: tìm kiếm nhanh, công cụ Grep của Claude chạy bằng nó
#   ffmpeg: đổi tiếng của edge-tts ra mp3
#   tini: tiến trình số 1, chuyển tín hiệu dừng cho uvicorn và dọn tiến trình con
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl git ripgrep ffmpeg tini \
    && rm -rf /var/lib/apt/lists/*

# Chép Node từ bước 1 (gói node của Debian chậm hơn bản LTS). Trong ảnh gốc, npm và npx chỉ là
# liên kết, nên ở đây tạo lại hai liên kết đó.
COPY --from=node_source /usr/local/bin/node /usr/local/bin/node
COPY --from=node_source /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm && \
    ln -sf /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

# Thư viện hệ thống cho Chromium, để Playwright kiểm được trang web.
# Phải cài lúc build: container chạy bằng user thường `naota` trên mã chỉ đọc, nên về sau không
# gì trong đó chạy nổi `apt-get`, kể cả một nút bấm trong app.
# Bản thân trình duyệt KHÔNG nằm trong ảnh vì nặng và ít người dùng. Trang Công cụ có nút tải nó
# về `<state>/browsers` trên volume, nên cập nhật bao nhiêu lần vẫn còn. Lần đầu khởi động mà chưa
# có, server tự tải (server/optional_tools.py). NAOTA_BROWSER_DEPS báo cho server biết ảnh có các
# thư viện này hay không, vì thiếu chúng thì trình duyệt không mở được.
# Đứng riêng một lớp để `docker history` thấy rõ nó tốn bao nhiêu, và build ảnh gọn thì
# truyền `--build-arg WITH_BROWSER_DEPS=0`.
ARG WITH_BROWSER_DEPS=1
ENV NAOTA_BROWSER_DEPS=${WITH_BROWSER_DEPS}
RUN if [ "$WITH_BROWSER_DEPS" = "1" ]; then \
      npx -y playwright@latest install-deps chromium && rm -rf /var/lib/apt/lists/* /root/.npm; \
    fi

# Claude Code KHÔNG nằm trong ảnh (từ 22/12/2026). Nó là phần mềm độc quyền của Anthropic
# ("All rights reserved", dùng theo Commercial Terms), và các điều khoản đó không cho phép phát
# tán lại. Ảnh này công khai trên GHCR, nên đóng Claude Code vào là phát tán lại.
# docker/entrypoint.sh cài nó lúc container khởi động, từ gói npm chính thức của Anthropic, mỗi bản
# một thư mục trong /data/home/.naota-claude, nên chỉ tải một lần và còn qua mọi lần cập nhật. Bản
# mới phải chạy được `claude --version` rồi mới thay bản đang dùng. Số bản vẫn
# ghim như cũ: quy trình phát hành truyền số bản mới nhất vào CLAUDE_CLI_VERSION, và số đó được
# đặt vào NAOTA_CLAUDE_CLI_VERSION ở cuối file này. Ảnh mới mang số bản Claude Code mới thì lần
# khởi động sau cài lại đúng số đó.
ARG CLAUDE_CLI_VERSION=latest

# Codex CLI, bộ não cho gói ChatGPT. Người dùng đăng nhập một lần ở trang Mô hình, token nằm
# trên volume .codex.
# Cài hỏng là build hỏng, cố ý. Trước kia lỗi bị nuốt bằng `|| echo` và đã có ảnh phát hành
# thiếu codex thật: nút đăng nhập ChatGPT vẫn xanh (Naota tự chạy OAuth, không cần binary), rồi
# câu chat đầu tiên vỡ mà không ai biết vì sao. Build đỏ còn hơn thế.
# Quy trình phát hành truyền vào số phiên bản mới nhất, nên Codex ra bản mới là khoá cache của
# lớp này đổi theo, dù Dockerfile không sửa gì.
ARG CODEX_CLI_VERSION=0.153.4
RUN npm install -g @openai/codex@${CODEX_CLI_VERSION} && npm cache clean --force && codex --version

# Ba CLI khác cũng cố ý không cài ở đây:
# - Gemini CLI: từ 2026-06-18 Google ngừng phục vụ mọi tài khoản cá nhân (miễn phí, AI Pro,
#   Ultra đều nhận UNSUPPORTED_CLIENT). Cài vào chỉ làm ảnh nặng thêm và hiện một thẻ trông như
#   dùng được mà không dùng được. Mã của engine này cũng đã bỏ.
# - Antigravity CLI (`agy`, đường Google cho gói cá nhân) và Grok Build (`grok`, đường xAI cho
#   SuperGrok hay X Premium+): cả hai cài bằng script của chính hãng, đóng binary vào một ảnh
#   công khai là phát tán lại phần mềm của họ. docker/entrypoint.sh cài chúng lúc container khởi
#   động, vào thư mục nối sang volume /data, nên chỉ cài một lần. Tắt bằng NAOTA_AUTO_INSTALL_CLIS=0.
#   (Claude Code có công tắc riêng: NAOTA_AUTO_INSTALL_CLAUDE=0.)

WORKDIR /app

# requirements.txt đi trước để sửa mã không bắt pip chạy lại.
COPY requirements.txt ./
# Gói claude-agent-sdk trên PyPI mang theo một bản Claude Code (`_bundled/claude`, khoảng 300 MB).
# Bản đó cũng là phần mềm độc quyền của Anthropic, nên xoá khỏi ảnh ngay sau khi cài. SDK vẫn chạy:
# Naota luôn đưa cho nó đường dẫn tới Claude Code đã cài trên máy (claude_cli.claude_cli_for_sdk),
# và không bao giờ dùng bản `_bundled`. tests/python/test_docker_claude_lan_dau.py canh dòng này.
RUN pip install --no-cache-dir -r requirements.txt && \
    rm -rf "$(python -c 'import claude_agent_sdk, os; print(os.path.dirname(claude_agent_sdk.__file__))')/_bundled"

# Toàn bộ mã (.dockerignore quyết định cái gì vào).
COPY . .

# COPY giữ nguyên quyền của file trong thư mục build. Máy clone mã với umask 077 sẽ đưa vào file
# chỉ root đọc được (`-rw-------`, `drwx------`). Sang `USER naota` (uid 10001), tini không chạy
# nổi entrypoint.sh và container khởi động lại mãi.
# `a+rX` cho mọi người quyền đọc, quyền chạy chỉ thêm cho thư mục và file vốn đã chạy được, không
# thêm quyền ghi: mã vẫn của root và naota chỉ đọc. Đứng trước compileall để .pyc ghi ra sau
# cũng đọc được.
RUN chmod -R a+rX /app && chmod 755 /app/docker/entrypoint.sh

# Giấy phép của phần mềm bên thứ ba có trong ảnh (docs/giay-phep-ben-thu-ba.md):
# - Danh sách gói Debian kèm số bản của đúng ảnh này, để tra mã nguồn GPL/LGPL trên
#   snapshot.debian.org (lời hứa cấp mã nguồn ở third_party/debian/README.md).
# - Giấy phép của Node.js (MIT, kèm OpenSSL, V8, ICU...). Bước 1 chỉ chép binary node, nên phải
#   chép riêng file này từ ảnh Node.
RUN dpkg-query -W -f '${Package} ${Version}\n' > /usr/share/doc/naota-debian-packages.txt
COPY --from=node_source /usr/local/LICENSE /usr/local/share/doc/node/LICENSE

# Dịch server/ ra bytecode một lần ngay lúc build.
# Có PYTHONDONTWRITEBYTECODE=1 và /app chỉ đọc thì server đang chạy không bao giờ lưu được .pyc,
# nên trước khi có bước này mỗi lần khởi động lại dịch lại cả server/ (534 module, main.py dài
# 36.000 dòng). Trên máy 2 vCPU, `import main` mất 20,4 giây từ mã nguồn và 7,2 giây từ bytecode:
# mỗi lần khởi động lại hay cập nhật, bảng điều khiển bớt chừng 13 giây không vào được.
# compileall vẫn ghi file bất kể PYTHONDONTWRITEBYTECODE (biến đó chỉ tác động lúc import).
# Lỗi cú pháp làm build đỏ ở đây, và tests/python/test_image_bytecode.py báo đỏ nếu bước này mất.
RUN python -m compileall -q server

# User thường chạy app. Mã vẫn thuộc root, chỉ đọc; user này chỉ sở hữu chỗ chứa dữ liệu.
RUN useradd -u 10001 -m -d /home/naota naota && \
    mkdir -p /data/state /data/vault /brains /home/naota/.claude /home/naota/.codex && \
    chown -R naota:naota /data /brains /home/naota

# Đường dẫn mặc định của app. Trạng thái ghi vào /data; mọi second brain ở /brains, một volume
# riêng để sao lưu lên git tách khỏi phần còn lại.
ENV NAOTA_HOST=0.0.0.0 \
    NAOTA_PORT=7777 \
    NAOTA_STATE_DIR=/data/state \
    OBSIDIAN_VAULT_PATH=/data/vault \
    BRAIN_PATH=/data/brain \
    BRAINS_DIR=/brains \
    CLAUDE_CWD=/app \
    HOME=/home/naota \
    PATH=/usr/local/bin:/home/naota/.naota-claude/current/bin:/home/naota/.local/bin:$PATH

# Tắt hộp cát riêng của Codex trong container; chính container là hàng rào.
# Codex (ChatGPT) chạy mỗi lệnh đụng file bên trong bubblewrap. bubblewrap cần tạo user namespace
# và đổi kiểu lan truyền mount của `/`. Ở đây tiến trình là user thường, không có CAP_SYS_ADMIN,
# và Ubuntu 24.04 còn dùng AppArmor chặn user namespace không đặc quyền. Vậy nên trong container
# hộp cát không chặt hơn, mà là không khởi động được: việc nền nào chạy ChatGPT cũng gặp
# `bwrap: Failed to make / slave: Permission denied` ở từng lệnh và không đọc được file nào
# (đã xảy ra thật).
# Cái giá phải nói rõ: Codex không có danh sách cho phép theo từng lệnh như Claude, nên với cờ này
# một vòng lặp `suggest` (chỉ đọc) chạy trên Codex không còn bị cản ghi file trong container.
# Các rào về tiền, đơn hàng, đăng bài, nhắn tin vẫn nguyên vì chúng nằm ở MCP Hub, không nằm
# trong hộp cát. Muốn bật lại hộp cát: đặt NAOTA_CODEX_SANDBOX=auto và cấp cho container quyền
# mà bubblewrap cần (chẳng hạn `security_opt: [apparmor:unconfined]`).
ENV NAOTA_CODEX_SANDBOX=off

# Nơi phát hành ảnh (ghcr.io/vuongtex/naota), do quy trình phát hành điền vào. Ảnh build ở chỗ
# khác (`docker build` trên PC rồi `docker save`, `docker load` sang VPS) để trống, và khi đó
# trang Cập nhật nói thẳng là kéo ảnh mới không cập nhật được nó, thay vì bảo chủ máy bấm
# Redeploy (từng có VPS kẹt bản cũ vì vậy). Đặt cuối cùng để con dấu này không làm mất cache
# của các lớp phía trên.
ARG NAOTA_IMAGE_SOURCE=""
ENV NAOTA_IMAGE_SOURCE=${NAOTA_IMAGE_SOURCE}
# Số bản Claude Code mà entrypoint.sh cài lúc khởi động. Đặt ở cuối vì số này đổi theo mỗi bản
# Claude Code mới, đặt sớm hơn là mất cache của mọi lớp phía dưới.
ENV NAOTA_CLAUDE_CLI_VERSION=${CLAUDE_CLI_VERSION}

USER naota

# Giữ lại qua mọi lần cập nhật: trạng thái, các brain, đăng nhập Claude, đăng nhập Codex (ChatGPT).
VOLUME ["/data", "/brains", "/home/naota/.claude", "/home/naota/.codex"]

EXPOSE 7777

# Gọi /health công khai bằng thư viện chuẩn của Python, không cần curl.
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import urllib.request,os,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:'+os.getenv('NAOTA_PORT','7777')+'/health',timeout=4).status==200 else 1)" || exit 1

# tini dọn tiến trình con của node. Trước khi chạy server, entrypoint.sh nối ~/.local,
# ~/.antigravity và ~/.config sang /data/home, để CLI người dùng tự cài (agy) cùng đăng nhập của
# nó còn nguyên sau cập nhật; trước đây HOME không nằm trên volume nào và mỗi ảnh mới là phải cài
# lại, đăng nhập lại.
# uvicorn cần --app-dir server vì main.py nạp dưới tên "main:app" và import thẳng các module
# đứng cạnh (`from claude_cli import ...`).
ENTRYPOINT ["/usr/bin/tini", "--", "/app/docker/entrypoint.sh"]
CMD ["sh", "-c", "python -m uvicorn main:app --app-dir server --host ${NAOTA_HOST} --port ${NAOTA_PORT}"]
