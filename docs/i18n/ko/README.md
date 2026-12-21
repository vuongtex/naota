<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA 로고">

# NAOTA

### 브레인을 갈아 끼울 수 있는 셀프 호스팅 AI 에이전트, 그리고 하루하루 더 똑똑해지는 Second Brain.

노트북이나 작은 VPS에 올려 두고 음성으로 대화하세요. Claude, ChatGPT, Grok, Gemini를 비롯한 15개 제공자 중 원하는 것을 연결할 수 있고, 제공자를 바꿔도 도구는 하나도 사라지지 않습니다. 잠든 사이에는 백그라운드에서 일을 맡겨 두면 됩니다.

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

[빠른 시작](#-빠른-시작) · [왜 Naota인가](#-왜-naota인가) · [브레인](#-15개-브레인-하나의-도구-상자) · [기능](#-기능) · [설치](#-설치) · [문서](../../../docs/en/README.md)


</div>

> 🌍 이 페이지는 영어 README를 자동으로 번역한 것입니다. Naota는 사용자가 입력한 언어로 답하며, 인터페이스는 현재 영어와 베트남어를 지원합니다. 전체 문서는 영어로 볼 수 있습니다([docs/en](../../../docs/en/README.md)). 번역을 바로잡아 주시면 언제나 감사히 받겠습니다([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ 빠른 시작

**가장 편한 방법은 이미 쓰고 있는 AI에게 설치를 맡기는 것입니다.** 내 컴퓨터의 Claude Code나 Codex에 이 저장소 링크를 건네고 *"NAOTA 설치해 줘"* 라고 말하세요. AI가 실행할 명령은 하나뿐입니다.

| 환경 | 이 명령 하나로 전부 설치 |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

설치가 끝나면 **http://localhost:7777** 을 여세요. 설치 프로그램이 Python, 구독형 CLI 브레인 네 개(`claude`, `codex`, `agy`, `grok`), `.env` 파일을 준비하고 서버까지 띄워 줍니다. 각 브레인 로그인은 **대시보드의 Models 페이지에서** 하면 되므로 명령어를 직접 칠 일이 없습니다.

> [!NOTE]
> Naota를 이미 실행해 둔 **뒤에** CLI를 하나 더 설치했다면 **Naota를 다시 시작하세요.** 실행 중인 프로세스는 시작 시점의 PATH를 계속 쓰기 때문에, 나중에 설치한 CLI를 찾지 못합니다.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="움직이는 터미널 그림: 한 줄짜리 설치 명령이 Python, 구독형 CLI 브레인 네 개, .env를 준비한 뒤 Naota가 http://localhost:7777 에서 실행 중이라고 알려 줍니다">
</p>

---

## 🤔 왜 Naota인가?

NAOTA는 챗봇이 **아닙니다**. 내 컴퓨터나 VPS에서 돌아가는 **셀프 호스팅 에이전트형 AI**로, 파일을 읽고 쓰고, MCP로 도구를 부르고, Skill을 실행하고, 백그라운드 작업을 줄 세우고, 스스로 일정을 잡습니다. 이 모든 기능은 **음성으로 조작하는 대시보드** 안에 있고, 그 뒤에는 시간이 갈수록 지식이 쌓이는 **Second Brain**(기억 + 위키)이 있습니다.

### 아무도 미리 말해 주지 않는 종속

AI 앱 하나를 골라 1년 동안 매일 써 보세요. 그리고 그 안에 무엇이 쌓였는지 살펴보세요.

- **수백 개의 대화**: 그동안 정리한 결정과 맥락이 담겨 있습니다.
- **나에 대한 기억**: 내가 누구인지, 어떻게 일하는지, 내 사업이 무엇을 파는지.
- **맞춤 지시문, 어시스턴트, 프로젝트**: 몇 시간씩 다듬은 노하우입니다.
- **자동화와 에이전트**: 그 플랫폼 안에서만 돌아갑니다.

이 모든 것이 업체의 서버에, 업체의 형식으로 저장됩니다. 그러다 다른 곳에서 더 좋은 모델이 나옵니다. 써 볼 수는 있지만 지금까지 한 일을 가져갈 수는 없습니다. 새 앱은 나를 전혀 모르고, 지시문은 옮겨지지 않으며, 기록은 예전 앱에 남습니다. 내보내기 기능이 있다 해도 대개 채팅 기록 덤프일 뿐, 다른 도구가 쓸 수 있는 기억은 아닙니다.

그래서 떠나지 못합니다. 예전 모델이 여전히 최고라서가 아니라, 떠나면 처음부터 다시 시작해야 하기 때문입니다. 업체가 가격을 올리거나, 사용 한도를 줄이거나, 모델을 내리거나, 계정을 막아 버리면 대안이 없습니다.

### Naota는 반대로 합니다: 모델은 빌려 쓰고, 브레인은 내가 가진다

Naota에서 모델은 갈아 끼울 수 있는 부품입니다. 내가 쌓아 올린 것은 모두 내 쪽에, 직접 열어 볼 수 있는 파일로 남습니다.

| 쌓이는 것 | 저장 위치 | 형식 |
|---|---|---|
| **대화** | 내 컴퓨터나 VPS의 `conversations.db`. 어느 브레인이 답했든 한곳에 모입니다 | SQLite, 전문 검색 가능 |
| **나에 대한 기억** | 브레인 안의 `memory/`: `MEMORY.md`와 사실 하나당 파일 하나 | Markdown |
| **지식** | 브레인의 Wiki 폴더와 Sources 폴더 | Markdown, Obsidian 호환 |
| **Skill** | `skills/<name>/SKILL.md` | Markdown |
| **에이전트와 워크플로** | `agents/*.md`, `workflows/*.md` | 프런트매터가 있는 Markdown |
| **루프와 리마인더** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

그 덕분에 얻는 것:

- **새 모델이 나왔나요? Models 페이지에서 바꾸고 하던 일을 이어 가세요.** 새 모델도 같은 기억을 읽고, 같은 Skill과 에이전트와 워크플로를 실행하고, MCP Hub를 통해 같은 연결을 씁니다. 옮길 것도, 다시 만들 것도 없습니다.
- **여러 브레인을 동시에 쓰세요.** 대화에는 강한 모델, 백그라운드 작업에는 저렴한 모델, 개인 메모에는 로컬 Ollama 모델을 두고, 모두 같은 브레인 위에서 일하게 할 수 있습니다.
- **Naota 없이도 읽을 수 있습니다.** 브레인은 Markdown 파일이 든 폴더일 뿐이라 Obsidian이나 아무 편집기로 열 수 있습니다. 내일 Naota가 사라져도 지식은 평범한 텍스트로 그대로 남습니다.
- **버전이 관리되고 옮기기 쉽습니다.** 학습이 한 번 일어날 때마다 git 커밋이 하나 생겨 한 번 눌러 되돌릴 수 있고, 브레인 전체를 내 비공개 GitHub 저장소에 동기화해 노트북과 VPS가 함께 쓸 수 있습니다.
- **데이터는 내 장비에 머뭅니다.** 중간에 Naota 클라우드 같은 것은 없습니다. 요청은 그 일에 내가 고른 모델 제공자에게만 가고, 로컬 Ollama 모델을 쓰면 컴퓨터 밖으로 아예 나가지 않습니다.

### 평범한 챗봇과 Naota 비교

| | 평범한 챗봇 | **NAOTA** |
|---|---|---|
| **브레인** | 모델 하나에 묶여 있고, 메시지마다 상태 없는 API 호출 한 번 | **교체 가능**: 15개 제공자, 각각 도구, MCP, Skill, 세션을 모두 갖추며 Ollama로 내 컴퓨터에서 돌리는 모델도 포함 |
| **기억** | 세션이 끝나면 잊어버림 | 나를 기억하고 대화할 때마다 두꺼워지는 **살아 있는 Second Brain** |
| **데이터** | 지어내거나 아예 없음 | 내가 연결한 서비스(매출, 광고, 캘린더, 이메일, 메신저)에서 가져온 **실제 수치** |
| **일** | 답하고 나서 기다림 | 결과를 알려 주는 **백그라운드 루프, 리마인더, AI가 굴리는 작업 큐** |
| **인터페이스** | 채팅창 하나 | 대시보드 + 지식 그래프 + **손을 쓰지 않는 음성** + Telegram, Slack, WhatsApp, Zalo + CLI |
| **내가 한 일** | 업체 서버에 업체 형식으로 남음 | **내 컴퓨터의 평범한 파일**: 기록, 기억, Skill, 에이전트, 워크플로가 어떤 새 모델로든 따라감 |
| **배포** | 남의 클라우드 | **셀프 호스팅**: 원클릭 [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX), Docker, 또는 아무 VPS |

> 💡 **원칙: 능력은 모델이 아니라 Naota에 있습니다.** 모든 브레인은 공용 연결 허브(MCP Hub) 하나를 통해 같은 도구 상자를 받습니다. Claude에서 Gemini로 바꿔도 잃는 것은 셸 접근뿐이고, 이것은 원래 CLI 엔진에만 있는 기능입니다.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="움직이는 그림: 채팅 메시지가 Naota로 들어가면 Naota는 일을 끝낼 수 있는 가장 작은 도구를 고릅니다. 바로 답하기부터 작업 대기열 추가, 에이전트, 워크플로, 리마인더, 루프 만들기까지">
</p>

---

## 🧠 15개 브레인, 하나의 도구 상자

**Models** 페이지에서 브레인을 고르고, 언제든 바꿀 수 있습니다. 현재 Naota는 **15개 제공자**를 지원합니다.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="움직이는 그림: 가운데 Naota 핵심과 그 둘레의 도구 상자(MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins). 브레인이 차례로 끼워지는 동안 모든 도구에 불이 켜진 채로 남습니다">
</p>

| 브레인 | 결제 방식 | 셸, 웹, 하위 에이전트 |
|---|---|---|
| **Claude Code** | 내 Claude 요금제 또는 Anthropic API 키 | ✅ |
| **ChatGPT** (Codex 경유) | 내 ChatGPT 요금제 | ✅ |
| **Grok Build** | 내 SuperGrok 또는 X Premium+ 요금제 | ✅ |
| **Antigravity CLI** | 내 Google 요금제(Antigravity IDE와 같은 모델 구성, Claude 포함) | 셸 ✅ |
| **OpenRouter** | API 키(키 하나로 수백 개 모델) | Naota 도구로 |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API 키 | Naota 도구로 |
| **Ollama Cloud** · **이 컴퓨터의 Ollama** | API 키, 또는 내 장비에서 무료 | Naota 도구로 |
| **OpenAI 호환 또는 Anthropic 호환 엔드포인트 아무거나** | 그 엔드포인트나 재판매처가 요구하는 방식 | Naota 도구로 |
| **Muse** (Meta, Muse Gateway 경유) | 쿠키를 붙여 넣어 연결한 내 Muse 계정(비공식) | Naota 도구로 |

모든 브레인은 연결된 MCP 서버를 부르고, 브레인을 읽고 쓰고, Skill을 실행하고, Kanban 작업을 줄 세우고, 에이전트, 워크플로, 루프, 리마인더를 만들 수 있습니다. CLI 엔진은 여기에 더해 **셸 명령 실행**, **웹 가져오기와 검색**, **병렬 하위 에이전트 생성**까지 합니다.

> [!WARNING]
> **구독 요금제에 백그라운드 작업을 맡기기 전에 알아 두세요.** Anthropic은 Claude Pro/Max를 Claude Code의 **일반적인 개인 사용** 범위로 정해 두었습니다. 쉬지 않는 백그라운드 실행(루프, 리마인더, Kanban 작업, 챗봇), VPS에서의 실행, 여러 사람이 계정 하나를 나눠 쓰는 경우는 이 범위 밖이므로 계정이 **잠길** 위험이 있습니다. 다만 지금까지 Naota에서 보고된 사례는 없습니다. 혹시 겪으셨다면 [Issues](https://github.com/vuongtex/naota/issues/new/choose)로 개발자에게 알려 주세요. Naota는 로그인 토큰을 절대 읽지 않고 실제 `claude` 바이너리를 실행하지만, 그렇다고 24시간 백그라운드 사용이 허용되는 것은 아닙니다. 안심하고 쓰려면 Models 페이지에서 Claude Code를 **API 키**로 돌리도록 설정하거나, **백그라운드 작업용 모델**을 다른 제공자로 지정하세요. xAI 요금제에도 같은 주의가 필요합니다. `server/claude_auth.py`를 참고하세요.

---

## ✨ 기능

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="움직이는 지식 그래프: Second Brain이 메모 몇 개에서 천 개가 넘게 자라는 동안 메모와 링크가 하나씩 나타납니다">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ 말로 대화하기
- **손을 쓰지 않는 음성**: 말하면 Naota가 듣고 소리 내어 답합니다(기본은 무료 Edge TTS, OpenAI나 ElevenLabs도 가능).
- **채팅 세션**을 저장하고, 다시 열고, 전문 검색할 수 있습니다. 긴 세션은 잘려 나가지 않고 요약으로 압축됩니다.
- **Telegram, Slack, WhatsApp, Zalo, CLI, 웹 대시보드**가 모두 같은 Naota와 이야기합니다([Slack과 WhatsApp 설정](../../../docs/en/29-slack-whatsapp.md)).
- **어떤 언어든**: Naota는 사용자가 쓴 언어로 답합니다. 인터페이스는 영어와 베트남어로 제공됩니다.

### 🧠 모든 것을 기억하기
- **Second Brain**: 장기 기억, Wiki, 원본 Sources를 담은 Markdown 보관함(Obsidian 호환).
- **지식 그래프**: `[[wikilink]]`로 이어진 메모를 오프라인에서도 동작하는 밝은 캔버스에 보여 줍니다.
- **스스로 학습**: 대화가 끝날 때마다 Naota가 기억, 위키 지식, Skill을 뽑아 정리합니다. 학습 한 번이 git 커밋 하나라서 **한 번 눌러 되돌릴 수 있습니다**.
- **GitHub에 백업**: 모든 브레인을 비공개 저장소와 양방향으로 동기화해 노트북과 VPS가 함께 씁니다.

</td>
<td width="50%" valign="top">

### ⚙️ 잠든 사이에 일하기
- **작업(Kanban)**: 목표를 평범한 말로 넘기세요. AI가 명세를 쓰고, 맡을 일꾼을 고르고, 백그라운드에서 실행하며, 예외가 생겼을 때만 부릅니다.
- **루프와 리마인더**: 일정 간격, 정해진 시각, cron 식에 맞춰 도는 백그라운드 작업이며, 각자 자기 결과를 점검합니다.
- **에이전트와 워크플로**: 자기 기억을 가진 전문 어시스턴트를 검증 단계가 있는 다단계 워크플로로 엮습니다.
- **챗봇**: 에이전트를 전용 Telegram, Slack, WhatsApp, Lark, Zalo 봇으로 고객 앞에 세우고, 함께 보는 받은편지함에서 언제든 대화를 넘겨받을 수 있습니다.

### 🔌 무엇이든 연결하기
- **MCP 연결 스토어**: 서비스마다 계정을 여러 개 둘 수 있고, Naota가 **강제로 지키는** 세 가지 권한 단계가 있습니다.
- **Skill과 플러그인**: 폴더 하나를 넣으면 노하우(Skill)나 네이티브 Python 도구(플러그인)가 모든 엔진에 추가됩니다.
- **이미지 생성**: 이미 로그인해 둔 ChatGPT 요금제로 만듭니다.
- **사용량 추적**: 하루별, 제공자별 토큰과 비용을 직접 입력한 몫과 저절로 돌아간 몫으로 나눠 보여 줍니다.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="밤의 Kanban 보드 움직이는 그림: 작업이 대기, 실행 중, 검토, 완료로 저절로 옮겨 가고 아침에 Telegram으로 보고가 도착합니다">
</p>


## 🏗️ 작동 방식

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

- **백엔드:** `server/`의 Python FastAPI. 엔진(`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), 도구(`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), 백그라운드 작업(`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), 언어와 지역 설정(`lang.py`, `lang_registry.py`, `localefmt.py`)으로 나뉩니다.
- **프런트엔드:** `dashboard/`의 순수 HTML/CSS/JS. 프레임워크도 빌드 단계도 없어 작은 VPS에서도 가볍습니다. 인터페이스 문구는 `dashboard/i18n/`에 있습니다.
- **Second Brain:** `brains/<brain name>/`에 있는 Markdown 보관함.

---

## 🚀 설치

> [!IMPORTANT]
> Naota는 컴퓨터에 대해 **전체 권한**을 가진 AI 브레인을 실행합니다. 공개 환경(Docker, VPS, Hostinger)에서 돌릴 때는 Naota가 **알아서 로그인을 강제합니다**. 앱을 열면 계정 만들기나 로그인 화면이 먼저 나오고, 비밀번호 없이는 아무도 조작할 수 없습니다.

<details open>
<summary><b>방법 1: Hostinger Docker Manager (도메인 + HTTPS, 원클릭)</b></summary>

> 🛒 **아직 VPS가 없나요?** [여기서 Hostinger VPS를 받으세요](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Docker Manager가 기본으로 들어 있어 Naota를 원클릭으로 설치할 수 있습니다. 준비가 끝나면 아래 단계로 돌아오세요.

Hostinger VPS → **Docker Manager → Compose → URL** → Hostinger용 파일 주소를 붙여 넣고 **Deploy**를 누릅니다.

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** 상자에는 세 항목만 있으면 됩니다: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`. 선택 항목으로 `NAOTA_AUTO_UPDATE`가 있는데, `true`로 두면 Naota가 매일 스스로 업데이트합니다.

Hostinger의 Traefik이 HTTPS 인증서를 발급하도록 `DOMAIN_NAME`을 지정하세요.
- **무료 주소**(도메인 구매 불필요): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud` (호스트 이름은 hPanel → VPS에서 확인, 예: `naota.srv1234567.hstgr.cloud`).
- **내 도메인:** `DOMAIN_NAME=example.com`으로 두고 A 레코드를 VPS IP로 향하게 합니다.

인증서가 나올 때까지 1-3분 기다린 뒤 `https://<DOMAIN_NAME>`을 엽니다. VPS에 Traefik이 없나요(Ubuntu 26 기본 이미지 등)? 같은 주소를 쓰면 됩니다. 함께 들어 있는 `naota-gateway`(Caddy)가 80/443 포트가 비어 있으면 인증서를 직접 받아 옵니다.

**처음 한 번만 하는 세 단계:**
1. **GHCR 이미지를 Public으로:** GitHub → 저장소 → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **관리자 계정 만들기:** `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD`를 채워 두거나(권장), 배포 직후 앱을 열어 직접 만드세요. 관리자가 없는 동안에는 링크를 가장 먼저 연 사람이 만들 수 있습니다. 그다음 **2FA를 켜세요**([보안과 계정](../../../docs/en/14-security-and-accounts.md)).
3. **Models** 페이지에서 **브레인에 로그인**합니다.

자세한 내용과 문제 해결: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>방법 2: 아무 VPS에서 Docker로 (clone 불필요)</b></summary>

> 🛒 **VPS가 필요한가요?** 이 방법은 [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX)에서도 돌아갑니다.

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

`http://<vps-ip>:7777`을 열고 곧바로 관리자 아이디와 비밀번호(8자 이상)를 정하세요. 또는 환경 변수에 `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD`를 미리 넣어 둘 수 있습니다. 그다음 2FA를 켭니다.

도메인 없이 원격으로 접속하려면 `docker compose --profile tunnel up -d`를 실행한 뒤 `docker compose logs tunnel | grep trycloudflare`로 HTTPS 링크를 확인하세요.

</details>

<details>
<summary><b>방법 3: Docker 없이 Linux 또는 macOS</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

스크립트가 Python, Node, CLI 브레인을 설치하고, venv를 만들고, 부팅할 때 시작되는 서비스를 등록한 뒤 접속 주소를 출력합니다.

🍎 **macOS에서 앱처럼 열기:** `NAOTA.app`(또는 `Start NAOTA.command`)을 더블클릭하세요. `./install.sh`가 로그인할 때 Naota가 시작되고 대시보드가 열리도록 설정합니다(끄려면 `./bin/naota-autostart.sh uninstall`). 자세한 내용: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>방법 4: Windows (개인 컴퓨터)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1`이 한 번에 모두 처리합니다: Python, venv와 라이브러리, 구독형 CLI 브레인 네 개(`claude`, `codex`, `agy`, `grok`), `.env`, 7777 포트 비우기, 서버 시작까지. 마지막에는 어떤 브레인이 준비됐는지 표로 보여 줍니다. `winget`이 없다면 먼저 Python 3.12("Add python.exe to PATH" 체크)와 Node.js LTS를 직접 설치한 뒤 다시 실행하세요.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **앱처럼 열기:** 처음 한 번 실행한 뒤에는 **`NAOTA.bat`**을 더블클릭하세요. 서버가 백그라운드에서 시작되고, 대시보드가 작업 표시줄 항목까지 갖춘 **전용 창**으로 열립니다. 설치 프로그램이 로그인할 때 Naota가 시작되고 대시보드가 열리도록 설정합니다(끄려면 `naota-autostart.bat uninstall` 또는 Settings의 버튼).

</details>

<details>
<summary><b>VPS 한 대에 Naota 여러 개 돌리기</b></summary>

브레인, 설정, 계정은 인스턴스마다 완전히 따로 유지됩니다. 인스턴스끼리 다른 값은 세 개뿐입니다: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** `docker-compose.hostinger.yml`을 두 번째 스택으로 한 번 더 배포하고 위 세 항목을 채웁니다.
- **직접 관리하는 VPS:** 기계 전체에 공용 프록시 `docker-compose.proxy.yml`을 한 번 띄운 뒤, 인스턴스마다 `docker-compose.multi.yml`로 폴더를 따로 둡니다. 프록시가 새 인스턴스를 알아서 찾아 SSL을 요청합니다.
- **네이티브:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

단계별 안내: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 처음 실행할 때

Naota를 열면 브라우저 언어로 설정 마법사가 차근차근 안내합니다.

1. **관리자 계정**: 공개 환경에서는 필수이며, 낯선 사람이 들어오지 못하게 막습니다.
2. **브레인 고르기**: 구독으로 한 번 로그인하거나 API 키를 붙여 넣습니다. Claude Code 카드에는 로그인한 요금제와 Anthropic API 키 사이를 오가는 **"Runs on"** 스위치가 있습니다.
3. **모델 고르기**: 나중에 제공자를 바꿔도 기능은 줄지 않습니다(CLI 엔진에만 있는 셸 명령은 예외).
4. **연결 설정**(선택): **Connections**를 열고 서비스를 고른 뒤 키를 붙여 넣거나 QR 코드를 스캔하세요. 그때부터 Naota가 그 서비스의 실제 수치로 보고합니다.

---

## 📖 Naota 사용하기

왼쪽 메뉴는 페이지를 **6개 그룹**으로 묶어 한꺼번에 보여 줍니다. **Advanced**만 접혀 있으니 이름을 눌러 펼치세요. 모든 페이지의 안내서가 [docs/en/](../../../docs/en/README.md)에 있습니다.

| 그룹 | 페이지 | 안내서 |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [채팅과 음성](../../../docs/en/02-chat-and-voice.md) · [지식 그래프](../../../docs/en/03-knowledge-graph.md) · [세션](../../../docs/en/04-sessions.md) · [파일 관리자](../../../docs/en/05-file-manager.md) · [스스로 학습](../../../docs/en/22-self-learning.md) |
| **Capabilities** | Partners(에이전트와 워크플로), Teams, Chatbot, Skills | [에이전트와 워크플로](../../../docs/en/07-agents-and-workflows.md) · [챗봇](../../../docs/en/25-chatbots.md) · [고객 대화](../../../docs/en/28-customer-conversations.md) · [Skill](../../../docs/en/06-skills.md) |
| **Work** | Tasks | [작업(Kanban)](../../../docs/en/21-kanban-work.md) · [반복 작업과 리마인더](../../../docs/en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [연결과 비즈니스 데이터](../../../docs/en/09-connections-and-business-data.md) · [Telegram](../../../docs/en/11-telegram.md) · [Zalo](../../../docs/en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [터미널](../../../docs/en/27-code-terminal.md) · [플러그인](../../../docs/en/20-plugins.md) |
| **System** | Models, Settings, Account | [모델과 엔진](../../../docs/en/10-models-and-engines.md) · [시작하기](../../../docs/en/01-getting-started.md) · [보안과 계정](../../../docs/en/14-security-and-accounts.md) · [사용량과 비용](../../../docs/en/23-usage-and-cost.md) · [Naota CLI](../../../docs/en/24-cli.md) |

더 보기: [Second Brain: 기억, Wiki, INGEST](../../../docs/en/13-second-brain.md) · [GitHub 백업](../../../docs/en/18-github-backup.md) · [메모 속 Tasks와 Dataview](../../../docs/en/19-tasks-and-dataview.md) · [브랜딩과 사용자 도메인](../../../docs/en/15-branding-and-domains.md) · [문제 해결](../../../docs/en/17-troubleshooting.md)

### 이렇게 써 보세요

- **숫자 물어보기:** *"오늘 매출이 어제와 비교해 어때?"* Naota가 알맞은 연결을 불러 실제 수치와 제안으로 답합니다.
- **지식 소화시키기:** 파일이나 메모를 넣어 주세요. Naota가 요약하고, 통찰을 뽑아 Wiki에 쓰고, 할 일을 제안합니다.
- **백그라운드 일 맡기기:** **Tasks** → **+ Assign goal** → *"이번 주 매출을 요약하고, 안 팔리는 재고를 찾고, 그걸 밀어 줄 캡션 세 개를 써 줘"*. AI가 명세를 쓰고, 실행하고, 결과를 알려 줍니다.
- **일정 잡기:** *"평일마다 8시 30분에 광고 예산 확인하라고 알려 줘"*. 채팅에서 말하거나 **Scheduled** 페이지에서 설정하세요.
- **목소리 쓰기:** 마이크를 누르거나(또는 핸즈프리를 켜고) 말하면 Naota가 소리 내어 답합니다.


## ⚙️ 설정 (`.env`)

모든 줄을 비워 둬도 Naota는 돌아갑니다. `env.example`을 `.env`로 복사한 뒤 필요한 것만 넣으세요. 변수별 설명이 담긴 전체 목록은 [docs/en/16-env-configuration.md](../../../docs/en/16-env-configuration.md)에 있습니다.

| 변수 | 의미 | 기본값 |
|---|---|---|
| `NAOTA_HOST` | 수신 주소. `127.0.0.1` = 이 컴퓨터에서만, `0.0.0.0` = 공개 | `127.0.0.1` |
| `NAOTA_PORT` | 포트 | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0`으로 로그인 강제를 켜거나 끔(기본: 공개 주소에 바인딩하면 켜짐) | *(자동)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | 배포할 때 관리자 생성 | - |
| `NAOTA_ALLOWED_HOSTS` | 허용 목록에 더할 호스트 이름(CSRF와 DNS 리바인딩 방어) | localhost + 내 도메인 |
| `NAOTA_STATE_DIR` | 설정, 세션, 암호화 키를 두는 곳 | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | 모든 브레인이 들어 있는 상위 폴더 | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false`면 내가 만든 플러그인을 모두 끔(서버 안에서 실제 Python을 실행하므로) | *(켜짐)* |
| `TTS_VOICE` / `TTS_RATE` | Edge TTS 목소리와 속도 | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 보안

- 공개 서버에서는 어떤 기능이든 쓰기 전에 **로그인이 필요합니다**. 브레인이 컴퓨터에서 전체 권한으로 돌아가기 때문입니다.
- **2FA(TOTP)**, 로그인 시도 횟수 제한, 8자 이상 비밀번호, HTTPS에서 `Secure` 쿠키, 30일 뒤 만료되는 세션.
- **CSRF와 DNS 리바인딩 방어**: 출처를 알 수 없는 쓰기 요청은 모두 거부합니다.
- **비밀 값은 암호화됩니다**: `settings.json` 안의 API 키, OAuth 토큰, 봇 토큰을 컴퓨터마다 다른 키로 암호화합니다.
- **내가 만든 플러그인은 기본으로 불러오지만, 앱에서 켜기 전까지는 하나하나 꺼져 있습니다**. 모두 끄려면 `NAOTA_ENABLE_USER_PLUGINS=false`로 설정하세요.
- **연결 권한은 모델이 아니라 허브가 강제합니다**: 읽기 전용 계정으로는 보내기, 결제, 게시를 할 수 없습니다.

취약점을 찾으셨나요? 공개 이슈를 열지 말고 [SECURITY.md](../../../SECURITY.md)를 따라 주세요.

---

## 🔄 업데이트

앱에서: **Settings → Updates → Update now**. 진행 막대가 보이고, 새 빌드가 문제를 일으키면 되돌리기 버튼이 있습니다. VPS에서: `cd naota && ./update.sh` (새 이미지를 받아 다시 시작하며, 볼륨 안의 데이터는 그대로 남습니다).

---

## 🩺 문제 해결

| 증상 | 해결 방법 |
|---|---|
| CLI를 설치했는데 Models 페이지에 설치되지 않았다고 나옴 | **Naota를 다시 시작하세요**: 실행 중인 프로세스는 시작할 때의 PATH를 그대로 씁니다. |
| 7777 포트가 사용 중이라 새 빌드가 시작되지 않음 | 먼저 예전 프로세스를 멈추고(`stop-naota.bat` 또는 PID 종료) 다시 시작하세요. |
| Hostinger가 이미지를 받아 오지 못함 | GHCR 패키지를 **Public**으로 바꾸고 GitHub Action 빌드가 끝날 때까지 기다리세요. |
| 브레인이 로그인되지 않았다고 함 | **Models** → 해당 제공자 카드 → 로그인. |

더 많은 내용은 [docs/en/17-troubleshooting.md](../../../docs/en/17-troubleshooting.md)에 있습니다.

---

## 📂 저장소 구조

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

## 🌍 언어

| 항목 | 현재 지원 언어 |
|---|---|
| **Naota의 답변** | 어떤 언어든: 사용자가 쓴 언어, 또는 Settings에서 고정한 언어로 답합니다 |
| **대시보드와 서버 메시지** | 🇬🇧 English · 🇻🇳 Tiếng Việt, 기기별 설정: 직접 고르기 전까지 브라우저마다 따로 언어가 정해집니다 |
| **연결 스토어, 플러그인, 새 브레인의 기본 파일** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README와 빠른 시작** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **전체 문서** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

언어를 추가하는 일은 코드가 아니라 데이터를 바꾸는 일입니다. `server/lang_registry.py`에 항목 하나, `dashboard/i18n/<code>.json` 파일 하나를 더하고, 원하면 `system/mcp-catalog.<code>.json`도 추가하면 됩니다. 아직 번역되지 않은 부분은 영어로 표시됩니다. 돕고 싶다면 [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations)를 보세요.

---

## 🤝 기여하기

버그 제보, 아이디어, 번역, 풀 리퀘스트 모두 환영합니다. 영어나 베트남어로 보내 주세요.

| 여기서 시작 | 얻을 수 있는 것 |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | 개발 환경 준비, 테스트 실행(`python tests/run.py`), 코드 규칙 |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | 각 부분이 어떻게 맞물리는지, 그리고 서버 모듈 지도 |
| [이슈 템플릿](https://github.com/vuongtex/naota/issues/new/choose) | 버그 제보, 기능 요청, 번역 지원 제안 |

[행동 강령](../../../CODE_OF_CONDUCT.md)을 지켜 주시고, 보안 문제는 [SECURITY.md](../../../SECURITY.md)에 적힌 대로 비공개로 알려 주세요.

Naota가 도움이 되었다면 저장소에 ⭐를 눌러 주세요. 다른 사람들이 Naota를 찾는 데 도움이 됩니다.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 크레딧

- **브레인:** [Claude Code](https://claude.com/claude-code)와 [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), 그리고 [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com), [Ollama](https://ollama.com)의 API.
- **도구 표준:** [Model Context Protocol](https://modelcontextprotocol.io). Naota의 연결 스토어 전체가 이 표준 위에서 돌아갑니다.
- Second Brain과 디지털 Bullet Journal 패턴.

## 📄 라이선스

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). All rights reserved. NAOTA 커뮤니티 회원은 NAOTA를 무료로 내려받아 설치하고 사용할 수 있습니다. 자세한 내용은 [LICENSE](../../../LICENSE)를 보세요.


<div align="center">
<br>
Made with ☕ in Vietnam by <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
