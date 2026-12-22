<!-- translated-from: QUICKSTART.en.md sha256:b8c936522aba -->
# NAOTA - Быстрый старт

*[English](../../../QUICKSTART.en.md) · [Tiếng Việt](../../../QUICKSTART.md) · [简体中文](../zh/QUICKSTART.md) · [Español](../es/QUICKSTART.md) · [日本語](../ja/QUICKSTART.md) · [हिन्दी](../hi/QUICKSTART.md) · [Português](../pt-BR/QUICKSTART.md) · [한국어](../ko/QUICKSTART.md) · **Русский** · [Deutsch](../de/QUICKSTART.md) · [Français](../fr/QUICKSTART.md) · [Bahasa Indonesia](../id/QUICKSTART.md)*

> Это руководство переведено с английской версии автоматически.

С этой страницей вы за несколько минут пройдёте путь от пустой машины до работающего NAOTA. Для каждой функции есть отдельное руководство в [docs/en/](../../en/README.md).

## Личный компьютер (Windows, macOS) - скачайте установщик

На компьютере, которым вы пользуетесь каждый день, NAOTA ставится как обычное приложение. Вы запускаете один файл, а дальше NAOTA открывается по значку. Установщик смотрит, что на машине уже есть (Git, Python, Node, ИИ-мозги), и добавляет только недостающее.

- **Windows 10/11:** скачайте [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe), дважды щёлкните по нему и нажимайте Next. Каждый шаг установки виден прямо в окне Setup, без лишнего чёрного окна, а всё вместе занимает несколько минут. В конце на рабочем столе и в меню «Пуск» появится значок NAOTA.
- **macOS 11 и новее:** откройте **Терминал** (в Launchpad наберите Terminal), вставьте строку ниже и нажмите Enter. Для приложения, установленного таким способом, macOS не показывает предупреждений:
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  Скрипт скачивает NAOTA, кладёт **NAOTA** в **Applications** и доводит установку до конца в том же окне Терминала. Один раз он может спросить данные аккаунта администратора NAOTA и пароль от Mac. Потом запускайте NAOTA из Launchpad.

  Можно установить и из файла: скачайте [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg), откройте его, перетащите **NAOTA** в **Applications** и запустите из Launchpad. У приложения пока нет подписи Apple Developer ID, поэтому первый запуск macOS не разрешит; как его пропустить, описано ниже в заметках о блокировке.

По значку NAOTA открывается в собственном окне, без адресной строки. NAOTA также сам запускается при включении компьютера, а кнопка **Update** внутри приложения работает так же, как при любой другой установке. Ваши данные хранятся в папке `Naota` внутри папки пользователя, и при удалении приложения эта папка остаётся на месте.

**Windows: способ без экрана предупреждения (рекомендуется).** У установщика для Windows пока нет цифровой подписи кода, поэтому браузер блокирует его при первой загрузке. Команда в одну строку скачивает тот же установщик, с логотипом NAOTA, но без блокировки. Нажмите «Пуск», наберите `PowerShell`, откройте его, вставьте эту строку и нажмите Enter:
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

Если загрузку через браузер заблокировали:
- Edge или Chrome пишет "Naota-Setup.exe isn't commonly downloaded" и ничего не сохраняет: в списке загрузок наведите курсор на эту строку, нажмите на три точки, выберите **Keep**, затем **Show more** и **Keep anyway**.
- Windows пишет "Windows protected your PC": нажмите **More info**, затем **Run anyway**.
- Антивирус удаляет файл или Windows блокирует его и не предлагает **Run anyway** (включён Smart App Control): обойдитесь без .exe. Установите [Git](https://git-scm.com/download/win), откройте PowerShell, вставьте эту строку и нажмите Enter. Когда всё закончится, NAOTA будет доступен по адресу http://localhost:7777 и станет запускаться вместе с компьютером:
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS отказывается открывать приложение: откройте **System Settings → Privacy & Security**, прокрутите в самый низ, нажмите **Open Anyway** и снова запустите NAOTA.

## Вариант 1 - VPS на Hostinger с Docker Manager (в один клик)

> 🛒 **Ещё нет VPS?** [VPS на Hostinger можно взять здесь](https://www.hostinger.com?REFERRALCODE=VUONGTEX). В нём есть Docker Manager, который ставит NAOTA одним кликом. Когда VPS будет готов, выполните шаги ниже.

1. В hPanel перейдите в VPS → **Docker Manager** → **Compose** → **Compose from URL**.
2. Вставьте этот адрес:
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. (Необязательно, для домена с HTTPS) впишите в поле **Environment**:
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   (Hostname указан в hPanel → VPS, например `naota.srv1234567.hstgr.cloud`.)
4. Нажмите **Deploy** и подождите от 1 до 3 минут. После этого кнопка **Open** (или адрес `https://<DOMAIN_NAME>`) откроет приложение.
5. На первом экране вас попросят создать аккаунт администратора. Затем один раз войдите в Claude Code из терминала контейнера: `claude auth login --claudeai`.

На VPS с **Ubuntu 26** или на чистой системе без Traefik от Hostinger вставьте тот же адрес, а `DOMAIN_NAME` при желании оставьте пустым. Тогда **Open** отправит вас на `https://naota.srvXXXX.hstgr.cloud` или `https://srvXXXX.hstgr.cloud`, а **Preferences → Domain** покажет, когда этот адрес заработает. Контейнер `naota-gateway` в стеке получает HTTPS-сертификат для `DOMAIN_NAME`, если порты 80 и 443 свободны, поэтому откройте оба в файрволе.

Обновление: нажмите **⬆ Update right away** на странице Releases в приложении или **Redeploy** в Docker Manager (образ `:latest` с `pull_policy: always`). В обоих случаях данные мозга остаются в его томе.

## Вариант 2 - Docker на любом компьютере или VPS

> 🛒 **Ищете VPS?** Этот вариант работает и на [VPS от Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```
docker compose -f docker-compose.yml up -d
```
Затем откройте http://localhost:7777. Для HTTPS через Caddy добавьте к команде `-f docker-compose.https.yml`.

## Вариант 3 - Прямо на Windows, без Docker

1. Установите Python 3.12 и Node 22.
2. Один раз запустите `setup.bat` в папке проекта. Он создаёт .venv, ставит зависимости, а заодно и два CLI-движка: Claude Code и Codex.
3. Запускайте `start-naota.bat`, чтобы NAOTA работал в фоне, и `stop-naota.bat`, чтобы его остановить.
4. Откройте в браузере http://localhost:7777.

## После запуска

- **Выберите движок и модель** на странице **Models** (Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama).
- **Подключите свои данные** (POS, реклама, календарь, Zalo...) на странице **Connections**, чтобы отчёты строились на реальных цифрах. См. [docs/09](../../en/09-connections-and-business-data.md).
- **Сделайте резервную копию мозга на GitHub** на странице **Memory**, чтобы не потерять данные. См. [docs/18](../../en/18-github-backup.md).
- **Следите за расходом токенов** на вкладке **Amount used** в **Preferences**. См. [docs/23](../../en/23-usage-and-cost.md).

## Все руководства

В [docs/en/README.md](../../en/README.md) собрано по одному руководству на каждую функцию: чат и голос, граф знаний, навыки, агенты, workflows, повторяющиеся задания, Kanban, самообучение, подключения, Telegram, Zalo, плагины, безопасность, резервное копирование и многое другое. Руководства на вьетнамском лежат в [docs/README.md](../../README.md).

## Частые проблемы

- **Кнопка Update ничего не делает на Hostinger.** Она работает через контейнер `naota-watchtower`, который входит в стек. Если стек пишет "Partially running", посмотрите журнал этого контейнера. Если починить не получается, обновляйтесь через **Redeploy** в Docker Manager.
- **ChatGPT/Codex отвечает "model not supported".** Выберите на странице Models модель Codex, например `gpt-5.5`. `gpt-5-mini` и `gpt-4o` это модели для API, и аккаунт Codex их запускать не может.
- Всё остальное: [docs/17 - Решение проблем](../../en/17-troubleshooting.md).
