<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Логотип NAOTA">

# NAOTA

### ИИ-агент на вашем собственном сервере: мозг можно сменить в любой момент, а Second Brain с каждым днём знает больше.

Запускайте его на ноутбуке или на недорогом VPS. Разговаривайте с ним голосом. Подключайте Claude, ChatGPT, Grok, Gemini или любого другого из 15 провайдеров, не теряя ни одного инструмента при переключении, и оставляйте его работать в фоне, пока вы спите.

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

[Быстрый старт](#-быстрый-старт) · [Зачем Naota](#-зачем-naota) · [Мозги](#-15-мозгов-один-набор-инструментов) · [Возможности](#-возможности) · [Установка](#-установка) · [Документация](../../en/README.md)


</div>

> 🌍 Этот текст переведён с английского README автоматически. Naota отвечает на том языке, на котором вы ему пишете; интерфейс пока есть только на английском и вьетнамском. Полная документация доступна на английском ([docs/en](../../en/README.md)). Нашли неточность? Будем рады исправлениям ([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ Быстрый старт

**Проще всего поручить установку вашему же ИИ.** Дайте ссылку на этот репозиторий Claude Code или Codex на своём компьютере и попросите *«установи мне NAOTA»*. Ему достаточно выполнить одну команду:

| Система | Одна команда ставит всё |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

После этого откройте **http://localhost:7777**. Установщик ставит Python, четыре CLI-мозга, работающих по подписке (`claude`, `codex`, `agy`, `grok`), создаёт `.env` и запускает сервер. Вход в каждый мозг выполняется **на странице Models в панели управления**, набирать команды больше не нужно.

> [!NOTE]
> Поставили ещё один CLI **после** того, как Naota уже работал? **Перезапустите Naota.** Запущенный процесс помнит только тот PATH, с которым стартовал, поэтому установленный позже CLI он не увидит.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Анимированный терминал: однострочный установщик ставит Python, четыре CLI-мозга по подписке и .env, а затем сообщает, что Naota работает по адресу http://localhost:7777">
</p>

---

## 🤔 Зачем Naota?

NAOTA **не** чат-бот. Это **агентный ИИ на вашем собственном железе**: он работает на вашем компьютере или VPS, читает и пишет файлы, вызывает инструменты через MCP, запускает навыки (skills), ставит задачи в фоновую очередь и сам составляет себе расписание. Управлять всем этим можно через **панель с голосовым управлением**, а рядом живёт **Second Brain** (память + вики), в котором со временем копятся знания.

### Ловушка, о которой никто не предупреждает

Выберите одно ИИ-приложение и пользуйтесь им каждый день целый год. А потом посмотрите, что в нём накопилось:

- **Сотни переписок**, в которых остались принятые решения и контекст, найденный по ходу работы.
- **Память** о том, кто вы, как работаете и что продаёт ваш бизнес.
- **Пользовательские инструкции, ассистенты и проекты**: опыт, на настройку которого ушли часы.
- **Автоматизации и агенты**, которые работают только на этой платформе.

Всё это хранится на серверах поставщика и в его формате. И вот где-то выходит модель получше. Попробовать её можно, а перенести свою работу нельзя: новое приложение ничего о вас не знает, инструкции не переносятся, история остаётся на старом месте. Экспорт, если он вообще есть, обычно выдаёт просто выгрузку переписок, а не память, которой мог бы пользоваться другой инструмент.

И вы остаётесь. Не потому, что старая модель всё ещё лучшая, а потому, что уйти значит начать с нуля. А когда поставщик поднимает цены, урезает лимиты, отключает модель или блокирует аккаунт, запасного плана нет.

### Naota переворачивает схему: модель берёте в аренду, мозг остаётся вашим

В Naota модель это просто деталь, которую можно заменить. Всё, что вы накопили, остаётся у вас в виде файлов, которые можно открыть:

| Что вы накапливаете | Где это лежит | Формат |
|---|---|---|
| **Переписки** | `conversations.db` на вашем компьютере или VPS, одно хранилище, какой бы мозг ни отвечал | SQLite с полнотекстовым поиском |
| **Память о вас** | `memory/` в вашем мозге: `MEMORY.md` и по файлу на каждый факт | Markdown |
| **Знания** | папки Wiki и Sources вашего мозга | Markdown, совместимый с Obsidian |
| **Навыки** | `skills/<name>/SKILL.md` | Markdown |
| **Агенты и workflows** | `agents/*.md`, `workflows/*.md` | Markdown с front matter |
| **Циклы и напоминания** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Что это вам даёт:

- **Вышла новая модель? Переключитесь на странице Models и работайте дальше.** Она читает ту же память, запускает те же навыки, агентов и workflows и вызывает те же подключения через MCP Hub. Ничего не нужно переносить или собирать заново.
- **Несколько мозгов одновременно.** Сильная модель для разговора, подешевле для фоновой работы, локальная модель Ollama для личных заметок, и все они работают с одним и тем же мозгом.
- **Читается и без Naota.** Ваш мозг это папка с markdown-файлами. Откройте её в Obsidian или в любом редакторе. Даже если Naota завтра исчезнет, знания останутся у вас в обычном тексте.
- **История версий и переносимость.** Каждый проход обучения сохраняется как git-коммит, который отменяется одним нажатием, а весь мозг можно синхронизировать с вашим личным приватным репозиторием на GitHub и пользоваться им и на ноутбуке, и на VPS.
- **Данные остаются на вашем оборудовании.** Никакого облака Naota посередине нет. Запрос уходит только тому провайдеру модели, которого вы для него выбрали, а с локальной моделью Ollama он вообще не покидает ваш компьютер.

### Naota и обычный чат-бот

| | Обычный чат-бот | **NAOTA** |
|---|---|---|
| **Мозг** | Привязан к одной модели, на каждое сообщение один вызов API без состояния | **Сменный**: 15 провайдеров, у каждого полный набор инструментов, MCP, навыки и сессии, включая модели на вашем компьютере через Ollama |
| **Память** | Забывает всё после каждой сессии | **Живой Second Brain**, который помнит вас и растёт с каждым разговором |
| **Данные** | Выдуманные или отсутствуют | **Реальные цифры** из подключённых вами сервисов (продажи, реклама, календарь, почта, мессенджеры) |
| **Работа** | Ответил и ждёт | **Фоновые циклы, напоминания и очередь задач под управлением ИИ**, которые отчитываются вам |
| **Интерфейс** | Окно чата | Панель + граф знаний + **голос без рук** + Telegram, Slack, WhatsApp, Zalo + CLI |
| **Ваша работа** | Остаётся на серверах поставщика в его формате | **Обычные файлы на вашем компьютере**: история, память, навыки, агенты и workflows переходят к любой новой модели |
| **Развёртывание** | Чужое облако | **На своём сервере**: в один клик на [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX), через Docker или на любом VPS |

> 💡 **Главная идея: возможности живут в Naota, а не в модели.** Каждый мозг получает одинаковый набор инструментов через общий узел подключений (MCP Hub). Переход с Claude на Gemini ничего у вас не отнимает, кроме доступа к командной оболочке, который есть только у CLI-движков.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Анимированная схема: сообщение из чата попадает в Naota, и тот выбирает самый лёгкий инструмент, способный довести дело до конца: от прямого ответа до постановки задачи, создания агента, workflow, напоминания или цикла">
</p>

---

## 🧠 15 мозгов, один набор инструментов

Мозг выбирается на странице **Models**, и сменить его можно когда угодно. Сейчас Naota поддерживает **15 провайдеров**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Анимированная схема: в центре ядро Naota, вокруг него инструменты (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins), мозги по очереди подключаются, а все инструменты продолжают гореть">
</p>

| Мозг | Как платить | Оболочка, веб, субагенты |
|---|---|---|
| **Claude Code** | Ваш тариф Claude или ключ Anthropic API | ✅ |
| **ChatGPT** (через Codex) | Ваш тариф ChatGPT | ✅ |
| **Grok Build** | Ваш тариф SuperGrok или X Premium+ | ✅ |
| **Antigravity CLI** | Ваш тариф Google (тот же набор моделей, что в Antigravity IDE, включая Claude) | Оболочка ✅ |
| **OpenRouter** | Ключ API (сотни моделей за одним ключом) | через инструменты Naota |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | Ключ API | через инструменты Naota |
| **Ollama Cloud** · **Ollama на этом компьютере** | Ключ API или бесплатно на своём оборудовании | через инструменты Naota |
| **Любой эндпоинт, совместимый с OpenAI или Anthropic** | То, что требует этот эндпоинт или реселлер | через инструменты Naota |
| **Muse** (Meta, через Muse Gateway) | Ваши аккаунты Muse, подключённые вставленным cookie (неофициально) | через инструменты Naota |

Любой мозг может вызывать подключённые вами MCP-серверы, читать и записывать данные в мозг, запускать навыки, ставить задачи на Kanban и создавать агентов, workflows, циклы и напоминания. CLI-движки вдобавок выполняют **команды оболочки**, **загружают страницы и ищут в интернете** и **запускают параллельных субагентов**.

> [!WARNING]
> **Прежде чем отдавать подписку под фоновую работу.** Anthropic разрешает использовать Claude Pro/Max в Claude Code только для **обычного личного использования**. Непрерывная фоновая работа (циклы, напоминания, задачи Kanban, чат-боты), запуск на VPS или один аккаунт на несколько человек выходят за эти рамки, поэтому есть риск, что аккаунт **заблокируют**, хотя до сих пор пользователи Naota о таких случаях не сообщали. Если это случится с вами, пожалуйста, расскажите разработчику через [Issues](https://github.com/vuongtex/naota/issues/new/choose). Naota никогда не читает ваш токен входа: он запускает настоящий бинарник `claude`, но это не делает круглосуточную фоновую работу допустимой. Для спокойствия переведите Claude Code на **ключ API** на странице Models или назначьте **модели для фоновой работы** другого провайдера. То же предостережение относится к тарифу xAI. Подробности в `server/claude_auth.py`.

---

## ✨ Возможности

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Анимированный граф знаний: заметки и связи появляются одна за другой, пока Second Brain разрастается от горстки заметок до более чем тысячи">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Общайтесь с ним
- **Голос без рук**: вы говорите, Naota слушает и отвечает вслух (по умолчанию бесплатный Edge TTS, также OpenAI и ElevenLabs).
- **Сессии чата** можно сохранять, открывать снова и искать по полному тексту. Длинные сессии не обрываются, а сжимаются в краткое изложение.
- **Telegram, Slack, WhatsApp, Zalo, CLI и веб-панель**, и все они говорят с одним и тем же Naota ([настройка Slack и WhatsApp](../../en/29-slack-whatsapp.md)).
- **Любой язык**: Naota отвечает на том языке, на котором вы пишете. Интерфейс поставляется на английском и вьетнамском.

### 🧠 Помнит всё
- **Second Brain**: хранилище markdown (совместимое с Obsidian) с долговременной памятью, Wiki и исходными материалами (Sources).
- **Граф знаний** из ваших заметок, связанных через `[[wikilink]]`, на светлом холсте, который работает и без сети.
- **Самообучение**: после каждого разговора Naota выделяет воспоминания, знания для вики и навыки. Каждый проход обучения это git-коммит, поэтому его **можно отменить одним нажатием**.
- **Резервная копия на GitHub**: двусторонняя синхронизация каждого мозга с приватным репозиторием, общим для ноутбука и VPS.

</td>
<td width="50%" valign="top">

### ⚙️ Работает, пока вы спите
- **Задачи (Kanban)**: поставьте цель обычными словами. ИИ сам пишет техническое задание, выбирает исполнителя, выполняет работу в фоне и зовёт вас только в нештатных случаях.
- **Циклы и напоминания**: фоновые задания по интервалу, по времени на часах или по выражению cron, и каждое само проверяет свою работу.
- **Агенты и workflows**: специализированные помощники со своей памятью, которых можно связать в многошаговые workflows с проверкой.
- **Чат-боты**: посадите агента общаться с вашими клиентами в его собственном боте Telegram, Slack, WhatsApp, Lark или Zalo, с общим почтовым ящиком, где разговор можно перехватить.

### 🔌 Подключайте что угодно
- **Магазин MCP-подключений** с несколькими аккаунтами на один сервис и тремя уровнями прав, которые Naota **жёстко соблюдает**.
- **Навыки и плагины**: положите папку, чтобы добавить опыт (skill) или нативный инструмент на Python (plugin) для всех движков.
- **Генерация изображений** по тарифу ChatGPT, в который вы уже вошли.
- **Учёт расхода**: токены и стоимость по дням и по провайдерам, отдельно то, что вы набрали сами, и то, что выполнилось автоматически.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Анимированная Kanban-доска ночью: задачи сами переходят из очереди в работу, на проверку и в готовые, а утром в Telegram приходит отчёт">
</p>


## 🏗️ Как это устроено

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

- **Бэкенд:** Python FastAPI в `server/`: движки (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), инструменты (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), фоновая работа (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), язык и локаль (`lang.py`, `lang_registry.py`, `localefmt.py`).
- **Фронтенд:** обычные HTML/CSS/JS в `dashboard/`. Ни фреймворка, ни этапа сборки, поэтому панель остаётся лёгкой даже на маленьком VPS. Строки интерфейса лежат в `dashboard/i18n/`.
- **Second Brain:** хранилище markdown в `brains/<brain name>/`.

---

## 🚀 Установка

> [!IMPORTANT]
> Naota запускает ИИ-мозг с **полными правами** на компьютере. Когда он доступен из сети (Docker, VPS, Hostinger), Naota **сам требует входа**: при открытии приложения появляется экран создания аккаунта или входа, и без пароля управлять им никто не сможет.

<details open>
<summary><b>Вариант 1: Hostinger Docker Manager (домен + HTTPS, в один клик)</b></summary>

> 🛒 **Ещё нет VPS?** [Возьмите VPS на Hostinger здесь](https://www.hostinger.com?REFERRALCODE=VUONGTEX). В нём уже есть Docker Manager, так что Naota ставится одним кликом. Когда сервер будет готов, возвращайтесь к шагам ниже.

VPS на Hostinger → **Docker Manager → Compose → URL** → вставьте файл для Hostinger и нажмите **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

В поле **Environment** нужны всего три значения: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`, и по желанию `NAOTA_AUTO_UPDATE` (поставьте `true`, и Naota будет обновляться сам раз в день).

Задайте `DOMAIN_NAME`, чтобы Traefik на Hostinger выпустил HTTPS-сертификат:
- **Бесплатный адрес** (домен покупать не нужно): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud` (hostname смотрите в hPanel → VPS, например `naota.srv1234567.hstgr.cloud`).
- **Свой домен:** `DOMAIN_NAME=example.com`, и направьте A-запись на IP VPS.

Подождите 1-3 минуты, пока выпустится сертификат, затем откройте `https://<DOMAIN_NAME>`. На VPS нет Traefik (чистый образ Ubuntu 26)? Используйте ту же ссылку: встроенный `naota-gateway` (Caddy) сам получит сертификат, если порты 80/443 свободны.

**Три шага, которые делаются один раз:**
1. **Сделайте образ GHCR публичным:** GitHub → репозиторий → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Создайте аккаунт администратора:** заполните `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` (рекомендуется) или откройте приложение сразу после развёртывания и задайте его сами. Пока администратора нет, создать его может тот, кто первым откроет ссылку. Затем **включите 2FA** ([Безопасность и аккаунты](../../en/14-security-and-accounts.md)).
3. **Войдите в мозг** на странице **Models**.

Подробности и решение проблем: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Вариант 2: Docker на любом VPS (клонировать репозиторий не нужно)</b></summary>

> 🛒 **Нужен VPS?** Этот вариант тоже работает на [VPS от Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Откройте `http://<vps-ip>:7777` и сразу задайте имя и пароль администратора (не короче 8 символов) или заранее пропишите `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` в окружении. Потом включите 2FA.

Доступ извне без домена: `docker compose --profile tunnel up -d`, после чего `docker compose logs tunnel | grep trycloudflare` выведет HTTPS-ссылку.

</details>

<details>
<summary><b>Вариант 3: Linux или macOS без Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Скрипт ставит Python, Node и CLI-мозги, создаёт venv, регистрирует службу, которая стартует при загрузке системы, и выводит адрес.

🍎 **macOS, запуск как обычного приложения:** дважды щёлкните `NAOTA.app` (или `Start NAOTA.command`). `./install.sh` настраивает запуск Naota при входе в систему и открытие панели (отключить: `./bin/naota-autostart.sh uninstall`). Подробности: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Вариант 4: Windows (личный компьютер)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` делает всё за один проход: Python, venv и библиотеки, четыре CLI-мозга по подписке (`claude`, `codex`, `agy`, `grok`), `.env`, освобождение порта 7777 и запуск сервера. В конце он показывает таблицу, какие мозги готовы к работе. Если `winget` нет, сначала вручную поставьте Python 3.12 (отметьте «Add python.exe to PATH») и Node.js LTS, а затем запустите скрипт ещё раз.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Запуск как обычного приложения:** после первого запуска дважды щёлкните **`NAOTA.bat`**. Сервер стартует в фоне, а панель открывается в **отдельном окне** со своим значком на панели задач. Установщик настраивает запуск Naota при входе в систему и открытие панели (отключить: `naota-autostart.bat uninstall` или кнопкой в Settings).

</details>

<details>
<summary><b>Несколько экземпляров Naota на одном VPS</b></summary>

Мозги, настройки и аккаунты у каждого экземпляра полностью отдельные. Различаются только три значения: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** разверните `docker-compose.hostinger.yml` ещё раз как второй стек и заполните эти три поля.
- **Свой VPS:** один раз на всю машину запустите общий прокси `docker-compose.proxy.yml`, а затем дайте каждому экземпляру свою папку с `docker-compose.multi.yml`. Прокси сам находит новые экземпляры и запрашивает для них SSL.
- **Без Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Пошагово: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 Первый запуск

Откройте Naota, и мастер настройки проведёт вас по шагам на языке вашего браузера:

1. **Аккаунт администратора**: обязателен, если сервер доступен из сети, чтобы посторонние не могли войти.
2. **Выбор мозга**: один раз войдите по подписке или вставьте ключ API. На карточке Claude Code есть переключатель **«Runs on»**: тариф, в который вы вошли, или ключ Anthropic API.
3. **Выбор модели**: если позже сменить провайдера, ни одна функция не пропадёт (кроме команд оболочки, которые есть только у CLI-движков).
4. **Подключения** (по желанию): откройте **Connections**, выберите сервис и вставьте ключ или отсканируйте QR-код. После этого Naota строит отчёты на реальных цифрах из него.

---

## 📖 Как пользоваться Naota

Боковая панель слева делит страницы на **6 групп** и показывает их все сразу; сворачивается только группа **Advanced**, чтобы её открыть, щёлкните по названию. Для каждой страницы есть руководство в [docs/en/](../../en/README.md).

| Группа | Страницы | Руководства |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Чат и голос](../../en/02-chat-and-voice.md) · [Граф знаний](../../en/03-knowledge-graph.md) · [Сессии](../../en/04-sessions.md) · [Файловый менеджер](../../en/05-file-manager.md) · [Самообучение](../../en/22-self-learning.md) |
| **Capabilities** | Partners (агенты и workflows), Teams, Chatbot, Skills | [Агенты и workflows](../../en/07-agents-and-workflows.md) · [Чат-боты](../../en/25-chatbots.md) · [Переписка с клиентами](../../en/28-customer-conversations.md) · [Навыки](../../en/06-skills.md) |
| **Work** | Tasks | [Задачи (Kanban)](../../en/21-kanban-work.md) · [Повторяющиеся задания и напоминания](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Подключения и данные бизнеса](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Терминал](../../en/27-code-terminal.md) · [Плагины](../../en/20-plugins.md) |
| **System** | Models, Settings, Account | [Модели и движки](../../en/10-models-and-engines.md) · [Начало работы](../../en/01-getting-started.md) · [Безопасность и аккаунты](../../en/14-security-and-accounts.md) · [Расход и стоимость](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

Ещё: [Second Brain: память, Wiki и INGEST](../../en/13-second-brain.md) · [Резервная копия на GitHub](../../en/18-github-backup.md) · [Задачи и Dataview в заметках](../../en/19-tasks-and-dataview.md) · [Брендинг и свои домены](../../en/15-branding-and-domains.md) · [Решение проблем](../../en/17-troubleshooting.md)

### Что можно попробовать

- **Спросите про цифры:** *«Какая сегодня выручка по сравнению со вчерашней?»* Naota обратится к нужному подключению и ответит реальными цифрами и предложениями.
- **Переработайте знания:** добавьте файл или заметку. Naota кратко изложит суть, вытащит выводы, запишет их в Wiki и предложит задачи.
- **Отдайте работу в фон:** **Tasks** → **+ Assign goal** → *«подведи итоги продаж за неделю, найди залежавшийся товар, набросай три подписи к постам, чтобы его продвинуть»*. ИИ сам распишет задачу, выполнит её и отчитается.
- **Поставьте что-то по расписанию:** *«каждый будний день в 8:30 напоминай проверить рекламный бюджет»*, в чате или на странице **Scheduled**.
- **Говорите голосом:** нажмите на микрофон (или включите режим без рук), скажите, и Naota ответит вслух.


## ⚙️ Настройка (`.env`)

Любую строку можно оставить пустой, Naota всё равно запустится. Скопируйте `env.example` → `.env` и добавьте то, что вам нужно. Полный список с пояснением к каждой переменной: [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Переменная | Значение | По умолчанию |
|---|---|---|
| `NAOTA_HOST` | Адрес, на котором слушает сервер. `127.0.0.1` = только этот компьютер, `0.0.0.0` = доступ из сети | `127.0.0.1` |
| `NAOTA_PORT` | Порт | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0`, чтобы принудительно включить или выключить вход (по умолчанию включён, если сервер доступен из сети) | *(авто)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Создать администратора при развёртывании | - |
| `NAOTA_ALLOWED_HOSTS` | Дополнительные имена хостов в списке разрешённых (защита от CSRF и DNS rebinding) | localhost + ваш домен |
| `NAOTA_STATE_DIR` | Где хранятся настройки, сессии и ключ шифрования | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Родительская папка для всех мозгов | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` отключает ваши собственные плагины (они выполняют настоящий Python внутри сервера) | *(включено)* |
| `TTS_VOICE` / `TTS_RATE` | Голос и скорость для Edge TTS | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Безопасность

- **Вход обязателен** на публичном сервере, прежде чем заработает любая функция, ведь мозг выполняется с полными правами на машине.
- **2FA (TOTP)**, ограничение частоты попыток входа, пароли не короче 8 символов, cookie с флагом `Secure` при HTTPS, сессии истекают через 30 дней.
- **Защита от CSRF и DNS rebinding**: любой запрос на запись с неизвестного источника отклоняется.
- **Секреты зашифрованы** в `settings.json` (ключи API, токены OAuth, токены ботов) ключом, уникальным для каждой машины.
- **Ваши собственные плагины загружаются по умолчанию, но каждый остаётся выключенным, пока вы не включите его** в приложении; `NAOTA_ENABLE_USER_PLUGINS=false` отключает их все разом.
- **Права подключений соблюдает узел (hub), а не модель**: через аккаунт только для чтения нельзя ничего отправить, оплатить или опубликовать.

Нашли уязвимость? Пожалуйста, действуйте по [SECURITY.md](../../../SECURITY.md), а не открывайте публичный issue.

---

## 🔄 Обновление

В приложении: **Settings → Updates → Update now**, с индикатором хода и кнопкой отката, если новая сборка сломается. На VPS: `cd naota && ./update.sh` (скачивает новый образ и перезапускает; ваши данные в томах сохраняются).

---

## 🩺 Решение проблем

| Признак | Что делать |
|---|---|
| Страница Models пишет, что CLI не установлен, хотя он установлен | **Перезапустите Naota**: запущенный процесс помнит PATH, который был при его старте. |
| Порт 7777 занят, и новая сборка не запускается | Сначала остановите старый процесс (`stop-naota.bat` или завершите PID), потом запустите снова. |
| Hostinger не может скачать образ | Сделайте пакет GHCR **публичным (Public)** и дождитесь окончания сборки GitHub Action. |
| Мозг пишет, что вход не выполнен | **Models** → карточка этого провайдера → войти. |

Больше в [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

---

## 📂 Структура репозитория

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

## 🌍 Языки

| Что | Языки на сегодня |
|---|---|
| **Ответы Naota** | Любой язык: отвечает на том, на котором вы пишете, или на закреплённом в Settings |
| **Панель и сообщения сервера** | 🇬🇧 English · 🇻🇳 Tiếng Việt, отдельно для каждого устройства: у каждого браузера свой язык, пока вы не выберете его сами |
| **Магазин подключений, плагины, стартовые файлы нового мозга** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README и быстрый старт** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Полная документация** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Новый язык добавляется изменением данных, а не кода: одна запись в `server/lang_registry.py`, один файл `dashboard/i18n/<code>.json` и при желании `system/mcp-catalog.<code>.json`. Всё, что ещё не переведено, показывается на английском. Если хотите помочь, загляните в [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

---

## 🤝 Участие в проекте

Мы рады сообщениям об ошибках, идеям, переводам и pull request'ам, на английском или вьетнамском.

| С чего начать | Что вы там найдёте |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Подготовка окружения, запуск тестов (`python tests/run.py`), правила оформления кода |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Как части системы сочетаются друг с другом, и карта серверных модулей |
| [Шаблоны issue](https://github.com/vuongtex/naota/issues/new/choose) | Сообщение об ошибке, запрос новой функции, предложение перевода |

Пожалуйста, соблюдайте [Кодекс поведения](../../../CODE_OF_CONDUCT.md), а о проблемах безопасности сообщайте приватно, как описано в [SECURITY.md](../../../SECURITY.md).

Если Naota вам пригодился, поставьте репозиторию ⭐: так его проще найти другим.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Благодарности

- **Мозги:** [Claude Code](https://claude.com/claude-code) и [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), а также API [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) и [Ollama](https://ollama.com).
- **Стандарт инструментов:** [Model Context Protocol](https://modelcontextprotocol.io). На нём построен весь магазин подключений Naota.
- Подходы Second Brain и цифрового Bullet Journal.

## 📄 Лицензия

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Все права защищены. Участники сообщества NAOTA могут бесплатно скачивать, устанавливать и использовать NAOTA. Подробности в [LICENSE](../../../LICENSE).


<div align="center">
<br>
Сделано с ☕ во Вьетнаме, автор <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
