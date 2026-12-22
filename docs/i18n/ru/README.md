<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Логотип NAOTA">

# NAOTA

### Ваш собственный ИИ-агент, у которого можно сменить мозг. А его Second Brain умнеет с каждым днём.

Ставьте его на ноутбук или на небольшой VPS. Говорите с ним голосом. Подключите Claude, ChatGPT, Grok, Gemini или любого из 15 провайдеров. При смене мозга все инструменты остаются на месте. А пока вы спите, он работает в фоне.

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<b>🌐 Доступно на 12 языках</b><br><br>
<a href="../../../README.en.md"><img src="../../assets/flags/gb.svg" width="30" alt="English" title="English"></a>
<a href="../vi/README.md"><img src="../../assets/flags/vn.svg" width="30" alt="Tiếng Việt" title="Tiếng Việt"></a>
<a href="../zh/README.md"><img src="../../assets/flags/cn.svg" width="30" alt="简体中文" title="简体中文"></a>
<a href="../es/README.md"><img src="../../assets/flags/es.svg" width="30" alt="Español" title="Español"></a>
<a href="../ja/README.md"><img src="../../assets/flags/jp.svg" width="30" alt="日本語" title="日本語"></a>
<a href="../hi/README.md"><img src="../../assets/flags/in.svg" width="30" alt="हिन्दी" title="हिन्दी"></a>
<a href="../pt-BR/README.md"><img src="../../assets/flags/br.svg" width="30" alt="Português" title="Português"></a>
<a href="../ko/README.md"><img src="../../assets/flags/kr.svg" width="30" alt="한국어" title="한국어"></a>
<img src="../../assets/flags/ru.svg" width="30" alt="Русский" title="Русский">
<a href="../de/README.md"><img src="../../assets/flags/de.svg" width="30" alt="Deutsch" title="Deutsch"></a>
<a href="../fr/README.md"><img src="../../assets/flags/fr.svg" width="30" alt="Français" title="Français"></a>
<a href="../id/README.md"><img src="../../assets/flags/id.svg" width="30" alt="Bahasa Indonesia" title="Bahasa Indonesia"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · 🇷🇺 **Русский** · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Помочь с переводом](../../../CONTRIBUTING.md#translations)

[Быстрый старт](#-как-быстро-начать) · [Почему Naota](#-почему-naota) · [Мозги](#-15-мозгов-и-один-набор-инструментов) · [Возможности](#-что-умеет-naota) · [Установка](#-как-установить) · [Документация](../../en/README.md)


</div>

> 🌍 Эта страница - машинный перевод английского README. Сам Naota пишет ответы на языке вашего сообщения. Интерфейс сейчас есть на английском и вьетнамском. Подробная документация написана на английском ([docs/en](../../en/README.md)). Увидели ошибку в переводе? Пришлите правку ([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ Как быстро начать

**Самый простой путь: пусть установкой займётся ваш собственный ИИ.** Откройте Claude Code или Codex на своём компьютере. Дайте ему ссылку на этот репозиторий и попросите *"install NAOTA for me"* (установи мне NAOTA). Ему нужно выполнить всего одну команду:

| Компьютер | Одна команда ставит всё |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Потом откройте **http://localhost:7777**. Установщик ставит Python и четыре CLI-мозга по подписке (`claude`, `codex`, `agy`, `grok`). Он создаёт файл `.env` и запускает сервер. Входить в каждый мозг вы будете **на странице Models в панели**. Вводить команды больше не нужно.

> [!NOTE]
> Поставили ещё один CLI, когда Naota **уже работал**? **Перезапустите Naota.** Работающий процесс знает только тот PATH, который был при его старте. CLI, поставленный позже, он не найдёт.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Анимация терминала: установщик одной строкой ставит Python, четыре CLI-мозга по подписке и .env, а затем пишет, что Naota работает по адресу http://localhost:7777">
</p>

---

## 🤔 Почему Naota?

NAOTA - **не** чат-бот. Это **агентный ИИ**, который вы держите у себя: на своём компьютере или своём VPS. Он читает и пишет файлы, вызывает инструменты через MCP и запускает навыки. Он ставит работу в фоновую очередь и сам себе назначает задания по расписанию. Управлять всем этим можно из **панели с голосовым управлением**. Рядом с ней живёт **Second Brain** (память + вики), и знаний в нём со временем становится всё больше.

### Ловушка, о которой молчат

Возьмите одно ИИ-приложение и пользуйтесь им каждый день целый год. А потом посмотрите, что в нём накопилось:

- **Сотни разговоров.** В них ваши решения и всё, до чего вы додумались по пути.
- **Память** о вас: кто вы, как вы работаете и что продаёт ваш бизнес.
- **Свои инструкции, ассистенты и проекты.** На их настройку ушли часы.
- **Агенты и автоматизации.** Они живут только на этой платформе и больше нигде не запускаются.

Всё это лежит на серверах компании-поставщика и в её формате. И вот где-то выходит модель получше. Попробовать её можно, а забрать с собой свою работу нельзя. Новое приложение о вас ничего не знает. Ваши инструкции туда не переносятся. История остаётся на старом месте. Даже если выгрузка есть, это обычно просто куча переписки, а не память, которой сможет пользоваться другой инструмент.

Вот вы и остаётесь. Старая модель уже не лучшая, но уйти значит начать с нуля. А если поставщик поднимет цены, урежет лимиты, уберёт модель или закроет ваш аккаунт, запасного пути у вас нет.

### Naota меняет правила: модель вы арендуете, а мозг принадлежит вам

В Naota модель - это деталь, которую можно заменить. Всё, что вы накопили, остаётся у вас в виде обычных файлов. Их можно открыть и прочитать:

| Что накапливается | Где лежит | Формат |
|---|---|---|
| **Разговоры** | `conversations.db` на вашем компьютере или VPS, одно хранилище для любого мозга | SQLite, поиск по всему тексту |
| **Память о вас** | `memory/` в вашем мозге: `MEMORY.md` и по одному файлу на каждый факт | Markdown |
| **Знания** | папки Wiki и Sources вашего мозга | Markdown, открывается в Obsidian |
| **Навыки** | `skills/<name>/SKILL.md` | Markdown |
| **Агенты и рабочие процессы** | `agents/*.md`, `workflows/*.md` | Markdown с шапкой метаданных (front matter) |
| **Циклы и напоминания** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Чем это полезно:

- **Вышла новая модель? Выберите её на странице Models и работайте дальше.** Она читает ту же память. Она запускает те же навыки, агентов и рабочие процессы. Она пользуется теми же подключениями через MCP Hub. Ничего не нужно переносить или строить заново.
- **Можно держать несколько мозгов сразу.** Сильная модель ведёт разговор. Модель подешевле делает фоновую работу. Локальная модель Ollama занимается личными заметками. И все они работают с одним и тем же мозгом.
- **Всё читается и без Naota.** Ваш мозг - это папка с файлами markdown. Откройте её в Obsidian или в любом редакторе. Даже если Naota завтра исчезнет, ваши знания останутся в виде простого текста.
- **Есть история версий, и всё легко переносится.** Каждый проход обучения - это коммит git. Его можно отменить одним нажатием. Весь мозг можно синхронизировать с вашим личным закрытым репозиторием на GitHub. Так он будет общим для ноутбука и VPS.
- **Ваши данные остаются на вашем железе.** Между вами и моделью нет никакого облака Naota. Запрос уходит только тому поставщику модели, которого вы для него выбрали. А с локальной моделью Ollama он вообще не покидает ваш компьютер.

### Naota рядом с обычным чат-ботом

| | Обычный чат-бот | **NAOTA** |
|---|---|---|
| **Мозг** | Привязан к одной модели. Каждое сообщение - отдельный вызов API без памяти | **Меняется**: 15 провайдеров, и у каждого полный набор инструментов, MCP, навыки и сессии. Есть и модели, которые работают на вашем компьютере через Ollama |
| **Память** | Всё забывает после каждой сессии | **Живой Second Brain**: он помнит вас и растёт с каждым разговором |
| **Данные** | Выдуманы или отсутствуют | **Настоящие цифры** из подключений, которые вы добавили (продажи, реклама, календарь, почта, мессенджеры) |
| **Работа** | Ответил и ждёт | **Фоновые циклы, напоминания и очередь задач под управлением ИИ.** Результаты приходят к вам |
| **Интерфейс** | Одно поле для чата | Панель, граф знаний, **голос без рук**, а ещё Telegram, Slack, WhatsApp, Zalo и CLI |
| **Ваша работа** | Хранится на серверах поставщика, в его формате | **Простые файлы на вашем компьютере**: история, память, навыки, агенты и рабочие процессы переходят к любой новой модели |
| **Где работает** | В чужом облаке | **У вас**: в один клик на [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX), в Docker или на любом VPS |

> 💡 **Главный принцип: умения живут в Naota, а не в модели.** Все мозги получают один и тот же ящик с инструментами через общий узел подключений (MCP Hub). Если вы перейдёте с Claude на Gemini, вы ничего не потеряете. Пропадёт только командная оболочка (shell), она есть лишь у CLI-движков.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Анимированная схема: сообщение из чата попадает в Naota, и Naota выбирает самый маленький инструмент, которого хватит для дела: от прямого ответа до задачи в очереди, нового агента, рабочего процесса, напоминания или цикла">
</p>

---

## 🧠 15 мозгов и один набор инструментов

Мозг выбирается на странице **Models**. Сменить его можно когда угодно. Сейчас Naota поддерживает **15 провайдеров**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Анимированная схема: в центре ядро Naota, вокруг его инструменты (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins), мозги по очереди подключаются к ядру, и все инструменты продолжают гореть">
</p>

| Мозг | Как платить | Shell, веб, субагенты |
|---|---|---|
| **Claude Code** | Ваш тариф Claude или ключ Anthropic API | ✅ |
| **ChatGPT** (через Codex) | Ваш тариф ChatGPT | ✅ |
| **Grok Build** | Ваш тариф SuperGrok или X Premium+ | ✅ |
| **Antigravity CLI** | Ваш тариф Google (те же модели, что в Antigravity IDE, включая Claude) | Shell ✅ |
| **OpenRouter** | Ключ API (сотни моделей за одним ключом) | через инструменты Naota |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | Ключ API | через инструменты Naota |
| **Ollama Cloud** · **Ollama on this machine** | Ключ API или бесплатно на вашем железе | через инструменты Naota |
| **Любой адрес, совместимый с OpenAI или Anthropic** | То, что требует этот адрес или перепродавец | через инструменты Naota |
| **Muse** (Meta, через Muse Gateway) | Ваши аккаунты Muse, подключение через вставленный cookie (неофициально) | через инструменты Naota |

Любой мозг умеет вызывать ваши подключённые серверы MCP. Он читает и пишет файлы мозга, запускает навыки и ставит задачи на доску Kanban. Он создаёт агентов, рабочие процессы, циклы и напоминания. CLI-движки умеют ещё больше: они выполняют **команды shell**, **ищут и открывают страницы в интернете** и **запускают параллельных субагентов**.

> [!WARNING]
> **Прочитайте, прежде чем поручать подписке фоновую работу.** Anthropic разрешает тарифы Claude Pro/Max для **обычного личного использования** Claude Code. Под это не подходят: непрерывная работа в фоне (циклы, напоминания, задачи Kanban, чат-боты), запуск на VPS и один аккаунт на нескольких человек. Поэтому есть риск, что аккаунт **заблокируют**. Правда, пока ни одного такого случая у Naota не было. Если это случится с вами, сообщите разработчику через [Issues](https://github.com/vuongtex/naota/issues/new/choose). Naota никогда не читает ваш токен входа. Он запускает настоящую программу `claude`. Но и это не делает круглосуточную фоновую работу разрешённой. Чтобы не рисковать, включите для Claude Code работу через **ключ API** на странице Models. Или отдайте **модель для фоновой работы** другому провайдеру. С тарифом xAI стоит быть так же осторожным. Подробнее в `server/claude_auth.py`.

---

## ✨ Что умеет Naota

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Анимированный граф знаний: заметки и связи появляются одна за другой, и Second Brain вырастает из нескольких заметок до тысячи с лишним">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Разговаривайте с ним
- **Голос без рук**: вы говорите, Naota слушает и отвечает вслух. По умолчанию это бесплатный Edge TTS, можно взять OpenAI или ElevenLabs.
- **Сессии чата** можно сохранять, снова открывать и искать по всему тексту. Длинные сессии не обрываются: Naota сжимает их в краткие пересказы.
- **Telegram, Slack, WhatsApp, Zalo, CLI и веб-панель** - все они говорят с одним и тем же Naota ([как подключить Slack и WhatsApp](../../en/29-slack-whatsapp.md)).
- **Любой язык**: Naota отвечает на том языке, на котором вы пишете. Интерфейс есть на английском и вьетнамском.

### 🧠 Ничего не забывает
- **Second Brain**: хранилище markdown (открывается в Obsidian). В нём долгая память, Wiki и сырые материалы (Sources).
- **Граф знаний**: ваши заметки, связанные через `[[wikilink]]`. Он рисуется на светлом холсте и работает без интернета.
- **Сам учится**: после каждого разговора Naota выделяет из него воспоминания, знания для вики и навыки. Каждый проход обучения - это коммит git, поэтому его **можно отменить одним нажатием**.
- **Резервная копия на GitHub**: каждый мозг синхронизируется в обе стороны с закрытым репозиторием. Так он общий для ноутбука и VPS.

</td>
<td width="50%" valign="top">

### ⚙️ Трудится, пока вы спите
- **Tasks (Kanban)**: опишите цель простыми словами. ИИ сам пишет задание, выбирает исполнителя и выполняет работу в фоне. Вас он зовёт только тогда, когда что-то пошло не так.
- **Циклы и напоминания**: фоновые задачи с интервалом, на определённое время или по выражению cron. Каждая сама проверяет свою работу.
- **Агенты и рабочие процессы**: ассистенты-специалисты со своей памятью. Их можно связать в рабочие процессы из нескольких шагов с проверкой.
- **Чат-боты**: поставьте агента общаться с вашими клиентами. У него будет свой бот в Telegram, Slack, WhatsApp, Lark или Zalo. Есть общий ящик сообщений, где разговор можно перехватить.

### 🔌 Подключайте любые сервисы
- **Магазин подключений MCP**: несколько аккаунтов для одного сервиса и три уровня прав. Naota **строго соблюдает** эти права.
- **Навыки и плагины**: положите папку, и у всех движков появится новое умение (навык) или родной инструмент на Python (плагин).
- **Создание картинок** через тариф ChatGPT, в который вы уже вошли.
- **Учёт расхода**: токены и деньги по дням и по провайдерам. Отдельно видно то, что вы набрали сами, и то, что выполнилось без вас.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Анимированная доска Kanban ночью: задачи сами переходят из Queued в Running, потом в Review и Done, а утром в Telegram приходит отчёт">
</p>


## 🏗️ Как он устроен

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

- **Серверная часть:** Python FastAPI в папке `server/`. Там движки (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), инструменты (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), фоновая работа (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), а также язык и региональные форматы (`lang.py`, `lang_registry.py`, `localefmt.py`).
- **Интерфейс:** простые HTML/CSS/JS в папке `dashboard/`. Нет ни фреймворка, ни шага сборки. Поэтому панель не нагружает даже маленький VPS. Тексты интерфейса лежат в `dashboard/i18n/`.
- **Second Brain:** хранилище markdown в `brains/<brain name>/`.

---

## 🚀 Как установить

> [!IMPORTANT]
> Naota запускает ИИ-мозг, у которого **все права** на компьютере. Если Naota открыт в сеть (Docker, VPS, Hostinger), он **сам включает обязательный вход**. Когда вы открываете приложение, вы видите экран создания аккаунта или входа. Без пароля управлять им не сможет никто.

<details open>
<summary><b>Способ 1: Hostinger Docker Manager (свой домен и HTTPS, одним кликом)</b></summary>

> 🛒 **Ещё нет VPS?** [Возьмите VPS на Hostinger здесь](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Docker Manager там уже встроен, поэтому Naota ставится в один клик. Когда сервер будет готов, вернитесь к шагам ниже.

Hostinger VPS → **Docker Manager → Compose → URL** → вставьте ссылку на файл для Hostinger и нажмите **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

В поле **Environment** нужно всего три значения: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`. Есть ещё необязательное `NAOTA_AUTO_UPDATE`: поставьте `true`, и Naota будет обновляться сам раз в день.

Укажите `DOMAIN_NAME`, чтобы Traefik от Hostinger выдал HTTPS:
- **Бесплатная ссылка** (покупать домен не нужно): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. Имя хоста смотрите в hPanel → VPS, например `naota.srv1234567.hstgr.cloud`.
- **Свой домен:** `DOMAIN_NAME=example.com`, и направьте запись A на IP вашего VPS.

Подождите 1-3 минуты, пока выпускается сертификат. Потом откройте `https://<DOMAIN_NAME>`. На VPS нет Traefik (например, чистый образ Ubuntu 26)? Используйте ту же ссылку. Встроенный `naota-gateway` (Caddy) сам получит сертификат, если порты 80/443 свободны.

**Три шага, которые нужны только один раз:**
1. **Сделайте образ GHCR публичным:** GitHub → репозиторий → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Создайте аккаунт администратора:** заполните `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` (так лучше). Или откройте приложение сразу после развёртывания и задайте их сами. Пока администратора нет, создать его может первый, кто откроет ссылку. Затем **включите 2FA** ([Security and accounts](../../en/14-security-and-accounts.md)).
3. На странице **Models** **выполните вход в мозг**.

Всё подробно и что делать при ошибках: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Способ 2: Docker на любом VPS (клонировать репозиторий не нужно)</b></summary>

> 🛒 **Нужен VPS?** Этот вариант тоже работает на [VPS от Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Откройте `http://<vps-ip>:7777` и сразу задайте имя и пароль администратора (не короче 8 символов). Можно и заранее прописать `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` в окружении. После этого включите 2FA.

Доступ издалека без домена: `docker compose --profile tunnel up -d`. Затем команда `docker compose logs tunnel | grep trycloudflare` покажет ссылку HTTPS.

</details>

<details>
<summary><b>Способ 3: Linux или macOS, Docker не нужен</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Скрипт ставит Python, Node и CLI-мозги. Он создаёт venv и регистрирует службу, которая стартует при загрузке компьютера. В конце он показывает адрес.

🍎 **macOS, запуск как обычного приложения:** дважды щёлкните `NAOTA.app` (или `Start NAOTA.command`). После `./install.sh` Naota запускается при входе в систему и открывает панель (отключить: `./bin/naota-autostart.sh uninstall`). Подробности: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Способ 4: Windows (ваш личный компьютер)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` делает всё за один проход. Он ставит Python, venv и библиотеки, четыре CLI-мозга по подписке (`claude`, `codex`, `agy`, `grok`) и файл `.env`. Он освобождает порт 7777 и запускает сервер. В конце вы увидите таблицу: какие мозги готовы к работе. Если `winget` нет, сначала поставьте вручную Python 3.12 (отметьте "Add python.exe to PATH") и Node.js LTS. Потом запустите скрипт ещё раз.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Запуск как обычного приложения:** после первого запуска дважды щёлкните **`NAOTA.bat`**. Сервер стартует в фоне, а панель открывается **в отдельном окне** со своим значком на панели задач. Установщик настраивает запуск Naota при входе в систему с открытием панели (отключить: `naota-autostart.bat uninstall` или кнопка в Settings).

</details>

<details>
<summary><b>Несколько копий Naota на одном VPS</b></summary>

У каждой копии свои мозги, настройки и аккаунты, они никак не смешиваются. Различаться должны только три значения: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** разверните `docker-compose.hostinger.yml` ещё раз, как второй стек, и заполните эти три поля.
- **Свой VPS:** один раз на весь компьютер запустите общий прокси `docker-compose.proxy.yml`. Затем дайте каждой копии свою папку с `docker-compose.multi.yml`. Прокси сам находит новые копии и сам запрашивает для них SSL.
- **Без Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Пошаговая инструкция: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 Самый первый запуск

Откройте Naota, и мастер настройки проведёт вас по шагам. Он говорит на языке вашего браузера:

1. **Аккаунт администратора**: нужен, если Naota открыт в сеть. Он не пускает чужих.
2. **Выберите мозг**: один раз войдите через подписку или вставьте ключ API. На карточке Claude Code есть переключатель **"Runs on"** (на чём работает). Он выбирает между тарифом, в который вы вошли, и ключом Anthropic API.
3. **Выберите модель**: если потом сменить провайдера, ни одна возможность не пропадёт. Исключение - команды shell, они есть только у CLI-движков.
4. **Добавьте подключения** (по желанию): откройте **Connections**, выберите сервис и вставьте ключ или отсканируйте QR-код. После этого Naota будет показывать настоящие цифры оттуда.

---

## 📖 Как работать с Naota

Левая панель делит страницы на **6 групп** и показывает их все сразу. Сворачивается только группа **Advanced**: чтобы её открыть, нажмите на её название. У каждой страницы есть руководство в [docs/en/](../../en/README.md).

| Группа | Какие страницы | Где почитать |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Chat and voice](../../en/02-chat-and-voice.md) · [Knowledge graph](../../en/03-knowledge-graph.md) · [Sessions](../../en/04-sessions.md) · [File manager](../../en/05-file-manager.md) · [Self-learning](../../en/22-self-learning.md) |
| **Capabilities** | Partners (агенты и рабочие процессы), Teams, Chatbot, Skills | [Agents and workflows](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [Customer conversations](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) |
| **Work** | Tasks | [Tasks (Kanban)](../../en/21-kanban-work.md) · [Recurring jobs and reminders](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Connections and business data](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) |
| **System** | Models, Settings, Account | [Models and engines](../../en/10-models-and-engines.md) · [Getting started](../../en/01-getting-started.md) · [Security and accounts](../../en/14-security-and-accounts.md) · [Usage and cost](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

Ещё: [Second Brain: memory, Wiki and INGEST](../../en/13-second-brain.md) · [GitHub backup](../../en/18-github-backup.md) · [Tasks and Dataview in notes](../../en/19-tasks-and-dataview.md) · [Branding and custom domains](../../en/15-branding-and-domains.md) · [Troubleshooting](../../en/17-troubleshooting.md)

### С чего начать

- **Спросите про цифры:** *"Какая сегодня выручка по сравнению со вчерашней?"* Naota сам обратится к нужному подключению. Он ответит настоящими цифрами и даст советы.
- **Разберите знания:** положите файл или заметку. Naota кратко перескажет её и вытащит главные мысли. Он запишет их в Wiki и предложит задачи.
- **Отдайте работу в фон:** **Tasks** → **+ Assign goal** → *"подведи итоги продаж за неделю, найди товары, которые плохо продаются, и напиши три подписи к постам, чтобы их продвинуть"*. ИИ сам составит задание, выполнит его и пришлёт отчёт.
- **Поставьте что-то по расписанию:** *"напоминай мне в будни в 8:30 проверить бюджет на рекламу"*. Это можно написать в чате или настроить на странице **Scheduled**.
- **Говорите голосом:** нажмите на микрофон (или включите режим без рук) и говорите. Naota ответит вслух.


## ⚙️ Настройки (`.env`)

Любую строку можно оставить пустой, Naota всё равно будет работать. Скопируйте `env.example` → `.env` и допишите то, что вам нужно. Полный список с пояснением к каждой переменной: [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Переменная | Что значит | По умолчанию |
|---|---|---|
| `NAOTA_HOST` | Адрес, на котором сервер ждёт запросы. `127.0.0.1` = только этот компьютер, `0.0.0.0` = открыто в сеть | `127.0.0.1` |
| `NAOTA_PORT` | Порт | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0`: вход обязателен или нет (по умолчанию обязателен, если сервер открыт в сеть) | *(авто)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Создать администратора при развёртывании | - |
| `NAOTA_ALLOWED_HOSTS` | Дополнительные имена хостов в списке разрешённых (защита от CSRF и DNS-rebinding) | localhost + ваш домен |
| `NAOTA_STATE_DIR` | Где лежат настройки, сессии и ключ шифрования | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Общая папка, в которой лежат все мозги | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` выключает ваши собственные плагины (они выполняют настоящий код Python внутри сервера) | *(включено)* |
| `TTS_VOICE` / `TTS_RATE` | Голос и скорость речи для Edge TTS | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Защита

- **Вход обязателен** на сервере, открытом в сеть. Без него не работает ни одна функция, ведь у мозга все права на компьютере.
- **2FA (TOTP)**, ограничение числа попыток входа, пароль не короче 8 символов, cookie с флагом `Secure` при HTTPS. Сессия истекает через 30 дней.
- **Защита от CSRF и DNS-rebinding**: любой запрос на запись с незнакомого источника отклоняется.
- **Секреты хранятся зашифрованными** в `settings.json` (ключи API, токены OAuth, токены ботов). Ключ шифрования у каждого компьютера свой.
- **Ваши собственные плагины загружаются сразу, но каждый остаётся выключенным, пока вы не включите его** в приложении. Чтобы выключить их все, задайте `NAOTA_ENABLE_USER_PLUGINS=false`.
- **Права подключений соблюдает узел (hub), а не модель.** Через аккаунт только для чтения нельзя ничего отправить, оплатить или опубликовать.

Нашли уязвимость? Пожалуйста, действуйте по [SECURITY.md](../../../SECURITY.md). Не открывайте о ней публичный issue.

---

## 🔄 Как обновить

В приложении: **Settings → Updates → Update now**. Там есть полоса прогресса. Если новая сборка сломается, есть кнопка отката. На VPS: `cd naota && ./update.sh`. Команда скачивает новый образ и перезапускает сервер, а ваши данные в томах (volumes) сохраняются.

---

## 🩺 Если что-то не работает

| Что случилось | Что делать |
|---|---|
| Страница Models пишет, что CLI не установлен, хотя он есть | **Перезапустите Naota**: работающий процесс помнит PATH с момента своего старта. |
| Порт 7777 занят, и новая сборка не запускается | Сначала остановите старый процесс (`stop-naota.bat` или завершите его по PID), потом запустите снова. |
| Hostinger не может скачать образ | Сделайте пакет GHCR публичным (**Public**) и дождитесь, пока закончится сборка в GitHub Action. |
| Мозг пишет, что вход не выполнен | **Models** → карточка этого провайдера → войдите. |

Больше в [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

---

## 📂 Что где лежит в репозитории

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

## 🌍 На каких языках работает Naota

| Что | Какие языки сейчас |
|---|---|
| **Ответы Naota** | Любой язык: Naota отвечает на языке вашего сообщения или на том, который вы закрепили в Settings |
| **Панель и сообщения сервера** | 🇬🇧 English · 🇻🇳 Tiếng Việt. Язык выбирается для каждого устройства: у каждого браузера свой язык, пока вы не выберете его сами |
| **Магазин подключений, плагины, стартовые файлы нового мозга** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README и страница быстрого старта** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Вся документация** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Чтобы добавить язык, код менять не нужно. Нужны только данные: одна запись в `server/lang_registry.py` и один файл `dashboard/i18n/<code>.json`. По желанию можно добавить `system/mcp-catalog.<code>.json`. Всё, что ещё не переведено, показывается на английском. Хотите помочь? Загляните в [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

---

## 🤝 Как помочь проекту

Мы рады сообщениям об ошибках, идеям, переводам и pull request. Писать можно на английском или вьетнамском.

| С чего начать | Что там |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Как всё настроить, как запускать тесты (`python tests/run.py`), правила оформления кода |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Как части связаны между собой, и карта модулей сервера |
| [Issue templates](https://github.com/vuongtex/naota/issues/new/choose) | Сообщить об ошибке, попросить новую функцию, предложить перевод |

Пожалуйста, соблюдайте [Code of Conduct](../../../CODE_OF_CONDUCT.md). О проблемах с безопасностью сообщайте лично, как написано в [SECURITY.md](../../../SECURITY.md).

Если Naota вам помогает, поставьте ⭐ репозиторию. Так его найдут и другие люди.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Спасибо

- **Мозги:** [Claude Code](https://claude.com/claude-code) и [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), а также API от [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) и [Ollama](https://ollama.com).
- **Стандарт инструментов:** [Model Context Protocol](https://modelcontextprotocol.io). На нём построен весь магазин подключений Naota.
- Идеи Second Brain и цифрового Bullet Journal.

## 📄 Условия использования (лицензия)

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Все права защищены. Участники сообщества NAOTA могут бесплатно скачивать, устанавливать и использовать NAOTA. Подробнее в [LICENSE](../../../LICENSE).


<div align="center">
<br>
Сделано с ☕ во Вьетнаме. Автор: <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
