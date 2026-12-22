<!-- translated-from: README.en.md sha256:127f6018f46f -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA 로고">

# NAOTA

### 내 컴퓨터에서 나 대신 일하는 AI. 두뇌는 내가 고르고, 노트와 기억은 내 것으로 남습니다.

만든 사람: **[Hoàng Ngọc Vương](https://vuong.ai)** · [naota.vuong.ai](https://naota.vuong.ai)

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<strong>🌐 12개 언어로 제공</strong><br><br>
<a href="../../../README.en.md" title="English"><img src="../../assets/flags/gb.svg" alt="English" width="30"></a>
<a href="../vi/README.md" title="Tiếng Việt"><img src="../../assets/flags/vn.svg" alt="Tiếng Việt" width="30"></a>
<a href="../zh/README.md" title="简体中文"><img src="../../assets/flags/cn.svg" alt="简体中文" width="30"></a>
<a href="../es/README.md" title="Español"><img src="../../assets/flags/es.svg" alt="Español" width="30"></a>
<a href="../ja/README.md" title="日本語"><img src="../../assets/flags/jp.svg" alt="日本語" width="30"></a>
<a href="../hi/README.md" title="हिन्दी"><img src="../../assets/flags/in.svg" alt="हिन्दी" width="30"></a>
<a href="../pt-BR/README.md" title="Português"><img src="../../assets/flags/br.svg" alt="Português" width="30"></a>
<img src="../../assets/flags/kr.svg" alt="한국어" title="한국어" width="30">
<a href="../ru/README.md" title="Русский"><img src="../../assets/flags/ru.svg" alt="Русский" width="30"></a>
<a href="../de/README.md" title="Deutsch"><img src="../../assets/flags/de.svg" alt="Deutsch" width="30"></a>
<a href="../fr/README.md" title="Français"><img src="../../assets/flags/fr.svg" alt="Français" width="30"></a>
<a href="../id/README.md" title="Bahasa Indonesia"><img src="../../assets/flags/id.svg" alt="Bahasa Indonesia" width="30"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · 🇰🇷 **한국어** · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 번역 돕기](../../../CONTRIBUTING.md#translations)

</div>

> 이 페이지는 영어 원문 [README.en.md](../../../README.en.md)를 기계 번역한 것입니다. 내용이 다르면 원문이 맞습니다.

## 설치하기

내 컴퓨터에 맞는 줄을 골라 터미널에 붙여 넣으세요. 그 한 줄이 모든 일을 합니다.

| 내 컴퓨터 | 붙여 넣을 명령 |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux 또는 macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

직접 입력하기 싫으신가요? Claude Code나 Codex를 열고 이 저장소 링크를 준 뒤 *"NAOTA 설치해 줘"* 라고 말하세요. 같은 명령을 대신 실행합니다.

설치가 끝나면 **http://localhost:7777** 을 여세요. 설치 프로그램이 Python, `.env` 파일, 그리고 이미 쓰고 있을지 모르는 요금제로 돌아가는 두뇌 네 개(`claude`, `codex`, `agy`, `grok`)를 깔아 줍니다. 로그인은 **Models**(모델) 페이지에서 각각 하면 됩니다. 명령은 더 필요 없습니다.

일반 앱 아이콘이 더 편한가요? Windows와 macOS용 데스크톱 설치 프로그램은 [QUICKSTART.md](QUICKSTART.md)에 있습니다.

> **알아 두세요:** NAOTA가 이미 실행 중일 때 새 CLI를 설치했나요? **NAOTA를 다시 시작하세요.** 실행 중인 프로그램은 시작할 때의 PATH만 알기 때문에, 다시 시작하기 전에는 새 CLI를 찾지 못합니다.

![터미널에서 한 줄 설치가 진행됩니다. Python, 요금제 두뇌 네 개, .env가 설치되고 NAOTA가 http://localhost:7777 에서 실행 중이라고 알립니다](../../assets/diagrams/install-terminal.svg)

## NAOTA란

NAOTA는 채팅 창이 아닙니다. 일을 끝내 주는 AI입니다. 파일을 읽고 씁니다. 연결한 서비스를 호출합니다. 스킬을 실행합니다. 뒤에서 도는 작업을 맡고, 일정을 잡아 둘 수도 있습니다.

대시보드 하나에서 모두 씁니다. 글로 써도 되고 말로 해도 됩니다. 그 뒤에는 **Second Brain**이 있습니다. 노트, 기억, 위키 페이지가 담긴 폴더로, 쓸 때마다 조금씩 자랍니다.

모든 것에 세 가지 생각이 깔려 있습니다.

- **두뇌는 내가 고르고, 언제든 바꿀 수 있습니다.** 이미 가진 Claude, ChatGPT, Grok, Google 요금제를 쓰거나 API 키 하나만 있으면 됩니다.
- **능력은 모델이 아니라 NAOTA에 있습니다.** 어떤 두뇌든 같은 도구를 받습니다. 바꿔도 잃는 것이 없습니다.
- **진짜 숫자만 씁니다.** 판매 앱, 광고, 캘린더, 이메일을 연결하면 NAOTA가 거기서 보고합니다. 연결되지 않은 곳이면 추측하지 않고 그렇다고 말합니다.

![채팅 메시지가 NAOTA로 들어가면, NAOTA는 가장 가벼운 방법을 고릅니다. 바로 답하기, 작업 대기열에 넣기, 새 에이전트, 워크플로, 알림, 루프](../../assets/diagrams/chat-to-action.svg)

## 내 작업은 내 것으로

대부분의 AI 앱은 내가 쌓은 것을 앱 안에 둡니다. 대화, 나에 대한 기억, 맞춤 지침, 자동화가 모두 그 회사 서버에 있습니다. 더 좋은 모델이 다른 곳에 나오면 처음부터 다시 시작해야 합니다. 가격이 오르거나 모델이 사라져도 갈 곳이 없습니다.

NAOTA는 반대입니다. 모델은 빌리고, 두뇌는 내가 가집니다. 쌓은 모든 것은 내 디스크의 파일입니다.

| 쌓이는 것 | 보관 위치 | 파일 종류 |
|---|---|---|
| 대화 기록 | 내 컴퓨터나 VPS의 `conversations.db`, 모든 두뇌가 함께 씀 | 전문 검색이 되는 SQLite |
| 나에 대한 기억 | 두뇌 안의 `memory/`: `MEMORY.md`와 사실 하나당 파일 하나 | Markdown |
| 지식 | 두뇌의 Wiki와 Sources 폴더 | Obsidian으로 열리는 Markdown |
| 스킬 | `skills/<name>/SKILL.md` | Markdown |
| 에이전트와 워크플로 | `agents/*.md`, `workflows/*.md` | front matter가 있는 Markdown |
| 루프와 알림 | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown과 JSON |

그래서 얻는 것:

- **새 모델이 나왔나요? Models 페이지에서 바꾸고 계속하면 됩니다.** 새 두뇌도 같은 기억을 읽고 같은 스킬, 에이전트, 워크플로를 실행합니다.
- **두뇌를 섞어 쓰세요.** 대화에는 강한 모델, 백그라운드 작업에는 싼 모델, 개인 노트에는 내 컴퓨터의 Ollama 모델. 모두 같은 두뇌에서 일합니다.
- **NAOTA 없이도 읽을 수 있습니다.** 평범한 Markdown입니다. 내일 NAOTA가 사라져도 노트는 그대로 남습니다.
- **모든 변경은 되돌릴 수 있습니다.** 학습 한 번이 git 커밋 하나입니다. 두뇌 전체를 내 비공개 GitHub 저장소와 동기화해서 노트북과 VPS가 함께 쓸 수 있습니다.
- **중간에 NAOTA 클라우드가 없습니다.** 요청은 내가 고른 모델 회사로만 갑니다. 내 컴퓨터의 Ollama 모델을 쓰면 아무것도 밖으로 나가지 않습니다.

## 연결할 수 있는 두뇌

NAOTA는 지금 **15개 제공자**와 함께 쓸 수 있습니다. **Models** 페이지에서 고르세요.

![가운데 NAOTA 핵심이 있고 주변에 도구가 있습니다: MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins. 두뇌가 차례로 끼워져도 모든 도구가 그대로 켜져 있습니다](../../assets/diagrams/swappable-brain.svg)

**이미 내는 요금제로** (API 키를 따로 살 필요 없음):

- **Claude Code**: Claude 요금제, 원하면 Anthropic API 키.
- **Codex를 통한 ChatGPT**: ChatGPT 요금제.
- **Grok Build**: SuperGrok 또는 X Premium+ 요금제.
- **Antigravity CLI**: Google 요금제. Antigravity IDE와 같은 모델 목록이며 Claude 모델도 들어 있습니다.

**API 키로:** OpenRouter(키 하나로 수백 개 모델), OpenAI API, Anthropic API, Google Gemini, Groq, DeepSeek, Ollama Cloud.

**그 밖의 방법:** 내 컴퓨터의 Ollama(무료), OpenAI 또는 Anthropic 형식을 쓰는 모든 엔드포인트, Muse Gateway를 통한 Meta의 Muse(쿠키를 붙여 넣는 비공식 경로).

어떤 두뇌든 연결을 쓰고, 두뇌를 읽고 쓰고, 스킬을 실행하고, 작업을 대기열에 넣고, 에이전트, 워크플로, 루프, 알림을 만들 수 있습니다. API 두뇌는 NAOTA 자체 도구로 진짜 셸과 웹 검색을 씁니다. CLI 두뇌는 자체 셸, 웹 도구, 병렬 하위 에이전트를 더 갖고, 이전 세션을 이어 갈 수도 있습니다.

> ⚠️ **요금제로 하루 종일 작업을 돌리기 전에.** Anthropic은 Claude Pro와 Max를 평범한 개인 사용을 위해 팝니다. 쉬지 않는 백그라운드 작업(루프, 알림, 작업 대기열, 챗봇), VPS에서 실행, 한 계정을 여러 사람이 함께 쓰는 것은 그 범위를 넘습니다. 계정이 잠길 수 있습니다. 다만 지금까지 그런 일을 겪었다는 NAOTA 사용자는 없습니다. 겪었다면 [Issues](https://github.com/vuongtex/naota/issues/new/choose)로 알려 주세요. NAOTA는 로그인 토큰을 읽지 않고 진짜 `claude` 프로그램을 실행합니다. 그렇다고 24시간 사용이 허용되는 것은 아닙니다. 마음 편히 쓰려면 Models 페이지에서 Claude Code를 **API 키**로 바꾸거나, 백그라운드 작업을 다른 제공자로 보내세요. xAI 요금제도 마찬가지로 조심하세요. `server/claude_auth.py`를 보세요.

## 할 수 있는 일

![지식 그래프가 채워집니다. Second Brain이 노트 몇 개에서 천 개 넘게 자라며 노트와 링크가 하나씩 나타납니다](../../assets/diagrams/second-brain-grows.svg)

**말로 대화하기**

- 말하면 소리 내어 답합니다. 손을 쓸 필요가 없습니다. Edge TTS는 무료이고 기본으로 켜져 있으며, OpenAI와 ElevenLabs 목소리도 쓸 수 있습니다.
- 대화는 저장되고, 다시 열 수 있고, 단어 하나로도 찾을 수 있습니다. 긴 대화는 잘리지 않고 요약됩니다.
- 웹 대시보드, Telegram, Slack, WhatsApp, Zalo, 터미널 어디서든 같은 NAOTA를 만납니다([Slack과 WhatsApp 설정](../../en/29-slack-whatsapp.md)).
- 내가 쓴 언어로 답합니다. 화면은 영어와 베트남어로 나옵니다.

**기억하기**

- 두뇌는 장기 기억, Wiki, 원본 Sources가 담긴 Markdown 폴더입니다. Obsidian으로 열 수 있습니다.
- 지식 그래프가 `[[wikilink]]`로 이어진 노트를 보여 줍니다. 오프라인에서도 됩니다.
- 대화가 끝날 때마다 NAOTA는 남길 만한 것을 적어 둡니다. 기억, 위키 페이지, 스킬입니다. 한 번이 git 커밋 하나라서 한 번 눌러 되돌립니다.
- 모든 두뇌를 비공개 GitHub 저장소에 양방향으로 백업합니다.

**자리를 비운 동안 일하기**

- **Tasks**(작업): 목표를 평범한 말로 적으세요. AI가 내용을 정리하고, 맡을 사람을 고르고, 뒤에서 실행하고, 문제가 있을 때만 묻습니다.
- **루프와 알림**: 타이머, 정해진 시각, cron 일정으로 도는 작업입니다. 각자 자기 결과를 확인합니다.
- **에이전트와 워크플로**: 자기 기억을 가진 도우미를 서로 확인하는 단계로 이어 붙입니다.
- **챗봇**: Telegram, Slack, WhatsApp, Lark, Zalo에서 고객 앞에 에이전트를 세우세요. 대화는 받은편지함 하나로 모이고, 언제든 직접 이어받을 수 있습니다.

**도구 연결하기**

- 연결 스토어가 있습니다. 서비스 하나에 계정 여러 개를 두고 계정마다 권한 수준을 정하며, NAOTA는 그 수준을 넘는 일을 막습니다.
- 노하우는 스킬로, 진짜 Python 도구는 플러그인으로 더하세요. 모든 두뇌가 둘 다 씁니다.
- 로그인한 ChatGPT 요금제로 이미지를 만듭니다.
- 하루별, 제공자별 토큰과 비용을 봅니다. 내가 한 대화와 백그라운드 작업은 따로 셉니다.

![밤의 작업 보드: 카드가 Queued에서 Running, Review, Done으로 저절로 옮겨 가고, 아침이면 보고가 Telegram에 도착합니다](../../assets/diagrams/background-work.svg)

**구성 요소가 맞물리는 방식**

```mermaid
flowchart TB
    In["나: 대시보드, 음성, Telegram, Zalo, CLI"] --> Core["NAOTA 서버 (FastAPI)"]
    Jobs["작업, 루프, 알림"] --> Core
    Core --> Pick{"어떤 두뇌?"}
    Pick --> Plans["요금제 CLI: Claude Code, Codex, Grok Build, Antigravity"]
    Pick --> Keys["API 두뇌: OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama"]
    Plans --> Hub["MCP Hub: 모든 두뇌가 쓰는 도구 상자"]
    Keys --> Hub
    Hub --> Brain[("Second Brain: 기억, 위키, 소스")]
    Hub --> Apps["내 서비스: 판매, 광고, 캘린더, 이메일"]
```

서버는 `server/`에 있습니다. 대시보드는 `dashboard/`의 평범한 HTML, CSS, JavaScript이고 빌드 단계가 없어서 작은 VPS에서도 가볍습니다. 화면 문구는 `dashboard/i18n/`에 있습니다. 두뇌마다 `brains/<brain name>/` 폴더 하나입니다.

## 다른 설치 방법

> 🔒 AI 두뇌는 실행되는 컴퓨터에서 **모든 권한**을 가집니다. 그래서 NAOTA가 인터넷에서 보이면(Docker, VPS, Hostinger) **항상 로그인을 요구합니다**. 첫 화면에서 계정을 만들거나 로그인합니다.

### Hostinger Docker Manager: 내 도메인과 HTTPS를 클릭 한 번에

> 🛒 **아직 VPS가 없나요?** [여기서 Hostinger VPS를 받으세요](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Docker Manager가 들어 있어서 NAOTA를 클릭 한 번으로 올립니다.

VPS에서 **Docker Manager → Compose → URL**을 열고, 아래 링크를 붙여 넣은 뒤 **Deploy**를 누르세요.

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** 칸에는 세 개만 채우면 됩니다: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`. NAOTA가 매일 스스로 업데이트하길 원하면 `NAOTA_AUTO_UPDATE=true`를 더하세요.

`DOMAIN_NAME`이 있어야 Hostinger의 Traefik이 HTTPS를 줍니다.

- **무료 주소:** `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. 호스트 이름은 hPanel → VPS에 있습니다. 예: `naota.srv1234567.hstgr.cloud`.
- **내 도메인:** `DOMAIN_NAME=example.com`으로 두고 A 레코드를 VPS IP로 향하게 하세요.

인증서가 나오기까지 1~3분 기다린 뒤 `https://<DOMAIN_NAME>`을 여세요. Traefik이 없는 평범한 Ubuntu VPS도 같은 링크를 쓸 수 있습니다. 80번과 443번 포트가 비어 있으면 함께 들어 있는 `naota-gateway`(Caddy)가 직접 인증서를 받습니다.

처음 한 번만 할 일 세 가지:

1. **이미지를 공개로:** GitHub → 저장소 → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **관리자 만들기:** `NAOTA_ADMIN_USER`와 `NAOTA_ADMIN_PASSWORD`를 채우거나, 배포 직후 앱을 열어 직접 만드세요. 관리자가 생기기 전에는 링크를 먼저 연 사람이 만들 수 있습니다. 그다음 2FA를 켜세요([보안과 계정](../../en/14-security-and-accounts.md)).
3. **두뇌 연결:** **Models** 페이지를 열고 로그인하세요.

더 많은 도움말: [DEPLOY.en.md](../../../DEPLOY.en.md).


### 아무 VPS에서 Docker로, 저장소 복제 없이

> 🛒 **VPS가 필요한가요?** [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX)도 이 방법에 맞습니다.

```bash
# Docker가 필요합니다. 아직 없나요?  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # 선택: Claude에 한 번 로그인
docker compose up -d                                          # 이미지를 받고 시작
```

`http://<vps-ip>:7777`을 열고 바로 관리자 이름과 비밀번호(8자 이상)를 정하세요. `NAOTA_ADMIN_USER`와 `NAOTA_ADMIN_PASSWORD`를 미리 정해 둘 수도 있습니다. 그다음 2FA를 켜세요.

도메인은 없지만 밖에서 접속하고 싶나요? `docker compose --profile tunnel up -d`를 실행하면 `docker compose logs tunnel | grep trycloudflare`가 HTTPS 링크를 보여 줍니다.


### Docker 없이 Linux 또는 macOS

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

스크립트가 Python, Node, CLI 두뇌를 설치하고, venv를 만들고, 컴퓨터가 켜질 때 NAOTA가 시작되게 하고, 열 주소를 알려 줍니다.

🍎 **Mac에서 앱처럼 열기:** `NAOTA.app`(또는 `Start NAOTA.command`)을 더블클릭하세요. `./install.sh`는 로그인할 때 NAOTA가 시작되고 대시보드가 열리게도 합니다. 끄려면 `./bin/naota-autostart.sh uninstall`. 자세한 내용은 [bin/README.md](../../../bin/README.md).


### 내 PC의 Windows

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1`이 한 번에 다 합니다. Python, venv와 라이브러리, 요금제 두뇌 네 개(`claude`, `codex`, `agy`, `grok`), `.env` 파일, 7777번 포트 비우기, 서버 시작까지입니다. 마지막에 어떤 두뇌가 준비됐는지 표로 보여 줍니다. PC에 `winget`이 없으면 Python 3.12("Add python.exe to PATH" 체크)와 Node.js LTS를 직접 설치한 뒤 다시 실행하세요.

```
창과 실시간 로그로 시작:   setup.bat
그다음부터 조용히 시작:    start-naota.vbs   (로그는 server\naota.log)
멈추기:                    stop-naota.bat
대시보드:                  http://localhost:7777
```

🪟 **앱처럼 열기:** 처음 실행한 뒤에는 **`NAOTA.bat`**을 더블클릭하세요. 서버는 보이지 않게 시작되고, 대시보드는 작업 표시줄 버튼이 따로 있는 **자기 창**으로 열립니다. 설치 프로그램은 로그인할 때 NAOTA가 시작되게도 합니다. 끄려면 `naota-autostart.bat uninstall`을 실행하거나 Settings(설정)의 버튼을 쓰세요.


### 한 VPS에 NAOTA 여러 개

복사본마다 두뇌, 설정, 계정이 따로입니다. 복사본마다 바뀌는 값은 세 개뿐입니다: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** `docker-compose.hostinger.yml`을 새 스택으로 한 번 더 배포하고 그 세 개를 채우세요.
- **내 VPS:** 공용 프록시 `docker-compose.proxy.yml`을 컴퓨터 전체에 한 번만 시작하세요. 그다음 복사본마다 `docker-compose.multi.yml`로 폴더를 따로 주세요. 프록시가 새 복사본을 찾아 SSL을 스스로 받습니다.
- **Docker 없이:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

전체 안내는 [DEPLOY.en.md](../../../DEPLOY.en.md)에 있습니다.


## 설치 후 첫걸음

NAOTA를 처음 열면 짧은 설정 안내가 브라우저 언어로 네 단계를 보여 줍니다.

1. **관리자 계정.** 공개 서버에서는 꼭 필요합니다. 모르는 사람이 들어오지 못하게 합니다.
2. **두뇌 고르기.** 요금제로 한 번 로그인하거나 API 키를 붙여 넣으세요. Claude Code 카드에는 **Powered by**(실행 방식) 스위치가 있어서, 로그인한 요금제와 Anthropic API 키 중 고를 수 있습니다.
3. **모델 고르기.** 나중에 제공자를 바꿔도 기능은 그대로입니다.
4. **연결 추가**(원할 때). **Connections**(연결)를 열고 서비스를 고른 뒤 키를 붙여 넣거나 QR 코드를 스캔하세요. 그때부터 NAOTA는 거기서 나온 진짜 숫자로 보고합니다.

## 화면 둘러보기

페이지는 화면 왼쪽에 **6개 그룹**으로 나뉩니다. 덜 쓰는 페이지(Command line, Plugins, Integrations, Saved logins, Shared links)는 아래쪽 계정 메뉴의 **Advanced**(고급)에 있습니다. 페이지마다 [docs/en/](../../en/README.md)에 안내서가 있습니다.

| 그룹 | 들어 있는 페이지 | 더 읽기 |
|---|---|---|
| **Your brain** | Brain map, Chat, Documents, Memory | [채팅과 음성](../../en/02-chat-and-voice.md) · [지식 그래프](../../en/03-knowledge-graph.md) · [세션](../../en/04-sessions.md) · [파일](../../en/05-file-manager.md) · [스스로 배우기](../../en/22-self-learning.md) |
| **Your team** | Assistants, Team chats, Chatbots, Know-how, Web browser | [에이전트와 워크플로](../../en/07-agents-and-workflows.md) · [챗봇](../../en/25-chatbots.md) · [고객 대화](../../en/28-customer-conversations.md) · [스킬](../../en/06-skills.md) · [브라우저](../../en/38-browser.md) |
| **Jobs** | Tasks, Office | [작업](../../en/21-kanban-work.md) · [반복 작업과 알림](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, My channels | [연결과 비즈니스 데이터](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Command line, Plugins, Integrations, Saved logins, Shared links | [터미널](../../en/27-code-terminal.md) · [플러그인](../../en/20-plugins.md) · [로그인 보관함](../../en/33-login-vault.md) |
| **Setup** | Models, Preferences, My account | [모델과 엔진](../../en/10-models-and-engines.md) · [시작하기](../../en/01-getting-started.md) · [보안과 계정](../../en/14-security-and-accounts.md) · [사용량과 비용](../../en/23-usage-and-cost.md) · [NAOTA CLI](../../en/24-cli.md) |

함께 볼 만한 것: [Second Brain: 기억, Wiki, INGEST](../../en/13-second-brain.md) · [GitHub 백업](../../en/18-github-backup.md) · [노트 속 작업과 Dataview](../../en/19-tasks-and-dataview.md) · [브랜딩과 내 도메인](../../en/15-branding-and-domains.md) · [문제 해결](../../en/17-troubleshooting.md)

첫날 해 볼 만한 것:

- **숫자 묻기:** *"오늘 매출이 어제와 비교해 어때?"* NAOTA가 맞는 연결에 물어보고 진짜 숫자와 제안 한두 가지로 답합니다.
- **파일 넣기:** 문서나 노트를 넣으세요. NAOTA가 요약하고, 핵심을 뽑고, Wiki에 더하고, 다음 할 일을 제안합니다.
- **일 맡기기:** **Tasks**에서 **Give Naota a task**(NAOTA에게 일 맡기기)를 누르고 *"이번 주 매출 정리하고, 안 팔리는 재고 찾고, 그걸 팔 게시글 세 개 써 줘"* 처럼 적으세요. 계획하고, 실행하고, 보고합니다.
- **알림 정하기:** *"평일마다 8시 30분에 광고 예산 확인하라고 알려 줘"*. 채팅으로 말하면 Tasks 페이지의 반복 목록에서 볼 수 있습니다.
- **목소리 쓰기:** 마이크를 누르거나 핸즈프리를 켜고 그냥 말하세요.

## .env 설정

모든 줄을 비워 둬도 NAOTA는 돌아갑니다. `env.example`을 `.env`로 복사하고 필요한 것만 더하세요. 모든 변수는 [docs/en/16-env-configuration.md](../../en/16-env-configuration.md)에 설명되어 있습니다.

| 변수 | 하는 일 | 기본값 |
|---|---|---|
| `NAOTA_HOST` | 받을 주소. `127.0.0.1` = 이 컴퓨터만, `0.0.0.0` = 네트워크에 공개 | `127.0.0.1` |
| `NAOTA_PORT` | 포트 | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` 또는 `0`으로 로그인을 강제로 켜거나 끔(기본은 서버가 공개일 때 켜짐) | *(자동)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | 배포할 때 관리자 만들기 | - |
| `NAOTA_ALLOWED_HOSTS` | 받아들일 호스트 이름 추가(CSRF와 DNS rebinding 방어) | localhost + 내 도메인 |
| `NAOTA_STATE_DIR` | 설정, 세션, 암호화 키를 두는 곳 | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | 모든 두뇌가 들어 있는 폴더 | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false`면 직접 더한 플러그인을 끔(서버 안에서 진짜 Python을 실행함) | *(켜짐)* |
| `TTS_VOICE` / `TTS_RATE` | 어떤 Edge TTS 목소리가 얼마나 빠르게 말할지 | `en-US-EmmaMultilingualNeural` / `+5%` |

## 안전하게 쓰기

- 공개 서버에서는 로그인하기 전까지 아무것도 되지 않습니다. 두뇌가 컴퓨터에서 모든 권한을 갖기 때문입니다.
- 인증 앱으로 하는 2FA, 로그인 실패 횟수 제한, 8자 이상 비밀번호, HTTPS에서 `Secure` 쿠키, 30일 뒤 끝나는 세션.
- 모르는 출처에서 온 쓰기 요청은 거절합니다(CSRF와 DNS rebinding 방어).
- `settings.json`의 API 키, OAuth 토큰, 봇 토큰은 컴퓨터마다 다른 키로 암호화됩니다.
- 직접 더한 플러그인은 기본으로 불러오지만, 앱에서 켜기 전까지는 하나하나 꺼져 있습니다. `NAOTA_ENABLE_USER_PLUGINS=false`면 모두 꺼집니다.
- 연결의 권한 수준은 모델에 맡기지 않고 NAOTA가 직접 지킵니다. 읽기 전용 계정으로는 보내기, 결제, 게시를 할 수 없습니다.

보안 구멍을 찾았나요? 공개 이슈 대신 [SECURITY.md](../../../SECURITY.md)를 따라 주세요.

## 업데이트

앱 왼쪽 아래의 버전 번호를 눌러 **Releases**(릴리스)를 열고 **Update right away**(지금 업데이트)를 누르세요. 진행 막대가 보이고, 새 버전에 문제가 있으면 되돌릴 수 있습니다. VPS에서는 `cd naota && ./update.sh`가 새 이미지를 받아 다시 시작합니다. 볼륨 안의 데이터는 그대로 남습니다.

## 문제가 생겼을 때

| 보이는 증상 | 할 일 |
|---|---|
| CLI를 설치했는데 Models 페이지에 없다고 나온다 | **NAOTA를 다시 시작하세요.** 실행 중인 프로그램이 아직 예전 PATH를 갖고 있습니다. |
| 7777번 포트가 사용 중이라 새 버전이 시작되지 않는다 | 예전 것을 먼저 멈추고(`stop-naota.bat` 또는 프로세스 종료) 다시 시작하세요. |
| Hostinger가 이미지를 받지 못한다 | GHCR 패키지를 **Public**으로 바꾸고 GitHub 빌드가 끝날 때까지 기다리세요. |
| 두뇌가 로그인되지 않았다고 한다 | **Models**로 가서 그 제공자의 카드를 열고 로그인하세요. |

더 많은 해결법은 [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md)에 있습니다.

## 이 저장소에 든 것

```
naota/
├── server/          # 백엔드: 두뇌, 연결, 백그라운드 작업, 채널, 기억
├── dashboard/       # 화면 (평범한 JavaScript, 빌드 단계 없음)
│   └── i18n/        # 화면 문구, 언어마다 JSON 파일 하나
├── brains/          # 모든 Second Brain (첫 번째는 brains/Brain Default)
├── system/          # 앱과 함께 오는 것: 기본 플러그인, 시스템 스킬, 연결 목록
├── docs/            # 안내서: 영어는 docs/en/, 번역은 docs/i18n/
├── tests/           # Python과 JavaScript 테스트 (python tests/run.py)
├── install.sh, install.ps1, update.sh   # 설치와 업데이트 스크립트
├── Dockerfile, docker-compose*.yml      # 컨테이너 설정
└── CLAUDE.md        # NAOTA가 따르는 시스템 프롬프트
```

## 언어

| 부분 | 언어 |
|---|---|
| **NAOTA의 답** | 어떤 언어든. 내가 쓴 언어나 Preferences에서 정한 언어로 답합니다 |
| **화면과 서버 메시지** | 🇬🇧 English · 🇻🇳 Tiếng Việt, 직접 고르기 전까지 기기마다 정해짐 |
| **연결 목록, 플러그인, 새 두뇌의 시작 파일** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **이 페이지와 빠른 시작** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **전체 안내서** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

새 언어에는 코드가 아니라 데이터가 필요합니다. `server/lang_registry.py`에 항목 하나, `dashboard/i18n/<code>.json` 하나, 원하면 `system/mcp-catalog.<code>.json`도. 아직 번역되지 않은 부분은 영어로 보입니다. 돕고 싶나요? [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations)를 보세요.

## 함께 만들기

버그 신고, 아이디어, 번역, 풀 리퀘스트 모두 환영합니다. 영어나 베트남어로 써 주세요.

- [CONTRIBUTING.md](../../../CONTRIBUTING.md): 개발용 복사본 준비, 테스트 실행(`python tests/run.py`), 코드 스타일.
- [ARCHITECTURE.md](../../../ARCHITECTURE.md): 구성 요소가 어떻게 이어지는지, 서버 모듈 지도.
- [이슈 양식](https://github.com/vuongtex/naota/issues/new/choose): 버그 신고, 기능 요청, 번역 제안.

[행동 강령](../../../CODE_OF_CONDUCT.md)을 지켜 주시고, 보안 문제는 [SECURITY.md](../../../SECURITY.md)에 나온 대로 비공개로 알려 주세요.

NAOTA가 도움이 됐다면 저장소에 ⭐ 하나가 다른 사람이 찾는 데 도움이 됩니다.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## 라이선스

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). 모든 권리 보유. NAOTA 커뮤니티 회원은 NAOTA를 무료로 내려받고, 설치하고, 쓸 수 있습니다. [LICENSE](../../../LICENSE)를 보세요.

NAOTA는 다른 곳에서 만든 두뇌와 도구와 함께 일합니다: Anthropic의 [Claude Code](https://claude.com/claude-code)와 [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview), OpenAI의 [Codex CLI](https://developers.openai.com/codex/cli), xAI의 [Grok Build](https://x.ai), Google의 [Antigravity](https://antigravity.google), 그리고 [OpenRouter](https://openrouter.ai), [Google Gemini](https://ai.google.dev), [Groq](https://groq.com), [Ollama](https://ollama.com)의 API입니다. 모든 연결은 [Model Context Protocol](https://modelcontextprotocol.io) 위에서 돌아갑니다.

<p align="center">베트남에서 ☕와 함께 만든 사람: <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b></p>
