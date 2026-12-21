<!-- translated-from: QUICKSTART.en.md sha256:b8c936522aba -->
# NAOTA - 빠른 시작

*[English](../../../QUICKSTART.en.md) · [Tiếng Việt](../../../QUICKSTART.md) · [简体中文](../zh/QUICKSTART.md) · [Español](../es/QUICKSTART.md) · [日本語](../ja/QUICKSTART.md) · [हिन्दी](../hi/QUICKSTART.md) · [Português](../pt-BR/QUICKSTART.md) · **한국어** · [Русский](../ru/QUICKSTART.md) · [Deutsch](../de/QUICKSTART.md) · [Français](../fr/QUICKSTART.md) · [Bahasa Indonesia](../id/QUICKSTART.md)*

> 이 페이지는 영어 빠른 시작 안내를 자동으로 번역한 것입니다.

이 페이지를 따라가면 아무것도 없는 상태에서 몇 분 만에 NAOTA를 돌려 볼 수 있습니다. 기능마다 따로 안내서가 있으며 [docs/en/](../../../docs/en/README.md)에서 볼 수 있습니다.

## 개인 컴퓨터 (Windows, macOS) - 설치 프로그램 내려받기

매일 쓰는 컴퓨터라면 NAOTA를 보통 앱처럼 설치합니다. 파일 하나만 실행하면 그다음부터는 NAOTA 아이콘으로 열 수 있습니다. 설치 프로그램은 컴퓨터에 이미 무엇이 있는지(Git, Python, Node, AI 브레인) 살펴보고 빠진 것만 채워 넣습니다.

- **Windows 10/11:** [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe)를 받아 더블클릭하고 Next를 계속 누르세요. 설치 단계는 모두 Setup 창 안에 표시되고 검은 창이 따로 뜨지 않으며, 전체 과정은 몇 분이면 끝납니다. 끝나면 바탕 화면과 시작 메뉴에 NAOTA 아이콘이 생깁니다.
- **macOS 11 이상:** **터미널**을 열고(Launchpad에서 Terminal 입력) 아래 줄을 붙여 넣은 뒤 Enter를 누르세요. 이 방법으로 설치한 앱에는 macOS가 경고를 띄우지 않습니다.
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  스크립트가 NAOTA를 내려받아 **NAOTA**를 **Applications**에 넣고, 그 터미널 창에서 설치를 마무리합니다. 중간에 NAOTA 관리자 계정과 Mac 암호를 한 번 물어볼 수 있습니다. 그다음 Launchpad에서 NAOTA를 실행하세요.

  파일로 설치할 수도 있습니다. [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg)를 받아 열고, **NAOTA**를 **Applications**로 끌어다 놓은 뒤 Launchpad에서 실행하세요. 앱에 아직 Apple Developer ID 서명이 없어서 macOS가 첫 실행을 막습니다. 통과시키는 방법은 아래 "막혔을 때" 부분을 보세요.

아이콘을 누르면 NAOTA가 주소 표시줄 없는 전용 창으로 열립니다. 컴퓨터가 켜질 때 NAOTA도 저절로 시작되고, 앱 안의 **Update** 버튼은 다른 설치 방식과 똑같이 동작합니다. 데이터는 사용자 폴더 안의 `Naota` 폴더에 저장되며, 앱을 지워도 이 폴더는 그대로 남습니다.

**Windows: 경고 화면이 뜨지 않는 방법(권장).** Windows 설치 프로그램에는 아직 코드 서명이 없어서, 처음 내려받을 때 브라우저가 막습니다. 한 줄짜리 명령을 쓰면 NAOTA 로고까지 그대로인 같은 설치 프로그램을 막힘 없이 받아 옵니다. 시작을 누르고 `PowerShell`을 입력해 연 다음, 아래 줄을 붙여 넣고 Enter를 누르세요.
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

브라우저로 내려받다가 막혔을 때:
- Edge나 Chrome에 "Naota-Setup.exe isn't commonly downloaded"라고 뜨고 아무것도 저장되지 않으면: 다운로드 목록에서 그 줄에 마우스를 올리고 점 세 개를 누른 뒤 **Keep**, 이어서 **Show more**와 **Keep anyway**를 고르세요.
- Windows에 "Windows protected your PC"라고 뜨면: **More info**를 누르고 **Run anyway**를 누르세요.
- 백신이 파일을 지우거나, Windows가 막으면서 **Run anyway**를 보여 주지 않으면(Smart App Control이 켜진 경우): .exe는 건너뛰세요. [Git](https://git-scm.com/download/win)을 설치하고 PowerShell을 연 다음, 아래 줄을 붙여 넣고 Enter를 누르세요. 끝나면 NAOTA가 http://localhost:7777 에서 열리고 컴퓨터와 함께 시작됩니다.
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS가 앱을 열지 않으면: **System Settings → Privacy & Security**를 열고 맨 아래로 내려가 **Open Anyway**를 누른 뒤 NAOTA를 다시 실행하세요.

## 방법 1 - Docker Manager가 있는 Hostinger VPS (원클릭)

> 🛒 **아직 VPS가 없나요?** [Hostinger VPS는 여기서 받을 수 있습니다](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Docker Manager가 함께 들어 있어 NAOTA를 원클릭으로 설치합니다. VPS가 준비되면 아래 단계를 따라 하세요.

1. hPanel에서 VPS → **Docker Manager** → **Compose** → **Compose from URL**로 갑니다.
2. 다음 주소를 붙여 넣습니다.
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. (선택, HTTPS 도메인을 쓰려면) **Environment** 상자에 다음을 넣습니다.
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   (호스트 이름은 hPanel → VPS에 나와 있습니다. 예: `naota.srv1234567.hstgr.cloud`.)
4. **Deploy**를 누르고 1-3분 기다리세요. 그다음 **Open** 버튼(또는 `https://<DOMAIN_NAME>`)으로 앱을 엽니다.
5. 첫 화면에서 관리자 계정을 만들라고 합니다. 그 뒤 컨테이너 터미널에서 Claude Code에 한 번 로그인하세요: `claude auth login --claudeai`.

**Ubuntu 26** VPS나 Hostinger의 Traefik이 없는 기본 시스템이라면, 같은 주소를 붙여 넣고 `DOMAIN_NAME`은 비워 둬도 됩니다. 그러면 **Open**이 `https://naota.srvXXXX.hstgr.cloud` 또는 `https://srvXXXX.hstgr.cloud`로 보내 주고, 그 주소가 언제 열리는지는 **Settings → Domain**에서 알려 줍니다. 스택 안의 `naota-gateway` 컨테이너는 80번과 443번 포트가 비어 있으면 `DOMAIN_NAME`용 HTTPS 인증서를 받아 오므로, 방화벽에서 두 포트를 모두 열어 두세요.

업데이트: 앱의 Updates 페이지에서 **⬆ Update now**를 누르거나, Docker Manager에서 **Redeploy**를 누르세요(이미지는 `:latest`, `pull_policy: always`). 어느 쪽이든 브레인 데이터는 볼륨에 그대로 남습니다.

## 방법 2 - 아무 컴퓨터나 VPS에서 Docker로

> 🛒 **VPS를 찾고 있나요?** 이 방법은 [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX)에서도 돌아갑니다.

```
docker compose -f docker-compose.yml up -d
```
그다음 http://localhost:7777 을 여세요. Caddy를 거쳐 HTTPS로 쓰려면 명령에 `-f docker-compose.https.yml`을 덧붙이면 됩니다.

## 방법 3 - Docker 없이 Windows에 바로 설치

1. Python 3.12와 Node 22를 설치합니다.
2. 프로젝트 폴더에서 `setup.bat`을 한 번 실행합니다. .venv를 만들고 의존성을 설치하며, CLI 엔진 두 개(Claude Code, Codex)까지 설치해 줍니다.
3. `start-naota.bat`을 실행하면 NAOTA가 백그라운드에서 시작되고, `stop-naota.bat`으로 멈출 수 있습니다.
4. 브라우저에서 http://localhost:7777 로 들어갑니다.

## 시작한 뒤에

- **Models** 페이지에서 **엔진과 모델을 고르세요**(Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama).
- **Connections** 페이지에서 **데이터를 연결하세요**(POS, 광고, 캘린더, Zalo...). 그래야 보고서가 실제 수치를 씁니다. [docs/09](../../../docs/en/09-connections-and-business-data.md)를 참고하세요.
- **Self-learning** 페이지에서 **브레인을 GitHub에 백업하세요**. 데이터를 잃지 않습니다. [docs/18](../../../docs/en/18-github-backup.md)을 참고하세요.
- **Usage** 페이지에서 **토큰 사용량을 지켜보세요**. [docs/23](../../../docs/en/23-usage-and-cost.md)을 참고하세요.

## 전체 안내서

[docs/en/README.md](../../../docs/en/README.md)에 기능별 안내서가 하나씩 정리되어 있습니다: 채팅과 음성, 지식 그래프, Skill, 에이전트, 워크플로, 반복 작업, Kanban, 스스로 학습, 연결, Telegram, Zalo, 플러그인, 보안, 백업 등. 베트남어 안내서는 [docs/README.md](../../../docs/README.md)에 있습니다.

## 자주 겪는 문제

- **Hostinger에서 Update 버튼이 아무 반응이 없습니다.** 이 버튼은 스택에 함께 들어 있는 `naota-watchtower` 컨테이너를 씁니다. 스택이 "Partially running"이라고 나오면 그 컨테이너의 로그를 읽어 보세요. 고칠 수 없다면 Docker Manager의 **Redeploy**로 업데이트하세요.
- **ChatGPT/Codex가 "model not supported"라고 답합니다.** Models 페이지에서 `gpt-5.5` 같은 Codex 모델을 고르세요. `gpt-5-mini`와 `gpt-4o`는 API 모델이라 Codex 계정으로는 실행할 수 없습니다.
- 그 밖의 문제: [docs/17 - 문제 해결](../../../docs/en/17-troubleshooting.md).
