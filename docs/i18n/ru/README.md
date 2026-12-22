<!-- translated-from: README.en.md sha256:127f6018f46f -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Логотип NAOTA">

# NAOTA

### ИИ, который работает на вас, на вашем собственном компьютере. Мозг выбираете вы. Заметки и память остаются у вас.

Автор: **[Hoàng Ngọc Vương](https://vuong.ai)** · [naota.vuong.ai](https://naota.vuong.ai)

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<strong>🌐 Доступно на 12 языках</strong><br><br>
<a href="../../../README.en.md" title="English"><img src="../../assets/flags/gb.svg" alt="English" width="30"></a>
<a href="../vi/README.md" title="Tiếng Việt"><img src="../../assets/flags/vn.svg" alt="Tiếng Việt" width="30"></a>
<a href="../zh/README.md" title="简体中文"><img src="../../assets/flags/cn.svg" alt="简体中文" width="30"></a>
<a href="../es/README.md" title="Español"><img src="../../assets/flags/es.svg" alt="Español" width="30"></a>
<a href="../ja/README.md" title="日本語"><img src="../../assets/flags/jp.svg" alt="日本語" width="30"></a>
<a href="../hi/README.md" title="हिन्दी"><img src="../../assets/flags/in.svg" alt="हिन्दी" width="30"></a>
<a href="../pt-BR/README.md" title="Português"><img src="../../assets/flags/br.svg" alt="Português" width="30"></a>
<a href="../ko/README.md" title="한국어"><img src="../../assets/flags/kr.svg" alt="한국어" width="30"></a>
<img src="../../assets/flags/ru.svg" alt="Русский" title="Русский" width="30">
<a href="../de/README.md" title="Deutsch"><img src="../../assets/flags/de.svg" alt="Deutsch" width="30"></a>
<a href="../fr/README.md" title="Français"><img src="../../assets/flags/fr.svg" alt="Français" width="30"></a>
<a href="../id/README.md" title="Bahasa Indonesia"><img src="../../assets/flags/id.svg" alt="Bahasa Indonesia" width="30"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · 🇷🇺 **Русский** · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Помочь с переводом](../../../CONTRIBUTING.md#translations)

</div>

> Это машинный перевод. Оригинал на английском: [README.en.md](../../../README.en.md).

## Установка

Выберите строку для своего компьютера и вставьте её в терминал. Одна строка делает всё.

| Ваш компьютер | Что вставить |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux или macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Не хотите ничего набирать? Откройте Claude Code или Codex, дайте ссылку на этот репозиторий и скажите *«установи мне NAOTA»*. Он выполнит ту же строку.

Когда всё закончится, откройте **http://localhost:7777**. Установщик ставит Python, файл `.env` и четыре мозга, которые работают по подпискам, возможно уже оплаченным вами: `claude`, `codex`, `agy` и `grok`. В каждый из них вы входите на странице **Models**. Больше никаких команд.

Хотите обычный значок приложения? Установщики для Windows и macOS описаны в [QUICKSTART.md](QUICKSTART.md).

> **Полезно знать:** поставили новый CLI, когда NAOTA уже работала? **Перезапустите NAOTA.** Запущенная программа знает только тот PATH, с которым стартовала, и не увидит новый CLI до перезапуска.

![Терминал показывает установку одной строкой: ставятся Python, четыре мозга по подписке и .env, затем NAOTA сообщает, что работает на http://localhost:7777](../../assets/diagrams/install-terminal.svg)

## Что такое NAOTA

NAOTA не просто окно чата. Это ИИ, который делает работу. Он читает и пишет файлы. Он обращается к подключённым сервисам. Он запускает навыки. Он берёт задачи, которые идут в фоне, и умеет ставить дела по расписанию.

Всё это в одной панели. Можно писать или говорить голосом. За ней стоит **Second Brain**: папка с заметками, памятью и страницами вики, которая растёт с каждым использованием.

Через всё проходят три идеи:

- **Мозг выбираете вы и можете сменить его в любой день.** Подойдёт подписка Claude, ChatGPT, Grok или Google, которая у вас уже есть, или просто API-ключ.
- **Умения принадлежат NAOTA, а не модели.** Каждый мозг получает одни и те же инструменты. Смена ничего вам не стоит.
- **Только реальные цифры.** Подключите программу продаж, рекламу, календарь или почту, и NAOTA будет отчитываться по ним. Если источник не подключён, она так и скажет, а не будет гадать.

![Сообщение из чата попадает в NAOTA, и она выбирает самый лёгкий способ его выполнить: простой ответ, задача в очереди, новый агент, процесс, напоминание или цикл](../../assets/diagrams/chat-to-action.svg)

## Ваша работа остаётся вашей

Большинство ИИ-приложений держат всё, что вы создали, у себя. Чаты, память о вас, ваши инструкции и автоматизации лежат на их серверах. Появилась модель лучше где-то ещё? Начинайте с нуля. Подняли цены или убрали модель? Идти некуда.

NAOTA делает наоборот. Модель вы арендуете. Мозг принадлежит вам. Всё, что вы накопили, это файлы на вашем диске:

| Что вы накапливаете | Где хранится | Тип файла |
|---|---|---|
| История чатов | `conversations.db` на вашем компьютере или VPS, общая для всех мозгов | SQLite с полнотекстовым поиском |
| Память о вас | `memory/` внутри мозга: `MEMORY.md` и по файлу на каждый факт | Markdown |
| Знания | папки Wiki и Sources вашего мозга | Markdown, открывается в Obsidian |
| Навыки | `skills/<name>/SKILL.md` | Markdown |
| Агенты и процессы | `agents/*.md` и `workflows/*.md` | Markdown с front matter |
| Циклы и напоминания | `Naota/loops/*.md` и `Naota/reminders.json` | Markdown и JSON |

Что это даёт:

- **Вышла новая модель? Переключитесь на странице Models и продолжайте.** Новый мозг читает ту же память и запускает те же навыки, агентов и процессы.
- **Смешивайте мозги.** Сильная модель для чата, дешёвая для фоновых задач, локальная модель Ollama для личных заметок. Все работают с одним мозгом.
- **Читается и без NAOTA.** Это обычный markdown. Если NAOTA завтра исчезнет, ваши заметки останутся.
- **Любое изменение можно отменить.** Каждый проход обучения это git-коммит. Весь мозг можно синхронизировать с вашим приватным репозиторием на GitHub, чтобы ноутбук и VPS делили его.
- **Никакого облака NAOTA посередине.** Запрос уходит только к тому поставщику модели, которого вы выбрали. С локальной моделью Ollama ничего не покидает ваш компьютер.

## Какие мозги можно подключить

Сейчас NAOTA работает с **15 поставщиками**. Выбор делается на странице **Models**.

![Ядро NAOTA в центре, вокруг его инструменты: MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins. Мозги подключаются по очереди, и каждый инструмент продолжает работать](../../assets/diagrams/swappable-brain.svg)

**По подписке, которую вы уже оплачиваете** (API-ключ покупать не нужно):

- **Claude Code**: ваша подписка Claude или, если хотите, API-ключ Anthropic.
- **ChatGPT через Codex**: ваша подписка ChatGPT.
- **Grok Build**: ваша подписка SuperGrok или X Premium+.
- **Antigravity CLI**: ваша подписка Google, с тем же списком моделей, что и в Antigravity IDE, включая модели Claude.

**С API-ключом:** OpenRouter (сотни моделей за одним ключом), OpenAI API, Anthropic API, Google Gemini, Groq, DeepSeek и Ollama Cloud.

**Другие пути:** Ollama на вашем компьютере (бесплатно), любой адрес, который говорит в формате OpenAI или Anthropic, и Muse от Meta через Muse Gateway (неофициальный путь со вставленным cookie).

Каждый мозг может пользоваться вашими подключениями, читать и писать в ваш мозг, запускать навыки, ставить задачи в очередь, создавать агентов, процессы, циклы и напоминания. Мозги через API получают настоящую командную строку и поиск в интернете через собственные инструменты NAOTA. CLI-мозги добавляют свою командную строку, веб-инструменты и параллельных субагентов и умеют продолжить прежнюю сессию.

> ⚠️ **Прежде чем пускать подписку работать весь день.** Anthropic продаёт Claude Pro и Max для обычного личного использования. Непрерывная фоновая работа (циклы, напоминания, очереди задач, чат-боты), запуск на VPS или несколько человек на одном аккаунте выходят за эти рамки. Аккаунт могут заблокировать, хотя пока ни один пользователь NAOTA об этом не сообщал. Если это случится с вами, расскажите нам через [Issues](https://github.com/vuongtex/naota/issues/new/choose). NAOTA не читает ваш токен входа: она запускает настоящую программу `claude`. Но и это не делает работу 24/7 разрешённой. Для спокойствия переключите Claude Code на **API-ключ** на странице Models или отправьте фоновую работу другому поставщику. То же касается подписки xAI. См. `server/claude_auth.py`.

## Что она умеет

![Граф знаний заполняется: заметки и связи появляются одна за другой, и Second Brain вырастает от нескольких заметок до тысячи с лишним](../../assets/diagrams/second-brain-grows.svg)

**Разговор**

- Говорите, и она отвечает вслух, без рук. Edge TTS бесплатен и включён по умолчанию; голоса OpenAI и ElevenLabs тоже подходят.
- Чаты сохраняются, их можно снова открыть и искать по любому слову. Длинные чаты сжимаются в краткое изложение, а не обрезаются.
- Одна и та же NAOTA доступна из веб-панели, Telegram, Slack, WhatsApp, Zalo или терминала ([настройка Slack и WhatsApp](../../en/29-slack-whatsapp.md)).
- Она отвечает на том языке, на котором вы пишете. Экраны есть на английском и вьетнамском.

**Память**

- Ваш мозг это папка markdown с долгой памятью, Wiki и исходными Sources. Obsidian её открывает.
- Граф знаний показывает, как заметки связаны через `[[wikilink]]`. Работает без интернета.
- После каждого чата NAOTA записывает то, что стоит сохранить: воспоминания, страницы вики, навыки. Каждый проход это git-коммит, его отменяет одно нажатие.
- Резервная копия каждого мозга в приватный репозиторий GitHub, в обе стороны.

**Работа, пока вас нет**

- **Tasks** (задачи): опишите цель простыми словами. ИИ оформит её, выберет исполнителя, запустит в фоне и спросит вас, только если что-то пошло не так.
- **Циклы и напоминания**: задачи по таймеру, в заданное время или по расписанию cron. Каждая проверяет свой результат.
- **Агенты и процессы**: помощники со своей памятью, связанные в цепочки шагов, которые проверяют друг друга.
- **Чат-боты**: поставьте агента общаться с клиентами в Telegram, Slack, WhatsApp, Lark или Zalo. Их чаты собираются в один ящик, и вы можете вмешаться в любой момент.

**Подключение инструментов**

- Магазин подключений. У одного сервиса может быть несколько аккаунтов, у каждого свой уровень прав, и NAOTA блокирует всё, что выше этого уровня.
- Добавляйте знания как навык или настоящий инструмент на Python как плагин. Каждый мозг может пользоваться и тем и другим.
- Создавайте картинки по подписке ChatGPT, в которую вы вошли.
- Смотрите токены и расходы по дням и по поставщикам, ваши чаты отдельно от фоновой работы.

![Доска задач ночью: карточки сами идут из Queued в Running, Review и Done, а к утру отчёт приходит в Telegram](../../assets/diagrams/background-work.svg)

**Как связаны части**

```mermaid
flowchart TB
    In["Вы: панель, голос, Telegram, Zalo, CLI"] --> Core["Сервер NAOTA (FastAPI)"]
    Jobs["Задачи, циклы, напоминания"] --> Core
    Core --> Pick{"Какой мозг?"}
    Pick --> Plans["CLI по подписке: Claude Code, Codex, Grok Build, Antigravity"]
    Pick --> Keys["Мозги через API: OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama"]
    Plans --> Hub["MCP Hub: один набор инструментов для всех мозгов"]
    Keys --> Hub
    Hub --> Brain[("Second Brain: память, вики, источники")]
    Hub --> Apps["Ваши сервисы: продажи, реклама, календарь, почта"]
```

Сервер находится в `server/`. Панель написана на обычных HTML, CSS и JavaScript в `dashboard/`, без сборки, поэтому она лёгкая даже на маленьком VPS. Тексты экранов лежат в `dashboard/i18n/`. Каждый мозг это папка в `brains/<brain name>/`.

## Другие способы установки

> 🔒 У ИИ-мозга **полные права** на компьютере, где он работает. Поэтому, когда NAOTA доступна из интернета (Docker, VPS, Hostinger), она **всегда требует вход**. Первый экран предлагает создать аккаунт или войти.

### Hostinger Docker Manager: свой домен и HTTPS в один клик

> 🛒 **Ещё нет VPS?** [Возьмите VPS Hostinger здесь](https://www.hostinger.com?REFERRALCODE=VUONGTEX). В нём есть Docker Manager, так что NAOTA ставится в один клик.

На VPS откройте **Docker Manager → Compose → URL**, вставьте эту ссылку и нажмите **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

В поле **Environment** нужны три значения: `DOMAIN_NAME`, `NAOTA_ADMIN_USER` и `NAOTA_ADMIN_PASSWORD`. Можно добавить `NAOTA_AUTO_UPDATE=true`, если хотите, чтобы NAOTA обновлялась сама каждый день.

`DOMAIN_NAME` позволяет Traefik от Hostinger выдать вам HTTPS:

- **Бесплатный адрес:** `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. Имя хоста есть в hPanel → VPS, например `naota.srv1234567.hstgr.cloud`.
- **Свой домен:** `DOMAIN_NAME=example.com`, затем направьте A-запись на IP вашего VPS.

Подождите от одной до трёх минут, пока выпускается сертификат, затем откройте `https://<DOMAIN_NAME>`. Чистый VPS на Ubuntu без Traefik может использовать ту же ссылку: встроенный `naota-gateway` (Caddy) сам получит сертификат, если порты 80 и 443 свободны.

Сделайте три вещи один раз:

1. **Сделайте образ публичным:** GitHub → репозиторий → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Создайте администратора:** заполните `NAOTA_ADMIN_USER` и `NAOTA_ADMIN_PASSWORD` или откройте приложение сразу после развёртывания и создайте его. Пока администратора нет, его может создать тот, кто первым откроет ссылку. Затем включите 2FA ([Безопасность и аккаунты](../../en/14-security-and-accounts.md)).
3. **Подключите мозг:** откройте страницу **Models** и войдите.

Подробнее: [DEPLOY.en.md](../../../DEPLOY.en.md).

### Docker на любом VPS, ничего не клонируя

> 🛒 **Нужен VPS?** [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) подходит и для этого способа.

```bash
# Нужен Docker. Ещё нет Docker?  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # по желанию: один раз войти в Claude
docker compose up -d                                          # скачать образ и запустить
```

Откройте `http://<vps-ip>:7777` и сразу задайте имя и пароль администратора (от 8 символов). Можно заранее задать `NAOTA_ADMIN_USER` и `NAOTA_ADMIN_PASSWORD`. Затем включите 2FA.

Нет домена, но нужен доступ снаружи? Выполните `docker compose --profile tunnel up -d`, затем `docker compose logs tunnel | grep trycloudflare` покажет ссылку HTTPS.

### Linux или macOS без Docker

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Скрипт ставит Python, Node и CLI-мозги, создаёт venv, настраивает запуск NAOTA вместе с компьютером и печатает адрес, который нужно открыть.

🍎 **На Mac открывайте как приложение:** дважды щёлкните `NAOTA.app` (или `Start NAOTA.command`). `./install.sh` также запускает NAOTA при входе в систему и открывает панель. Чтобы это отключить: `./bin/naota-autostart.sh uninstall`. Подробнее в [bin/README.md](../../../bin/README.md).

### Windows, на вашем компьютере

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` делает всё за один проход: Python, venv и библиотеки, четыре мозга по подписке (`claude`, `codex`, `agy`, `grok`), файл `.env`, освобождение порта 7777 и запуск сервера. В конце он показывает таблицу, какие мозги готовы. Если на компьютере нет `winget`, сначала сами поставьте Python 3.12 (отметьте "Add python.exe to PATH") и Node.js LTS, затем запустите снова.

```
Запуск с окном и живым логом:  setup.bat
Тихий запуск в дальнейшем:     start-naota.vbs   (лог в server\naota.log)
Остановка:                     stop-naota.bat
Панель:                        http://localhost:7777
```

🪟 **Открывайте как приложение:** после первого запуска дважды щёлкните **`NAOTA.bat`**. Сервер стартует незаметно, а панель открывается в **своём окне** со своей кнопкой на панели задач. Установщик также запускает NAOTA при входе в систему. Чтобы это отключить, выполните `naota-autostart.bat uninstall` или нажмите кнопку в Settings.

### Несколько NAOTA на одном VPS

У каждой копии свои мозги, настройки и аккаунты. От копии к копии меняются только три значения: `NAOTA_NAME`, `NAOTA_HOST_PORT` и `DOMAIN_NAME`.

- **Hostinger:** разверните `docker-compose.hostinger.yml` ещё раз как новый стек и заполните эти три поля.
- **Свой VPS:** один раз на весь компьютер запустите общий прокси `docker-compose.proxy.yml`. Затем дайте каждой копии свою папку с `docker-compose.multi.yml`. Прокси сам находит новые копии и получает для них SSL.
- **Без Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Полное пошаговое описание в [DEPLOY.en.md](../../../DEPLOY.en.md).

## Первые шаги после установки

При первом открытии NAOTA короткий мастер проведёт вас через четыре шага на языке вашего браузера:

1. **Аккаунт администратора.** Обязателен на публичном сервере, чтобы чужие не вошли.
2. **Выберите мозг.** Войдите один раз по подписке или вставьте API-ключ. На карточке Claude Code есть переключатель **Powered by** (на чём работает): ваша подписка или API-ключ Anthropic.
3. **Выберите модель.** Поставщика можно сменить позже, все функции сохранятся.
4. **Добавьте подключения**, если хотите. Откройте **Connections**, выберите сервис, затем вставьте ключ или отсканируйте QR-код. С этого момента NAOTA отчитывается реальными цифрами из него.

## Как найти нужное

Страницы разбиты на **6 групп** в левой части экрана. Редкие страницы (Command line, Plugins, Integrations, Saved logins, Shared links) ждут в разделе **Advanced** в меню аккаунта внизу. У каждой страницы есть руководство в [docs/en/](../../en/README.md).

| Группа | Страницы в ней | Подробнее |
|---|---|---|
| **Your brain** | Brain map, Chat, Documents, Memory | [Чат и голос](../../en/02-chat-and-voice.md) · [Граф знаний](../../en/03-knowledge-graph.md) · [Сессии](../../en/04-sessions.md) · [Файлы](../../en/05-file-manager.md) · [Самообучение](../../en/22-self-learning.md) |
| **Your team** | Assistants, Team chats, Chatbots, Know-how, Web browser | [Агенты и процессы](../../en/07-agents-and-workflows.md) · [Чат-боты](../../en/25-chatbots.md) · [Разговоры с клиентами](../../en/28-customer-conversations.md) · [Навыки](../../en/06-skills.md) · [Браузер](../../en/38-browser.md) |
| **Jobs** | Tasks, Office | [Задачи](../../en/21-kanban-work.md) · [Повторяющиеся задачи и напоминания](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, My channels | [Подключения и данные бизнеса](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Command line, Plugins, Integrations, Saved logins, Shared links | [Терминал](../../en/27-code-terminal.md) · [Плагины](../../en/20-plugins.md) · [Хранилище входов](../../en/33-login-vault.md) |
| **Setup** | Models, Preferences, My account | [Модели и движки](../../en/10-models-and-engines.md) · [Начало работы](../../en/01-getting-started.md) · [Безопасность и аккаунты](../../en/14-security-and-accounts.md) · [Использование и расходы](../../en/23-usage-and-cost.md) · [NAOTA CLI](../../en/24-cli.md) |

Стоит заглянуть и сюда: [Second Brain: память, Wiki и INGEST](../../en/13-second-brain.md) · [Резервная копия на GitHub](../../en/18-github-backup.md) · [Задачи и Dataview в заметках](../../en/19-tasks-and-dataview.md) · [Бренд и свой домен](../../en/15-branding-and-domains.md) · [Решение проблем](../../en/17-troubleshooting.md)

Что попробовать в первый день:

- **Спросите про цифры:** *«Как продажи сегодня по сравнению со вчера?»* NAOTA обратится к нужному подключению и ответит реальными цифрами и парой советов.
- **Дайте ей файл:** бросьте документ или заметку. NAOTA кратко перескажет, выделит главное, добавит в Wiki и предложит следующие шаги.
- **Передайте работу:** на странице **Tasks** нажмите **Give Naota a task** (дать задачу) и напишите, например, *«подведи продажи за неделю, найди залежавшийся товар, набросай три поста, чтобы его продать»*. Она спланирует работу, выполнит и отчитается.
- **Поставьте напоминание:** *«по будням в 8:30 напоминай проверить рекламный бюджет»*. Скажите это в чате; напоминание появится в списке повторяющихся дел на странице Tasks.
- **Говорите голосом:** нажмите микрофон или включите режим без рук и просто говорите.

## Настройки в .env

NAOTA работает, даже если все строки пустые. Скопируйте `env.example` в `.env` и добавьте только нужное. Каждая переменная описана в [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Переменная | Что делает | По умолчанию |
|---|---|---|
| `NAOTA_HOST` | Адрес, на котором слушать. `127.0.0.1` = только этот компьютер, `0.0.0.0` = открыто в сеть | `127.0.0.1` |
| `NAOTA_PORT` | Порт | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` или `0`, чтобы принудительно включить или выключить вход (по умолчанию включён, если сервер публичный) | *(авто)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Создать администратора при развёртывании | - |
| `NAOTA_ALLOWED_HOSTS` | Дополнительные имена хостов (защита от CSRF и DNS rebinding) | localhost + ваш домен |
| `NAOTA_STATE_DIR` | Где хранятся настройки, сессии и ключ шифрования | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Папка, где лежат все мозги | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` выключает плагины, добавленные вами (они выполняют настоящий Python на сервере) | *(вкл.)* |
| `TTS_VOICE` / `TTS_RATE` | Какой голос Edge TTS говорит и как быстро | `en-US-EmmaMultilingualNeural` / `+5%` |

## Безопасность

- На публичном сервере ничего не работает, пока вы не вошли, потому что у мозга полные права на компьютере.
- 2FA через приложение-аутентификатор, ограничение неудачных входов, пароли от 8 символов, cookie `Secure` под HTTPS и сессии, которые заканчиваются через 30 дней.
- Запросы на запись с неизвестного источника отклоняются (защита от CSRF и DNS rebinding).
- API-ключи, токены OAuth и токены ботов в `settings.json` зашифрованы ключом, уникальным для компьютера.
- Добавленные вами плагины загружаются по умолчанию, но каждый остаётся выключенным, пока вы не включите его в приложении. `NAOTA_ENABLE_USER_PLUGINS=false` выключает их все.
- Уровни прав подключений соблюдает сама NAOTA, а не модель. Аккаунт только для чтения не может отправлять, платить или публиковать.

Нашли уязвимость? Следуйте [SECURITY.md](../../../SECURITY.md), а не открывайте публичный issue.

## Обновления

В приложении нажмите номер версии внизу левой части, чтобы открыть **Releases**, затем нажмите **Update right away**. Вы увидите полосу прогресса и сможете откатиться, если с новой версией что-то не так. На VPS: `cd naota && ./update.sh` скачивает новый образ и перезапускает. Ваши данные в томах остаются.

## Если что-то пошло не так

| Что вы видите | Что делать |
|---|---|
| Страница Models говорит, что CLI нет, хотя вы его поставили | **Перезапустите NAOTA.** У запущенной программы всё ещё старый PATH. |
| Порт 7777 занят, и новая версия не стартует | Сначала остановите старую (`stop-naota.bat` или завершите её процесс), затем запустите снова. |
| Hostinger не может скачать образ | Сделайте пакет GHCR **Public** и дождитесь окончания сборки на GitHub. |
| Мозг пишет, что вход не выполнен | Откройте **Models**, карточку этого поставщика и войдите. |

Больше решений в [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

## Что лежит в репозитории

```
naota/
├── server/          # Бэкенд: мозги, подключения, фоновые задачи, каналы, память
├── dashboard/       # Экраны (обычный JavaScript, без сборки)
│   └── i18n/        # Тексты экранов, по файлу JSON на язык
├── brains/          # Все Second Brain (первый: brains/Brain Default)
├── system/          # Идёт с приложением: встроенные плагины, системные навыки, список подключений
├── docs/            # Руководства: английские в docs/en/, переводы в docs/i18n/
├── tests/           # Тесты на Python и JavaScript (python tests/run.py)
├── install.sh, install.ps1, update.sh   # скрипты установки и обновления
├── Dockerfile, docker-compose*.yml      # настройка контейнеров
└── CLAUDE.md        # Системный промпт, на котором работает NAOTA
```

## Языки

| Часть | Языки |
|---|---|
| **Ответы NAOTA** | Любой язык. Она отвечает на языке, на котором вы пишете, или на том, что задан в Preferences |
| **Экраны и сообщения сервера** | 🇬🇧 English · 🇻🇳 Tiếng Việt, выбирается для каждого устройства, пока вы не выберете сами |
| **Список подключений, плагины, стартовые файлы нового мозга** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **Эта страница и быстрый старт** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Полные руководства** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Новому языку нужны данные, а не код: одна запись в `server/lang_registry.py` и один `dashboard/i18n/<code>.json`, плюс по желанию `system/mcp-catalog.<code>.json`. Всё, что ещё не переведено, показывается на английском. Хотите помочь? См. [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

## Как помочь

Сообщения об ошибках, идеи, переводы и pull request приветствуются, на английском или вьетнамском.

- [CONTRIBUTING.md](../../../CONTRIBUTING.md): как поднять копию для разработки, запустить тесты (`python tests/run.py`), соблюдать стиль кода.
- [ARCHITECTURE.md](../../../ARCHITECTURE.md): как связаны части, с картой модулей сервера.
- [Формы issue](https://github.com/vuongtex/naota/issues/new/choose): сообщить об ошибке, попросить функцию, предложить перевод.

Пожалуйста, соблюдайте [Кодекс поведения](../../../CODE_OF_CONDUCT.md), а о проблемах безопасности сообщайте приватно, как описано в [SECURITY.md](../../../SECURITY.md).

Если NAOTA вам помогает, ⭐ на репозитории поможет другим её найти.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## Лицензия

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Все права защищены. Участники сообщества NAOTA могут бесплатно скачивать, устанавливать и использовать NAOTA. См. [LICENSE](../../../LICENSE).

NAOTA работает с мозгами и инструментами других создателей: [Claude Code](https://claude.com/claude-code) и [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) от Anthropic, [Codex CLI](https://developers.openai.com/codex/cli) от OpenAI, [Grok Build](https://x.ai) от xAI, [Antigravity](https://antigravity.google) от Google, а также API [OpenRouter](https://openrouter.ai), [Google Gemini](https://ai.google.dev), [Groq](https://groq.com) и [Ollama](https://ollama.com). Все подключения работают на [Model Context Protocol](https://modelcontextprotocol.io).

<p align="center">Сделано с ☕ во Вьетнаме, автор <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b></p>
