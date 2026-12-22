<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA 的标志">

# NAOTA

### 装在你自己机器上的 AI 助手。模型可以随时换，Second Brain（第二大脑）每天都在变聪明。

笔记本能跑，小 VPS 也能跑。你可以开口跟它说话。Claude、ChatGPT、Grok、Gemini，一共 15 家服务商，想接哪家就接哪家。换了模型，所有工具都还在。你去睡觉，它在后台继续干活。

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

[马上开始](#-马上开始) · [选 Naota 的理由](#-为什么选-naota) · [可用的大脑](#-15-个大脑共用一套工具) · [能做什么](#-主要功能) · [怎么安装](#-安装方法) · [说明文档](../../en/README.md)

</div>

> 🌍 这一页是从英文 README 机器翻译过来的。你用哪种语言跟 Naota 说话，它就用哪种语言回你。界面目前只有英文和越南语。完整的说明文档请看英文版（[docs/en](../../en/README.md)）。看到翻得不对的地方，欢迎帮忙改正（[CONTRIBUTING](../../../CONTRIBUTING.md#translations)）。

---

## ⚡ 马上开始

**最简单的做法：交给你自己的 AI 去装。** 打开你电脑上的 Claude Code 或 Codex，把这个仓库的地址发给它，再说一句 *"帮我装好 NAOTA"*。它只要跑下面其中一条命令：

| 你的机器 | 一条命令全部装好 |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

装完后，在浏览器里打开 **http://localhost:7777**。安装程序会帮你准备好 Python、`.env` 文件，还有四个用订阅套餐的 CLI 大脑（`claude`、`codex`、`agy`、`grok`），最后把服务启动起来。每个大脑的登录都在 **控制台的 Models 页面** 里点几下就行，不用再敲命令。

> [!NOTE]
> Naota 已经开着，你**之后**又装了一个 CLI？请**重启 Naota**。程序在运行时只记得它启动那一刻的 PATH，所以看不见后来才装上的 CLI。

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="终端动画：一条安装命令装好 Python、四个订阅版 CLI 大脑和 .env，然后提示 Naota 已在 http://localhost:7777 运行">
</p>

---

## 🤔 为什么选 Naota？

NAOTA **不是** 一个聊天机器人。它是一个**自己部署的 AI 智能体**，跑在你的电脑或 VPS 上。它会读写文件，会通过 MCP 调用工具，会运行技能，会把工作排进后台，还会给自己定时间表。这一切都放在一个**可以用声音操作的控制台**里，背后还有一个**第二大脑**（记忆加知识库），知识会越攒越多。

### 没人提醒你的"被绑住"

假设你选了一个 AI 应用，每天用，用满一年。回头看看里面都存了什么：

- **几百段对话**，里面有你一路想清楚的决定和背景。
- **关于你的记忆**：你是谁，你怎么做事，你的生意卖什么。
- **自定义指令、助手和项目**：你花了好几个小时调出来的经验。
- **自动化流程和智能体**，只能在那一个平台上跑。

这些东西全在厂商的服务器上，用的是厂商自己的格式。后来别家出了一个更好的模型。你可以去试，但你的成果带不走。新应用对你一无所知，指令搬不过去，历史也留在原地。就算能导出，通常也只是一堆聊天记录，别的工具没法当记忆来用。

所以你只好留下。不是因为老模型还是最好，而是走了就得从头再来。等到厂商涨价、收紧额度、下架模型，或者封了你的账号，你手里没有任何退路。

### Naota 反过来做：模型是租的，大脑是你的

在 Naota 里，模型只是一个能换的零件。你攒下来的一切都跟着你走，都是你能打开的文件：

| 你攒下的东西 | 存在哪里 | 什么格式 |
|---|---|---|
| **对话** | 你自己电脑或 VPS 上的 `conversations.db`，不管哪个大脑回答，都存在同一个地方 | SQLite，可全文搜索 |
| **关于你的记忆** | 大脑里的 `memory/`：一个 `MEMORY.md`，加上每条事实一个文件 | Markdown |
| **知识** | 大脑里的 Wiki 和 Sources 两个文件夹 | Markdown，Obsidian 能直接打开 |
| **技能** | `skills/<name>/SKILL.md` | Markdown |
| **智能体和工作流** | `agents/*.md`、`workflows/*.md` | 带 front matter 的 Markdown |
| **循环任务和提醒** | `Naota/loops/*.md`、`Naota/reminders.json` | Markdown、JSON |

这样做你能得到什么：

- **出了新模型？在 Models 页面切过去，接着用。** 它读的是同一份记忆，跑的是同样的技能、智能体和工作流，通过 MCP Hub 用的也是同样的连接。没有东西要搬，也没有东西要重做。
- **几个大脑一起用。** 聊天用一个强模型，后台活交给便宜一点的，私人笔记交给本机的 Ollama 模型。它们共用同一个大脑。
- **没有 Naota 也能看懂。** 你的大脑就是一个装满 markdown 的文件夹，用 Obsidian 或任何编辑器都能打开。就算哪天 Naota 没了，你的知识还在，都是普通文字。
- **有版本记录，也能随身带走。** 每一次学习都是一次 git 提交，点一下就能撤回。整个大脑还能同步到你自己的私有 GitHub 仓库，笔记本和 VPS 共用一份。
- **数据留在你自己的设备上。** 中间没有什么 Naota 云。请求只会发给你选的那家模型服务商。如果用本机的 Ollama 模型，数据根本不出你的电脑。

### Naota 和普通聊天机器人比一比

| | 普通聊天机器人 | **NAOTA** |
|---|---|---|
| **大脑** | 只能用一个模型，每条消息就是一次不带状态的 API 调用 | **可以换**：15 家服务商，每家都能用全套工具、MCP、技能和会话，也包括通过 Ollama 跑在你自己电脑上的模型 |
| **记忆** | 每次会话结束就忘 | **一个活的第二大脑**，记得你，每聊一次就更厚一点 |
| **数据** | 靠编，或者干脆没有 | **真实数字**，来自你接上的连接（销售、广告、日历、邮件、消息） |
| **干活** | 回答完就等着 | **后台循环、提醒，加上一个由 AI 管理的任务队列**，做完会向你汇报 |
| **界面** | 一个聊天框 | 控制台 + 知识图谱 + **不用动手的语音** + Telegram、Slack、WhatsApp、Zalo + 一个 CLI |
| **你的成果** | 留在厂商的服务器上，用厂商的格式 | **就是你电脑上的普通文件**：历史、记忆、技能、智能体和工作流，换任何新模型都能接着用 |
| **部署** | 别人的云 | **自己部署**：[Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) 一键装好、Docker，或者任意一台 VPS |

> 💡 **核心思路：本事在 Naota 身上，不在模型身上。** 所有大脑都通过同一个连接中心（MCP Hub）拿到同一个工具箱。从 Claude 换到 Gemini，你什么都不会丢。唯一的差别是 shell 权限，只有 CLI 引擎才有。

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="动画图：一条聊天消息进入 Naota，Naota 选出能把事办完的最小工具，从直接回答，到排一个任务，再到建智能体、工作流、提醒或循环">
</p>

---

## 🧠 15 个大脑，共用一套工具

到 **Models** 页面选一个大脑，想换就换。Naota 现在支持 **15 家服务商**。

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="动画图：Naota 核心在中间，周围是它的工具箱（MCP Hub、技能、第二大脑、任务、日程、插件），各个大脑轮流接进来，每样工具都一直亮着">
</p>

| 大脑 | 怎么付费 | Shell、网页、子智能体 |
|---|---|---|
| **Claude Code** | 你的 Claude 套餐，或者 Anthropic API 密钥 | ✅ |
| **ChatGPT**（通过 Codex） | 你的 ChatGPT 套餐 | ✅ |
| **Grok Build** | 你的 SuperGrok 或 X Premium+ 套餐 | ✅ |
| **Antigravity CLI** | 你的 Google 套餐（模型和 Antigravity IDE 里一样，也有 Claude） | Shell ✅ |
| **OpenRouter** | API 密钥（一个密钥能用几百个模型） | 用 Naota 的工具 |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API 密钥 | 用 Naota 的工具 |
| **Ollama Cloud** · **本机上的 Ollama** | API 密钥；在自己的设备上跑则免费 | 用 Naota 的工具 |
| **任何兼容 OpenAI 或 Anthropic 的接口** | 看那个接口或转售商要什么 | 用 Naota 的工具 |
| **Muse**（Meta 的，经 Muse Gateway） | 你的 Muse 账号，粘贴一段 cookie 接上（非官方） | 用 Naota 的工具 |

每个大脑都能调用你接好的 MCP 服务器，能读写大脑，能运行技能，能往 Kanban 里排活，也能建智能体、工作流、循环和提醒。CLI 引擎还多几样本事：能跑 **shell 命令**，能**上网抓取和搜索**，还能**同时派出多个子智能体**。

> [!WARNING]
> **让订阅套餐跑后台活之前，先看这一段。** Anthropic 规定，Claude Pro/Max 只用于 Claude Code 的**普通个人使用**。下面几种情况都超出了这个范围：一直不停地跑后台（循环、提醒、Kanban 任务、聊天机器人）、放在 VPS 上跑、好几个人共用一个账号。这样做账号有**被封**的风险，不过到目前为止，Naota 还没收到过这样的案例。如果你真遇到了，请通过 [Issues](https://github.com/vuongtex/naota/issues/new/choose) 告诉开发者。Naota 从不读取你的登录 token，它运行的是真正的 `claude` 程序。但这并不代表日夜不停地在后台使用就合规。想稳妥一些，就在 Models 页面让 Claude Code 改用 **API 密钥**，或者把**后台工作用的模型**换成别家。xAI 的套餐也一样要小心。详见 `server/claude_auth.py`。

---

## ✨ 主要功能

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="知识图谱动画：笔记和连线一个个冒出来，第二大脑从几条笔记长到一千多条">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ 跟它说话
- **不用动手的语音**：你说，Naota 听，然后出声回答（默认用免费的 Edge TTS，也可以换成 OpenAI 或 ElevenLabs）。
- **聊天会话**能保存、重新打开，还能全文搜索。会话太长时会压缩成摘要，不会被截断。
- **Telegram、Slack、WhatsApp、Zalo、CLI 和网页控制台**，连的都是同一个 Naota（[Slack 和 WhatsApp 的设置方法](../../en/29-slack-whatsapp.md)）。
- **什么语言都行**：你用什么语言写，Naota 就用什么语言回。界面自带英文和越南语。

### 🧠 什么都记得
- **第二大脑**：一个 markdown 笔记库（Obsidian 能直接打开），里面有长期记忆、Wiki 和原始资料 Sources。
- **知识图谱**：把用 `[[wikilink]]` 连起来的笔记画成一张图，画布是浅色的，离线也能用。
- **自己学习**：每次聊完，Naota 都会整理出记忆、Wiki 知识和技能。每次学习都是一次 git 提交，所以**点一下就能撤回**。
- **备份到 GitHub**：每个大脑都和一个私有仓库双向同步，笔记本和 VPS 共用。

</td>
<td width="50%" valign="top">

### ⚙️ 你睡觉，它干活
- **任务（Kanban）**：用大白话交代一个目标。AI 自己写需求、挑执行者、放到后台跑，只有出了意外才来找你。
- **循环和提醒**：后台任务可以按间隔、按固定钟点，或按 cron 表达式来跑，每个任务都会检查自己的结果。
- **智能体和工作流**：有自己记忆的专职助手，可以串成多步骤的工作流，每一步都有核对。
- **聊天机器人**：让一个智能体通过它自己的 Telegram、Slack、WhatsApp、Lark 或 Zalo 机器人去接待你的客户。有一个共用的收件箱，你随时可以接手。

### 🔌 什么都能接
- **MCP 连接商店**：每个服务能接好几个账号，有三档权限，由 Naota **强制执行**。
- **技能和插件**：放进一个文件夹，就能给所有引擎加上经验（技能）或一个原生 Python 工具（插件）。
- **生成图片**：用你已经登录的 ChatGPT 套餐。
- **用量统计**：按天、按服务商算 token 和费用，还把你自己输入的和它自动跑的分开算。

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="夜里的 Kanban 看板动画：任务自己从排队走到运行、审核、完成，早上一份报告发到 Telegram">
</p>


## 🏗️ 它是怎么运作的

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

- **后端：** 用 Python FastAPI 写的，在 `server/` 里。引擎有 `claude_sdk_engine.py`、`claude_cli.py`、`antigravity_cli.py`、`engine.py`、`aux_engine.py`；工具有 `mcp_hub.py`、`mcp_store.py`、`plugins_host.py`；后台工作有 `tasks.py`、`self_improve.py`、`reminders.py`、`learn.py`；语言和地区格式有 `lang.py`、`lang_registry.py`、`localefmt.py`。
- **前端：** 就是普通的 HTML/CSS/JS，在 `dashboard/` 里。不用框架，也不用编译，所以在小 VPS 上也很轻。界面文字放在 `dashboard/i18n/`。
- **第二大脑：** 一个 markdown 笔记库，在 `brains/<brain name>/`。

---

## 🚀 安装方法

> [!IMPORTANT]
> Naota 运行的 AI 大脑在这台机器上有**全部权限**。所以只要是公开运行（Docker、VPS、Hostinger），Naota **自己就会强制要求登录**：一打开应用，先看到的是创建账号或登录的画面。没有密码，谁也操作不了它。

<details open>
<summary><b>方式 1：Hostinger Docker Manager（带域名和 HTTPS，一键完成）</b></summary>

> 🛒 **还没有 VPS？** [在这里买一台 Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX)。它自带 Docker Manager，Naota 点一下就能装上。准备好以后，再回来看下面的步骤。

在 Hostinger VPS 里依次打开 **Docker Manager → Compose → URL**，粘贴下面这个 Hostinger 专用文件，然后按 **Deploy**：

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** 框里只要填三项：`DOMAIN_NAME`、`NAOTA_ADMIN_USER`、`NAOTA_ADMIN_PASSWORD`。还有一项 `NAOTA_AUTO_UPDATE` 可填可不填（填 `true`，Naota 就会每天自己更新）。

`DOMAIN_NAME` 一定要填，这样 Hostinger 的 Traefik 才会签发 HTTPS 证书：
- **免费地址**（不用买域名）：`DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`（主机名在 hPanel → VPS 里能看到，比如 `naota.srv1234567.hstgr.cloud`）。
- **你自己的域名：** `DOMAIN_NAME=example.com`，再加一条 A 记录指向 VPS 的 IP。

等 1-3 分钟让证书生成，然后打开 `https://<DOMAIN_NAME>`。VPS 上没有 Traefik（比如装的是干净的 Ubuntu 26 镜像）？照样用这个链接就行：只要 80/443 端口空着，自带的 `naota-gateway`（Caddy）会自己去申请证书。

**只需做一次的三件事：**
1. **把 GHCR 镜像设为公开：** GitHub → 仓库 → **Packages** → `naota` → *Package settings* → Visibility 选 **Public**。
2. **建管理员账号：** 填好 `NAOTA_ADMIN_USER` 和 `NAOTA_ADMIN_PASSWORD`（推荐这样做），或者部署完马上打开应用自己设。还没有管理员的时候，谁先打开链接，谁就能建这个账号。建好以后**打开 2FA**（[安全与账号](../../en/14-security-and-accounts.md)）。
3. **登录一个大脑**：到 **Models** 页面去做。

更多细节和排错办法：[DEPLOY.en.md](../../../DEPLOY.en.md)。

</details>

<details>
<summary><b>方式 2：在任意 VPS 上用 Docker（不用克隆仓库）</b></summary>

> 🛒 **需要 VPS？** [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) 也能用这种方式。

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

打开 `http://<vps-ip>:7777`，马上设好管理员的用户名和密码（至少 8 个字符）。也可以事先在环境变量里填好 `NAOTA_ADMIN_USER` 和 `NAOTA_ADMIN_PASSWORD`。之后打开 2FA。

没有域名也想从外面访问：运行 `docker compose --profile tunnel up -d`，再运行 `docker compose logs tunnel | grep trycloudflare`，就会打印出一个 HTTPS 链接。

</details>

<details>
<summary><b>方式 3：Linux 或 macOS，不用 Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

这个脚本会装好 Python、Node 和各个 CLI 大脑，建一个 venv，注册一个开机自启的服务，最后把访问地址打印出来。

🍎 **在 macOS 上像普通应用一样打开：** 双击 `NAOTA.app`（或者 `Start NAOTA.command`）。`./install.sh` 会让 Naota 在登录系统时自动启动并打开控制台（想关掉就运行 `./bin/naota-autostart.sh uninstall`）。详见 [bin/README.md](../../../bin/README.md)。

</details>

<details>
<summary><b>方式 4：Windows（个人电脑）</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` 一次就全部搞定：Python、venv 和依赖库、四个订阅版 CLI 大脑（`claude`、`codex`、`agy`、`grok`）、`.env` 文件，还会腾出 7777 端口，再启动服务。最后它会列一张表，告诉你哪些大脑已经可以用。如果没有 `winget`，就先手动装 Python 3.12（记得勾选 "Add python.exe to PATH"）和 Node.js LTS，然后再运行一次。

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **像普通应用一样打开：** 第一次运行之后，双击 **`NAOTA.bat`**。服务会在后台启动，控制台会在**单独的窗口**里打开，任务栏上也有它自己的图标。安装程序会让 Naota 在登录系统时自动启动并打开控制台（想关掉就运行 `naota-autostart.bat uninstall`，或者点 Settings 里的按钮）。

</details>

<details>
<summary><b>一台 VPS 上跑好几个 Naota</b></summary>

每个实例的大脑、设置和账号都完全分开。它们之间只有三个值不一样：`NAOTA_NAME`、`NAOTA_HOST_PORT`、`DOMAIN_NAME`。

- **Hostinger：** 把 `docker-compose.hostinger.yml` 再部署一次，当成第二个 stack，填好这三项。
- **自己管理的 VPS：** 整台机器先运行一次共用代理 `docker-compose.proxy.yml`，然后每个实例用 `docker-compose.multi.yml` 放在各自的文件夹里。代理会自己发现新实例，自己申请 SSL。
- **不用 Docker：** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`。

一步一步的说明：[DEPLOY.en.md](../../../DEPLOY.en.md)。

</details>

### 🎬 第一次运行

打开 Naota，设置向导会一步步带你走完，用的是你浏览器的语言：

1. **管理员账号**：公开运行时必须有，免得陌生人闯进来。
2. **选一个大脑**：用订阅套餐登录一次，或者粘贴一个 API 密钥。Claude Code 的卡片上有一个 **"Runs on"** 开关，可以在你已登录的套餐和 Anthropic API 密钥之间切换。
3. **选一个模型**：以后换服务商，功能一样不少（只有 shell 命令例外，那只有 CLI 引擎才有）。
4. **接上连接**（可选）：打开 **Connections**，选一个服务，粘贴密钥或者扫二维码。之后 Naota 就能用那里的真实数字给你汇报。

---

## 📖 使用 Naota

左边的侧栏把页面分成 **6 组**，全部一次显示出来；只有 **Advanced** 是折叠的，点它的名字就能展开。每个页面在 [docs/en/](../../en/README.md) 里都有一篇说明。

| 分组 | 页面 | 说明文档 |
|---|---|---|
| **Brain** | Graph、Chat、Files、Self-learning | [聊天和语音](../../en/02-chat-and-voice.md) · [知识图谱](../../en/03-knowledge-graph.md) · [会话](../../en/04-sessions.md) · [文件管理](../../en/05-file-manager.md) · [自己学习](../../en/22-self-learning.md) |
| **Capabilities** | Partners（智能体和工作流）、Teams、Chatbot、Skills | [智能体和工作流](../../en/07-agents-and-workflows.md) · [聊天机器人](../../en/25-chatbots.md) · [客户对话](../../en/28-customer-conversations.md) · [技能](../../en/06-skills.md) |
| **Work** | Tasks | [任务（Kanban）](../../en/21-kanban-work.md) · [定期任务和提醒](../../en/08-recurring-jobs.md) |
| **Connections** | Connections、Naota Store、Channels | [连接和业务数据](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal、Plugins、Webhooks、Cookies、Share links | [终端](../../en/27-code-terminal.md) · [插件](../../en/20-plugins.md) |
| **System** | Models、Settings、Account | [模型和引擎](../../en/10-models-and-engines.md) · [入门](../../en/01-getting-started.md) · [安全与账号](../../en/14-security-and-accounts.md) · [用量和费用](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

还有：[第二大脑：记忆、Wiki 和 INGEST](../../en/13-second-brain.md) · [GitHub 备份](../../en/18-github-backup.md) · [笔记里的 Tasks 和 Dataview](../../en/19-tasks-and-dataview.md) · [品牌和自定义域名](../../en/15-branding-and-domains.md) · [排错](../../en/17-troubleshooting.md)

### 可以先试试这几件事

- **问数字：** *"今天的营业额跟昨天比怎么样？"* Naota 会找到对应的连接，用真实数字回答，还会给出建议。
- **消化知识：** 放进一个文件或一条笔记。Naota 会做摘要、提炼要点、写进 Wiki，还会提议要做的任务。
- **把后台活交出去：** **Tasks** → **+ Assign goal** → *"总结这周的销售，找出卖得慢的货，写三条推它的文案"*。AI 会自己写需求、去执行，然后向你汇报。
- **定个时间：** *"每个工作日早上 8:30 提醒我看一下广告预算"*，在聊天里说，或者到 **Scheduled** 页面设。
- **用嗓子：** 按一下麦克风（或者打开免动手模式），说话，Naota 就会出声回答。


## ⚙️ 设置项（`.env`）

每一行都可以留空，Naota 照样能跑。把 `env.example` 复制成 `.env`，再加上你需要的内容。所有变量的完整列表和逐条解释在 [docs/en/16-env-configuration.md](../../en/16-env-configuration.md)。

| 变量 | 作用 | 默认值 |
|---|---|---|
| `NAOTA_HOST` | 监听地址。`127.0.0.1` 表示只有本机能访问，`0.0.0.0` 表示公开 | `127.0.0.1` |
| `NAOTA_PORT` | 端口 | `7777` |
| `NAOTA_REQUIRE_LOGIN` | 填 `1`/`0` 来强制开启或关闭登录（默认：公开监听时自动开启） | *(自动)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | 部署时就建好管理员 | - |
| `NAOTA_ALLOWED_HOSTS` | 额外加进白名单的主机名（防 CSRF 和 DNS 重绑定） | localhost + 你的域名 |
| `NAOTA_STATE_DIR` | 设置、会话和加密密钥存放的位置 | `server/`（Docker：`/data/state`） |
| `BRAINS_DIR` | 放所有大脑的上级文件夹 | `brains/`（Docker：`/brains`） |
| `NAOTA_ENABLE_USER_PLUGINS` | 填 `false` 就关掉你自己的插件（它们会在服务器里跑真正的 Python） | *(开启)* |
| `TTS_VOICE` / `TTS_RATE` | Edge TTS 用的嗓音和说话快慢 | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 安全保护

- 在公开的服务器上，**必须先登录**，任何功能才能用。因为大脑在这台机器上有全部权限。
- **2FA（TOTP）**、登录次数限制、密码至少 8 个字符、HTTPS 下的 `Secure` cookie、会话 30 天后失效。
- **防 CSRF 和 DNS 重绑定**：来源不明的写入请求一律拒绝。
- **机密信息都加密保存**在 `settings.json` 里（API 密钥、OAuth token、机器人 token），用的是每台机器自己的密钥。
- **你自己的插件默认会加载，但每一个都保持关闭，直到你在应用里打开它**；设置 `NAOTA_ENABLE_USER_PLUGINS=false` 可以全部关掉。
- **连接的权限由连接中心强制执行**，不靠模型自觉：只读账号没法用来发消息、付款或发布内容。

发现了安全漏洞？请按 [SECURITY.md](../../../SECURITY.md) 里的办法处理，别直接公开提 issue。

---

## 🔄 升级到新版本

在应用里：**Settings → Updates → Update now**，有进度条；如果新版本出了问题，还有回退按钮。在 VPS 上：`cd naota && ./update.sh`（拉取新镜像并重启；volume 里的数据都会保留）。

---

## 🩺 排错

| 现象 | 怎么办 |
|---|---|
| Models 页面说某个 CLI 没装，可它明明装了 | **重启 Naota**：正在跑的程序还记着它启动时的 PATH。 |
| 7777 端口被占了，新版本起不来 | 先停掉旧的进程（`stop-naota.bat`，或者结束那个 PID），再重新启动。 |
| Hostinger 拉不下镜像 | 把 GHCR 包设成 **Public**，再等 GitHub Action 构建完成。 |
| 某个大脑说它没登录 | **Models** → 那家服务商的卡片 → 登录。 |

更多内容请看 [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md)。

---

## 📂 仓库里有什么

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

## 🌍 支持的语言

| 哪部分 | 现在有哪些语言 |
|---|---|
| **Naota 的回答** | 任何语言：你用什么语言写，它就用什么语言答；也可以在 Settings 里固定一种 |
| **控制台和服务器消息** | 🇬🇧 English · 🇻🇳 Tiếng Việt，按设备分：每个浏览器各用各的语言，直到你自己选一个 |
| **连接商店、插件、新大脑的初始文件** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README 和快速上手** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **全套说明文档** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

加一种新语言只需要改数据，不用改代码：在 `server/lang_registry.py` 里加一条，再加一个 `dashboard/i18n/<code>.json`，愿意的话再加 `system/mcp-catalog.<code>.json`。还没翻译的部分会用英文显示。如果你想出一份力，请看 [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations)。

---

## 🤝 一起来改进

报 bug、提想法、做翻译、发 pull request，我们都欢迎，用英文或越南语都可以。

| 从这里开始 | 能看到什么 |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | 怎么搭环境、怎么跑测试（`python tests/run.py`）、写代码的规矩 |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | 各个部分怎么拼在一起，还有一张服务器模块地图 |
| [Issue 模板](https://github.com/vuongtex/naota/issues/new/choose) | 报告 bug、提新功能、报名翻译 |

请遵守 [行为准则](../../../CODE_OF_CONDUCT.md)。安全问题请按 [SECURITY.md](../../../SECURITY.md) 里写的方法私下报告。

如果 Naota 帮到了你，给仓库点一颗 ⭐，能让更多人发现它。

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 感谢

- **大脑：** Anthropic 的 [Claude Code](https://claude.com/claude-code) 和 [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview)，OpenAI 的 [Codex CLI](https://developers.openai.com/codex/cli)，xAI 的 [Grok Build](https://x.ai)，Google 的 [Antigravity](https://antigravity.google)，还有 [OpenRouter](https://openrouter.ai)、OpenAI、[Google Gemini](https://ai.google.dev)、Anthropic、[Groq](https://groq.com) 和 [Ollama](https://ollama.com) 的 API。
- **工具标准：** [Model Context Protocol](https://modelcontextprotocol.io)。Naota 的整个连接商店都靠它运行。
- 第二大脑和数字版子弹笔记（Bullet Journal）的做法。

## 📄 授权许可

© 2026 Hoàng Ngọc Vương（[vuong.ai](https://vuong.ai)）。保留一切权利。NAOTA 社区的成员可以免费下载、安装和使用 NAOTA。详见 [LICENSE](../../../LICENSE)。


<div align="center">
<br>
Made with ☕ in Vietnam by <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
