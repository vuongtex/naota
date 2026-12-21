<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA-Logo">

# NAOTA

### Dein KI-Agent zum Selbsthosten: mit einem Gehirn zum Austauschen und einem Second Brain, das täglich klüger wird.

Betreibe ihn auf deinem Laptop oder einem kleinen VPS. Sprich einfach mit ihm. Hänge Claude, ChatGPT, Grok, Gemini oder einen der 15 Anbieter an, verliere beim Wechsel kein einziges Tool, und lass ihn weiterarbeiten, während du schläfst.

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

[Schnellstart](#-schnellstart) · [Warum Naota](#-warum-naota) · [Gehirne](#-15-gehirne-ein-werkzeugkasten) · [Funktionen](#-funktionen) · [Installation](#-installation) · [Dokumentation](../../en/README.md)


</div>

> 🌍 Diese Seite wurde automatisch aus der englischen README übersetzt. Naota selbst antwortet in der Sprache, in der du schreibst; die Oberfläche gibt es bisher auf Englisch und Vietnamesisch. Die ausführliche Dokumentation liegt auf Englisch vor ([docs/en](../../en/README.md)). Verbesserungen nehmen wir gern an ([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ Schnellstart

**Am bequemsten: Lass deine eigene KI die Installation übernehmen.** Gib Claude Code oder Codex auf deinem Rechner den Link zu diesem Repository und sag *„Installier mir NAOTA“*. Mehr als ein einziger Befehl ist dafür nicht nötig:

| Rechner | Ein Befehl richtet alles ein |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Anschließend rufst du **http://localhost:7777** auf. Das Installationsprogramm bringt Python, die vier CLI-Gehirne für Abos (`claude`, `codex`, `agy`, `grok`) und eine `.env` mit und startet danach den Server. Angemeldet wird jedes Gehirn **auf der Seite Models im Dashboard**, Befehle musst du dafür nicht mehr eintippen.

> [!NOTE]
> Hast du eine weitere CLI installiert, **als Naota schon lief**? Dann **starte Naota neu.** Ein laufender Prozess arbeitet mit dem PATH aus dem Moment seines Starts weiter und findet eine später installierte CLI deshalb nicht.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Animiertes Terminal: Der Installer in einer Zeile richtet Python, die vier CLI-Gehirne für Abos und eine .env ein und meldet anschließend, dass Naota unter http://localhost:7777 erreichbar ist">
</p>

---

## 🤔 Warum Naota?

NAOTA ist **kein** Chatbot, sondern eine **agentische KI zum Selbsthosten** auf deinem eigenen Rechner oder VPS. Sie liest und schreibt Dateien, nutzt Tools über MCP, führt Skills aus, schiebt Arbeit in eine Hintergrund-Warteschlange und plant ihre eigenen Termine. Bedient wird das Ganze über ein **Dashboard mit Sprachsteuerung**, hinter dem ein **Second Brain** (Gedächtnis + Wiki) steht, das mit der Zeit immer mehr Wissen sammelt.

### Die Abhängigkeit, über die keiner spricht

Nimm irgendeine KI-App und arbeite ein Jahr lang täglich damit. Schau dann nach, was sich darin angehäuft hat:

- **Hunderte Unterhaltungen** mit Entscheidungen und Zusammenhängen, die du dir Schritt für Schritt erarbeitet hast.
- **Ein Gedächtnis** darüber, wer du bist, wie du arbeitest und was deine Firma verkauft.
- **Eigene Anweisungen, Assistenten und Projekte**: Wissen, in dessen Feinschliff du Stunden gesteckt hast.
- **Automatisierungen und Agents**, die ausschließlich auf dieser einen Plattform laufen.

Das alles liegt auf den Servern des Anbieters und in dessen eigenem Format. Irgendwann kommt woanders ein besseres Modell heraus. Testen kannst du es, aber deine Arbeit wandert nicht mit: Die neue App kennt dich nicht, deine Anweisungen funktionieren dort nicht, und dein Verlauf bleibt, wo er ist. Wenn es überhaupt einen Export gibt, ist das meist ein Stapel Chatprotokolle und kein Gedächtnis, das ein anderes Tool nutzen könnte.

Also bleibst du. Nicht, weil das alte Modell noch vorne liegt, sondern weil du bei einem Wechsel wieder bei null stehst. Und wenn der Anbieter die Preise anhebt, die Limits enger zieht, ein Modell abschaltet oder dein Konto sperrt, hast du keine Alternative.

### Naota macht es andersherum: Das Modell mietest du, das Brain gehört dir

Bei Naota ist das Modell ein austauschbares Teil. Was du aufbaust, bleibt bei dir, und zwar als Dateien, die du selbst öffnen kannst:

| Was du aufbaust | Wo es gespeichert ist | Format |
|---|---|---|
| **Unterhaltungen** | `conversations.db` auf deinem eigenen Rechner oder VPS, ein gemeinsamer Speicher für jedes Gehirn, das geantwortet hat | SQLite, im Volltext durchsuchbar |
| **Gedächtnis über dich** | `memory/` in deinem Brain: `MEMORY.md` und eine Datei je Fakt | Markdown |
| **Wissen** | die Ordner Wiki und Sources in deinem Brain | Markdown, kompatibel mit Obsidian |
| **Skills** | `skills/<name>/SKILL.md` | Markdown |
| **Agents und Workflows** | `agents/*.md`, `workflows/*.md` | Markdown mit Front Matter |
| **Loops und Erinnerungen** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Was du davon hast:

- **Ein neues Modell ist da? Stell auf der Seite Models um und arbeite einfach weiter.** Es greift auf dasselbe Gedächtnis zu, nutzt dieselben Skills, Agents und Workflows und erreicht über den MCP Hub dieselben Verbindungen. Du musst nichts umziehen und nichts neu bauen.
- **Mehrere Gehirne parallel.** Ein starkes Modell fürs Gespräch, ein günstiges für die Hintergrundarbeit, ein lokales Ollama-Modell für private Notizen, und alle greifen auf dasselbe Brain zu.
- **Auch ohne Naota lesbar.** Dein Brain ist ein Ordner mit Markdown-Dateien, den du in Obsidian oder jedem Editor öffnen kannst. Gäbe es Naota morgen nicht mehr, hättest du dein Wissen trotzdem noch, als ganz normalen Text.
- **Mit Versionsverlauf und mitnehmbar.** Jeder Lerndurchlauf ist ein Git-Commit, den du mit einem Tipp zurücknimmst, und das komplette Brain kann sich mit deinem eigenen privaten GitHub-Repository abgleichen, sodass Laptop und VPS denselben Stand haben.
- **Deine Daten bleiben auf deiner Hardware.** Eine Naota-Cloud dazwischen gibt es nicht. Jede Anfrage geht ausschließlich an den Modellanbieter, den du dafür ausgesucht hast, und mit einem lokalen Ollama-Modell verlässt sie deinen Rechner überhaupt nicht.

### Naota im Vergleich zu einem normalen Chatbot

| | Ein normaler Chatbot | **NAOTA** |
|---|---|---|
| **Gehirn** | Fest an ein Modell gebunden, pro Nachricht ein API-Aufruf ohne Zustand | **Austauschbar**: 15 Anbieter, jeder mit sämtlichen Tools, MCP, Skills und Sitzungen, dazu Modelle, die per Ollama auf deinem eigenen Rechner laufen |
| **Gedächtnis** | Vergisst nach jeder Sitzung alles wieder | **Ein lebendiges Second Brain**, das dich kennt und mit jeder Unterhaltung dichter wird |
| **Daten** | Ausgedacht oder gar nicht vorhanden | **Echte Zahlen** aus den Verbindungen, die du anschließt (Verkauf, Werbung, Kalender, E-Mail, Messenger) |
| **Arbeit** | Antwortet und wartet dann ab | **Loops im Hintergrund, Erinnerungen und eine von der KI geführte Aufgabenliste**, die dir berichten |
| **Oberfläche** | Ein Eingabefeld für den Chat | Dashboard + Wissensgraph + **Sprachbedienung ohne Hände** + Telegram, Slack, WhatsApp, Zalo + eine CLI |
| **Deine Arbeit** | Liegt auf den Servern des Anbieters, im Format des Anbieters | **Normale Dateien auf deinem Rechner**: Verlauf, Gedächtnis, Skills, Agents und Workflows funktionieren mit jedem neuen Modell weiter |
| **Betrieb** | In der Cloud eines Fremden | **Selbst gehostet**: [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) per Klick, Docker oder ein beliebiger VPS |

> 💡 **Der Grundgedanke: Die Fähigkeiten gehören zu Naota, nicht zum Modell.** Jedes Gehirn erhält über eine gemeinsame Verbindungszentrale (den MCP Hub) exakt denselben Werkzeugkasten. Wenn du von Claude auf Gemini wechselst, verlierst du nur den Shell-Zugang, den ausschließlich die CLI-Engines mitbringen.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Animiertes Diagramm: Eine Chatnachricht kommt bei Naota an, das sich das kleinste passende Werkzeug für die Aufgabe aussucht, von der direkten Antwort über eine Aufgabe in der Warteschlange bis zu einem neuen Agent, Workflow, einer Erinnerung oder einem Loop">
</p>

---

## 🧠 15 Gehirne, ein Werkzeugkasten

Das Gehirn wählst du auf der Seite **Models** aus und kannst es jederzeit wechseln. Aktuell unterstützt Naota **15 Anbieter**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Animiertes Diagramm: In der Mitte der Naota-Kern mit seinem Werkzeugkasten (MCP Hub, Skills, Second Brain, Aufgaben, Zeitpläne, Plugins), während die Gehirne nacheinander andocken und jedes Tool weiter leuchtet">
</p>

| Gehirn | Bezahlung | Shell, Web, Sub-Agents |
|---|---|---|
| **Claude Code** | Dein Claude-Abo oder ein Anthropic-API-Schlüssel | ✅ |
| **ChatGPT** (über Codex) | Dein ChatGPT-Abo | ✅ |
| **Grok Build** | Dein Abo für SuperGrok oder X Premium+ | ✅ |
| **Antigravity CLI** | Dein Google-Abo (gleiche Modellauswahl wie in der Antigravity IDE, Claude eingeschlossen) | Shell ✅ |
| **OpenRouter** | API-Schlüssel (Hunderte Modelle mit nur einem Schlüssel) | über Naota-Tools |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API-Schlüssel | über Naota-Tools |
| **Ollama Cloud** · **Ollama auf diesem Rechner** | API-Schlüssel oder gratis auf eigener Hardware | über Naota-Tools |
| **Jeder Endpunkt, der zu OpenAI oder Anthropic kompatibel ist** | Was der jeweilige Endpunkt oder Wiederverkäufer verlangt | über Naota-Tools |
| **Muse** (Meta, über Muse Gateway) | Deine Muse-Konten, verbunden über ein eingefügtes Cookie (inoffiziell) | über Naota-Tools |

Jedes Gehirn kann deine angebundenen MCP-Server nutzen, im Brain lesen und schreiben, Skills ausführen, Kanban-Aufgaben einreihen und Agents, Workflows, Loops und Erinnerungen erstellen. Die CLI-Engines können darüber hinaus **Shell-Befehle ausführen**, **im Web suchen und Seiten abrufen** sowie **parallele Sub-Agents starten**.

> [!WARNING]
> **Bevor du ein Abo für Hintergrundarbeit einsetzt.** Anthropic sieht Claude Pro/Max für die **übliche private Nutzung** von Claude Code vor. Dauerbetrieb im Hintergrund (Loops, Erinnerungen, Kanban-Jobs, Chatbots), der Einsatz auf einem VPS oder ein Konto, das sich mehrere Personen teilen, gehören nicht dazu. Damit besteht das Risiko, dass das Konto **gesperrt wird**, auch wenn bei Naota bisher kein solcher Fall bekannt ist. Sollte es dich treffen, gib dem Entwickler bitte über [Issues](https://github.com/vuongtex/naota/issues/new/choose) Bescheid. Naota liest dein Anmeldetoken nie aus, sondern startet das echte `claude`-Programm, doch das macht eine Nutzung rund um die Uhr im Hintergrund nicht erlaubt. Wenn du auf Nummer sicher gehen willst, stell Claude Code auf der Seite Models auf einen **API-Schlüssel** um oder lass das **Modell für Hintergrundarbeit** über einen anderen Anbieter laufen. Für das xAI-Abo gilt dieselbe Vorsicht. Siehe `server/claude_auth.py`.

---

## ✨ Funktionen

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Animierter Wissensgraph: Nach und nach tauchen Notizen und Verknüpfungen auf, während das Second Brain von wenigen Notizen auf mehr als tausend anwächst">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Mit Naota sprechen
- **Sprachbedienung ohne Hände**: Du redest, Naota hört zu und antwortet hörbar (standardmäßig gratis über Edge TTS, alternativ mit OpenAI oder ElevenLabs).
- **Chatsitzungen**, die du speichern, wieder aufrufen und im Volltext durchsuchen kannst. Lange Sitzungen werden zu Zusammenfassungen verdichtet, statt einfach abzubrechen.
- **Telegram, Slack, WhatsApp, Zalo, eine CLI und ein Web-Dashboard**, die alle mit demselben Naota verbunden sind ([Slack und WhatsApp einrichten](../../en/29-slack-whatsapp.md)).
- **Jede Sprache**: Naota antwortet in der Sprache, in der du schreibst. Die Oberfläche gibt es auf Englisch und Vietnamesisch.

### 🧠 Nichts vergessen
- **Second Brain**: ein Markdown-Vault (kompatibel mit Obsidian) mit Langzeitgedächtnis, einem Wiki und unbearbeiteten Quellen (Sources).
- **Wissensgraph** deiner Notizen, verknüpft über `[[wikilink]]`, auf einer hellen Fläche, die auch ohne Internet funktioniert.
- **Selbstlernen**: Nach jeder Unterhaltung zieht Naota Erinnerungen, Wiki-Wissen und Skills heraus. Jeder Lerndurchlauf ist ein Git-Commit und lässt sich deshalb **mit einem Tipp rückgängig machen**.
- **Sicherung auf GitHub**: Jedes Brain gleicht sich in beide Richtungen mit einem privaten Repository ab, sodass Laptop und VPS denselben Stand teilen.

</td>
<td width="50%" valign="top">

### ⚙️ Arbeiten, während du schläfst
- **Aufgaben (Kanban)**: Beschreib ein Ziel in deinen eigenen Worten. Die KI formuliert die Spezifikation, sucht einen Bearbeiter aus, erledigt die Aufgabe im Hintergrund und meldet sich nur, wenn etwas aus dem Rahmen fällt.
- **Loops und Erinnerungen**: Hintergrundjobs im Intervall, zu einer festen Uhrzeit oder per Cron-Ausdruck, die ihre Ergebnisse jeweils selbst prüfen.
- **Agents und Workflows**: Fachassistenten mit eigenem Gedächtnis, die sich zu mehrstufigen Workflows mit Prüfschritten verketten lassen.
- **Chatbots**: Setz einen Agent mit eigenem Bot auf Telegram, Slack, WhatsApp, Lark oder Zalo vor deine Kundschaft, samt gemeinsamem Posteingang, in dem du jederzeit selbst übernehmen kannst.

### 🔌 Alles verbinden
- **MCP-Verbindungsstore** mit mehreren Konten je Dienst und drei Berechtigungsstufen, die Naota **verbindlich durchsetzt**.
- **Skills und Plugins**: Ein Ordner genügt, um Wissen (Skill) oder ein natives Python-Tool (Plugin) für alle Engines hinzuzufügen.
- **Bilder erzeugen** über das ChatGPT-Abo, mit dem du ohnehin angemeldet bist.
- **Verbrauchsübersicht**: Tokens und Kosten je Tag und Anbieter, getrennt danach, was du eingegeben hast und was selbstständig lief.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Animiertes Kanban-Board in der Nacht: Aufgaben rutschen ganz von allein von Queued über Running und Review nach Done, und am Morgen kommt ein Bericht in Telegram an">
</p>


## 🏗️ So funktioniert es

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

- **Backend:** Python FastAPI in `server/`: Engines (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), Tools (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), Hintergrundarbeit (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), Sprache und Regionalformate (`lang.py`, `lang_registry.py`, `localefmt.py`).
- **Frontend:** schlichtes HTML/CSS/JS in `dashboard/`. Ohne Framework und ohne Build-Schritt, damit es auch auf einem kleinen VPS schlank bleibt. Die Texte der Oberfläche stehen in `dashboard/i18n/`.
- **Second Brain:** ein Markdown-Vault unter `brains/<brain name>/`.

---

## 🚀 Installation

> [!IMPORTANT]
> Naota betreibt ein KI-Gehirn mit **uneingeschränkten Rechten** auf dem Rechner. Ist es öffentlich erreichbar (Docker, VPS, Hostinger), **verlangt Naota von sich aus eine Anmeldung**: Beim Aufrufen der App erscheint zuerst ein Bildschirm zum Anlegen eines Kontos oder zum Einloggen, und ohne Passwort kann niemand etwas steuern.

<details open>
<summary><b>Option 1: Hostinger Docker Manager (Domain + HTTPS, per Klick)</b></summary>

> 🛒 **Du hast noch keinen VPS?** [Einen Hostinger VPS bekommst du hier](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Der Docker Manager ist schon dabei, sodass sich Naota per Klick installieren lässt. Sobald der Server bereitsteht, geht es mit den Schritten unten weiter.

Hostinger VPS → **Docker Manager → Compose → URL** → die Hostinger-Datei einfügen und **Deploy** drücken:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

Im Feld **Environment** brauchst du nur drei Angaben: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`, dazu auf Wunsch `NAOTA_AUTO_UPDATE` (mit `true` hält sich Naota täglich selbst aktuell).

Trag `DOMAIN_NAME` ein, damit das Traefik von Hostinger ein HTTPS-Zertifikat ausstellt:
- **Kostenlose Adresse** (ohne gekaufte Domain): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud` (den Hostnamen findest du in hPanel → VPS, etwa `naota.srv1234567.hstgr.cloud`).
- **Eigene Domain:** `DOMAIN_NAME=example.com` und einen A-Eintrag auf die IP-Adresse des VPS setzen.

Gib dem Zertifikat 1-3 Minuten Zeit und öffne dann `https://<DOMAIN_NAME>`. Läuft auf dem VPS kein Traefik (etwa bei einem schlichten Ubuntu-26-Image)? Nimm einfach denselben Link: Das mitgelieferte `naota-gateway` (Caddy) holt sich das Zertifikat selbst, solange die Ports 80/443 frei sind.

**Drei Schritte, die nur einmal nötig sind:**
1. **Das GHCR-Image auf öffentlich stellen:** GitHub → Repository → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Das Admin-Konto anlegen:** `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` ausfüllen (empfohlen) oder die App gleich nach dem Deployment öffnen und das Konto selbst einrichten. Solange es noch keinen Admin gibt, darf ihn anlegen, wer den Link zuerst aufruft. Schalte danach **2FA ein** ([Sicherheit und Konten](../../en/14-security-and-accounts.md)).
3. **Bei einem Gehirn anmelden**, und zwar auf der Seite **Models**.

Einzelheiten und Hilfe bei Problemen: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Option 2: Docker auf einem beliebigen VPS (ohne Klonen)</b></summary>

> 🛒 **Auf der Suche nach einem VPS?** Auch diese Variante läuft auf einem [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Ruf `http://<vps-ip>:7777` auf und vergib gleich Benutzername und Passwort für den Admin (mindestens 8 Zeichen), oder hinterlege `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` vorher in der Umgebung. Schalte danach 2FA ein.

Zugriff von außen ohne Domain: `docker compose --profile tunnel up -d`, danach zeigt `docker compose logs tunnel | grep trycloudflare` eine HTTPS-Adresse an.

</details>

<details>
<summary><b>Option 3: Linux oder macOS, ohne Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Das Skript installiert Python, Node und die CLI-Gehirne, erstellt ein venv, richtet einen Dienst ein, der beim Hochfahren startet, und zeigt am Ende die Adresse an.

🍎 **macOS, wie eine App starten:** Doppelklick auf `NAOTA.app` (oder `Start NAOTA.command`). `./install.sh` sorgt dafür, dass Naota beim Anmelden startet und das Dashboard öffnet (abschalten: `./bin/naota-autostart.sh uninstall`). Mehr dazu: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Option 4: Windows (privater Rechner)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` erledigt alles in einem Rutsch: Python, venv und Bibliotheken, die vier CLI-Gehirne für Abos (`claude`, `codex`, `agy`, `grok`), die `.env`, das Freimachen von Port 7777 und den Serverstart. Zum Schluss siehst du eine Tabelle, welche Gehirne startklar sind. Fehlt `winget`, installiere vorher Python 3.12 (Haken bei "Add python.exe to PATH" setzen) und Node.js LTS von Hand und starte das Skript dann noch einmal.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Wie eine App starten:** Nach dem ersten Durchlauf genügt ein Doppelklick auf **`NAOTA.bat`**. Der Server läuft dann im Hintergrund, und das Dashboard öffnet sich in **einem eigenen Fenster** mit eigenem Symbol in der Taskleiste. Das Installationsprogramm richtet ein, dass Naota beim Anmelden startet und das Dashboard öffnet (abschalten: `naota-autostart.bat uninstall` oder über den Schalter in Settings).

</details>

<details>
<summary><b>Mehrere Naota-Instanzen auf einem VPS</b></summary>

Brains, Einstellungen und Konten sind pro Instanz komplett voneinander getrennt. Unterschiedlich sind nur drei Werte: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** `docker-compose.hostinger.yml` noch einmal als zweiten Stack bereitstellen und diese drei Felder ausfüllen.
- **Eigener VPS:** Den gemeinsamen Proxy `docker-compose.proxy.yml` einmal für den gesamten Rechner starten und danach jeder Instanz mit `docker-compose.multi.yml` einen eigenen Ordner geben. Der Proxy findet neue Instanzen selbst und besorgt sich die SSL-Zertifikate automatisch.
- **Direkt installiert:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Die einzelnen Schritte: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 Der erste Start

Sobald du Naota öffnest, führt dich ein Einrichtungsassistent in der Sprache deines Browsers durch alles Nötige:

1. **Admin-Konto**: bei öffentlichem Betrieb vorgeschrieben, damit Fremde keinen Zugriff bekommen.
2. **Gehirn auswählen**: einmal mit einem Abo anmelden oder einen API-Schlüssel einfügen. Auf der Karte von Claude Code gibt es einen Schalter **"Runs on"**, mit dem du zwischen deinem angemeldeten Abo und einem Anthropic-API-Schlüssel umschaltest.
3. **Modell auswählen**: Wechselst du später den Anbieter, gehen keine Funktionen verloren (bis auf Shell-Befehle, die nur die CLI-Engines beherrschen).
4. **Verbindungen anlegen** (optional): **Connections** öffnen, einen Dienst wählen und einen Schlüssel einfügen oder einen QR-Code scannen. Danach berichtet Naota mit den echten Zahlen aus diesem Dienst.

---

## 📖 Naota im Alltag

Die linke Leiste ordnet die Seiten in **6 Gruppen** und zeigt alle auf einmal; eingeklappt ist nur **Advanced**, ein Klick auf den Namen klappt es auf. Zu jeder Seite gibt es eine Anleitung in [docs/en/](../../en/README.md).

| Gruppe | Seiten | Anleitungen |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Chat und Sprache](../../en/02-chat-and-voice.md) · [Wissensgraph](../../en/03-knowledge-graph.md) · [Sitzungen](../../en/04-sessions.md) · [Dateiverwaltung](../../en/05-file-manager.md) · [Selbstlernen](../../en/22-self-learning.md) |
| **Capabilities** | Partners (Agents und Workflows), Teams, Chatbot, Skills | [Agents und Workflows](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [Gespräche mit Kunden](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) |
| **Work** | Tasks | [Aufgaben (Kanban)](../../en/21-kanban-work.md) · [Wiederkehrende Jobs und Erinnerungen](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Verbindungen und Geschäftsdaten](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) |
| **System** | Models, Settings, Account | [Modelle und Engines](../../en/10-models-and-engines.md) · [Erste Schritte](../../en/01-getting-started.md) · [Sicherheit und Konten](../../en/14-security-and-accounts.md) · [Verbrauch und Kosten](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

Außerdem: [Second Brain: Gedächtnis, Wiki und INGEST](../../en/13-second-brain.md) · [Sicherung auf GitHub](../../en/18-github-backup.md) · [Aufgaben und Dataview in Notizen](../../en/19-tasks-and-dataview.md) · [Eigenes Branding und eigene Domains](../../en/15-branding-and-domains.md) · [Fehlerbehebung](../../en/17-troubleshooting.md)

### Ein paar Ideen zum Ausprobieren

- **Nach Zahlen fragen:** *„Wie steht der Umsatz heute gegenüber gestern da?“* Naota nutzt die passende Verbindung und antwortet mit echten Werten und Vorschlägen.
- **Wissen verarbeiten lassen:** Leg eine Datei oder Notiz ab. Naota fasst sie zusammen, holt die wichtigen Erkenntnisse heraus, trägt sie ins Wiki ein und schlägt Aufgaben vor.
- **Arbeit in den Hintergrund geben:** **Tasks** → **+ Assign goal** → *„Fass die Verkäufe dieser Woche zusammen, such die Ladenhüter heraus und schreib drei Captions, die sie anschieben“*. Die KI plant die Aufgabe, erledigt sie und berichtet dir.
- **Etwas einplanen:** *„Erinnere mich an jedem Werktag um 8:30, das Werbebudget zu prüfen“*, im Chat oder auf der Seite **Scheduled**.
- **Die Stimme benutzen:** Tipp auf das Mikrofon (oder schalte die Freisprechfunktion ein), sprich los, und Naota antwortet hörbar.


## ⚙️ Konfiguration (`.env`)

Jede Zeile darf leer bleiben, Naota startet trotzdem. Kopier `env.example` → `.env` und trag ein, was du brauchst. Alle Variablen samt Erklärung findest du in [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Variable | Bedeutung | Standardwert |
|---|---|---|
| `NAOTA_HOST` | Adresse, auf der der Server lauscht. `127.0.0.1` = nur dieser Rechner, `0.0.0.0` = öffentlich | `127.0.0.1` |
| `NAOTA_PORT` | Port | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` schaltet die Anmeldepflicht fest ein oder aus (Standard: ein, sobald öffentlich gebunden) | *(automatisch)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Legt den Admin schon beim Deployment an | - |
| `NAOTA_ALLOWED_HOSTS` | Weitere erlaubte Hostnamen (Schutz gegen CSRF und DNS-Rebinding) | localhost + deine Domain |
| `NAOTA_STATE_DIR` | Speicherort für Einstellungen, Sitzungen und den Verschlüsselungsschlüssel | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Oberordner, in dem alle Brains liegen | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` deaktiviert deine eigenen Plugins (sie führen echten Python-Code im Server aus) | *(ein)* |
| `TTS_VOICE` / `TTS_RATE` | Stimme und Sprechtempo für Edge TTS | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Sicherheit

- **Anmeldung ist Voraussetzung** auf einem öffentlichen Server, bevor überhaupt eine Funktion nutzbar ist, weil das Gehirn uneingeschränkte Rechte auf dem Rechner hat.
- **2FA (TOTP)**, gebremste Anmeldeversuche, Passwörter mit mindestens 8 Zeichen, `Secure`-Cookies bei HTTPS und Sitzungen, die nach 30 Tagen auslaufen.
- **Schutz gegen CSRF und DNS-Rebinding**: Schreibende Anfragen von unbekannter Herkunft werden abgewiesen.
- **Geheimnisse liegen verschlüsselt** in `settings.json` (API-Schlüssel, OAuth-Tokens, Bot-Tokens), mit einem eigenen Schlüssel pro Rechner.
- **Eigene Plugins werden standardmäßig geladen, bleiben aber einzeln ausgeschaltet, bis du sie** in der App aktivierst; mit `NAOTA_ENABLE_USER_PLUGINS=false` deaktivierst du alle auf einmal.
- **Berechtigungen für Verbindungen setzt der Hub durch**, nicht das Modell: Ein Konto, das nur lesen darf, kann weder senden noch bezahlen noch veröffentlichen.

Du hast eine Sicherheitslücke entdeckt? Dann geh bitte nach [SECURITY.md](../../../SECURITY.md) vor, statt ein öffentliches Issue anzulegen.

---

## 🔄 Aktualisieren

In der App: **Settings → Updates → Update now**, mit Fortschrittsanzeige und einer Schaltfläche zum Zurückrollen, falls der neue Build Probleme macht. Auf einem VPS: `cd naota && ./update.sh` (holt das neue Image und startet neu; deine Daten in den Volumes bleiben unangetastet).

---

## 🩺 Fehlerbehebung

| Problem | Lösung |
|---|---|
| Die Seite Models behauptet, eine CLI fehle, obwohl sie installiert ist | **Starte Naota neu**: Der laufende Prozess hat noch den PATH von seinem Startzeitpunkt. |
| Port 7777 ist besetzt und der neue Build startet nicht | Beende zuerst den alten Prozess (`stop-naota.bat` oder die PID beenden) und starte dann neu. |
| Hostinger kann das Image nicht herunterladen | Stell das GHCR-Paket auf **Public** und warte, bis die GitHub Action den Build abgeschlossen hat. |
| Ein Gehirn meldet, es sei nicht angemeldet | **Models** → Karte dieses Anbieters → anmelden. |

Weiteres in [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

---

## 📂 Aufbau des Repositorys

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

| Bereich | Aktuelle Sprachen |
|---|---|
| **Antworten von Naota** | Jede Sprache: Naota antwortet in der Sprache, in der du schreibst, oder in der, die du in Settings festlegst |
| **Dashboard und Servermeldungen** | 🇬🇧 English · 🇻🇳 Tiếng Việt, je Gerät: Jeder Browser behält seine eigene Sprache, bis du eine auswählst |
| **Verbindungsstore, Plugins, Startdateien eines neuen Brains** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README und Schnellstart** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Vollständige Dokumentation** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Eine neue Sprache erfordert nur neue Daten, keinen neuen Code: einen Eintrag in `server/lang_registry.py` und eine Datei `dashboard/i18n/<code>.json`, auf Wunsch zusätzlich `system/mcp-catalog.<code>.json`. Was noch nicht übersetzt ist, erscheint auf Englisch. Wenn du mithelfen willst, schau in [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

---

## 🤝 Mitmachen

Fehlermeldungen, Ideen, Übersetzungen und Pull Requests sind jederzeit willkommen, auf Englisch oder Vietnamesisch.

| Einstieg | Was du dort findest |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Einrichtung, Tests ausführen (`python tests/run.py`), Konventionen für den Code |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Wie die Bausteine zusammenspielen, plus eine Übersicht der Servermodule |
| [Vorlagen für Issues](https://github.com/vuongtex/naota/issues/new/choose) | Fehlermeldung, Wunsch nach einer Funktion, Angebot zum Übersetzen |

Halte dich bitte an den [Code of Conduct](../../../CODE_OF_CONDUCT.md) und melde Sicherheitsprobleme vertraulich, so wie in [SECURITY.md](../../../SECURITY.md) beschrieben.

Wenn dir Naota weiterhilft, sorgt ein ⭐ für das Repository dafür, dass andere es leichter finden.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Dank

- **Gehirne:** [Claude Code](https://claude.com/claude-code) und das [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google) sowie die APIs von [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) und [Ollama](https://ollama.com).
- **Standard für Tools:** [Model Context Protocol](https://modelcontextprotocol.io). Der komplette Verbindungsstore von Naota baut darauf auf.
- Die Ideen hinter dem Second Brain und dem digitalen Bullet Journal.

## 📄 Lizenz

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Alle Rechte vorbehalten. Mitglieder der NAOTA-Community dürfen NAOTA kostenlos herunterladen, installieren und verwenden. Siehe [LICENSE](../../../LICENSE).


<div align="center">
<br>
Mit ☕ in Vietnam gemacht von <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
