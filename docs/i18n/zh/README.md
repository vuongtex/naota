<!-- translated-from: README.en.md sha256:127f6018f46f -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA 标志">

# NAOTA

### 一个在你自己电脑上替你干活的 AI。大脑由你来选，笔记和记忆始终属于你。

作者 **[Hoàng Ngọc Vương](https://vuong.ai)** · [naota.vuong.ai](https://naota.vuong.ai)

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<strong>🌐 提供 12 种语言</strong><br><br>
<a href="../../../README.en.md" title="English"><img src="../../assets/flags/gb.svg" alt="English" width="30"></a>
<a href="../vi/README.md" title="Tiếng Việt"><img src="../../assets/flags/vn.svg" alt="Tiếng Việt" width="30"></a>
<img src="../../assets/flags/cn.svg" alt="简体中文" title="简体中文" width="30">
<a href="../es/README.md" title="Español"><img src="../../assets/flags/es.svg" alt="Español" width="30"></a>
<a href="../ja/README.md" title="日本語"><img src="../../assets/flags/jp.svg" alt="日本語" width="30"></a>
<a href="../hi/README.md" title="हिन्दी"><img src="../../assets/flags/in.svg" alt="हिन्दी" width="30"></a>
<a href="../pt-BR/README.md" title="Português"><img src="../../assets/flags/br.svg" alt="Português" width="30"></a>
<a href="../ko/README.md" title="한국어"><img src="../../assets/flags/kr.svg" alt="한국어" width="30"></a>
<a href="../ru/README.md" title="Русский"><img src="../../assets/flags/ru.svg" alt="Русский" width="30"></a>
<a href="../de/README.md" title="Deutsch"><img src="../../assets/flags/de.svg" alt="Deutsch" width="30"></a>
<a href="../fr/README.md" title="Français"><img src="../../assets/flags/fr.svg" alt="Français" width="30"></a>
<a href="../id/README.md" title="Bahasa Indonesia"><img src="../../assets/flags/id.svg" alt="Bahasa Indonesia" width="30"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · 🇨🇳 **简体中文** · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 帮助翻译](../../../CONTRIBUTING.md#translations)

</div>

## 安装

找到适合你电脑的那一行，粘贴到终端里。一行就能装好全部。

| 你的电脑 | 粘贴这一行 |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux 或 macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

不想自己敲命令？打开 Claude Code 或 Codex，把这个仓库的链接给它，说一句 *"帮我安装 NAOTA"*。它会运行同样的那一行。

装完后打开 **http://localhost:7777**。安装程序会装好 Python、一个 `.env` 文件，以及四个用你可能已经在付费的订阅来运行的大脑：`claude`、`codex`、`agy` 和 `grok`。每个大脑都在 **Models**（模型）页面登录，不用再敲命令。

想要一个普通的应用图标？Windows 和 macOS 的桌面安装包见 [QUICKSTART.md](QUICKSTART.md)。

> **提示：** NAOTA 运行时又装了新的 CLI？**重启 Naota。** 正在运行的程序只认得它启动时的 PATH，所以要重新启动后才能找到新的 CLI。

![终端演示一行安装：装入 Python、四个订阅大脑和 .env，然后 NAOTA 提示已在 http://localhost:7777 运行](../../assets/diagrams/install-terminal.svg)

## NAOTA 是什么

NAOTA 不是一个聊天框，而是一个能把事情做完的 AI。它能读写文件，能调用你接入的服务，能运行技能。它能接下在后台运行的任务，也能把事情排进日程。

你在一个控制台里使用它，可以打字，也可以说话。它背后有一个 **Second Brain**（第二大脑）：一个装着笔记、记忆和 wiki 页面的文件夹，你每用一次，它就长大一点。

有三个理念贯穿始终：

- **大脑由你选，随时都能换。** 用你已有的 Claude、ChatGPT、Grok 或 Google 订阅，或者只用一个 API key。
- **本事属于 NAOTA，而不是模型。** 每个大脑拿到的工具都一样，换大脑不损失任何东西。
- **只用真实数字。** 接入你的销售软件、广告、日历或邮箱，NAOTA 就用它们的数据汇报。没接入的数据源，它会直接说明，而不是瞎猜。

![一条聊天消息进入 NAOTA，它挑最轻的方式完成：直接回答、排队任务、新建 agent、workflow、提醒或循环](../../assets/diagrams/chat-to-action.svg)

## 你的成果归你所有

大多数 AI 应用会把你积累的东西锁在里面。你的聊天、关于你的记忆、自定义指令和自动化都放在它们的服务器上。别处出了更好的模型，你只能从零开始。涨价或者模型下线时，你也无路可走。

NAOTA 反过来做：模型是租来的，大脑是你自己的。你积累的一切都是你硬盘上的文件：

| 你积累的东西 | 存放位置 | 文件类型 |
|---|---|---|
| 聊天记录 | 你电脑或 VPS 上的 `conversations.db`，所有大脑共用 | SQLite，支持全文搜索 |
| 关于你的记忆 | 大脑里的 `memory/`：`MEMORY.md` 加上每条事实一个文件 | Markdown |
| 知识 | 大脑里的 Wiki 和 Sources 文件夹 | Obsidian 能打开的 Markdown |
| 技能 | `skills/<name>/SKILL.md` | Markdown |
| Agent 和 workflow | `agents/*.md` 和 `workflows/*.md` | 带 front matter 的 Markdown |
| 循环和提醒 | `Naota/loops/*.md` 和 `Naota/reminders.json` | Markdown 和 JSON |

这样你能得到：

- **出了新模型？在 Models 页面切换，接着干。** 新大脑读同样的记忆，运行同样的技能、agent 和 workflow。
- **混用多个大脑。** 聊天用强模型，后台任务用便宜的，私人笔记用本地 Ollama 模型。它们都在同一个大脑上工作。
- **没有 NAOTA 也能读。** 全是普通 markdown。哪天 NAOTA 不在了，你的笔记还在。
- **每次改动都能撤销。** 每次学习都是一次 git 提交。整个大脑可以同步到你自己的私有 GitHub 仓库，笔记本和 VPS 共用一份。
- **中间没有 NAOTA 云。** 请求只发给你选的模型服务商。用本地 Ollama 模型时，数据不离开你的电脑。

## 可以接入的大脑

NAOTA 目前支持 **15 家服务商**，在 **Models** 页面选择。

![NAOTA 核心居中，四周是工具：MCP Hub、Skills、Second Brain、Tasks、Schedules、Plugins。大脑一个接一个接入，所有工具都一直亮着](../../assets/diagrams/swappable-brain.svg)

**用你已经付费的订阅**（不用另买 API key）：

- **Claude Code**：你的 Claude 订阅，也可以改用 Anthropic API key。
- **ChatGPT（通过 Codex）**：你的 ChatGPT 订阅。
- **Grok Build**：你的 SuperGrok 或 X Premium+ 订阅。
- **Antigravity CLI**：你的 Google 订阅，模型列表和 Antigravity IDE 一样，包括 Claude 模型。

**用 API key：** OpenRouter（一个 key 背后几百个模型）、OpenAI API、Anthropic API、Google Gemini、Groq、DeepSeek 和 Ollama Cloud。

**其他方式：** 你自己电脑上的 Ollama（免费）、任何兼容 OpenAI 或 Anthropic 格式的接口，以及通过 Muse Gateway 使用 Meta 的 Muse（非官方方式，需要粘贴 cookie）。

每个大脑都能使用你的连接、读写你的大脑、运行技能、排队任务，并创建 agent、workflow、循环和提醒。API 大脑通过 NAOTA 自带的工具获得真正的命令行和网页搜索。CLI 大脑还有自己原生的命令行、网页工具和并行子 agent，并且能接着之前的会话继续。

> ⚠️ **让订阅整天跑任务之前请注意。** Anthropic 出售 Claude Pro 和 Max 是给普通个人使用的。不停歇的后台工作（循环、提醒、任务队列、聊天机器人）、在 VPS 上运行，或多人共用一个账号，都超出了这个范围。账号可能会被封，不过目前还没有 NAOTA 用户反馈过。如果你遇到了，请通过 [Issues](https://github.com/vuongtex/naota/issues/new/choose) 告诉我们。NAOTA 不读取你的登录 token，它运行的是真正的 `claude` 程序，但这并不让 24 小时不停的使用变得合规。想安心的话，在 Models 页面把 Claude Code 改成 **API key**，或者把后台任务交给别的服务商。xAI 订阅也同样要小心。详见 `server/claude_auth.py`。

## 它能做什么

![知识图谱逐渐填满：随着 Second Brain 从几条笔记长到上千条，笔记和链接一个个出现](../../assets/diagrams/second-brain-grows.svg)

**和它说话**

- 你说话，它出声回答，不用动手。Edge TTS 免费且默认开启，也可以用 OpenAI 和 ElevenLabs 的声音。
- 聊天会被保存，可以重新打开，也能逐字搜索。长对话会被总结，而不是被截断。
- 在网页控制台、Telegram、Slack、WhatsApp、Zalo 或终端里，找到的都是同一个 NAOTA（[Slack 和 WhatsApp 设置](../../en/29-slack-whatsapp.md)）。
- 你用什么语言写，它就用什么语言回复。界面提供英语和越南语。

**记住东西**

- 你的大脑是一个 markdown 文件夹，里面有长期记忆、Wiki 和原始资料 Sources。Obsidian 可以打开它。
- 知识图谱展示笔记之间通过 `[[wikilink]]` 的连接，离线也能用。
- 每次聊天后，NAOTA 会记下值得保留的内容：记忆、wiki 页面、技能。每次都是一个 git 提交，点一下就能撤销。
- 把每个大脑双向备份到私有 GitHub 仓库。

**你不在时也在干活**

- **Tasks**（任务）：用大白话描述一个目标。AI 会把它写清楚，挑人去做，在后台运行，只在出问题时找你。
- **循环和提醒**：按间隔、按固定时间或按 cron 运行的任务，每个都会自己检查结果。
- **Agent 和 workflow**：有自己记忆的助手，串成多个互相检查的步骤。
- **聊天机器人**：在 Telegram、Slack、WhatsApp、Lark 或 Zalo 上让一个 agent 接待你的客户。客户的对话汇到一个收件箱，你随时可以接手。

**接入你的工具**

- 一个连接商店。一个服务可以接多个账号，每个账号有自己的权限等级，超出等级的操作 NAOTA 会直接拦下。
- 把经验做成技能，或者把真正的 Python 工具做成插件。每个大脑都能用。
- 用你已登录的 ChatGPT 订阅生成图片。
- 按天、按服务商查看 token 和费用，你自己的聊天和后台任务分开统计。

![夜里的任务看板：卡片自己从 Queued 到 Running、Review 再到 Done，早上报告送到 Telegram](../../assets/diagrams/background-work.svg)

**各部分如何配合**

```mermaid
flowchart TB
    In["你：控制台、语音、Telegram、Zalo、CLI"] --> Core["NAOTA 服务器 (FastAPI)"]
    Jobs["任务、循环、提醒"] --> Core
    Core --> Pick{"用哪个大脑？"}
    Pick --> Plans["订阅 CLI：Claude Code、Codex、Grok Build、Antigravity"]
    Pick --> Keys["API 大脑：OpenRouter、OpenAI、Anthropic、Gemini、Groq、DeepSeek、Ollama"]
    Plans --> Hub["MCP Hub：所有大脑共用一套工具"]
    Keys --> Hub
    Hub --> Brain[("Second Brain：记忆、wiki、资料")]
    Hub --> Apps["你的服务：销售、广告、日历、邮件"]
```

服务器代码在 `server/`。控制台是 `dashboard/` 里的纯 HTML、CSS 和 JavaScript，不需要构建，所以在小 VPS 上也很轻。界面文字在 `dashboard/i18n/`。每个大脑是 `brains/<brain name>/` 里的一个文件夹。

## 其他安装方式

> 🔒 AI 大脑在它运行的机器上拥有**全部权限**。所以当 NAOTA 能从互联网访问时（Docker、VPS、Hostinger），它**一定会要求登录**。第一个页面会让你创建账号或登录。

### Hostinger Docker Manager：一键拥有自己的域名和 HTTPS

> 🛒 **还没有 VPS？** [在这里购买 Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX)。它自带 Docker Manager，NAOTA 一键就能装上。

在 VPS 上打开 **Docker Manager → Compose → URL**，粘贴下面的链接，然后点 **Deploy**：

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** 框只需要三个字段：`DOMAIN_NAME`、`NAOTA_ADMIN_USER` 和 `NAOTA_ADMIN_PASSWORD`。如果想让 NAOTA 每天自动更新，可以再加 `NAOTA_AUTO_UPDATE=true`。

`DOMAIN_NAME` 让 Hostinger 的 Traefik 为你提供 HTTPS：

- **免费地址：** `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`。主机名在 hPanel → VPS 里查看，例如 `naota.srv1234567.hstgr.cloud`。
- **你自己的域名：** `DOMAIN_NAME=example.com`，然后把 A 记录指向 VPS 的 IP。

等一到三分钟证书生效，然后打开 `https://<DOMAIN_NAME>`。没有 Traefik 的普通 Ubuntu VPS 也能用同一个链接：端口 80 和 443 空闲时，自带的 `naota-gateway`（Caddy）会自己申请证书。

以下三件事做一次就好：

1. **把镜像设为公开：** GitHub → 仓库 → **Packages** → `naota` → *Package settings* → Visibility = **Public**。
2. **创建管理员：** 填好 `NAOTA_ADMIN_USER` 和 `NAOTA_ADMIN_PASSWORD`，或者部署后马上打开应用自己创建。在管理员存在之前，谁先打开链接谁就能创建。然后开启 2FA（[安全与账号](../../en/14-security-and-accounts.md)）。
3. **接入一个大脑：** 打开 **Models** 页面并登录。

更多帮助：[DEPLOY.en.md](../../../DEPLOY.en.md)。


### 任意 VPS 上的 Docker，无需克隆

> 🛒 **需要 VPS？** [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) 也适用这种方式。

```bash
# 需要 Docker。还没有？  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # 可选：登录一次 Claude
docker compose up -d                                          # 拉取镜像并启动
```

打开 `http://<vps-ip>:7777`，马上设置管理员用户名和密码（至少 8 个字符）。也可以事先设好 `NAOTA_ADMIN_USER` 和 `NAOTA_ADMIN_PASSWORD`。然后开启 2FA。

没有域名但想从外面访问？运行 `docker compose --profile tunnel up -d`，然后 `docker compose logs tunnel | grep trycloudflare` 会显示一个 HTTPS 链接。


### 不用 Docker 的 Linux 或 macOS

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

脚本会安装 Python、Node 和 CLI 大脑，创建 venv，设置 NAOTA 随开机启动，并打印要打开的地址。

🍎 **在 Mac 上像应用一样打开：** 双击 `NAOTA.app`（或 `Start NAOTA.command`）。`./install.sh` 还会让 NAOTA 在你登录时启动并打开控制台。要关掉这个功能：`./bin/naota-autostart.sh uninstall`。详见 [bin/README.md](../../../bin/README.md)。


### Windows，你自己的电脑

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` 一次搞定一切：Python、venv 和依赖库、四个订阅大脑（`claude`、`codex`、`agy`、`grok`）、`.env` 文件、释放 7777 端口并启动服务器。最后它会列出一张表，显示哪些大脑已经就绪。如果你的电脑没有 `winget`，先自己装好 Python 3.12（勾选 "Add python.exe to PATH"）和 Node.js LTS，再运行一次。

```
带窗口和实时日志启动:  setup.bat
之后静默启动:          start-naota.vbs   (日志在 server\naota.log)
停止:                  stop-naota.bat
控制台:                http://localhost:7777
```

🪟 **像应用一样打开：** 第一次运行后，双击 **`NAOTA.bat`**。服务器在后台启动，控制台在**单独的窗口**里打开，任务栏上有自己的按钮。安装程序还会让 NAOTA 在你登录时启动。要关掉，运行 `naota-autostart.bat uninstall`，或者用 Settings（设置）里的按钮。


### 同一台 VPS 上运行多个 NAOTA

每个副本都有自己的大脑、设置和账号。副本之间只需要改三个值：`NAOTA_NAME`、`NAOTA_HOST_PORT` 和 `DOMAIN_NAME`。

- **Hostinger：** 再部署一次 `docker-compose.hostinger.yml`，作为新的 stack，并填好这三项。
- **你自己的 VPS：** 为整台机器启动一次共享代理 `docker-compose.proxy.yml`。然后给每个副本一个单独的文件夹，配合 `docker-compose.multi.yml` 使用。代理会自己发现新副本并为它们申请 SSL。
- **不用 Docker：** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`。

完整步骤见 [DEPLOY.en.md](../../../DEPLOY.en.md)。


## 安装后的第一步

第一次打开 NAOTA 时，一个简短的设置向导会用你浏览器的语言带你走完四步：

1. **管理员账号。** 在公开的服务器上必须设置，防止陌生人进来。
2. **选一个大脑。** 用订阅登录一次，或者粘贴一个 API key。Claude Code 卡片上有一个 **Powered by**（运行方式）开关：用已登录的订阅，或用 Anthropic API key。
3. **选一个模型。** 以后换服务商，所有功能都保留。
4. **添加连接**（可选）。打开 **Connections**（连接），选一个服务，然后粘贴 key 或扫二维码。从此 NAOTA 就用它的真实数字汇报。

## 熟悉界面

页面在屏幕左侧分成 **6 组**。不常用的页面（Command line、Plugins、Integrations、Saved logins、Shared links）放在底部账号菜单的 **Advanced**（高级）里。每个页面在 [docs/en/](../../en/README.md) 都有一份指南。

| 分组 | 包含的页面 | 延伸阅读 |
|---|---|---|
| **Your brain**（你的大脑） | Brain map、Chat、Documents、Memory | [聊天和语音](../../en/02-chat-and-voice.md) · [知识图谱](../../en/03-knowledge-graph.md) · [会话](../../en/04-sessions.md) · [文件](../../en/05-file-manager.md) · [自我学习](../../en/22-self-learning.md) |
| **Your team**（你的团队） | Assistants、Team chats、Chatbots、Know-how、Web browser | [Agent 和 workflow](../../en/07-agents-and-workflows.md) · [聊天机器人](../../en/25-chatbots.md) · [客户对话](../../en/28-customer-conversations.md) · [技能](../../en/06-skills.md) · [浏览器](../../en/38-browser.md) |
| **Jobs**（工作） | Tasks、Office | [任务](../../en/21-kanban-work.md) · [定期任务和提醒](../../en/08-recurring-jobs.md) |
| **Connections**（连接） | Connections、Naota Store、My channels | [连接和业务数据](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced**（高级） | Command line、Plugins、Integrations、Saved logins、Shared links | [终端](../../en/27-code-terminal.md) · [插件](../../en/20-plugins.md) · [登录库](../../en/33-login-vault.md) |
| **Setup**（配置） | Models、Preferences、My account | [模型和引擎](../../en/10-models-and-engines.md) · [入门](../../en/01-getting-started.md) · [安全与账号](../../en/14-security-and-accounts.md) · [用量和费用](../../en/23-usage-and-cost.md) · [NAOTA CLI](../../en/24-cli.md) |

也值得一看：[Second Brain：记忆、Wiki 和 INGEST](../../en/13-second-brain.md) · [GitHub 备份](../../en/18-github-backup.md) · [笔记里的任务和 Dataview](../../en/19-tasks-and-dataview.md) · [品牌和自己的域名](../../en/15-branding-and-domains.md) · [故障排查](../../en/17-troubleshooting.md)

第一天可以试试这些：

- **问数字：** *"今天的销售和昨天比怎么样？"* NAOTA 会去问对应的连接，用真实数字回答，再给一两条建议。
- **喂它一个文件：** 放进一份文档或一条笔记。NAOTA 会总结它，提炼要点，写进 Wiki，并建议下一步。
- **交出一件事：** 在 **Tasks** 页面点 **Give Naota a task**（交给 Naota 一个任务），写下类似 *"总结本周销售，找出卖得慢的货，写三篇帖子把它推出去"*。它会规划、执行并汇报。
- **设个提醒：** *"每个工作日 8:30 提醒我检查广告预算"*。在聊天里说就行，你会在 Tasks 页面的定期列表里看到它。
- **用你的声音：** 按下麦克风，或打开免提模式，直接说话。

## .env 里的设置

所有行都留空，NAOTA 也能运行。把 `env.example` 复制为 `.env`，只加你需要的。每个变量都在 [docs/en/16-env-configuration.md](../../en/16-env-configuration.md) 里有说明。

| 变量 | 作用 | 默认值 |
|---|---|---|
| `NAOTA_HOST` | 监听地址。`127.0.0.1` = 只限本机，`0.0.0.0` = 对网络开放 | `127.0.0.1` |
| `NAOTA_PORT` | 端口 | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` 或 `0`，强制开启或关闭登录（默认在服务器公开时开启） | *(自动)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | 部署时创建管理员 | - |
| `NAOTA_ALLOWED_HOSTS` | 额外允许的主机名（防范 CSRF 和 DNS rebinding） | localhost + 你的域名 |
| `NAOTA_STATE_DIR` | 存放设置、会话和加密密钥的位置 | `server/`（Docker：`/data/state`） |
| `BRAINS_DIR` | 存放所有大脑的文件夹 | `brains/`（Docker：`/brains`） |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` 关闭你自己添加的插件（它们在服务器里运行真正的 Python） | *(开启)* |
| `TTS_VOICE` / `TTS_RATE` | 用哪个 Edge TTS 声音朗读，以及语速 | `en-US-EmmaMultilingualNeural` / `+5%` |

## 保持安全

- 在公开的服务器上，不登录什么都用不了，因为大脑在机器上拥有全部权限。
- 支持验证器应用的 2FA、登录失败次数限制、至少 8 个字符的密码、HTTPS 下的 `Secure` cookie，会话 30 天后过期。
- 来自未知来源的写请求会被拒绝（防范 CSRF 和 DNS rebinding）。
- `settings.json` 里的 API key、OAuth token 和机器人 token 都用本机独有的密钥加密。
- 你添加的插件默认会加载，但每个都保持关闭，直到你在应用里打开。`NAOTA_ENABLE_USER_PLUGINS=false` 会把它们全部关掉。
- 连接上的权限等级由 NAOTA 自己执行，不交给模型决定。只读账号不能发送、付款或发帖。

发现了安全漏洞？请按照 [SECURITY.md](../../../SECURITY.md) 处理，不要公开提 issue。

## 更新

在应用里，点左侧底部的版本号打开 **Releases**（版本发布），然后点 **Update right away**（立即更新）。你会看到进度条，新版本有问题时还能回退。在 VPS 上：`cd naota && ./update.sh` 会拉取新镜像并重启，卷里的数据都会保留。

## 出问题时

| 你看到的情况 | 怎么办 |
|---|---|
| Models 页面说缺少某个 CLI，但你已经装了 | **重启 NAOTA。** 正在运行的程序还在用旧的 PATH。 |
| 7777 端口被占用，新版本起不来 | 先停掉旧的（`stop-naota.bat`，或结束它的进程），再重新启动。 |
| Hostinger 拉不到镜像 | 把 GHCR 包设为 **Public**，并等 GitHub 构建完成。 |
| 某个大脑说没有登录 | 进入 **Models**，打开那家服务商的卡片并登录。 |

更多解决办法见 [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md)。

## 仓库里有什么

```
naota/
├── server/          # 后端：大脑、连接、后台任务、渠道、记忆
├── dashboard/       # 界面（纯 JavaScript，无需构建）
│   └── i18n/        # 界面文字，每种语言一个 JSON 文件
├── brains/          # 所有 Second Brain（第一个是 brains/Brain Default）
├── system/          # 随应用附带：内置插件、系统技能、连接列表
├── docs/            # 指南：英文在 docs/en/，翻译在 docs/i18n/
├── tests/           # Python 和 JavaScript 测试 (python tests/run.py)
├── install.sh, install.ps1, update.sh   # 安装和更新脚本
├── Dockerfile, docker-compose*.yml      # 容器配置
└── CLAUDE.md        # NAOTA 运行所用的系统提示词
```

## 语言

| 部分 | 语言 |
|---|---|
| **NAOTA 的回复** | 任何语言。你用什么语言写，它就用什么语言回答，也可以在 Preferences 里固定一种 |
| **界面和服务器消息** | 🇬🇧 English · 🇻🇳 Tiếng Việt，按设备选择，直到你自己选定 |
| **连接列表、插件、新大脑的初始文件** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **本页和快速入门** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **完整指南** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

新增一种语言只需要数据，不需要改代码：在 `server/lang_registry.py` 里加一条，再加一个 `dashboard/i18n/<code>.json`，愿意的话再加 `system/mcp-catalog.<code>.json`。还没翻译的内容会显示英文。想帮忙？请看 [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations)。

## 参与贡献

欢迎提交问题报告、想法、翻译和 pull request，用英语或越南语都可以。

- [CONTRIBUTING.md](../../../CONTRIBUTING.md)：搭建开发环境、运行测试（`python tests/run.py`）、遵守代码风格。
- [ARCHITECTURE.md](../../../ARCHITECTURE.md)：各部分如何连接，附服务器模块地图。
- [Issue 表单](https://github.com/vuongtex/naota/issues/new/choose)：报告 bug、提功能需求、提供翻译。

请遵守[行为准则](../../../CODE_OF_CONDUCT.md)，安全问题请按 [SECURITY.md](../../../SECURITY.md) 的说明私下报告。

如果 NAOTA 帮到了你，给仓库点个 ⭐ 能让更多人找到它。

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## 许可

© 2026 Hoàng Ngọc Vương（[vuong.ai](https://vuong.ai)）。保留所有权利。NAOTA 社区成员可以免费下载、安装和使用 NAOTA。详见 [LICENSE](../../../LICENSE)。

NAOTA 会与其他人开发的大脑和工具协作：Anthropic 的 [Claude Code](https://claude.com/claude-code) 和 [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview)、OpenAI 的 [Codex CLI](https://developers.openai.com/codex/cli)、xAI 的 [Grok Build](https://x.ai)、Google 的 [Antigravity](https://antigravity.google)，以及 [OpenRouter](https://openrouter.ai)、[Google Gemini](https://ai.google.dev)、[Groq](https://groq.com) 和 [Ollama](https://ollama.com) 的 API。所有连接都基于 [Model Context Protocol](https://modelcontextprotocol.io)。

<p align="center">在越南用 ☕ 制作，作者 <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b></p>
