<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA 标志">

# NAOTA

### 一个自己部署的 AI Agent：大脑随时可换，Second Brain 一天比一天聪明。

装在笔记本上或一台小 VPS 上都行。可以直接用语音跟它说话。Claude、ChatGPT、Grok、Gemini 等 15 家提供商任你接入，换模型时工具一样不少，你睡觉时它照样在后台干活。

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<b>🌐 提供 12 种语言</b><br><br>
<a href="../../../README.en.md"><img src="../../assets/flags/gb.svg" width="30" alt="English" title="English"></a>
<a href="../vi/README.md"><img src="../../assets/flags/vn.svg" width="30" alt="Tiếng Việt" title="Tiếng Việt"></a>
<img src="../../assets/flags/cn.svg" width="30" alt="简体中文" title="简体中文">
<a href="../es/README.md"><img src="../../assets/flags/es.svg" width="30" alt="Español" title="Español"></a>
<a href="../ja/README.md"><img src="../../assets/flags/jp.svg" width="30" alt="日本語" title="日本語"></a>
<a href="../hi/README.md"><img src="../../assets/flags/in.svg" width="30" alt="हिन्दी" title="हिन्दी"></a>
<a href="../pt-BR/README.md"><img src="../../assets/flags/br.svg" width="30" alt="Português" title="Português"></a>
<a href="../ko/README.md"><img src="../../assets/flags/kr.svg" width="30" alt="한국어" title="한국어"></a>
<a href="../ru/README.md"><img src="../../assets/flags/ru.svg" width="30" alt="Русский" title="Русский"></a>
<a href="../de/README.md"><img src="../../assets/flags/de.svg" width="30" alt="Deutsch" title="Deutsch"></a>
<a href="../fr/README.md"><img src="../../assets/flags/fr.svg" width="30" alt="Français" title="Français"></a>
<a href="../id/README.md"><img src="../../assets/flags/id.svg" width="30" alt="Bahasa Indonesia" title="Bahasa Indonesia"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · 🇨🇳 **简体中文** · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 帮助翻译](../../../CONTRIBUTING.md#translations)

[快速开始](#-快速开始) · [为什么是 Naota](#-为什么是-naota) · [大脑](#-15-种大脑同一套工具) · [功能](#-功能一览) · [安装](#-安装) · [文档](../../en/README.md)

</div>

> 🌍 本页由英文 README 自动翻译而来。不管你用什么语言提问，Naota 都会用同一种语言回答；界面目前只有英文和越南语两种。完整文档以英文版为准（[docs/en](../../en/README.md)）。发现译文有误，欢迎提交修改（[CONTRIBUTING](../../../CONTRIBUTING.md#translations)）。

---

## ⚡ 快速开始

**最省事的办法：让你自己的 AI 来装。** 把这个仓库的链接交给你电脑上的 Claude Code 或 Codex，对它说 *"帮我安装 NAOTA"*。它只需要执行一条命令：

| 系统 | 一条命令装好全部 |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

装好后打开 **http://localhost:7777**。安装程序会配好 Python、四个按订阅使用的 CLI 大脑（`claude`、`codex`、`agy`、`grok`）和 `.env`，然后启动服务。每个大脑都在**控制台的 Models 页面**上登录，不用再敲命令。

> [!NOTE]
> Naota 已经在运行**之后**才另装了某个 CLI？那就**重启 Naota**。正在运行的进程只认它启动那一刻的 PATH，后来装的 CLI 它看不到。

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="终端动画：一行安装命令配好 Python、四个订阅制 CLI 大脑和 .env，最后提示 Naota 已在 http://localhost:7777 运行">
</p>

---

## 🤔 为什么是 Naota？

NAOTA **不是**聊天机器人。它是一个**自己部署的 Agent 型 AI**，跑在你自己的电脑或 VPS 上：能读写文件，通过 MCP 调用工具，运行技能，把任务排进后台队列，还能给自己排日程。这一切都通过一个**可以用语音操控的控制台**来使用，背后还有一个会随着时间不断积累知识的 **Second Brain**（记忆 + Wiki）。

### 没人提醒你的"锁定"

挑一个 AI 应用，天天用，用上一年。然后看看里面攒下了什么：

- **几百段对话**，里面是你一路摸索出来的决定和背景。
- **关于你的记忆**：你是谁，你怎么做事，你的生意卖什么。
- **自定义指令、助手和项目**：你花了好几个小时调出来的经验。
- **自动化流程和 Agent**，只能在那一个平台上跑。

这些东西全都放在厂商的服务器上，用的是厂商的格式。后来别家出了更好的模型。你可以去试，可你的成果搬不过去：新应用对你一无所知，指令带不过去，历史记录也留在原地。就算有导出功能，导出来的通常也只是一堆聊天记录，不是别的工具能直接用的记忆。

于是你只好留下。不是因为老模型还是最好的，而是因为一走就得从零开始。等到厂商涨价、收紧额度、下架模型或者封了你的账号，你连退路都没有。

### Naota 把这件事反过来：模型是租的，大脑是你的

在 Naota 里，模型只是一个可以替换的零件。你积累的一切都留在你手里，是一个个打得开的文件：

| 你积累的东西 | 存放位置 | 格式 |
|---|---|---|
| **对话** | 你自己电脑或 VPS 上的 `conversations.db`，不管哪个大脑回答，都存在同一处 | SQLite，可全文搜索 |
| **关于你的记忆** | 大脑里的 `memory/`：一个 `MEMORY.md`，每条事实一个文件 | Markdown |
| **知识** | 大脑的 Wiki 和 Sources 文件夹 | Markdown，兼容 Obsidian |
| **技能** | `skills/<name>/SKILL.md` | Markdown |
| **Agent 和工作流** | `agents/*.md`、`workflows/*.md` | 带 front matter 的 Markdown |
| **循环任务和提醒** | `Naota/loops/*.md`、`Naota/reminders.json` | Markdown、JSON |

这样做的好处：

- **出了新模型？在 Models 页面切过去，接着干。** 它读的是同一份记忆，跑的是同一批技能、Agent 和工作流，通过 MCP Hub 调用的也是同样的连接。不用迁移，也不用重建。
- **几个大脑同时用。** 对话交给强模型，后台活交给便宜的模型，私密笔记交给本地的 Ollama 模型，大家共用同一个大脑。
- **离开 Naota 也能看。** 你的大脑就是一个装满 markdown 的文件夹，用 Obsidian 或任何编辑器都能打开。哪天 Naota 没了，你的知识照样以纯文本的形式留在那里。
- **有版本，能搬走。** 每一轮自学都是一次 git commit，点一下就能撤销；整个大脑还能同步到你自己的 GitHub 私有仓库，笔记本和 VPS 共用一份。
- **数据留在你自己的硬件上。** 中间没有什么 Naota 云。请求只会发给你为它选定的模型提供商；用本地 Ollama 模型的话，数据根本不出你的电脑。

### Naota 和普通聊天机器人放在一起比

| | 普通聊天机器人 | **NAOTA** |
|---|---|---|
| **大脑** | 绑死一个模型，每条消息就是一次无状态的 API 调用 | **可替换**：15 家提供商，每一家都有完整的工具、MCP、技能和会话，也包括通过 Ollama 跑在你自己电脑上的模型 |
| **记忆** | 每次会话结束就忘 | **活的 Second Brain**，记得你，每聊一次就更厚一点 |
| **数据** | 要么编造，要么没有 | 来自你接入的连接（销售、广告、日历、邮件、消息）的**真实数字** |
| **干活** | 答完就等着 | **后台循环任务、提醒和由 AI 运转的任务队列**，做完会向你汇报 |
| **界面** | 一个聊天框 | 控制台 + 知识图谱 + **免手持语音** + Telegram、Slack、WhatsApp、Zalo + 命令行 |
| **你的成果** | 留在厂商服务器上，用厂商的格式 | **你电脑上的普通文件**：历史、记忆、技能、Agent 和工作流都能带到任何新模型上 |
| **部署** | 别人的云 | **自己部署**：一键 [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX)、Docker，或任何 VPS |

> 💡 **核心理念：能力长在 Naota 身上，而不是长在模型身上。** 每个大脑都通过同一个共享的连接中心（MCP Hub）拿到同一套工具箱。从 Claude 换到 Gemini，你什么都不会损失，只少了 shell 访问，那是 CLI 引擎才有的。

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="动画示意图：一条聊天消息进入 Naota，Naota 挑选能完成任务的最小工具，从直接回答，到排队一个任务，再到创建 Agent、工作流、提醒或循环任务">
</p>

---

## 🧠 15 种大脑，同一套工具

在 **Models** 页面挑选大脑，想换随时换。Naota 目前支持 **15 家提供商**。

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="动画示意图：Naota 核心居中，周围是它的工具箱（MCP Hub、技能、Second Brain、任务、日程、插件），各个大脑轮流接入，每样工具始终亮着">
</p>

| 大脑 | 付费方式 | Shell、网络、子 Agent |
|---|---|---|
| **Claude Code** | 你的 Claude 订阅，或 Anthropic API key | ✅ |
| **ChatGPT**（通过 Codex） | 你的 ChatGPT 订阅 | ✅ |
| **Grok Build** | 你的 SuperGrok 或 X Premium+ 订阅 | ✅ |
| **Antigravity CLI** | 你的 Google 订阅（模型阵容与 Antigravity IDE 相同，包括 Claude） | Shell ✅ |
| **OpenRouter** | API key（一个 key 背后有几百个模型） | 通过 Naota 工具 |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API key | 通过 Naota 工具 |
| **Ollama Cloud** · **本机 Ollama** | API key，或在自己的硬件上免费运行 | 通过 Naota 工具 |
| **任何兼容 OpenAI 或兼容 Anthropic 的端点** | 看那个端点或代理商要求什么 | 通过 Naota 工具 |
| **Muse**（Meta，经由 Muse Gateway） | 你的 Muse 账号，粘贴 cookie 接入（非官方） | 通过 Naota 工具 |

每个大脑都能调用你接入的 MCP 服务器，读写大脑，运行技能，往 Kanban 里排任务，还能创建 Agent、工作流、循环任务和提醒。CLI 引擎另外还能执行 **shell 命令**、**抓取和搜索网页**，以及**派出并行的子 Agent**。

> [!WARNING]
> **让订阅账号跑后台任务之前，先看这一段。** Anthropic 把 Claude Pro/Max 限定在 Claude Code 的**普通个人使用**范围内。持续不断的后台执行（循环任务、提醒、Kanban 任务、聊天机器人）、在 VPS 上运行，或者几个人共用一个账号，都不在这个范围内，所以账号有**被封**的风险，不过到目前为止 Naota 还没收到过这样的案例。如果你碰上了，请通过 [Issues](https://github.com/vuongtex/naota/issues/new/choose) 告诉开发者。Naota 从不读取你的登录令牌：它运行的是真正的 `claude` 程序，但这并不会让全天候的后台使用变得合规。保险起见，可以在 Models 页面把 Claude Code 改成用 **API key** 运行，或者把**后台任务模型**指向别的提供商。xAI 的订阅也要同样小心。参见 `server/claude_auth.py`。

---

## ✨ 功能一览

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="知识图谱动画：笔记和链接一个接一个出现，Second Brain 从寥寥几条笔记长到一千多条">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ 跟它说话
- **免手持语音**：你开口，Naota 听完就出声回答（默认使用免费的 Edge TTS，也可以用 OpenAI 和 ElevenLabs）。
- **聊天会话**可以保存、重新打开、全文搜索。很长的会话会被压缩成摘要，而不是直接截断。
- **Telegram、Slack、WhatsApp、Zalo、命令行和网页控制台**，连的都是同一个 Naota（[Slack 和 WhatsApp 的设置方法](../../en/29-slack-whatsapp.md)）。
- **任何语言**：你用什么语言写，Naota 就用什么语言回。界面自带英文和越南语。

### 🧠 什么都记得
- **Second Brain**：一个 markdown 笔记库（兼容 Obsidian），有长期记忆、Wiki 和原始资料 Sources。
- 用 `[[wikilink]]` 把笔记连起来的**知识图谱**，画在浅色画布上，离线也能用。
- **自我学习**：每次对话之后，Naota 会提炼出记忆、Wiki 知识和技能。每一轮学习都是一次 git commit，所以**点一下就能撤销**。
- **备份到 GitHub**：每个大脑都和一个私有仓库双向同步，笔记本和 VPS 共用。

</td>
<td width="50%" valign="top">

### ⚙️ 你睡觉，它干活
- **任务（Kanban）**：用大白话交代一个目标。AI 写好需求说明，挑一个执行者，在后台跑完，只有遇到例外情况才来找你。
- **循环任务和提醒**：按间隔、按钟点或按 cron 表达式运行的后台任务，每个都会自己检查结果。
- **Agent 和工作流**：各有记忆的专业助手，可以串成带校验的多步工作流。
- **聊天机器人**：让一个 Agent 用它自己的 Telegram、Slack、WhatsApp、Lark 或 Zalo 机器人去接待你的客户，配一个你随时可以接手的共享收件箱。

### 🔌 什么都能接
- **MCP 连接商店**：每个服务可以接多个账号，有三个权限等级，由 Naota **强制执行**。
- **技能和插件**：放进一个文件夹，就能给所有引擎加上经验（技能）或一个原生 Python 工具（插件）。
- **图片生成**，用的是你已经登录的 ChatGPT 订阅。
- **用量统计**：按天、按提供商统计 token 和费用，并把你手动输入的部分和自动运行的部分分开。

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="夜间 Kanban 看板动画：任务自己从排队中、运行中、待审核一路走到已完成，早上一份报告送到 Telegram">
</p>


## 🏗️ 工作原理

```mermaid
flowchart LR
    subgraph You
        W[Web dashboard<br>voice + graph]
        T[Telegram]
        C[Naota CLI]
        Z[Zalo / bot channels]
    end
    subgraph Naota["NAOTA (FastAPI, self-hosted)"]
        R[Engine router]
        H[MCP Hub<br>shared toolbox]
        B[(Second Brain<br>Memory + Wiki + Sources)]
        Q[Background work<br>Tasks, loops, reminders]
    end
    subgraph Brains
        S[Subscription CLIs<br>Claude Code, Codex, Grok, Antigravity]
        A[API engines<br>OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama]
    end
    W & T & C & Z --> R
    R --> S & A
    S & A --> H
    H --> B
    H --> M[Your MCP servers<br>sales, ads, calendar, email...]
    Q --> R
```

- **后端：** `server/` 里的 Python FastAPI：引擎（`claude_sdk_engine.py`、`claude_cli.py`、`antigravity_cli.py`、`engine.py`、`aux_engine.py`），工具（`mcp_hub.py`、`mcp_store.py`、`plugins_host.py`），后台任务（`tasks.py`、`self_improve.py`、`reminders.py`、`learn.py`），语言和地区格式（`lang.py`、`lang_registry.py`、`localefmt.py`）。
- **前端：** `dashboard/` 里的纯 HTML/CSS/JS。不用框架，也不需要构建，所以在小 VPS 上也很轻。界面文字放在 `dashboard/i18n/`。
- **Second Brain：** `brains/<brain name>/` 里的一个 markdown 笔记库。

---

## 🚀 安装

> [!IMPORTANT]
> Naota 运行的 AI 大脑在机器上拥有**全部权限**。公开运行时（Docker、VPS、Hostinger），Naota 会**自己强制要求登录**：打开应用先出现创建账号或登录的画面，没有密码谁也操作不了它。

<details open>
<summary><b>方式 1：Hostinger Docker Manager（域名 + HTTPS，一键完成）</b></summary>

> 🛒 **还没有 VPS？** [在这里买一台 Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX)。它自带 Docker Manager，一键就能装好 Naota。准备好之后，回来按下面的步骤做。

Hostinger VPS → **Docker Manager → Compose → URL** → 粘贴 Hostinger 专用文件，然后按 **Deploy**：

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** 框里只需要填三项：`DOMAIN_NAME`、`NAOTA_ADMIN_USER`、`NAOTA_ADMIN_PASSWORD`，另外可选填 `NAOTA_AUTO_UPDATE`（设为 `true`，Naota 每天自动更新）。

填好 `DOMAIN_NAME`，Hostinger 的 Traefik 才会签发 HTTPS 证书：
- **免费链接**（不用买域名）：`DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`（主机名在 hPanel → VPS 里能看到，例如 `naota.srv1234567.hstgr.cloud`）。
- **自己的域名：** `DOMAIN_NAME=example.com`，再加一条 A 记录指向 VPS 的 IP。

等 1-3 分钟让证书签好，然后打开 `https://<DOMAIN_NAME>`。VPS 上没有 Traefik（比如纯净的 Ubuntu 26 镜像）？用同一个链接就行：只要 80/443 端口空着，自带的 `naota-gateway`（Caddy）会自己去签证书。

**只需做一次的三步：**
1. **把 GHCR 镜像设为公开：** GitHub → 仓库 → **Packages** → `naota` → *Package settings* → Visibility = **Public**。
2. **创建管理员账号：** 填好 `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD`（推荐），或者部署完马上打开应用自己设一个。在还没有管理员之前，谁先打开链接谁就能创建。之后记得**开启 2FA**（[安全与账号](../../en/14-security-and-accounts.md)）。
3. 在 **Models** 页面**登录一个大脑**。

详细说明和排障：[DEPLOY.en.md](../../../DEPLOY.en.md)。

</details>

<details>
<summary><b>方式 2：在任意 VPS 上用 Docker（不用 clone）</b></summary>

> 🛒 **需要 VPS？** [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) 也能用这种方式。

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

打开 `http://<vps-ip>:7777`，马上设置管理员用户名和密码（至少 8 个字符），或者事先在环境变量里填好 `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD`。然后开启 2FA。

没有域名也想远程访问：运行 `docker compose --profile tunnel up -d`，再用 `docker compose logs tunnel | grep trycloudflare` 打印出一个 HTTPS 链接。

</details>

<details>
<summary><b>方式 3：Linux 或 macOS，不用 Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

脚本会安装 Python、Node 和各个 CLI 大脑，创建 venv，注册一个开机自启的服务，最后打印出访问地址。

🍎 **在 macOS 上像普通应用一样打开：** 双击 `NAOTA.app`（或 `Start NAOTA.command`）。`./install.sh` 会让 Naota 在登录时自动启动并打开控制台（关闭方法：`./bin/naota-autostart.sh uninstall`）。详情见 [bin/README.md](../../../bin/README.md)。

</details>

<details>
<summary><b>方式 4：Windows（个人电脑）</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` 一次搞定所有事：Python、venv 和依赖库，四个订阅制 CLI 大脑（`claude`、`codex`、`agy`、`grok`），`.env`，腾出 7777 端口并启动服务。最后会列出一张表，告诉你哪些大脑已经可用。没有 `winget` 的话，先手动装好 Python 3.12（勾选 "Add python.exe to PATH"）和 Node.js LTS，再重新运行一次。

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **像普通应用一样打开：** 第一次运行之后，双击 **`NAOTA.bat`**。服务会在后台启动，控制台在**单独的窗口**里打开，任务栏上也有它自己的图标。安装程序会让 Naota 在登录时自动启动并打开控制台（关闭方法：`naota-autostart.bat uninstall`，或 Settings 里的按钮）。

</details>

<details>
<summary><b>一台 VPS 上跑多个 Naota</b></summary>

每个实例的大脑、设置和账号都完全独立。它们之间只有三个值不同：`NAOTA_NAME`、`NAOTA_HOST_PORT`、`DOMAIN_NAME`。

- **Hostinger：** 把 `docker-compose.hostinger.yml` 作为第二个 stack 再部署一次，填好这三项。
- **自己管理的 VPS：** 整台机器先运行一次共享代理 `docker-compose.proxy.yml`，然后每个实例用 `docker-compose.multi.yml` 各占一个文件夹。代理会自己发现新实例并申请 SSL。
- **原生安装：** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`。

分步说明：[DEPLOY.en.md](../../../DEPLOY.en.md)。

</details>

### 🎬 第一次运行

打开 Naota，设置向导会用你浏览器的语言一步步带你完成：

1. **管理员账号**：公开运行时必须设置，防止陌生人闯进来。
2. **选一个大脑**：用订阅登录一次，或者粘贴一个 API key。Claude Code 的卡片上有一个 **"Runs on"** 开关，可以在你已登录的订阅和 Anthropic API key 之间切换。
3. **选一个模型**：以后换提供商不会少任何功能（shell 命令除外，那只有 CLI 引擎才有）。
4. **接入连接**（可选）：打开 **Connections**，选一个服务，粘贴 key 或扫码。之后 Naota 就能用它的真实数字给你做汇报。

---

## 📖 使用 Naota

左侧栏把页面分成 **6 组**，全部同时显示；只有 **Advanced** 是折叠的，点它的名字就能展开。每个页面在 [docs/en/](../../en/README.md) 里都有一份指南。

| 分组 | 页面 | 指南 |
|---|---|---|
| **Brain** | Graph、Chat、Files、Self-learning | [聊天与语音](../../en/02-chat-and-voice.md) · [知识图谱](../../en/03-knowledge-graph.md) · [会话](../../en/04-sessions.md) · [文件管理](../../en/05-file-manager.md) · [自我学习](../../en/22-self-learning.md) |
| **Capabilities** | Partners（Agent 和工作流）、Teams、Chatbot、Skills | [Agent 和工作流](../../en/07-agents-and-workflows.md) · [聊天机器人](../../en/25-chatbots.md) · [客户对话](../../en/28-customer-conversations.md) · [技能](../../en/06-skills.md) |
| **Work** | Tasks | [任务（Kanban）](../../en/21-kanban-work.md) · [定期任务和提醒](../../en/08-recurring-jobs.md) |
| **Connections** | Connections、Naota Store、Channels | [连接与业务数据](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal、Plugins、Webhooks、Cookies、Share links | [终端](../../en/27-code-terminal.md) · [插件](../../en/20-plugins.md) |
| **System** | Models、Settings、Account | [模型与引擎](../../en/10-models-and-engines.md) · [入门](../../en/01-getting-started.md) · [安全与账号](../../en/14-security-and-accounts.md) · [用量与费用](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

更多：[Second Brain：记忆、Wiki 和 INGEST](../../en/13-second-brain.md) · [GitHub 备份](../../en/18-github-backup.md) · [笔记里的任务和 Dataview](../../en/19-tasks-and-dataview.md) · [品牌与自定义域名](../../en/15-branding-and-domains.md) · [故障排查](../../en/17-troubleshooting.md)

### 可以先试试这些

- **问数字：** *"今天的营收跟昨天比怎么样？"* Naota 会调用对应的连接，用真实数字回答，再附上建议。
- **消化知识：** 丢进去一个文件或一条笔记。Naota 会做摘要、提炼要点、写进 Wiki，并提出可做的任务。
- **把活交给后台：** **Tasks** → **+ Assign goal** → *"汇总本周销售，找出卖得慢的库存，写三条推广文案"*。AI 会写好需求、跑完并回来汇报。
- **排个日程：** *"每个工作日 8:30 提醒我检查广告预算"*，在聊天里说或在 **Scheduled** 页面设置都行。
- **用语音：** 按下麦克风（或打开免手持模式），开口说话，Naota 会出声回答。


## ⚙️ 配置（`.env`）

每一行都可以留空，Naota 照样能跑。把 `env.example` 复制成 `.env`，按需添加。完整变量列表和每个变量的说明见 [docs/en/16-env-configuration.md](../../en/16-env-configuration.md)。

| 变量 | 含义 | 默认值 |
|---|---|---|
| `NAOTA_HOST` | 监听地址。`127.0.0.1` = 只限本机，`0.0.0.0` = 公开 | `127.0.0.1` |
| `NAOTA_PORT` | 端口 | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` 强制开启或关闭登录（默认：绑定到公网时开启） | *（自动）* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | 部署时创建管理员 | - |
| `NAOTA_ALLOWED_HOSTS` | 额外加入白名单的主机名（防 CSRF 和 DNS 重绑定） | localhost + 你的域名 |
| `NAOTA_STATE_DIR` | 设置、会话和加密密钥的存放位置 | `server/`（Docker：`/data/state`） |
| `BRAINS_DIR` | 存放所有大脑的上级文件夹 | `brains/`（Docker：`/brains`） |
| `NAOTA_ENABLE_USER_PLUGINS` | 设为 `false` 会关掉你自己的插件（它们在服务器里运行真正的 Python） | *（开启）* |
| `TTS_VOICE` / `TTS_RATE` | Edge TTS 的声音和语速 | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 安全

- 在公网服务器上，任何功能都要**先登录**才能用，因为大脑在机器上拥有全部权限。
- **2FA（TOTP）**、登录频率限制、密码至少 8 个字符、HTTPS 下的 `Secure` cookie、会话 30 天后过期。
- **防 CSRF 和 DNS 重绑定**：来源不明的写请求一律拒绝。
- **密钥加密存储**：`settings.json` 里的 API key、OAuth 令牌、机器人令牌都用每台机器独有的密钥加密。
- **你自己的插件默认会加载，但每一个都保持关闭，直到你在应用里启用它**；设置 `NAOTA_ENABLE_USER_PLUGINS=false` 可以全部关掉。
- **连接权限由 Hub 强制执行**，而不是靠模型自觉：只读账号不能拿来发送、付款或发布。

发现了安全漏洞？请按 [SECURITY.md](../../../SECURITY.md) 的说明处理，不要公开提 issue。

---

## 🔄 更新

在应用里：**Settings → Updates → Update now**，有进度条，新版本出问题时还有回滚按钮。在 VPS 上：`cd naota && ./update.sh`（拉取新镜像并重启；volume 里的数据会保留）。

---

## 🩺 故障排查

| 现象 | 怎么办 |
|---|---|
| Models 页面说某个 CLI 没装，其实已经装了 | **重启 Naota**：正在运行的进程用的还是它启动时的 PATH。 |
| 7777 端口被占用，新版本起不来 | 先停掉旧进程（`stop-naota.bat`，或结束那个 PID），再重新启动。 |
| Hostinger 拉不到镜像 | 把 GHCR 包设为 **Public**，并等 GitHub Action 构建完成。 |
| 某个大脑提示未登录 | **Models** → 该提供商的卡片 → 登录。 |

更多内容见 [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md)。

---

## 📂 仓库结构

```
naota/
├── server/          # FastAPI backend: engines, connections, background work, channels, memory
├── dashboard/       # Frontend (plain JS, no build step)
│   └── i18n/        # Interface strings, one JSON file per language
├── brains/          # Every Second Brain (default: brains/Brain Default)
├── system/          # Ships with the app: bundled plugins, system skills, connection catalogue
├── docs/            # User guides (docs/en/ in English) and translations (docs/i18n/)
├── tests/           # Python + JS test suite (python tests/run.py)
├── install.sh · install.ps1 · update.sh
├── Dockerfile · docker-compose*.yml
└── CLAUDE.md        # The system prompt Naota runs on
```

---

## 🌍 语言

| 内容 | 目前支持的语言 |
|---|---|
| **Naota 的回答** | 任何语言：你用什么语言写它就用什么语言答，也可以在 Settings 里固定一种 |
| **控制台和服务器消息** | 🇬🇧 English · 🇻🇳 Tiếng Việt，按设备区分：在你选定之前，每个浏览器各用各的语言 |
| **连接商店、插件、新大脑的初始文件** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README 和快速开始** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **完整文档** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

新增一种语言改的是数据，不是代码：在 `server/lang_registry.py` 里加一条，再加一个 `dashboard/i18n/<code>.json`，可选再加 `system/mcp-catalog.<code>.json`。还没翻译的内容会显示英文。想帮忙的话，请看 [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations)。

---

## 🤝 参与贡献

欢迎提交 bug 报告、想法、翻译和 pull request，用英文或越南语都可以。

| 从这里开始 | 你能得到什么 |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | 环境搭建、运行测试（`python tests/run.py`）、代码约定 |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | 各部分如何配合，以及服务器模块地图 |
| [Issue 模板](https://github.com/vuongtex/naota/issues/new/choose) | Bug 报告、功能请求、认领翻译 |

请遵守[行为准则](../../../CODE_OF_CONDUCT.md)，安全问题请按 [SECURITY.md](../../../SECURITY.md) 的说明私下报告。

如果 Naota 对你有用，给仓库点个 ⭐ 能让更多人找到它。

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 致谢

- **大脑：** [Claude Code](https://claude.com/claude-code) 和 [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview)（Anthropic）、[Codex CLI](https://developers.openai.com/codex/cli)（OpenAI）、[Grok Build](https://x.ai)（xAI）、[Antigravity](https://antigravity.google)（Google），以及 [OpenRouter](https://openrouter.ai)、OpenAI、[Google Gemini](https://ai.google.dev)、Anthropic、[Groq](https://groq.com) 和 [Ollama](https://ollama.com) 的 API。
- **工具标准：** [Model Context Protocol](https://modelcontextprotocol.io)。整个 Naota 连接商店都建立在它之上。
- Second Brain 和数字版 Bullet Journal 的思路。

## 📄 许可证

© 2026 Hoàng Ngọc Vương（[vuong.ai](https://vuong.ai)）。保留所有权利。NAOTA 社区成员可以免费下载、安装和使用 NAOTA。参见 [LICENSE](../../../LICENSE)。


<div align="center">
<br>
Made with ☕ in Vietnam by <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
