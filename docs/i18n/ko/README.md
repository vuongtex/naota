<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA 로고">

# NAOTA

### 내 서버에서 돌리는 AI 에이전트. 두뇌는 마음대로 바꾸고, Second Brain은 날마다 똑똑해집니다.

노트북에도, 작은 VPS에도 설치할 수 있습니다. 목소리로 말을 걸면 됩니다. Claude, ChatGPT, Grok, Gemini 등 15곳의 제공자 가운데 하나를 골라 붙이세요. 두뇌를 바꿔도 도구는 그대로 남습니다. 내가 자는 동안에는 뒤에서 혼자 일합니다.

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<b>🌐 12개 언어로 제공</b><br><br>
<a href="../../../README.en.md"><img src="../../assets/flags/gb.svg" width="30" alt="English" title="English"></a>
<a href="../vi/README.md"><img src="../../assets/flags/vn.svg" width="30" alt="Tiếng Việt" title="Tiếng Việt"></a>
<a href="../zh/README.md"><img src="../../assets/flags/cn.svg" width="30" alt="简体中文" title="简体中文"></a>
<a href="../es/README.md"><img src="../../assets/flags/es.svg" width="30" alt="Español" title="Español"></a>
<a href="../ja/README.md"><img src="../../assets/flags/jp.svg" width="30" alt="日本語" title="日本語"></a>
<a href="../hi/README.md"><img src="../../assets/flags/in.svg" width="30" alt="हिन्दी" title="हिन्दी"></a>
<a href="../pt-BR/README.md"><img src="../../assets/flags/br.svg" width="30" alt="Português" title="Português"></a>
<img src="../../assets/flags/kr.svg" width="30" alt="한국어" title="한국어">
<a href="../ru/README.md"><img src="../../assets/flags/ru.svg" width="30" alt="Русский" title="Русский"></a>
<a href="../de/README.md"><img src="../../assets/flags/de.svg" width="30" alt="Deutsch" title="Deutsch"></a>
<a href="../fr/README.md"><img src="../../assets/flags/fr.svg" width="30" alt="Français" title="Français"></a>
<a href="../id/README.md"><img src="../../assets/flags/id.svg" width="30" alt="Bahasa Indonesia" title="Bahasa Indonesia"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · 🇰🇷 **한국어** · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 번역 돕기](../../../CONTRIBUTING.md#translations)

[빨리 시작하기](#-빨리-시작하기) · [Naota를 쓰는 이유](#-naota를-쓰는-이유) · [두뇌](#-두뇌-15개-도구는-한-벌) · [주요 기능](#-주요-기능) · [설치 방법](#-설치-방법) · [문서](../../../docs/en/README.md)


</div>

> 🌍 이 한국어 페이지는 영어 README를 옮긴 것입니다. Naota는 여러분이 쓴 언어로 대답합니다. 앱 화면은 지금 영어와 베트남어로만 나옵니다. 모든 안내서는 영어판([docs/en](../../../docs/en/README.md))에 있습니다. 번역이 어색한 곳을 고쳐 주시면 큰 도움이 됩니다([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ 빨리 시작하기

**제일 쉬운 길은 내 AI에게 설치를 시키는 것입니다.** 내 컴퓨터에 있는 Claude Code나 Codex에게 이 저장소 주소를 주세요. 그리고 *"NAOTA 설치해 줘"* 하고 부탁하면 됩니다. AI는 명령어 한 줄만 실행하면 됩니다.

| 컴퓨터 | 이 한 줄로 전부 설치됩니다 |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

끝나면 **http://localhost:7777** 을 여세요. 설치 프로그램이 Python을 깔아 줍니다. 구독으로 쓰는 CLI 두뇌 네 개(`claude`, `codex`, `agy`, `grok`)와 `.env` 파일도 만들어 줍니다. 그다음 서버를 켭니다. 두뇌마다 로그인은 **대시보드의 Models 페이지**에서 하면 됩니다. 명령어를 칠 필요가 없습니다.

> [!NOTE]
> Naota를 켜 둔 **뒤에** CLI를 하나 더 깔았나요? 그렇다면 **Naota를 다시 켜세요.** 이미 돌고 있는 프로그램은 처음 켤 때의 PATH만 알고 있습니다. 그래서 나중에 깐 CLI를 찾지 못합니다.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="움직이는 터미널 그림: 한 줄짜리 설치 명령이 Python, 구독 CLI 두뇌 네 개, .env를 준비하고 Naota가 http://localhost:7777 에서 돌고 있다고 알려 줍니다">
</p>

---

## 🤔 Naota를 쓰는 이유

NAOTA는 그냥 채팅 봇이 **아닙니다**. 내 컴퓨터나 VPS에서 직접 돌아가는 **자체 호스팅 에이전트형 AI**입니다. 파일을 읽고 씁니다. MCP로 도구를 부릅니다. 스킬을 실행합니다. 일을 뒤에서 처리하도록 줄 세우고, 스스로 일정도 잡습니다. 이 모든 일은 **목소리로 움직이는 대시보드**에서 합니다. 여기에 **Second Brain**(기억 + 위키)이 붙어 있어서 아는 것이 점점 쌓입니다.

### 아무도 알려 주지 않는 함정

AI 앱 하나를 골라 1년 동안 매일 써 본다고 해 봅시다. 그 안에 무엇이 쌓였는지 보세요.

- **수백 개의 대화.** 그동안 정한 일과 배경 이야기가 다 들어 있습니다.
- **나에 대한 기억.** 내가 누구인지, 어떻게 일하는지, 내 가게가 무엇을 파는지 압니다.
- **맞춤 지시문, 도우미, 프로젝트.** 몇 시간씩 다듬은 노하우입니다.
- **자동화와 에이전트.** 이것들은 그 플랫폼에서만 돌아갑니다.

이것은 모두 그 회사 서버에, 그 회사 방식으로 저장됩니다. 그러다 다른 곳에서 더 좋은 모델이 나옵니다. 써 볼 수는 있습니다. 하지만 내 작업은 가져갈 수 없습니다. 새 앱은 나를 전혀 모릅니다. 지시문도 옮겨지지 않고, 지난 기록도 두고 와야 합니다. 내보내기 기능이 있어도 보통은 대화 기록 덩어리일 뿐입니다. 다른 도구가 기억으로 쓸 수 있는 형태가 아닙니다.

그래서 떠나지 못합니다. 옛 모델이 여전히 최고라서가 아닙니다. 떠나면 처음부터 다시 해야 하기 때문입니다. 그 회사가 값을 올리거나, 사용 한도를 줄이거나, 모델을 없애거나, 계정을 막아 버리면 다른 길이 없습니다.

### Naota는 거꾸로 갑니다: 모델은 빌리고, 두뇌는 내 것으로

Naota에서 모델은 갈아 끼우는 부품입니다. 내가 쌓은 것은 모두 내 곁에 남습니다. 직접 열어 볼 수 있는 파일로 남습니다.

| 내가 쌓는 것 | 저장되는 곳 | 형식 |
|---|---|---|
| **대화** | 내 컴퓨터나 VPS의 `conversations.db`. 어느 두뇌가 답했든 한곳에 모입니다 | SQLite, 전체 글 검색 가능 |
| **나에 대한 기억** | 두뇌 안의 `memory/`: `MEMORY.md`와, 사실 하나당 파일 하나 | Markdown |
| **지식** | 두뇌 안의 Wiki 폴더와 Sources 폴더 | Markdown, Obsidian과 호환 |
| **스킬** | `skills/<name>/SKILL.md` | Markdown |
| **에이전트와 워크플로** | `agents/*.md`, `workflows/*.md` | 머리말(front matter)이 있는 Markdown |
| **반복 작업과 알림** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

그래서 이런 점이 좋습니다.

- **새 모델이 나왔나요? Models 페이지에서 바꾸고 하던 일을 계속하세요.** 새 모델도 같은 기억을 읽습니다. 같은 스킬, 에이전트, 워크플로를 돌립니다. MCP Hub를 거쳐 같은 연결을 부릅니다. 옮길 것도, 다시 만들 것도 없습니다.
- **두뇌 여러 개를 한꺼번에 쓰세요.** 대화에는 똑똑한 모델을, 뒤에서 하는 일에는 싼 모델을 씁니다. 비밀 메모에는 내 컴퓨터의 Ollama 모델을 씁니다. 모두 같은 두뇌를 놓고 일합니다.
- **Naota 없이도 읽힙니다.** 두뇌는 Markdown 파일이 든 폴더일 뿐입니다. Obsidian이나 아무 편집기로 열 수 있습니다. 내일 Naota가 사라져도 내 지식은 평범한 글자로 그대로 남습니다.
- **버전이 남고, 들고 다닐 수 있습니다.** 배우는 과정 한 번이 git 커밋 하나가 됩니다. 버튼 한 번으로 되돌릴 수 있습니다. 두뇌 전체를 내 비공개 GitHub 저장소와 맞춰 둘 수도 있습니다. 그러면 노트북과 VPS가 같은 두뇌를 나눠 씁니다.
- **내 데이터는 내 기계에 남습니다.** 중간에 Naota 클라우드 같은 것은 없습니다. 요청은 내가 고른 모델 제공자에게만 갑니다. 내 컴퓨터의 Ollama 모델을 쓰면 데이터가 아예 밖으로 나가지 않습니다.

### 보통 채팅 봇과 Naota를 나란히 보면

| | 보통 채팅 봇 | **NAOTA** |
|---|---|---|
| **두뇌** | 모델 하나에 묶여 있고, 메시지마다 앞뒤 기억 없는 API 호출 한 번 | **갈아 끼울 수 있음**: 제공자 15곳, 모두 도구, MCP, 스킬, 세션을 전부 씀. Ollama로 내 컴퓨터에서 도는 모델도 포함 |
| **기억** | 세션이 끝날 때마다 잊음 | 나를 기억하고 대화할수록 두꺼워지는 **살아 있는 Second Brain** |
| **데이터** | 지어내거나, 아예 없음 | 내가 이어 둔 연결(판매, 광고, 일정, 이메일, 메신저)에서 가져온 **진짜 숫자** |
| **일** | 대답하고 나서 기다림 | 결과를 알려 주는 **백그라운드 반복 작업, 알림, AI가 돌리는 작업 대기열** |
| **화면** | 채팅 창 하나 | 대시보드 + 지식 그래프 + **손 안 쓰는 음성** + Telegram, Slack, WhatsApp, Zalo + CLI |
| **내 작업** | 그 회사 서버에, 그 회사 방식으로 남음 | **내 기계의 평범한 파일**: 기록, 기억, 스킬, 에이전트, 워크플로를 어느 새 모델로든 가져감 |
| **설치 위치** | 남의 클라우드 | **자체 호스팅**: 클릭 한 번 [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX), Docker, 또는 아무 VPS |

> 💡 **기본 생각: 능력은 모델이 아니라 Naota에 들어 있습니다.** 모든 두뇌는 함께 쓰는 연결 허브(MCP Hub) 하나를 거쳐 같은 도구 상자를 받습니다. Claude에서 Gemini로 바꿔도 잃는 것이 없습니다. 딱 하나, 셸 사용만 빠집니다. 셸은 CLI 엔진에만 있기 때문입니다.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="움직이는 그림: 채팅 메시지가 Naota로 들어가면 Naota가 일을 끝낼 가장 작은 도구를 고릅니다. 바로 대답하기부터 작업 줄 세우기, 에이전트, 워크플로, 알림, 반복 작업 만들기까지 있습니다">
</p>

---

## 🧠 두뇌 15개, 도구는 한 벌

두뇌는 **Models** 페이지에서 고릅니다. 언제든 바꿔도 됩니다. 지금 Naota가 지원하는 제공자는 **15곳**입니다.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="움직이는 그림: 가운데에 Naota 중심부가 있고 둘레에 도구 상자(MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins)가 있습니다. 두뇌들이 차례로 꽂혀도 도구는 모두 계속 켜져 있습니다">
</p>

| 두뇌 | 비용 내는 방법 | 셸, 웹, 하위 에이전트 |
|---|---|---|
| **Claude Code** | 쓰고 있는 Claude 요금제, 또는 Anthropic API 키 | ✅ |
| **ChatGPT** (Codex를 통해) | 쓰고 있는 ChatGPT 요금제 | ✅ |
| **Grok Build** | 쓰고 있는 SuperGrok 또는 X Premium+ 요금제 | ✅ |
| **Antigravity CLI** | 쓰고 있는 Google 요금제 (Antigravity IDE와 같은 모델 목록, Claude도 있음) | 셸 ✅ |
| **OpenRouter** | API 키 (키 하나로 모델 수백 개) | Naota 도구로 |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API 키 | Naota 도구로 |
| **Ollama Cloud** · **이 컴퓨터의 Ollama** | API 키, 또는 내 장비에서 무료 | Naota 도구로 |
| **OpenAI 호환 또는 Anthropic 호환 주소라면 무엇이든** | 그 주소나 재판매처가 요구하는 것 | Naota 도구로 |
| **Muse** (Meta, Muse Gateway를 통해) | 쓰고 있는 Muse 계정, 쿠키를 붙여 넣어 연결 (비공식) | Naota 도구로 |

어떤 두뇌든 연결해 둔 MCP 서버를 부를 수 있습니다. 두뇌를 읽고 쓰고, 스킬을 돌리고, Kanban에 일을 올립니다. 에이전트, 워크플로, 반복 작업, 알림도 만듭니다. CLI 엔진은 여기에 더해 **셸 명령을 실행**하고, **웹을 검색하고 읽어 오며**, **하위 에이전트를 여럿 동시에 띄웁니다**.

> [!WARNING]
> **구독 요금제로 백그라운드 일을 돌리기 전에 꼭 읽으세요.** Anthropic은 Claude Pro/Max를 Claude Code의 **평범한 개인 사용**에 쓰라고 정해 두었습니다. 쉬지 않고 도는 백그라운드 작업(반복 작업, 알림, Kanban 일, 채팅 봇), VPS에서 돌리기, 여러 사람이 계정 하나를 같이 쓰기는 이 범위 밖입니다. 그래서 계정이 **잠길** 위험이 있습니다. 다만 지금까지 Naota에서 그런 일이 생겼다는 신고는 없습니다. 혹시 겪으셨다면 [Issues](https://github.com/vuongtex/naota/issues/new/choose)로 개발자에게 알려 주세요. Naota는 로그인 토큰을 절대 읽지 않고, 진짜 `claude` 프로그램을 실행합니다. 그렇다고 하루 종일 백그라운드로 쓰는 것이 허용되는 것은 아닙니다. 안전하게 가려면 Models 페이지에서 Claude Code를 **API 키**로 돌리게 바꾸세요. 아니면 **백그라운드 작업용 모델**을 다른 제공자로 돌리세요. xAI 요금제도 똑같이 조심하세요. `server/claude_auth.py`를 참고하세요.

---

## ✨ 주요 기능

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="움직이는 지식 그래프: Second Brain이 메모 몇 개에서 천 개가 넘게 자라면서 메모와 연결선이 하나씩 나타납니다">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ 말로 부리기
- **손 안 쓰는 음성**: 말하면 Naota가 듣고 소리 내어 대답합니다. 기본은 무료 Edge TTS이고, OpenAI나 ElevenLabs도 쓸 수 있습니다.
- **채팅 세션**은 저장하고, 다시 열고, 전체 글로 찾을 수 있습니다. 긴 세션은 잘라 버리지 않고 요약으로 줄여 둡니다.
- **Telegram, Slack, WhatsApp, Zalo, CLI, 웹 대시보드**가 모두 같은 Naota와 이야기합니다 ([Slack, WhatsApp 설정 방법](../../../docs/en/29-slack-whatsapp.md)).
- **어떤 언어든**: 여러분이 쓴 언어로 Naota가 대답합니다. 앱 화면은 영어와 베트남어로 나옵니다.

### 🧠 다 기억하기
- **Second Brain**: Markdown 보관함(Obsidian과 호환)입니다. 오래 가는 기억, Wiki, 원본 자료(Sources)가 들어 있습니다.
- **지식 그래프**: `[[wikilink]]`로 이어진 메모를 보여 줍니다. 밝은 화면이고, 인터넷 없이도 됩니다.
- **스스로 배우기**: 대화가 끝날 때마다 Naota가 기억, 위키 지식, 스킬을 뽑아 정리합니다. 배우는 과정 한 번이 git 커밋 하나라서 **버튼 한 번으로 되돌릴 수 있습니다**.
- **GitHub에 백업**: 모든 두뇌를 비공개 저장소와 양쪽으로 맞춥니다. 노트북과 VPS가 함께 씁니다.

</td>
<td width="50%" valign="top">

### ⚙️ 자는 동안 일하기
- **Tasks (Kanban)**: 목표를 평소 말로 맡기세요. AI가 할 일을 정리하고, 맡을 일꾼을 고르고, 뒤에서 처리합니다. 예외가 생길 때만 여러분을 부릅니다.
- **반복 작업과 알림**: 정해진 간격, 시각, 또는 cron 식에 맞춰 도는 백그라운드 일입니다. 저마다 자기 결과를 스스로 확인합니다.
- **에이전트와 워크플로**: 자기 기억을 가진 전문 도우미입니다. 여러 단계를 잇는 워크플로로 묶고, 결과를 검사합니다.
- **채팅 봇**: 에이전트를 내 손님 앞에 세웁니다. Telegram, Slack, WhatsApp, Lark, Zalo에 따로 봇을 둡니다. 함께 보는 받은편지함이 있어서 언제든 내가 대화를 넘겨받을 수 있습니다.

### 🔌 무엇이든 잇기
- **MCP 연결 스토어**: 서비스마다 계정을 여러 개 둘 수 있습니다. 권한은 세 단계이고, Naota가 **빈틈없이 지키게 합니다**.
- **스킬과 플러그인**: 폴더 하나를 넣으면 됩니다. 노하우(스킬)나 Python으로 된 도구(플러그인)가 모든 엔진에 생깁니다.
- **그림 만들기**: 이미 로그인해 둔 ChatGPT 요금제로 그립니다.
- **사용량 보기**: 날짜별, 제공자별 토큰과 비용을 보여 줍니다. 내가 직접 입력한 것과 혼자 돈 것을 나눠 보여 줍니다.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="밤의 Kanban 보드 그림: 작업들이 Queued에서 Running, Review, Done으로 저절로 옮겨 가고 아침에 보고가 Telegram으로 옵니다">
</p>


## 🏗️ 안에서는 이렇게 돌아갑니다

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

- **서버 쪽(Backend):** `server/` 안의 Python FastAPI입니다. 엔진은 `claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`이고, 도구는 `mcp_hub.py`, `mcp_store.py`, `plugins_host.py`입니다. 백그라운드 일은 `tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`가 맡고, 언어와 지역 설정은 `lang.py`, `lang_registry.py`, `localefmt.py`가 맡습니다.
- **화면 쪽(Frontend):** `dashboard/` 안의 평범한 HTML/CSS/JS입니다. 프레임워크도, 빌드 과정도 없습니다. 그래서 작은 VPS에서도 가볍게 돕니다. 화면 글자는 `dashboard/i18n/`에 있습니다.
- **Second Brain:** `brains/<brain name>/` 안의 Markdown 보관함입니다.

---

## 🚀 설치 방법

> [!IMPORTANT]
> Naota는 기계 위에서 **모든 권한**을 가진 AI 두뇌를 돌립니다. 그래서 바깥에 공개해서 돌릴 때(Docker, VPS, Hostinger)는 Naota가 **알아서 로그인을 강제합니다**. 앱을 열면 계정 만들기 화면이나 로그인 화면이 먼저 나옵니다. 비밀번호 없이는 아무도 조작할 수 없습니다.

<details open>
<summary><b>방법 1: Hostinger Docker Manager (도메인 + HTTPS, 클릭 한 번)</b></summary>

> 🛒 **아직 VPS가 없나요?** [여기서 Hostinger VPS를 마련하세요](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Docker Manager가 처음부터 들어 있어서 Naota를 클릭 한 번으로 설치합니다. VPS가 준비되면 아래 순서로 돌아오세요.

Hostinger VPS → **Docker Manager → Compose → URL** 로 가서 Hostinger용 파일 주소를 붙여 넣고 **Deploy**를 누르세요.

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** 칸에는 세 가지만 넣으면 됩니다: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`. 원하면 `NAOTA_AUTO_UPDATE`도 넣으세요. `true`로 두면 Naota가 매일 스스로 업데이트합니다.

Hostinger의 Traefik이 HTTPS 인증서를 내주도록 `DOMAIN_NAME`을 정하세요.
- **무료 주소** (도메인을 살 필요 없음): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. 호스트 이름은 hPanel → VPS에 있습니다. 예: `naota.srv1234567.hstgr.cloud`.
- **내 도메인:** `DOMAIN_NAME=example.com`으로 두고, A 레코드가 VPS IP를 가리키게 하세요.

인증서가 나올 때까지 1-3분 기다린 뒤 `https://<DOMAIN_NAME>`을 여세요. VPS에 Traefik이 없나요(아무것도 없는 Ubuntu 26 이미지 등)? 같은 주소를 그대로 쓰세요. 80번과 443번 포트가 비어 있으면 함께 들어 있는 `naota-gateway`(Caddy)가 인증서를 직접 받아 옵니다.

**처음 한 번만 해 두면 되는 일 세 가지:**
1. **GHCR 이미지를 Public으로 바꾸기:** GitHub → 저장소 → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **관리자 계정 만들기:** `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD`를 채우세요(추천). 아니면 배포가 끝나자마자 앱을 열고 직접 만드세요. 관리자가 없는 동안에는 링크를 먼저 연 사람이 관리자를 만들 수 있습니다. 그다음 **2FA를 켜세요** ([보안과 계정](../../../docs/en/14-security-and-accounts.md)).
3. **Models** 페이지에서 **두뇌에 로그인하기**.

더 자세한 설명과 막혔을 때 풀기: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>방법 2: 아무 VPS에서 Docker로 (저장소 복제 필요 없음)</b></summary>

> 🛒 **VPS가 필요한가요?** [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX)에서도 이 방법이 됩니다.

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

`http://<vps-ip>:7777`을 열고 바로 관리자 아이디와 비밀번호(8자 이상)를 정하세요. 아니면 환경 변수에 `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD`를 미리 넣어 두세요. 그다음 2FA를 켜세요.

도메인 없이 밖에서 접속하려면 `docker compose --profile tunnel up -d`를 실행하세요. 그 뒤 `docker compose logs tunnel | grep trycloudflare`를 치면 HTTPS 주소가 나옵니다.

</details>

<details>
<summary><b>방법 3: Docker 없이 Linux나 macOS에서</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

이 스크립트는 Python, Node, CLI 두뇌를 깔고 venv를 만듭니다. 컴퓨터가 켜질 때 함께 켜지는 서비스도 등록합니다. 마지막에 접속 주소를 보여 줍니다.

🍎 **macOS에서 앱처럼 열기:** `NAOTA.app`(또는 `Start NAOTA.command`)을 더블클릭하세요. `./install.sh`를 돌리면 로그인할 때 Naota가 켜지고 대시보드가 열립니다. 끄려면 `./bin/naota-autostart.sh uninstall`을 실행하세요. 자세한 내용: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>방법 4: 내가 쓰는 Windows 컴퓨터</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` 하나가 한 번에 다 해 줍니다. Python, venv와 라이브러리, 구독 CLI 두뇌 네 개(`claude`, `codex`, `agy`, `grok`), `.env`를 준비합니다. 7777번 포트를 비우고 서버를 켭니다. 끝에는 어느 두뇌가 준비됐는지 표로 보여 줍니다. `winget`이 없다면 먼저 Python 3.12("Add python.exe to PATH"에 체크)와 Node.js LTS를 손으로 까세요. 그리고 다시 실행하세요.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **앱처럼 열기:** 처음 한 번 돌린 뒤에는 **`NAOTA.bat`**을 더블클릭하세요. 서버는 뒤에서 켜지고, 대시보드는 작업 표시줄에 따로 뜨는 **자기만의 창**으로 열립니다. 설치 프로그램은 로그인할 때 Naota가 켜지고 대시보드가 열리게 해 둡니다. 끄려면 `naota-autostart.bat uninstall`을 실행하거나 Settings에 있는 버튼을 누르세요.

</details>

<details>
<summary><b>VPS 한 대에 Naota 여러 개 돌리기</b></summary>

두뇌, 설정, 계정은 Naota마다 완전히 따로 갑니다. 서로 다른 값은 세 개뿐입니다: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** `docker-compose.hostinger.yml`을 두 번째 스택으로 한 번 더 배포하고, 이 세 칸을 채우세요.
- **직접 관리하는 VPS:** 함께 쓰는 프록시 `docker-compose.proxy.yml`을 기계 전체에 한 번만 돌리세요. 그다음 Naota마다 폴더를 하나씩 주고 `docker-compose.multi.yml`을 쓰세요. 새 Naota가 생기면 프록시가 알아서 찾고 SSL도 직접 받아 옵니다.
- **Docker 없이 설치:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

차근차근 따라 하기: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 처음 켰을 때

Naota를 열면 설정 도우미가 하나씩 안내합니다. 안내는 브라우저 언어로 나옵니다.

1. **관리자 계정**: 공개해서 돌릴 때는 꼭 있어야 합니다. 모르는 사람이 들어오지 못하게 막아 줍니다.
2. **두뇌 고르기**: 구독 요금제로 한 번 로그인하거나, API 키를 붙여 넣으세요. Claude Code 카드에는 **"Runs on"** 스위치가 있습니다. 로그인한 요금제와 Anthropic API 키 중 하나를 고릅니다.
3. **모델 고르기**: 나중에 제공자를 바꿔도 기능이 줄지 않습니다. 셸 명령만 예외입니다. 셸은 CLI 엔진에만 있습니다.
4. **연결 잇기** (하고 싶을 때만): **Connections**를 열고 서비스를 고른 뒤 키를 붙여 넣거나 QR 코드를 찍으세요. 그러면 Naota가 그 서비스의 진짜 숫자로 보고합니다.

---

## 📖 Naota 쓰는 법

왼쪽 메뉴는 페이지를 **6개 묶음**으로 나눠 모두 한눈에 보여 줍니다. 접혀 있는 것은 **Advanced** 하나뿐입니다. 이름을 누르면 펼쳐집니다. 페이지마다 [docs/en/](../../../docs/en/README.md)에 안내서가 있습니다.

| 묶음 | 페이지 | 안내서 |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [채팅과 음성](../../../docs/en/02-chat-and-voice.md) · [지식 그래프](../../../docs/en/03-knowledge-graph.md) · [세션](../../../docs/en/04-sessions.md) · [파일 관리](../../../docs/en/05-file-manager.md) · [스스로 배우기](../../../docs/en/22-self-learning.md) |
| **Capabilities** | Partners (에이전트와 워크플로), Teams, Chatbot, Skills | [에이전트와 워크플로](../../../docs/en/07-agents-and-workflows.md) · [채팅 봇](../../../docs/en/25-chatbots.md) · [손님과의 대화](../../../docs/en/28-customer-conversations.md) · [스킬](../../../docs/en/06-skills.md) |
| **Work** | Tasks | [Tasks (Kanban)](../../../docs/en/21-kanban-work.md) · [반복 작업과 알림](../../../docs/en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [연결과 사업 데이터](../../../docs/en/09-connections-and-business-data.md) · [Telegram](../../../docs/en/11-telegram.md) · [Zalo](../../../docs/en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [터미널](../../../docs/en/27-code-terminal.md) · [플러그인](../../../docs/en/20-plugins.md) |
| **System** | Models, Settings, Account | [모델과 엔진](../../../docs/en/10-models-and-engines.md) · [시작하기](../../../docs/en/01-getting-started.md) · [보안과 계정](../../../docs/en/14-security-and-accounts.md) · [사용량과 비용](../../../docs/en/23-usage-and-cost.md) · [Naota CLI](../../../docs/en/24-cli.md) |

더 보기: [Second Brain: 기억, Wiki, INGEST](../../../docs/en/13-second-brain.md) · [GitHub 백업](../../../docs/en/18-github-backup.md) · [메모 안의 Tasks와 Dataview](../../../docs/en/19-tasks-and-dataview.md) · [브랜드와 내 도메인](../../../docs/en/15-branding-and-domains.md) · [문제 해결](../../../docs/en/17-troubleshooting.md)

### 한번 해 볼 만한 것들

- **숫자 물어보기:** *"오늘 매출이 어제보다 어때?"* Naota가 알맞은 연결을 불러 진짜 숫자와 제안을 함께 알려 줍니다.
- **지식 소화시키기:** 파일이나 메모를 넣어 보세요. Naota가 요약하고, 쓸 만한 점을 뽑고, Wiki에 적고, 할 일을 제안합니다.
- **뒤에서 할 일 맡기기:** **Tasks** → **+ Assign goal** → *"이번 주 매출을 정리하고, 잘 안 팔리는 재고를 찾고, 그걸 밀어 줄 홍보 문구 세 개를 써 줘"*. AI가 할 일을 정리하고, 처리하고, 결과를 알려 줍니다.
- **일정 잡기:** *"평일마다 8시 30분에 광고 예산 확인하라고 알려 줘"*. 채팅에서 말해도 되고 **Scheduled** 페이지에서 해도 됩니다.
- **목소리 쓰기:** 마이크를 누르거나 손 안 쓰는 음성을 켜고 말하세요. Naota가 소리 내어 대답합니다.


## ⚙️ `.env` 파일로 설정하기

모든 줄을 비워 둬도 Naota는 돌아갑니다. `env.example`을 `.env`로 복사하고 필요한 것만 넣으세요. 변수마다 설명이 붙은 전체 목록은 [docs/en/16-env-configuration.md](../../../docs/en/16-env-configuration.md)에 있습니다.

| 변수 | 뜻 | 기본값 |
|---|---|---|
| `NAOTA_HOST` | 접속을 받는 주소. `127.0.0.1` = 이 컴퓨터에서만, `0.0.0.0` = 공개 | `127.0.0.1` |
| `NAOTA_PORT` | 포트 | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0`으로 로그인 강제를 켜거나 끔 (기본: 공개로 열면 켜짐) | *(자동)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | 배포할 때 관리자를 만듦 | - |
| `NAOTA_ALLOWED_HOSTS` | 허용 목록에 더할 호스트 이름 (CSRF와 DNS 리바인딩 막기) | localhost + 내 도메인 |
| `NAOTA_STATE_DIR` | 설정, 세션, 암호화 키를 두는 곳 | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | 모든 두뇌가 들어 있는 상위 폴더 | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false`로 두면 내가 만든 플러그인이 꺼짐 (서버 안에서 진짜 Python을 돌리기 때문) | *(켜짐)* |
| `TTS_VOICE` / `TTS_RATE` | Edge TTS의 목소리와 빠르기 | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 안전 장치

- 공개 서버에서는 어떤 기능이든 쓰기 전에 **로그인해야 합니다**. 두뇌가 기계 위에서 모든 권한을 갖고 돌기 때문입니다.
- **2FA (TOTP)**, 로그인 시도 횟수 제한, 8자 이상 비밀번호, HTTPS에서 쓰는 `Secure` 쿠키, 30일 뒤 끝나는 세션이 있습니다.
- **CSRF와 DNS 리바인딩 막기**: 모르는 출처에서 온 쓰기 요청은 모두 거절합니다.
- **비밀 값은 암호화합니다.** `settings.json` 안의 API 키, OAuth 토큰, 봇 토큰을 기계마다 다른 키로 잠급니다.
- **내가 만든 플러그인은 기본으로 불러오지만, 앱에서 직접 켜기 전까지는 하나하나 꺼져 있습니다.** 전부 끄려면 `NAOTA_ENABLE_USER_PLUGINS=false`로 두세요.
- **연결 권한은 모델이 아니라 허브가 지킵니다.** 읽기 전용 계정으로는 보내기, 결제, 게시를 할 수 없습니다.

보안 구멍을 찾으셨나요? 공개 이슈를 열지 말고 [SECURITY.md](../../../SECURITY.md)의 방법을 따라 주세요.

---

## 🔄 새 버전으로 올리기

앱 안에서: **Settings → Updates → Update now**. 진행 막대가 보이고, 새 버전이 망가지면 되돌리기 버튼이 있습니다. VPS에서: `cd naota && ./update.sh`. 새 이미지를 받아 다시 켭니다. 볼륨 안의 데이터는 그대로 남습니다.

---

## 🩺 막혔을 때

| 증상 | 이렇게 하세요 |
|---|---|
| CLI를 깔았는데 Models 페이지는 안 깔렸다고 나옴 | **Naota를 다시 켜세요.** 돌고 있는 프로그램은 켤 때의 PATH를 그대로 씁니다. |
| 7777번 포트가 이미 쓰여서 새 버전이 안 켜짐 | 옛 프로그램을 먼저 끄세요(`stop-naota.bat`, 또는 PID를 강제 종료). 그다음 다시 켜세요. |
| Hostinger가 이미지를 못 받아 옴 | GHCR 패키지를 **Public**으로 바꾸고, GitHub Action 빌드가 끝날 때까지 기다리세요. |
| 두뇌가 로그인 안 됐다고 함 | **Models** → 그 제공자의 카드 → 로그인. |

더 많은 내용은 [docs/en/17-troubleshooting.md](../../../docs/en/17-troubleshooting.md)에 있습니다.

---

## 📂 저장소 안의 폴더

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

## 🌍 지원하는 언어

| 무엇 | 지금 되는 언어 |
|---|---|
| **Naota의 대답** | 아무 언어나: 여러분이 쓴 언어로, 또는 Settings에서 고정한 언어로 대답합니다 |
| **대시보드와 서버 메시지** | 🇬🇧 English · 🇻🇳 Tiếng Việt, 기기마다 따로: 직접 고르기 전까지 브라우저마다 자기 언어를 씁니다 |
| **연결 스토어, 플러그인, 새 두뇌의 기본 파일** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README와 빠른 시작 안내** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **모든 안내서** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

언어를 더하는 일은 코드를 고치는 일이 아니라 데이터를 더하는 일입니다. `server/lang_registry.py`에 항목 하나, `dashboard/i18n/<code>.json` 파일 하나를 넣으면 됩니다. 원하면 `system/mcp-catalog.<code>.json`도 넣으세요. 아직 번역이 안 된 곳은 영어로 나옵니다. 도와주고 싶으시면 [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations)를 보세요.

---

## 🤝 함께 만들기

버그 신고, 아이디어, 번역, 풀 리퀘스트 모두 반갑습니다. 영어나 베트남어로 보내 주세요.

| 여기서 시작하세요 | 얻을 수 있는 것 |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | 개발 환경 준비, 테스트 돌리기(`python tests/run.py`), 코드 규칙 |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | 부분들이 어떻게 맞물리는지, 서버 모듈 지도 |
| [Issue templates](https://github.com/vuongtex/naota/issues/new/choose) | 버그 신고, 기능 요청, 번역 돕기 신청 |

[Code of Conduct](../../../CODE_OF_CONDUCT.md)(행동 규칙)를 지켜 주세요. 보안 문제는 [SECURITY.md](../../../SECURITY.md)에 적힌 대로 조용히 따로 알려 주세요.

Naota가 쓸모 있었다면 저장소에 ⭐ 하나를 눌러 주세요. 다른 사람들이 Naota를 찾는 데 도움이 됩니다.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 고마운 곳들

- **두뇌:** [Claude Code](https://claude.com/claude-code)와 [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google). 그리고 [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com), [Ollama](https://ollama.com)의 API.
- **도구 표준:** [Model Context Protocol](https://modelcontextprotocol.io). Naota 연결 스토어는 모두 이 표준으로 돌아갑니다.
- Second Brain과 디지털 Bullet Journal의 방식.

## 📄 사용 허락(라이선스)

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). All rights reserved. NAOTA 커뮤니티 회원은 NAOTA를 돈 내지 않고 내려받아 설치하고 쓸 수 있습니다. [LICENSE](../../../LICENSE)를 보세요.


<div align="center">
<br>
Made with ☕ in Vietnam by <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
