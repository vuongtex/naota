<!-- translated-from: QUICKSTART.en.md sha256:b8c936522aba -->
# NAOTA - 빨리 시작하기

*[English](../../../QUICKSTART.en.md) · [Tiếng Việt](../../../QUICKSTART.md) · [简体中文](../zh/QUICKSTART.md) · [Español](../es/QUICKSTART.md) · [日本語](../ja/QUICKSTART.md) · [हिन्दी](../hi/QUICKSTART.md) · [Português](../pt-BR/QUICKSTART.md) · **한국어** · [Русский](../ru/QUICKSTART.md) · [Deutsch](../de/QUICKSTART.md) · [Français](../fr/QUICKSTART.md) · [Bahasa Indonesia](../id/QUICKSTART.md)*

> 이 한국어 페이지는 영어 빠른 시작 안내([QUICKSTART.en.md](../../../QUICKSTART.en.md))를 옮긴 것입니다.

이 페이지만 따라 하면 아무것도 없는 상태에서 몇 분 안에 NAOTA가 돌아갑니다. 기능마다 따로 쓴 안내서는 [docs/en/](../../../docs/en/README.md)에 있습니다.

## 내 컴퓨터 (Windows, macOS) - 설치 파일 받기

매일 쓰는 컴퓨터에서는 NAOTA가 보통 앱처럼 깔립니다. 파일 하나만 실행하면 됩니다. 그 뒤로는 NAOTA 아이콘을 누르면 열립니다. 설치 프로그램은 컴퓨터에 이미 있는 것(Git, Python, Node, AI 두뇌)을 먼저 살핍니다. 그리고 없는 것만 더합니다.

- **Windows 10/11:** [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe)를 받아 더블클릭하세요. 그다음 Next만 계속 누르면 됩니다. 설치 단계는 전부 Setup 창 안에 보입니다. 검은 창이 따로 뜨지 않습니다. 전체는 몇 분이면 끝납니다. 다 되면 바탕 화면과 Start 메뉴에 NAOTA 아이콘이 생깁니다.
- **macOS 11 이상:** **Terminal**을 여세요(Launchpad에서 Terminal이라고 치면 됩니다). 아래 줄을 붙여 넣고 Enter를 누르세요. 이렇게 깐 앱에는 macOS가 경고를 띄우지 않습니다.
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  스크립트가 NAOTA를 받아서 **NAOTA**를 **Applications**에 넣습니다. 남은 설치는 그 Terminal 창에서 마칩니다. 중간에 NAOTA 관리자 계정과 Mac 비밀번호를 한 번 물을 수 있습니다. 끝나면 Launchpad에서 NAOTA를 켜세요.

  파일로 깔 수도 있습니다. [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg)를 받아 여세요. **NAOTA**를 **Applications**로 끌어다 놓고 Launchpad에서 켜세요. 이 앱은 아직 Apple Developer ID 서명이 없습니다. 그래서 처음 켤 때 macOS가 막습니다. 통과시키는 방법은 아래 "막혔을 때" 부분을 보세요.

아이콘을 누르면 NAOTA가 주소창 없는 자기만의 창으로 열립니다. 컴퓨터를 켜면 NAOTA도 저절로 켜집니다. 앱 안의 **Update** 버튼은 다른 설치 방식과 똑같이 됩니다. 내 데이터는 사용자 폴더 안의 `Naota` 폴더에 저장됩니다. 앱을 지워도 이 폴더는 남습니다.

**Windows: 경고 화면 없이 까는 방법 (추천).** Windows 설치 파일에는 아직 코드 서명이 없습니다. 그래서 처음 받을 때 브라우저가 막습니다. 명령어 한 줄을 쓰면 NAOTA 로고까지 똑같은 설치 파일을 막힘 없이 받아 옵니다. Start를 누르고 `PowerShell`을 쳐서 여세요. 이 줄을 붙여 넣고 Enter를 누르세요.
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

브라우저에서 받다가 막혔을 때:
- Edge나 Chrome이 "Naota-Setup.exe isn't commonly downloaded"라고 하고 파일을 남기지 않을 때: 다운로드 목록에서 그 줄에 마우스를 올리고 점 세 개를 누르세요. **Keep**을 고르고, 이어서 **Show more**, **Keep anyway**를 누르세요.
- Windows가 "Windows protected your PC"라고 할 때: **More info**를 누르고 **Run anyway**를 누르세요.
- 백신이 파일을 지우거나, Windows가 막으면서 **Run anyway**를 주지 않을 때(Smart App Control이 켜진 경우): .exe는 건너뛰세요. [Git](https://git-scm.com/download/win)을 깔고 PowerShell을 여세요. 이 줄을 붙여 넣고 Enter를 누르세요. 끝나면 NAOTA가 http://localhost:7777 에 있고, 컴퓨터와 함께 켜집니다.
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS가 앱을 열지 않을 때: **System Settings → Privacy & Security**를 여세요. 맨 아래로 내려가 **Open Anyway**를 누르고, NAOTA를 다시 켜세요.

## 방법 1 - Docker Manager가 있는 Hostinger VPS (클릭 한 번)

> 🛒 **아직 VPS가 없나요?** [Hostinger VPS는 여기서 마련할 수 있습니다](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Docker Manager가 들어 있어서 NAOTA를 클릭 한 번으로 깝니다. VPS가 준비되면 아래 순서를 따라 하세요.

1. hPanel에서 VPS → **Docker Manager** → **Compose** → **Compose from URL**로 가세요.
2. 이 주소를 붙여 넣으세요.
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. (하고 싶을 때만. HTTPS가 되는 도메인을 원하면) **Environment** 칸에 이것을 넣으세요.
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   (호스트 이름은 hPanel → VPS에 나와 있습니다. 예: `naota.srv1234567.hstgr.cloud`.)
4. **Deploy**를 누르고 1-3분 기다리세요. 그러면 **Open** 버튼(또는 `https://<DOMAIN_NAME>`)으로 앱이 열립니다.
5. 첫 화면에서 관리자 계정을 만들라고 합니다. 그 뒤 컨테이너 터미널에서 Claude Code에 한 번 로그인하세요: `claude auth login --claudeai`.

**Ubuntu 26**이 깔린 VPS나, Hostinger의 Traefik이 없는 깨끗한 시스템이어도 같은 주소를 붙여 넣으면 됩니다. `DOMAIN_NAME`은 비워 둬도 됩니다. 그러면 **Open**이 `https://naota.srvXXXX.hstgr.cloud`나 `https://srvXXXX.hstgr.cloud`로 보내 줍니다. 그 주소가 언제 열리는지는 **Preferences → Domain**이 알려 줍니다. 스택 안의 `naota-gateway` 컨테이너는 80번과 443번 포트가 비어 있으면 `DOMAIN_NAME`용 HTTPS 인증서를 받아 옵니다. 그러니 방화벽에서 두 포트를 모두 여세요.

업데이트하기: 앱의 Releases 페이지에서 **⬆ Update right away**를 누르세요. 아니면 Docker Manager에서 **Redeploy**를 누르세요(이미지는 `:latest`이고 `pull_policy: always`입니다). 어느 쪽이든 두뇌의 데이터는 볼륨에 그대로 남습니다.

## 방법 2 - Docker로 어떤 컴퓨터나 VPS에든

> 🛒 **VPS를 찾고 있나요?** 이 방법도 [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX)에서 됩니다.

```
docker compose -f docker-compose.yml up -d
```
그다음 http://localhost:7777 을 여세요. Caddy를 거쳐 HTTPS로 쓰려면 명령에 `-f docker-compose.https.yml`을 더하세요.

## 방법 3 - Docker 없이 Windows에 바로

1. Python 3.12와 Node 22를 까세요.
2. 프로젝트 폴더에서 `setup.bat`을 한 번 실행하세요. .venv를 만들고, 필요한 것들을 깔고, CLI 엔진 두 개(Claude Code와 Codex)도 깝니다.
3. `start-naota.bat`을 실행하면 NAOTA가 뒤에서 켜집니다. 끄려면 `stop-naota.bat`을 실행하세요.
4. 브라우저에서 http://localhost:7777 로 가세요.

## 켜고 나서 할 일

- **Models** 페이지에서 **엔진과 모델을 고르세요** (Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama).
- **Connections** 페이지에서 **내 데이터를 이으세요** (POS, 광고, 일정, Zalo...). 그래야 보고서가 진짜 숫자를 씁니다. [docs/09](../../../docs/en/09-connections-and-business-data.md)를 보세요.
- **Memory** 페이지에서 **두뇌를 GitHub에 백업하세요**. 그러면 데이터를 잃지 않습니다. [docs/18](../../../docs/en/18-github-backup.md)을 보세요.
- **Preferences**의 **Amount used** 탭에서 **토큰을 얼마나 쓰는지 살피세요**. [docs/23](../../../docs/en/23-usage-and-cost.md)을 보세요.

## 안내서 모음

[docs/en/README.md](../../../docs/en/README.md)에는 기능 하나마다 안내서가 하나씩 있습니다. 채팅과 음성, 지식 그래프, 스킬, 에이전트, 워크플로, 반복 작업, Kanban, 스스로 배우기, 연결, Telegram, Zalo, 플러그인, 보안, 백업 등이 있습니다. 베트남어 안내서는 [docs/README.md](../../../docs/README.md)에 있습니다.

## 자주 생기는 문제

- **Hostinger에서 Update 버튼을 눌러도 아무 일이 없어요.** 이 버튼은 스택에 함께 들어 있는 `naota-watchtower` 컨테이너로 움직입니다. 스택에 "Partially running"이라고 나오면 그 컨테이너의 로그를 읽어 보세요. 고칠 수 없으면 Docker Manager의 **Redeploy**로 업데이트하세요.
- **ChatGPT/Codex가 "model not supported"라고 해요.** Models 페이지에서 `gpt-5.5` 같은 Codex 모델을 고르세요. `gpt-5-mini`와 `gpt-4o`는 API 모델이라서 Codex 계정으로는 돌릴 수 없습니다.
- 그 밖의 문제: [docs/17 - Troubleshooting](../../../docs/en/17-troubleshooting.md).
