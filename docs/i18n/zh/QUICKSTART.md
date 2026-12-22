<!-- translated-from: QUICKSTART.en.md sha256:b8c936522aba -->
# NAOTA - 快速开始

*[English](../../../QUICKSTART.en.md) · [Tiếng Việt](../../../QUICKSTART.md) · **简体中文** · [Español](../es/QUICKSTART.md) · [日本語](../ja/QUICKSTART.md) · [हिन्दी](../hi/QUICKSTART.md) · [Português](../pt-BR/QUICKSTART.md) · [한국어](../ko/QUICKSTART.md) · [Русский](../ru/QUICKSTART.md) · [Deutsch](../de/QUICKSTART.md) · [Français](../fr/QUICKSTART.md) · [Bahasa Indonesia](../id/QUICKSTART.md)*

> 本页由英文版快速开始指南自动翻译而来。

跟着这一页走，几分钟就能从零装好一个能用的 NAOTA。每个功能在 [docs/en/](../../en/README.md) 里都有单独的指南。

## 个人电脑（Windows、macOS）- 下载安装程序

在你每天用的电脑上，NAOTA 跟普通应用一样安装。运行一个文件，之后点 NAOTA 图标就能打开。安装程序会先看看电脑上已经有什么（Git、Python、Node、各个 AI 大脑），只补装缺少的部分。

- **Windows 10/11：** 下载 [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe)，双击，一路点 Next。每一步安装都直接显示在 Setup 窗口里，不会再多弹一个黑窗口，整个过程几分钟。装完后桌面和开始菜单里都会有 NAOTA 图标。
- **macOS 11 或更新版本：** 打开**终端**（在启动台里输入 Terminal），粘贴下面这一行，按回车。用这种方式安装的应用，macOS 不会弹警告：
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  脚本会下载 NAOTA，把 **NAOTA** 放进 **Applications**，并在这个终端窗口里装完。中间可能会请你设置一次 NAOTA 管理员账号，并输入一次 Mac 密码。之后从启动台打开 NAOTA 即可。

  也可以用安装文件：下载 [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg)，打开它，把 **NAOTA** 拖进 **Applications**，再从启动台打开。这个应用暂时还没有 Apple Developer ID 签名，所以 macOS 会拒绝第一次启动；放行的方法见下面关于"被拦截"的说明。

点图标会在一个独立窗口里打开 NAOTA，没有地址栏。电脑开机时 NAOTA 也会自己启动，应用里的 **Update** 按钮和其他安装方式一样好用。你的数据存放在用户文件夹下的 `Naota` 文件夹里，卸载应用时这个文件夹会原样保留。

**Windows：不出现警告画面的方法（推荐）。** Windows 安装程序暂时还没有代码签名，所以第一次下载时浏览器会拦下它。用一行命令就能拿到同一个安装程序（带 NAOTA 标志），而且不会被拦。按开始键，输入 `PowerShell`，打开它，粘贴这一行并按回车：
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

如果浏览器下载被拦了：
- Edge 或 Chrome 提示 "Naota-Setup.exe isn't commonly downloaded"，文件没留下：在下载列表里把鼠标移到那一行，点三个点，选 **Keep**，再点 **Show more** 和 **Keep anyway**。
- Windows 提示 "Windows protected your PC"：点 **More info**，再点 **Run anyway**。
- 杀毒软件把文件删了，或者 Windows 拦下它却没有 **Run anyway** 可点（Smart App Control 已开启）：别用 .exe 了。先装好 [Git](https://git-scm.com/download/win)，打开 PowerShell，粘贴这一行并按回车。跑完之后，NAOTA 就在 http://localhost:7777，并会随电脑一起启动：
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS 不让打开应用：打开 **System Settings → Privacy & Security**，拉到最底下，点 **Open Anyway**，然后重新启动 NAOTA。

## 方式 1 - 带 Docker Manager 的 Hostinger VPS（一键完成）

> 🛒 **还没有 VPS？** [在这里可以买到 Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX)。它自带 Docker Manager，一键就能装好 NAOTA。VPS 准备好后，按下面的步骤做。

1. 在 hPanel 里进入 VPS → **Docker Manager** → **Compose** → **Compose from URL**。
2. 粘贴这个地址：
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. （可选，想要带 HTTPS 的域名时）在 **Environment** 框里填：
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   （主机名在 hPanel → VPS 里能看到，例如 `naota.srv1234567.hstgr.cloud`。）
4. 按 **Deploy**，等 1 到 3 分钟。然后点 **Open** 按钮（或打开 `https://<DOMAIN_NAME>`）就能进入应用。
5. 第一个画面会让你创建管理员账号。之后在容器终端里给 Claude Code 登录一次：`claude auth login --claudeai`。

如果 VPS 装的是 **Ubuntu 26**，或者是没有 Hostinger Traefik 的纯净系统，同样粘贴这个地址，`DOMAIN_NAME` 想留空也可以。这时 **Open** 会带你去 `https://naota.srvXXXX.hstgr.cloud` 或 `https://srvXXXX.hstgr.cloud`，**Preferences → Domain** 会告诉你这个地址什么时候可以访问。只要 80 和 443 端口空着，stack 里的 `naota-gateway` 容器就会为 `DOMAIN_NAME` 拿到 HTTPS 证书，所以请在防火墙里把这两个端口都打开。

更新：在应用的 Releases 页面点 **⬆ Update right away**，或在 Docker Manager 里点 **Redeploy**（镜像是 `:latest`，并设置了 `pull_policy: always`）。两种方式下，大脑的数据都留在它的 volume 里。

## 方式 2 - 在任意电脑或 VPS 上用 Docker

> 🛒 **在找 VPS？** 这种方式在 [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) 上也能跑。

```
docker compose -f docker-compose.yml up -d
```
然后打开 http://localhost:7777。想通过 Caddy 使用 HTTPS，就在命令里加上 `-f docker-compose.https.yml`。

## 方式 3 - 直接装在 Windows 上，不用 Docker

1. 安装 Python 3.12 和 Node 22。
2. 在项目文件夹里运行一次 `setup.bat`。它会创建 .venv、安装依赖，还会装好 Claude Code 和 Codex 这两个 CLI 引擎。
3. 运行 `start-naota.bat` 让 NAOTA 在后台启动，运行 `stop-naota.bat` 停止它。
4. 在浏览器里打开 http://localhost:7777。

## 启动之后

- 在 **Models** 页面**选择引擎和模型**（Claude Code、ChatGPT/Codex、Antigravity CLI、OpenRouter、OpenAI、Google Gemini、Anthropic API、Groq、DeepSeek、Ollama）。
- 在 **Connections** 页面**接入你的数据**（POS、广告、日历、Zalo...），让汇报用上真实数字。参见 [docs/09](../../en/09-connections-and-business-data.md)。
- 在 **Memory** 页面**把大脑备份到 GitHub**，数据就不会丢。参见 [docs/18](../../en/18-github-backup.md)。
- 在 **Preferences** 的 **Amount used** 标签页**留意 token 用量**。参见 [docs/23](../../en/23-usage-and-cost.md)。

## 全部指南

[docs/en/README.md](../../en/README.md) 按功能列出了每一份指南：聊天与语音、知识图谱、技能、Agent、工作流、定期任务、Kanban、自我学习、连接、Telegram、Zalo、插件、安全、备份等等。越南语指南在 [docs/README.md](../../README.md)。

## 常见问题

- **在 Hostinger 上点 Update 按钮没反应。** 这个按钮依赖 stack 里自带的 `naota-watchtower` 容器。如果 stack 显示 "Partially running"，去看这个容器的日志。实在修不好，就用 Docker Manager 里的 **Redeploy** 来更新。
- **ChatGPT/Codex 回答 "model not supported"。** 在 Models 页面选一个 Codex 模型，例如 `gpt-5.5`。`gpt-5-mini` 和 `gpt-4o` 是 API 模型，Codex 账号跑不了。
- 其他问题：[docs/17 - 故障排查](../../en/17-troubleshooting.md)。
