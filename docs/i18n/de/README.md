<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA logo">

# NAOTA

### Ein KI-Agent, der bei dir läuft. Sein Gehirn kannst du tauschen, und sein Second Brain lernt jeden Tag dazu.

Er läuft auf deinem Laptop oder auf einem kleinen VPS. Du kannst per Stimme mit ihm reden. Schließ Claude, ChatGPT, Grok, Gemini oder einen von 15 Anbietern an. Beim Wechsel bleiben alle Werkzeuge erhalten. Und während du schläfst, arbeitet er im Hintergrund weiter.

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<b>🌐 In 12 Sprachen verfügbar</b><br><br>
<a href="../../../README.en.md"><img src="../../assets/flags/gb.svg" width="30" alt="English" title="English"></a>
<a href="../vi/README.md"><img src="../../assets/flags/vn.svg" width="30" alt="Tiếng Việt" title="Tiếng Việt"></a>
<a href="../zh/README.md"><img src="../../assets/flags/cn.svg" width="30" alt="简体中文" title="简体中文"></a>
<a href="../es/README.md"><img src="../../assets/flags/es.svg" width="30" alt="Español" title="Español"></a>
<a href="../ja/README.md"><img src="../../assets/flags/jp.svg" width="30" alt="日本語" title="日本語"></a>
<a href="../hi/README.md"><img src="../../assets/flags/in.svg" width="30" alt="हिन्दी" title="हिन्दी"></a>
<a href="../pt-BR/README.md"><img src="../../assets/flags/br.svg" width="30" alt="Português" title="Português"></a>
<a href="../ko/README.md"><img src="../../assets/flags/kr.svg" width="30" alt="한국어" title="한국어"></a>
<a href="../ru/README.md"><img src="../../assets/flags/ru.svg" width="30" alt="Русский" title="Русский"></a>
<img src="../../assets/flags/de.svg" width="30" alt="Deutsch" title="Deutsch">
<a href="../fr/README.md"><img src="../../assets/flags/fr.svg" width="30" alt="Français" title="Français"></a>
<a href="../id/README.md"><img src="../../assets/flags/id.svg" width="30" alt="Bahasa Indonesia" title="Bahasa Indonesia"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · 🇩🇪 **Deutsch** · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Beim Übersetzen helfen](../../../CONTRIBUTING.md#translations)

[Schnellstart](#-schnellstart) · [Warum Naota](#-warum-naota) · [Gehirne](#-15-gehirne-ein-werkzeugkasten) · [Funktionen](#-was-naota-kann) · [Installation](#-installation) · [Doku](../../en/README.md)


</div>

> 🌍 Diesen Text hat eine Maschine aus der englischen README übertragen. Naota antwortet dir in der Sprache, in der du schreibst. Die Oberfläche gibt es im Moment auf Englisch und Vietnamesisch. Die vollständige Doku findest du auf Englisch unter [docs/en](../../en/README.md). Hilfe beim Verbessern ist willkommen: [CONTRIBUTING](../../../CONTRIBUTING.md#translations).

---

## ⚡ Schnellstart

**Am einfachsten: Deine eigene KI macht die Installation.** Öffne Claude Code oder Codex auf deinem Rechner. Gib ihm den Link zu diesem Repo und schreib *"install NAOTA for me"* (installier mir NAOTA). Es muss nur einen einzigen Befehl ausführen:

| Rechner | Ein Befehl, und alles ist eingerichtet |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Danach rufst du **http://localhost:7777** auf. Das Installationsprogramm richtet Python ein, dazu die vier Abo-Gehirne als CLI (`claude`, `codex`, `agy`, `grok`) und eine `.env`. Dann startet es den Server. Bei jedem Gehirn meldest du dich **im Dashboard auf der Seite Models** an. Befehle tippen musst du dafür nicht mehr.

> [!NOTE]
> Du hast eine weitere CLI installiert, **als Naota schon lief**? Dann **starte Naota neu.** Ein laufender Prozess behält den PATH von seinem Start. Eine später installierte CLI findet er deshalb nicht.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Animated terminal: the one-line installer sets up Python, the four subscription CLI brains and a .env, then reports that Naota is running at http://localhost:7777">
</p>

---

## 🤔 Warum Naota?

NAOTA ist **kein** Chatbot. Es ist eine **agentische KI, die du selbst hostest**, auf deinem Rechner oder deinem VPS. Sie liest und schreibt Dateien. Sie ruft Werkzeuge über MCP auf und führt Skills aus. Sie stellt Arbeit für den Hintergrund in eine Warteschlange und plant sich selbst Termine. Gesteuert wird das alles über ein **Dashboard, das auf deine Stimme hört**. Dazu kommt ein **Second Brain** (Gedächtnis + Wiki), in dem sich mit der Zeit Wissen sammelt.

### Die Falle, vor der dich keiner warnt

Nimm eine KI-App und nutze sie ein Jahr lang jeden Tag. Dann schau, was sich darin angesammelt hat:

- **Hunderte Gespräche**, mit allen Entscheidungen und dem Hintergrund, den du dir unterwegs erarbeitet hast.
- **Ein Gedächtnis** darüber, wer du bist, wie du arbeitest und was deine Firma verkauft.
- **Eigene Anweisungen, Assistenten und Projekte**: Wissen, an dem du viele Stunden gefeilt hast.
- **Automatisierungen und Agenten**, die nur auf genau dieser einen Plattform laufen.

Das alles liegt auf den Servern des Anbieters, in seinem eigenen Format. Irgendwann kommt woanders ein besseres Modell heraus. Ausprobieren kannst du es. Deine Arbeit mitnehmen kannst du aber nicht. Die neue App weiß nichts über dich. Deine Anweisungen gehen nicht mit. Dein Verlauf bleibt zurück. Wenn es überhaupt einen Export gibt, ist das meist nur ein Haufen Chatprotokolle. Ein anderes Werkzeug kann das nicht als Gedächtnis nutzen.

Also bleibst du. Nicht weil das alte Modell noch das beste ist. Sondern weil ein Wechsel heißt: wieder bei null anfangen. Und wenn der Anbieter die Preise erhöht, die Grenzen enger zieht, ein Modell abschaltet oder dein Konto sperrt, hast du keinen Plan B.

### Naota dreht das um: Das Modell mietest du, das Gehirn gehört dir

Bei Naota ist das Modell ein Bauteil, das du austauschen kannst. Alles, was du aufbaust, bleibt bei dir. Es liegt in Dateien, die du öffnen kannst:

| Was sich ansammelt | Speicherort | Format |
|---|---|---|
| **Gespräche** | `conversations.db` auf deinem eigenen Rechner oder VPS, ein gemeinsamer Speicher, egal welches Gehirn geantwortet hat | SQLite, im Volltext durchsuchbar |
| **Gedächtnis über dich** | `memory/` in deinem Gehirn: `MEMORY.md` und eine Datei pro Fakt | Markdown |
| **Wissen** | die Ordner Wiki und Sources in deinem Gehirn | Markdown, passt zu Obsidian |
| **Skills** | `skills/<name>/SKILL.md` | Markdown |
| **Agenten und Workflows** | `agents/*.md`, `workflows/*.md` | Markdown mit Front Matter |
| **Schleifen und Erinnerungen** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Was du davon hast:

- **Ein neues Modell ist da? Stell es auf der Seite Models um und mach einfach weiter.** Es liest dasselbe Gedächtnis. Es nutzt dieselben Skills, Agenten und Workflows. Und es ruft über den MCP Hub dieselben Verbindungen auf. Du musst nichts umziehen und nichts neu bauen.
- **Mehrere Gehirne gleichzeitig.** Ein starkes Modell für das Gespräch, ein günstigeres für die Arbeit im Hintergrund, ein lokales Ollama-Modell für private Notizen. Alle arbeiten am selben Gehirn.
- **Lesbar auch ohne Naota.** Dein Gehirn ist ein Ordner voller Markdown-Dateien. Du öffnest ihn in Obsidian oder in jedem Editor. Gäbe es Naota morgen nicht mehr, wäre dein Wissen trotzdem noch da, als normaler Text.
- **Mit Versionen und leicht mitzunehmen.** Jede Lernrunde ist ein git-Commit, den du mit einem Tippen zurücknimmst. Das ganze Gehirn kann sich mit deinem eigenen privaten GitHub-Repo abgleichen, gemeinsam für Laptop und VPS.
- **Deine Daten bleiben auf deiner Hardware.** Eine Naota-Cloud dazwischen gibt es nicht. Eine Anfrage geht nur an den Modell-Anbieter, den du dafür gewählt hast. Mit einem lokalen Ollama-Modell verlässt sie deinen Rechner gar nicht.

### Naota und ein gewöhnlicher Chatbot im Vergleich

| | Ein gewöhnlicher Chatbot | **NAOTA** |
|---|---|---|
| **Gehirn** | An ein Modell gebunden, pro Nachricht ein API-Aufruf ohne Gedächtnis | **Austauschbar**: 15 Anbieter, jeder mit allen Werkzeugen, MCP, Skills und Sitzungen, dazu Modelle, die über Ollama auf deinem eigenen Rechner laufen |
| **Gedächtnis** | Nach jeder Sitzung ist alles weg | **Ein lebendiges Second Brain**: Es kennt dich und wird mit jedem Gespräch reicher |
| **Daten** | Ausgedacht oder gar nicht vorhanden | **Echte Zahlen** aus den Verbindungen, die du anschließt (Verkauf, Werbung, Kalender, E-Mail, Nachrichten) |
| **Arbeit** | Antwortet und wartet dann | **Schleifen im Hintergrund, Erinnerungen und eine Aufgabenliste, die die KI selbst abarbeitet** und dir Bericht erstattet |
| **Oberfläche** | Ein Chatfenster | Dashboard + Wissensgraph + **Sprache ohne Hände** + Telegram, Slack, WhatsApp, Zalo + eine CLI |
| **Deine Arbeit** | Bleibt auf den Servern des Anbieters, in seinem Format | **Normale Dateien auf deinem Rechner**: Verlauf, Gedächtnis, Skills, Agenten und Workflows gehen zu jedem neuen Modell mit |
| **Betrieb** | Die Cloud von jemand anderem | **Selbst gehostet**: mit einem Klick bei [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX), mit Docker oder auf jedem VPS |

> 💡 **Die Idee dahinter: Die Fähigkeiten stecken in Naota, nicht im Modell.** Jedes Gehirn bekommt denselben Werkzeugkasten, über einen gemeinsamen Verbindungsknoten (den MCP Hub). Ein Wechsel von Claude zu Gemini kostet dich nichts. Nur den Zugriff auf die Shell verlierst du, denn den haben allein die CLI-Engines.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Animated diagram: a chat message goes into Naota, which picks the smallest tool that finishes the job, from answering directly to queuing a task, creating an agent, a workflow, a reminder or a loop">
</p>

---

## 🧠 15 Gehirne, ein Werkzeugkasten

Das Gehirn wählst du auf der Seite **Models**. Du kannst es jederzeit wechseln. Im Moment unterstützt Naota **15 Anbieter**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Animated diagram: the Naota core in the middle with its toolkit (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins) around it, while the brains take turns plugging in and every tool stays lit">
</p>

| Gehirn | Wie du bezahlst | Shell, Web, Sub-Agenten |
|---|---|---|
| **Claude Code** | Dein Claude-Abo oder ein Anthropic-API-Schlüssel | ✅ |
| **ChatGPT** (mit Codex) | Läuft über dein ChatGPT-Abo | ✅ |
| **Grok Build** | Dein Abo SuperGrok oder X Premium+ | ✅ |
| **Antigravity CLI** | Dein Google-Abo (dieselbe Modellauswahl wie in der Antigravity IDE, Claude inklusive) | Shell ✅ |
| **OpenRouter** | API-Schlüssel (Hunderte Modelle hinter einem Schlüssel) | über Naota-Werkzeuge |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API-Schlüssel | über Naota-Werkzeuge |
| **Ollama Cloud** · **Ollama auf diesem Rechner** | API-Schlüssel, oder kostenlos auf deiner eigenen Hardware | über Naota-Werkzeuge |
| **Jeder Endpunkt, der mit OpenAI oder Anthropic kompatibel ist** | Was dieser Endpunkt oder Wiederverkäufer eben verlangt | über Naota-Werkzeuge |
| **Muse** (Meta, über Muse Gateway) | Deine Muse-Konten, verbunden über ein eingefügtes Cookie (inoffiziell) | über Naota-Werkzeuge |

Jedes Gehirn kann deine angeschlossenen MCP-Server aufrufen. Es kann im Gehirn lesen und schreiben, Skills ausführen und Kanban-Arbeit in die Warteschlange stellen. Es kann Agenten, Workflows, Schleifen und Erinnerungen anlegen. Die CLI-Engines können noch mehr: Sie führen **Shell-Befehle** aus, **rufen Webseiten ab und suchen im Web** und **starten Sub-Agenten, die parallel arbeiten**.

> [!WARNING]
> **Bevor ein Abo Arbeit im Hintergrund erledigt, lies das hier.** Anthropic sieht Claude Pro/Max für die **normale persönliche Nutzung** von Claude Code vor. Dauerbetrieb im Hintergrund (Schleifen, Erinnerungen, Kanban-Jobs, Chatbots), der Betrieb auf einem VPS oder mehrere Leute an einem Konto fallen nicht darunter. Dann kann das Konto **gesperrt werden**. Bei Naota ist bisher allerdings kein solcher Fall gemeldet. Falls es dir passiert, sag dem Entwickler bitte über [Issues](https://github.com/vuongtex/naota/issues/new/choose) Bescheid. Naota liest dein Anmelde-Token nie. Es startet das echte Programm `claude`. Das macht einen Einsatz rund um die Uhr im Hintergrund aber nicht erlaubt. Sicherer ist es so: Stell Claude Code auf der Seite Models auf einen **API-Schlüssel** um. Oder leg das **Modell für die Hintergrundarbeit** auf einen anderen Anbieter. Für das xAI-Abo gilt dieselbe Vorsicht. Siehe `server/claude_auth.py`.

---

## ✨ Was Naota kann

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Animated knowledge graph: notes and links appear one by one as the Second Brain grows from a handful of notes to more than a thousand">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Mit ihm reden
- **Sprache ohne Hände**: Du sprichst, Naota hört zu und antwortet laut (standardmäßig kostenlos mit Edge TTS, oder mit OpenAI und ElevenLabs).
- **Chat-Sitzungen**, die du speichern, wieder öffnen und im Volltext durchsuchen kannst. Lange Sitzungen werden zu Zusammenfassungen verdichtet, statt abgeschnitten zu werden.
- **Telegram, Slack, WhatsApp, Zalo, eine CLI und ein Web-Dashboard**: Alle sprechen mit demselben Naota ([Einrichtung von Slack und WhatsApp](../../en/29-slack-whatsapp.md)).
- **Jede Sprache**: Naota antwortet in der Sprache, in der du schreibst. Die Oberfläche gibt es auf Englisch und Vietnamesisch.

### 🧠 Sich alles merken
- **Second Brain**: ein Markdown-Vault (passt zu Obsidian) mit Langzeitgedächtnis, einem Wiki und Rohquellen (Sources).
- **Wissensgraph** deiner Notizen, verbunden über `[[wikilink]]`, auf einer hellen Fläche, die auch offline läuft.
- **Lernt selbst**: Nach jedem Gespräch zieht Naota Erinnerungen, Wiki-Wissen und Skills heraus. Jede Lernrunde ist ein git-Commit. Du kannst sie also **mit einem Tippen rückgängig machen**.
- **Sicherung auf GitHub**: Jedes Gehirn gleicht sich in beide Richtungen mit einem privaten Repo ab, gemeinsam für Laptop und VPS.

</td>
<td width="50%" valign="top">

### ⚙️ Es arbeitet, während du schläfst
- **Tasks (Kanban)**: Du beschreibst ein Ziel in einfachen Worten. Die KI schreibt die Vorgaben, wählt einen Bearbeiter und erledigt es im Hintergrund. Sie meldet sich nur, wenn etwas Ungewöhnliches passiert.
- **Schleifen und Erinnerungen**: Jobs im Hintergrund, in festen Abständen, zu einer Uhrzeit oder nach einem Cron-Ausdruck. Jeder Job prüft seine eigene Arbeit.
- **Agenten und Workflows**: Fach-Assistenten mit eigenem Gedächtnis. Du kannst sie zu Workflows mit mehreren Schritten und Prüfung verketten.
- **Chatbots**: Stell einen Agenten vor deine Kunden, mit einem eigenen Bot auf Telegram, Slack, WhatsApp, Lark oder Zalo. Dazu gibt es einen gemeinsamen Posteingang, in dem du jederzeit übernehmen kannst.

### 🔌 Alles anschließen
- **MCP-Verbindungsstore** mit mehreren Konten pro Dienst und drei Rechtestufen, die Naota **strikt durchsetzt**.
- **Skills und Plugins**: Leg einen Ordner hinein, und jede Engine bekommt neues Wissen (Skill) oder ein echtes Python-Werkzeug (Plugin).
- **Bilder erzeugen** mit dem ChatGPT-Abo, bei dem du schon angemeldet bist.
- **Verbrauch im Blick**: Tokens und Kosten pro Tag und pro Anbieter. Getrennt nach dem, was du getippt hast, und dem, was von selbst lief.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Animated Kanban board at night: tasks move from Queued to Running to Review to Done on their own, and a report lands on Telegram in the morning">
</p>


## 🏗️ Wie es funktioniert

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

- **Backend:** Python FastAPI in `server/`. Engines (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), Werkzeuge (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), Arbeit im Hintergrund (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), Sprache und Ländereinstellungen (`lang.py`, `lang_registry.py`, `localefmt.py`).
- **Frontend:** einfaches HTML/CSS/JS in `dashboard/`. Ohne Framework und ohne Build-Schritt. So bleibt es auch auf einem kleinen VPS leicht. Die Texte der Oberfläche liegen in `dashboard/i18n/`.
- **Second Brain:** liegt als Markdown-Vault in `brains/<brain name>/`.

---

## 🚀 Installation

> [!IMPORTANT]
> Naota betreibt ein KI-Gehirn mit **vollen Rechten** auf dem Rechner. Läuft es öffentlich (Docker, VPS, Hostinger), **verlangt Naota von sich aus eine Anmeldung**. Wer die App öffnet, sieht zuerst eine Seite zum Anlegen eines Kontos oder zum Anmelden. Ohne Passwort kann niemand sie bedienen.

<details open>
<summary><b>Weg 1: Hostinger Docker Manager (Domain + HTTPS, mit einem Klick)</b></summary>

> 🛒 **Noch kein VPS?** [Hier bekommst du einen Hostinger-VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Der Docker Manager ist schon eingebaut. Naota installierst du damit mit einem Klick. Ist der VPS bereit, mach mit den Schritten unten weiter.

Hostinger-VPS → **Docker Manager → Compose → URL** → die Hostinger-Datei einfügen und auf **Deploy** drücken:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

Im Feld **Environment** brauchst du nur drei Einträge: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`. Wahlweise kommt `NAOTA_AUTO_UPDATE` dazu. Steht es auf `true`, aktualisiert sich Naota jeden Tag selbst.

Trag `DOMAIN_NAME` ein, damit Traefik von Hostinger ein HTTPS-Zertifikat ausstellt:
- **Kostenloser Link** (ohne eigene Domain): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. Den Hostnamen findest du im hPanel unter VPS, zum Beispiel `naota.srv1234567.hstgr.cloud`.
- **Eigene Domain:** `DOMAIN_NAME=example.com`. Leg dann einen A-Eintrag an, der auf die IP des VPS zeigt.

Warte 1-3 Minuten auf das Zertifikat. Dann öffne `https://<DOMAIN_NAME>`. Auf dem VPS läuft kein Traefik (etwa bei einem reinen Ubuntu-26-Image)? Nimm denselben Link. Das mitgelieferte `naota-gateway` (Caddy) holt sich das Zertifikat dann selbst, sofern die Ports 80/443 frei sind.

**Drei Schritte, nur einmal nötig:**
1. **Das GHCR-Image auf Public stellen:** GitHub → Repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Das Admin-Konto anlegen:** Trag `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` ein (empfohlen). Oder öffne die App gleich nach dem Deploy und leg es selbst an. Solange es keinen Admin gibt, kann ihn der Erste anlegen, der den Link öffnet. Danach **schalte 2FA ein** ([Sicherheit und Konten](../../en/14-security-and-accounts.md)).
3. **Bei einem Gehirn anmelden**, auf der Seite **Models**.

Mehr Details und Hilfe bei Problemen: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Weg 2: Docker auf einem beliebigen VPS (ohne Klonen)</b></summary>

> 🛒 **Du brauchst einen VPS?** Auch auf einem [Hostinger-VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) klappt dieser Weg.

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Öffne `http://<vps-ip>:7777` und leg sofort Benutzername und Passwort für den Admin fest (mindestens 8 Zeichen). Du kannst `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` auch vorher in der Umgebung setzen. Schalte danach 2FA ein.

Zugriff von außen ohne Domain: `docker compose --profile tunnel up -d`. Danach zeigt `docker compose logs tunnel | grep trycloudflare` einen HTTPS-Link an.

</details>

<details>
<summary><b>Weg 3: Linux oder macOS, ohne Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Das Skript installiert Python, Node und die CLI-Gehirne. Es legt ein venv an und richtet einen Dienst ein, der beim Hochfahren startet. Am Ende zeigt es die Adresse an.

🍎 **macOS, wie eine App öffnen:** Doppelklick auf `NAOTA.app` (oder `Start NAOTA.command`). `./install.sh` sorgt dafür, dass Naota beim Anmelden startet und das Dashboard öffnet (abschalten: `./bin/naota-autostart.sh uninstall`). Mehr dazu: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Weg 4: Windows (eigener Rechner)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` erledigt alles in einem Durchgang: Python, venv und Bibliotheken, die vier Abo-Gehirne als CLI (`claude`, `codex`, `agy`, `grok`) und die `.env`. Es macht Port 7777 frei und startet den Server. Zum Schluss zeigt eine Tabelle, welche Gehirne bereit sind. Ohne `winget` installierst du vorher Python 3.12 von Hand (Haken bei "Add python.exe to PATH" setzen) und Node.js LTS. Dann starte das Skript noch einmal.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Wie eine App öffnen:** Nach dem ersten Start reicht ein Doppelklick auf **`NAOTA.bat`**. Der Server startet im Hintergrund. Das Dashboard öffnet sich in **einem eigenen Fenster** mit eigenem Eintrag in der Taskleiste. Das Installationsprogramm sorgt dafür, dass Naota beim Anmelden startet und das Dashboard öffnet (abschalten: `naota-autostart.bat uninstall` oder der Knopf in Settings).

</details>

<details>
<summary><b>Mehrere Naota-Instanzen auf einem VPS</b></summary>

Gehirne, Einstellungen und Konten bleiben bei jeder Instanz komplett getrennt. Nur drei Werte unterscheiden sich: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** Deploye `docker-compose.hostinger.yml` noch einmal als zweiten Stack und trag diese drei Felder ein.
- **VPS, den du selbst verwaltest:** Starte den gemeinsamen Proxy `docker-compose.proxy.yml` einmal für den ganzen Rechner. Dann bekommt jede Instanz einen eigenen Ordner mit `docker-compose.multi.yml`. Der Proxy findet neue Instanzen von selbst und holt ihnen SSL-Zertifikate.
- **Direkt installiert:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Die Anleitung Schritt für Schritt: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 Der erste Start

Öffnest du Naota, führt dich ein Einrichtungsassistent durch alles, in der Sprache deines Browsers:

1. **Admin-Konto**: Läuft Naota öffentlich, musst du es anlegen. So kommen Fremde nicht hinein.
2. **Gehirn wählen**: Melde dich einmal mit einem Abo an oder füge einen API-Schlüssel ein. Die Karte von Claude Code hat einen Schalter **"Runs on"** (läuft mit). Damit wählst du zwischen deinem angemeldeten Abo und einem Anthropic-API-Schlüssel.
3. **Modell wählen**: Wechselst du später den Anbieter, verlierst du keine Funktion (außer Shell-Befehlen, die nur die CLI-Engines haben).
4. **Verbindungen anschließen** (freiwillig): Öffne **Connections** (Verbindungen), wähl einen Dienst und füge einen Schlüssel ein oder scanne einen QR-Code. Ab dann berichtet Naota mit echten Zahlen aus diesem Dienst.

---

## 📖 Naota benutzen

Die linke Leiste ordnet die Seiten in **6 Gruppen** und zeigt alle auf einmal. Nur **Advanced** (Erweitert) ist eingeklappt. Klick auf den Namen, um es aufzuklappen. Zu jeder Seite gibt es eine Anleitung in [docs/en/](../../en/README.md).

| Gruppe | Enthaltene Seiten | Passende Anleitungen |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Chat and voice](../../en/02-chat-and-voice.md) · [Knowledge graph](../../en/03-knowledge-graph.md) · [Sessions](../../en/04-sessions.md) · [File manager](../../en/05-file-manager.md) · [Self-learning](../../en/22-self-learning.md) |
| **Capabilities** | Partners (Agenten und Workflows), Teams, Chatbot, Skills | [Agents and workflows](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [Customer conversations](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) |
| **Work** | Tasks | [Tasks (Kanban)](../../en/21-kanban-work.md) · [Recurring jobs and reminders](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Connections and business data](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) |
| **System** | Models, Settings, Account | [Models and engines](../../en/10-models-and-engines.md) · [Getting started](../../en/01-getting-started.md) · [Security and accounts](../../en/14-security-and-accounts.md) · [Usage and cost](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

Weitere Anleitungen (auf Englisch): [Second Brain: memory, Wiki and INGEST](../../en/13-second-brain.md) · [GitHub backup](../../en/18-github-backup.md) · [Tasks and Dataview in notes](../../en/19-tasks-and-dataview.md) · [Branding and custom domains](../../en/15-branding-and-domains.md) · [Troubleshooting](../../en/17-troubleshooting.md)

### Ideen zum Ausprobieren

- **Nach Zahlen fragen:** *"Wie läuft der Umsatz heute im Vergleich zu gestern?"* Naota fragt die passende Verbindung ab. Es antwortet mit echten Zahlen und gibt dir Vorschläge.
- **Wissen verarbeiten:** Leg eine Datei oder eine Notiz hinein. Naota fasst sie zusammen und zieht die wichtigen Erkenntnisse heraus. Es schreibt sie ins Wiki und schlägt Aufgaben vor.
- **Arbeit für den Hintergrund abgeben:** **Tasks** → **+ Assign goal** (Ziel vergeben) → *"Fass die Verkäufe dieser Woche zusammen, finde Ware, die sich schlecht verkauft, und schreib drei Texte, um sie anzuschieben"*. Die KI plant es, erledigt es und meldet sich mit dem Ergebnis.
- **Etwas planen:** *"Erinnere mich an jedem Werktag um 8:30, das Werbebudget zu prüfen"*, im Chat oder auf der Seite **Scheduled** (Geplant).
- **Die Stimme nutzen:** Drück auf das Mikrofon (oder schalte den Modus ohne Hände ein) und sprich. Naota antwortet laut.


## ⚙️ Einstellungen (`.env`)

Jede Zeile darf leer bleiben, Naota läuft trotzdem. Kopiere `env.example` → `.env` und trag ein, was du brauchst. Die ganze Liste mit einer Erklärung zu jeder Variable steht in [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Variable | Wofür sie da ist | Standardwert |
|---|---|---|
| `NAOTA_HOST` | Adresse, auf der der Server lauscht. `127.0.0.1` = nur dieser Rechner, `0.0.0.0` = öffentlich | `127.0.0.1` |
| `NAOTA_PORT` | Port | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` schaltet die Pflicht zur Anmeldung ein oder aus (Standard: an, wenn öffentlich erreichbar) | *(automatisch)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Legt den Admin schon beim Deploy an | - |
| `NAOTA_ALLOWED_HOSTS` | Weitere erlaubte Hostnamen (Schutz vor CSRF und DNS-Rebinding) | localhost + deine Domain |
| `NAOTA_STATE_DIR` | Ort für Einstellungen, Sitzungen und den Schlüssel zur Verschlüsselung | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Oberordner, in dem alle Gehirne liegen | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` schaltet deine eigenen Plugins ab (sie führen echtes Python im Server aus) | *(an)* |
| `TTS_VOICE` / `TTS_RATE` | Stimme und Tempo für Edge TTS | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Sicherheit

- **Auf einem öffentlichen Server ist eine Anmeldung Pflicht**, bevor irgendeine Funktion läuft. Denn das Gehirn hat volle Rechte auf dem Rechner.
- **2FA (TOTP)**, eine Bremse gegen zu viele Anmeldeversuche, Passwörter mit mindestens 8 Zeichen, `Secure`-Cookies unter HTTPS und Sitzungen, die nach 30 Tagen ablaufen.
- **Schutz vor CSRF und DNS-Rebinding**: Jede schreibende Anfrage von einer unbekannten Herkunft wird abgelehnt.
- **Geheimnisse werden verschlüsselt** in `settings.json` gespeichert (API-Schlüssel, OAuth-Tokens, Bot-Tokens). Dafür gibt es einen eigenen Schlüssel pro Rechner.
- **Deine eigenen Plugins werden standardmäßig geladen. Jedes bleibt aber aus, bis du es** in der App einschaltest. Mit `NAOTA_ENABLE_USER_PLUGINS=false` schaltest du alle ab.
- **Die Rechte der Verbindungen setzt der Hub durch**, nicht das Modell. Mit einem Konto, das nur lesen darf, kann nichts gesendet, bezahlt oder veröffentlicht werden.

Du hast eine Sicherheitslücke gefunden? Dann folge bitte [SECURITY.md](../../../SECURITY.md) und eröffne kein öffentliches Issue.

---

## 🔄 Updates einspielen

In der App: **Settings → Updates → Update now**. Dabei siehst du einen Fortschrittsbalken. Läuft die neue Version nicht, gibt es einen Knopf zum Zurückgehen. Auf einem VPS: `cd naota && ./update.sh`. Das lädt das neue Image und startet neu. Deine Daten in den Volumes bleiben erhalten.

---

## 🩺 Hilfe bei Problemen

| Was passiert | Was du tun kannst |
|---|---|
| Die Seite Models sagt, eine CLI fehle, obwohl sie installiert ist | **Starte Naota neu**: Der laufende Prozess hat noch den PATH von seinem Start. |
| Port 7777 ist belegt und die neue Version startet nicht | Beende zuerst den alten Prozess (`stop-naota.bat` oder die PID beenden). Dann starte neu. |
| Hostinger kann das Image nicht laden | Stell das GHCR-Paket auf **Public** und warte, bis der Build der GitHub Action fertig ist. |
| Ein Gehirn sagt, es sei nicht angemeldet | **Models** → Karte dieses Anbieters → anmelden. |

Mehr dazu in [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

---

## 📂 Aufbau des Repos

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

## 🌍 Sprachen

| Was | Sprachen im Moment |
|---|---|
| **Antworten von Naota** | Jede Sprache: Es antwortet in der Sprache, in der du schreibst, oder in einer, die du in Settings festlegst |
| **Dashboard und Meldungen des Servers** | 🇬🇧 English · 🇻🇳 Tiếng Việt, pro Gerät: Jeder Browser hat seine eigene Sprache, bis du eine auswählst |
| **Verbindungsstore, Plugins, Startdateien eines neuen Gehirns** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README und Seite für den Schnellstart** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Vollständige Doku** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Eine neue Sprache ist eine Änderung an Daten, nicht am Code. Du brauchst einen Eintrag in `server/lang_registry.py` und eine Datei `dashboard/i18n/<code>.json`. Wenn du magst, noch `system/mcp-catalog.<code>.json`. Was noch nicht übersetzt ist, erscheint auf Englisch. Möchtest du helfen, lies [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

---

## 🤝 Mitmachen

Fehlerberichte, Ideen, Übersetzungen und Pull Requests freuen uns sehr, auf Englisch oder Vietnamesisch.

| Startpunkt | Was dort steht |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Einrichten, Tests ausführen (`python tests/run.py`), Regeln für den Code |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Wie die Teile zusammenspielen, und eine Karte der Server-Module |
| [Issue templates](https://github.com/vuongtex/naota/issues/new/choose) | Fehlerbericht, Wunsch nach einer Funktion, Angebot für eine Übersetzung |

Halte dich bitte an den [Code of Conduct](../../../CODE_OF_CONDUCT.md). Sicherheitsprobleme meldest du nicht öffentlich, sondern so, wie es in [SECURITY.md](../../../SECURITY.md) steht.

Hilft dir Naota? Dann gib dem Repo einen ⭐. So finden es auch andere.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Danksagung

- **Gehirne:** [Claude Code](https://claude.com/claude-code) und das [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (beides von Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), dazu die APIs von [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) und [Ollama](https://ollama.com).
- **Standard für Werkzeuge:** [Model Context Protocol](https://modelcontextprotocol.io). Der ganze Verbindungsstore von Naota baut darauf auf.
- Die Ideen hinter dem Second Brain und dem digitalen Bullet Journal.

## 📄 Lizenz

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Alle Rechte vorbehalten. Mitglieder der NAOTA-Community dürfen NAOTA kostenlos herunterladen, installieren und nutzen. Siehe [LICENSE](../../../LICENSE).


<div align="center">
<br>
Gemacht mit ☕ in Vietnam von <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
