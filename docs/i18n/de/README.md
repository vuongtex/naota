<!-- translated-from: README.en.md sha256:127f6018f46f -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA-Logo">

# NAOTA

### Eine KI, die für Sie arbeitet, auf Ihrem eigenen Rechner. Sie wählen das Gehirn. Ihre Notizen und Ihr Gedächtnis bleiben bei Ihnen.

Entwickelt von **[Hoàng Ngọc Vương](https://vuong.ai)** · [naota.vuong.ai](https://naota.vuong.ai)

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)

<!-- flags:start -->
<p align="center">
<strong>🌐 In 12 Sprachen verfügbar</strong><br><br>
<a href="../../../README.en.md" title="English"><img src="../../assets/flags/gb.svg" alt="English" width="30"></a>
<a href="../vi/README.md" title="Tiếng Việt"><img src="../../assets/flags/vn.svg" alt="Tiếng Việt" width="30"></a>
<a href="../zh/README.md" title="简体中文"><img src="../../assets/flags/cn.svg" alt="简体中文" width="30"></a>
<a href="../es/README.md" title="Español"><img src="../../assets/flags/es.svg" alt="Español" width="30"></a>
<a href="../ja/README.md" title="日本語"><img src="../../assets/flags/jp.svg" alt="日本語" width="30"></a>
<a href="../hi/README.md" title="हिन्दी"><img src="../../assets/flags/in.svg" alt="हिन्दी" width="30"></a>
<a href="../pt-BR/README.md" title="Português"><img src="../../assets/flags/br.svg" alt="Português" width="30"></a>
<a href="../ko/README.md" title="한국어"><img src="../../assets/flags/kr.svg" alt="한국어" width="30"></a>
<a href="../ru/README.md" title="Русский"><img src="../../assets/flags/ru.svg" alt="Русский" width="30"></a>
<img src="../../assets/flags/de.svg" alt="Deutsch" title="Deutsch" width="30">
<a href="../fr/README.md" title="Français"><img src="../../assets/flags/fr.svg" alt="Français" width="30"></a>
<a href="../id/README.md" title="Bahasa Indonesia"><img src="../../assets/flags/id.svg" alt="Bahasa Indonesia" width="30"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · 🇩🇪 **Deutsch** · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Beim Übersetzen helfen](../../../CONTRIBUTING.md#translations)

</div>

> Diese Seite ist eine Übersetzung. Das englische Original ist [README.en.md](../../../README.en.md).

## Installieren

Wählen Sie die Zeile für Ihren Rechner und fügen Sie sie in ein Terminal ein. Diese eine Zeile erledigt alles.

| Ihr Rechner | Einfügen |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux oder macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Lieber nichts tippen? Öffnen Sie Claude Code oder Codex, geben Sie den Link zu diesem Repo und sagen Sie *„installiere NAOTA für mich"*. Es führt dieselbe Zeile aus.

Danach öffnen Sie **http://localhost:7777**. Das Installationsprogramm bringt Python, eine `.env`-Datei und vier Gehirne mit, die über Abos laufen, die Sie vielleicht schon bezahlen: `claude`, `codex`, `agy` und `grok`. Angemeldet wird jedes davon auf der Seite **Models**. Keine weiteren Befehle.

Lieber ein normales App-Symbol? Die Desktop-Installer für Windows und macOS finden Sie in [QUICKSTART.md](QUICKSTART.md).

> **Gut zu wissen:** Sie haben ein neues CLI installiert, während NAOTA schon lief? **Starten Sie NAOTA neu.** Ein laufendes Programm kennt nur den PATH von seinem Start. Das neue CLI findet es erst nach einem Neustart.

![Ein Terminal spielt die Installation in einer Zeile ab: Python, vier Abo-Gehirne und eine .env kommen dazu, dann meldet NAOTA, dass es unter http://localhost:7777 läuft](../../assets/diagrams/install-terminal.svg)

## Was NAOTA ist

NAOTA ist kein bloßes Chatfenster. Es ist eine KI, die Arbeit erledigt. Sie liest und schreibt Dateien. Sie ruft Ihre verbundenen Dienste auf. Sie führt Skills aus. Sie übernimmt Aufgaben im Hintergrund und kann Dinge zeitlich planen.

Bedient wird alles über ein Dashboard. Sie können tippen oder sprechen. Dahinter steht ein **Second Brain**: ein Ordner mit Notizen, Gedächtnis und Wiki-Seiten, der mit jeder Nutzung wächst.

Drei Ideen ziehen sich durch alles:

- **Sie wählen das Gehirn und können es jederzeit wechseln.** Nutzen Sie ein Claude-, ChatGPT-, Grok- oder Google-Abo, das Sie schon haben, oder einfach einen API-Schlüssel.
- **Die Fähigkeiten gehören NAOTA, nicht dem Modell.** Jedes Gehirn bekommt dieselben Werkzeuge. Ein Wechsel kostet Sie nichts.
- **Nur echte Zahlen.** Verbinden Sie Ihr Kassensystem, Ihre Werbung, Ihren Kalender oder Ihre E-Mails, und NAOTA berichtet daraus. Ist eine Quelle nicht verbunden, sagt es das, statt zu raten.

![Eine Chatnachricht kommt bei NAOTA an, das den leichtesten Weg zur Erledigung wählt: eine direkte Antwort, eine Aufgabe in der Warteschlange, ein neuer Agent, ein Workflow, eine Erinnerung oder eine Schleife](../../assets/diagrams/chat-to-action.svg)

## Ihre Arbeit bleibt Ihre

Die meisten KI-Apps behalten, was Sie aufbauen. Ihre Chats, das Wissen über Sie, Ihre eigenen Anweisungen und Automatisierungen liegen auf deren Servern. Kommt woanders ein besseres Modell heraus, fangen Sie bei null an. Steigen die Preise oder wird ein Modell eingestellt, können Sie nirgendwohin.

NAOTA dreht das um. Sie mieten das Modell. Das Gehirn gehört Ihnen. Alles, was Sie aufbauen, ist eine Datei auf Ihrer eigenen Festplatte:

| Was Sie aufbauen | Wo es liegt | Dateiart |
|---|---|---|
| Chatverlauf | `conversations.db` auf Ihrem Rechner oder VPS, von allen Gehirnen geteilt | SQLite mit Volltextsuche |
| Gedächtnis über Sie | `memory/` in Ihrem Gehirn: `MEMORY.md` plus eine Datei pro Fakt | Markdown |
| Wissen | die Ordner Wiki und Sources Ihres Gehirns | Markdown, das Obsidian öffnen kann |
| Skills | `skills/<name>/SKILL.md` | Markdown |
| Agenten und Workflows | `agents/*.md` und `workflows/*.md` | Markdown mit Front Matter |
| Schleifen und Erinnerungen | `Naota/loops/*.md` und `Naota/reminders.json` | Markdown und JSON |

Was Sie davon haben:

- **Ein neues Modell erscheint? Auf der Seite Models umschalten und weitermachen.** Das neue Gehirn liest dasselbe Gedächtnis und nutzt dieselben Skills, Agenten und Workflows.
- **Gehirne mischen.** Ein starkes Modell für den Chat, ein günstigeres für Hintergrundaufgaben, ein lokales Ollama-Modell für private Notizen. Alle arbeiten am selben Gehirn.
- **Lesbar ohne NAOTA.** Es ist einfaches Markdown. Wäre NAOTA morgen weg, wären Ihre Notizen immer noch da.
- **Jede Änderung lässt sich rückgängig machen.** Jeder Lerndurchgang ist ein Git-Commit. Das ganze Gehirn kann mit Ihrem privaten GitHub-Repo synchronisiert werden, damit Laptop und VPS es teilen.
- **Keine NAOTA-Cloud dazwischen.** Eine Anfrage geht nur an den Modellanbieter, den Sie gewählt haben. Mit einem lokalen Ollama-Modell verlässt nichts Ihren Rechner.

## Gehirne zum Einstecken

NAOTA arbeitet heute mit **15 Anbietern**. Gewählt wird auf der Seite **Models**.

![Der NAOTA-Kern in der Mitte, rundherum seine Werkzeuge: MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins. Gehirne werden nacheinander eingesteckt, und jedes Werkzeug bleibt an](../../assets/diagrams/swappable-brain.svg)

**Mit einem Abo, das Sie schon bezahlen** (kein API-Schlüssel nötig):

- **Claude Code**: Ihr Claude-Abo, oder ein Anthropic-API-Schlüssel, wenn Sie das lieber möchten.
- **ChatGPT über Codex**: Ihr ChatGPT-Abo.
- **Grok Build**: Ihr SuperGrok- oder X-Premium+-Abo.
- **Antigravity CLI**: Ihr Google-Abo, mit derselben Modellliste wie die Antigravity IDE, Claude-Modelle eingeschlossen.

**Mit einem API-Schlüssel:** OpenRouter (Hunderte Modelle hinter einem Schlüssel), OpenAI API, Anthropic API, Google Gemini, Groq, DeepSeek und Ollama Cloud.

**Weitere Wege:** Ollama auf Ihrem eigenen Rechner (kostenlos), jeder Endpunkt im OpenAI- oder Anthropic-Format, und Muse von Meta über Muse Gateway (ein inoffizieller Weg mit eingefügtem Cookie).

Jedes Gehirn kann Ihre Verbindungen nutzen, Ihr Gehirn lesen und beschreiben, Skills ausführen, Aufgaben einreihen und Agenten, Workflows, Schleifen und Erinnerungen anlegen. API-Gehirne bekommen über NAOTAs eigene Werkzeuge eine echte Shell und Websuche. Die CLI-Gehirne bringen zusätzlich ihre eigene Shell, Web-Werkzeuge und parallele Sub-Agenten mit und können eine frühere Sitzung fortsetzen.

> ⚠️ **Bevor ein Abo den ganzen Tag Aufgaben abarbeitet.** Anthropic verkauft Claude Pro und Max für normale private Nutzung. Ununterbrochene Hintergrundarbeit (Schleifen, Erinnerungen, Aufgabenwarteschlangen, Chatbots), der Betrieb auf einem VPS oder mehrere Personen an einem Konto gehen darüber hinaus. Das Konto könnte gesperrt werden, auch wenn das bisher kein NAOTA-Nutzer gemeldet hat. Passiert es Ihnen, sagen Sie uns bitte über [Issues](https://github.com/vuongtex/naota/issues/new/choose) Bescheid. NAOTA liest Ihr Anmelde-Token nicht; es startet das echte Programm `claude`. Das macht eine Nutzung rund um die Uhr trotzdem nicht erlaubt. Wer sichergehen will, stellt Claude Code auf der Seite Models auf einen **API-Schlüssel** um oder schickt die Hintergrundarbeit an einen anderen Anbieter. Dieselbe Vorsicht gilt für das xAI-Abo. Siehe `server/claude_auth.py`.

## Was es kann

![Ein Wissensgraph füllt sich: Notizen und Verknüpfungen erscheinen nacheinander, während das Second Brain von wenigen Notizen auf über tausend wächst](../../assets/diagrams/second-brain-grows.svg)

**Mit ihm sprechen**

- Sie sprechen, es antwortet laut, ganz ohne Hände. Edge TTS ist kostenlos und standardmäßig an; Stimmen von OpenAI und ElevenLabs gehen auch.
- Chats werden gespeichert, lassen sich wieder öffnen und Wort für Wort durchsuchen. Lange Chats werden zusammengefasst statt abgeschnitten.
- Erreichen Sie dasselbe NAOTA über das Web-Dashboard, Telegram, Slack, WhatsApp, Zalo oder ein Terminal ([Slack und WhatsApp einrichten](../../en/29-slack-whatsapp.md)).
- Es antwortet in der Sprache, in der Sie schreiben. Die Oberfläche gibt es auf Englisch und Vietnamesisch.

**Sich erinnern**

- Ihr Gehirn ist ein Markdown-Ordner mit Langzeitgedächtnis, einem Wiki und rohen Sources. Obsidian kann ihn öffnen.
- Ein Wissensgraph zeigt, wie Ihre Notizen über `[[wikilink]]` verknüpft sind. Er funktioniert offline.
- Nach jedem Chat schreibt NAOTA auf, was sich zu behalten lohnt: Erinnerungen, Wiki-Seiten, Skills. Jeder Durchgang ist ein Git-Commit, ein Klick macht ihn rückgängig.
- Sichern Sie jedes Gehirn in beide Richtungen in einem privaten GitHub-Repo.

**Arbeiten, während Sie weg sind**

- **Tasks**: Beschreiben Sie ein Ziel in einfachen Worten. Die KI formuliert es aus, wählt, wer es übernimmt, führt es im Hintergrund aus und meldet sich nur, wenn etwas nicht stimmt.
- **Schleifen und Erinnerungen**: Aufgaben im Intervall, zu einer festen Uhrzeit oder nach einem Cron-Plan. Jede prüft ihr eigenes Ergebnis.
- **Agenten und Workflows**: Helfer mit eigenem Gedächtnis, verkettet zu Schritten, die sich gegenseitig prüfen.
- **Chatbots**: Stellen Sie einen Agenten vor Ihre Kunden auf Telegram, Slack, WhatsApp, Lark oder Zalo. Ihre Nachrichten landen in einem Posteingang, und Sie können jederzeit übernehmen.

**Ihre Werkzeuge verbinden**

- Ein Verbindungsshop. Ein Dienst kann mehrere Konten haben, jedes mit eigener Berechtigungsstufe, und NAOTA blockiert alles darüber.
- Fügen Sie Know-how als Skill hinzu oder ein echtes Python-Werkzeug als Plugin. Jedes Gehirn kann beides nutzen.
- Erstellen Sie Bilder mit dem ChatGPT-Abo, mit dem Sie angemeldet sind.
- Sehen Sie Tokens und Kosten pro Tag und pro Anbieter, Ihre eigenen Chats getrennt von der Hintergrundarbeit.

![Ein Aufgabenboard in der Nacht: Karten wandern von selbst von Queued über Running und Review nach Done, und morgens kommt ein Bericht auf Telegram an](../../assets/diagrams/background-work.svg)

**Wie die Teile zusammenpassen**

```mermaid
flowchart TB
    In["Sie: Dashboard, Sprache, Telegram, Zalo, CLI"] --> Core["NAOTA-Server (FastAPI)"]
    Jobs["Aufgaben, Schleifen, Erinnerungen"] --> Core
    Core --> Pick{"Welches Gehirn?"}
    Pick --> Plans["Abo-CLIs: Claude Code, Codex, Grok Build, Antigravity"]
    Pick --> Keys["API-Gehirne: OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama"]
    Plans --> Hub["MCP Hub: ein Werkzeugkasten für jedes Gehirn"]
    Keys --> Hub
    Hub --> Brain[("Second Brain: Gedächtnis, Wiki, Quellen")]
    Hub --> Apps["Ihre Dienste: Verkauf, Werbung, Kalender, E-Mail"]
```

Der Server liegt in `server/`. Das Dashboard besteht aus einfachem HTML, CSS und JavaScript in `dashboard/`, ganz ohne Build-Schritt, und bleibt so leicht auf einem kleinen VPS. Die Bildschirmtexte stehen in `dashboard/i18n/`. Jedes Gehirn ist ein Ordner in `brains/<brain name>/`.

## Weitere Installationswege

> 🔒 Das KI-Gehirn hat **volle Rechte** auf dem Rechner, auf dem es läuft. Sobald NAOTA aus dem Internet erreichbar ist (Docker, VPS, Hostinger), **verlangt es daher immer eine Anmeldung**. Der erste Bildschirm fordert Sie auf, ein Konto anzulegen oder sich anzumelden.

### Hostinger Docker Manager: eigene Domain und HTTPS mit einem Klick

> 🛒 **Noch kein VPS?** [Hier einen Hostinger-VPS holen](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Docker Manager ist dabei, NAOTA ist also mit einem Klick installiert.

Öffnen Sie auf dem VPS **Docker Manager → Compose → URL**, fügen Sie diesen Link ein und drücken Sie **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

Das Feld **Environment** braucht drei Einträge: `DOMAIN_NAME`, `NAOTA_ADMIN_USER` und `NAOTA_ADMIN_PASSWORD`. Mit `NAOTA_AUTO_UPDATE=true` aktualisiert sich NAOTA jeden Tag selbst.

Über `DOMAIN_NAME` stellt Hostingers Traefik HTTPS bereit:

- **Kostenlose Adresse:** `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. Den Hostnamen finden Sie in hPanel → VPS, zum Beispiel `naota.srv1234567.hstgr.cloud`.
- **Eigene Domain:** `DOMAIN_NAME=example.com`, dann einen A-Eintrag auf die IP des VPS setzen.

Warten Sie ein bis drei Minuten auf das Zertifikat und öffnen Sie dann `https://<DOMAIN_NAME>`. Ein schlichter Ubuntu-VPS ohne Traefik kann denselben Link nutzen: Das mitgelieferte `naota-gateway` (Caddy) holt das Zertifikat selbst, wenn die Ports 80 und 443 frei sind.

Diese drei Dinge einmal erledigen:

1. **Image öffentlich machen:** GitHub → Repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Admin anlegen:** `NAOTA_ADMIN_USER` und `NAOTA_ADMIN_PASSWORD` ausfüllen, oder die App gleich nach dem Deploy öffnen und einen anlegen. Solange es keinen Admin gibt, kann ihn anlegen, wer den Link als Erstes öffnet. Danach 2FA einschalten ([Sicherheit und Konten](../../en/14-security-and-accounts.md)).
3. **Ein Gehirn verbinden:** die Seite **Models** öffnen und anmelden.

Mehr Hilfe: [DEPLOY.en.md](../../../DEPLOY.en.md).

### Docker auf jedem VPS, nichts zu klonen

> 🛒 **VPS gesucht?** Ein [Hostinger-VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) eignet sich auch hierfür.

```bash
# Docker nötig. Noch kein Docker?  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # optional: einmal bei Claude anmelden
docker compose up -d                                          # Image holen und starten
```

Öffnen Sie `http://<vps-ip>:7777` und legen Sie sofort Admin-Namen und Passwort fest (mindestens 8 Zeichen). Sie können `NAOTA_ADMIN_USER` und `NAOTA_ADMIN_PASSWORD` auch vorab setzen. Danach 2FA einschalten.

Keine Domain, aber Zugriff von außen gewünscht? Starten Sie `docker compose --profile tunnel up -d`; danach zeigt `docker compose logs tunnel | grep trycloudflare` einen HTTPS-Link.

### Linux oder macOS ohne Docker

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Das Skript installiert Python, Node und die CLI-Gehirne, legt ein venv an, lässt NAOTA mit dem Rechner starten und zeigt die Adresse zum Öffnen.

🍎 **Auf dem Mac wie eine App öffnen:** Doppelklick auf `NAOTA.app` (oder `Start NAOTA.command`). `./install.sh` lässt NAOTA außerdem bei der Anmeldung starten und öffnet das Dashboard. Abschalten mit `./bin/naota-autostart.sh uninstall`. Mehr in [bin/README.md](../../../bin/README.md).

### Windows, auf Ihrem eigenen PC

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` erledigt alles in einem Durchgang: Python, venv und Bibliotheken, die vier Abo-Gehirne (`claude`, `codex`, `agy`, `grok`), die `.env`-Datei, das Freimachen von Port 7777 und den Serverstart. Am Ende zeigt es eine Tabelle, welche Gehirne bereit sind. Hat Ihr PC kein `winget`, installieren Sie Python 3.12 (Haken bei "Add python.exe to PATH") und Node.js LTS selbst und starten es dann erneut.

```
Mit Fenster und Live-Log starten:  setup.bat
Danach still starten:              start-naota.vbs   (Log in server\naota.log)
Beenden:                           stop-naota.bat
Dashboard:                         http://localhost:7777
```

🪟 **Wie eine App öffnen:** Nach dem ersten Start genügt ein Doppelklick auf **`NAOTA.bat`**. Der Server startet unsichtbar, und das Dashboard öffnet sich in **einem eigenen Fenster** mit eigener Schaltfläche in der Taskleiste. Das Installationsprogramm lässt NAOTA außerdem bei der Anmeldung starten. Abschalten mit `naota-autostart.bat uninstall` oder über die Schaltfläche in Settings.

### Mehrere NAOTA auf demselben VPS

Jede Kopie behält ihre eigenen Gehirne, Einstellungen und Konten. Nur drei Werte unterscheiden sich von Kopie zu Kopie: `NAOTA_NAME`, `NAOTA_HOST_PORT` und `DOMAIN_NAME`.

- **Hostinger:** `docker-compose.hostinger.yml` erneut als neuen Stack deployen und diese drei ausfüllen.
- **Eigener VPS:** den gemeinsamen Proxy `docker-compose.proxy.yml` einmal für den ganzen Rechner starten. Dann bekommt jede Kopie ihren eigenen Ordner mit `docker-compose.multi.yml`. Der Proxy findet neue Kopien und holt ihr SSL selbst.
- **Ohne Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Die ganze Anleitung steht in [DEPLOY.en.md](../../../DEPLOY.en.md).

## Erste Schritte nach der Installation

Beim ersten Öffnen führt Sie ein kurzer Einrichtungsassistent durch vier Schritte, in der Sprache Ihres Browsers:

1. **Admin-Konto.** Auf einem öffentlichen Server Pflicht, damit Fremde draußen bleiben.
2. **Gehirn wählen.** Einmal mit einem Abo anmelden oder einen API-Schlüssel einfügen. Die Karte Claude Code hat einen Schalter **Runs on** (läuft mit): Ihr angemeldetes Abo oder ein Anthropic-API-Schlüssel.
3. **Modell wählen.** Sie können den Anbieter später wechseln und behalten jede Funktion.
4. **Verbindungen hinzufügen**, wenn Sie möchten. Öffnen Sie **Connections**, wählen Sie einen Dienst und fügen Sie einen Schlüssel ein oder scannen Sie einen QR-Code. Ab dann berichtet NAOTA mit echten Zahlen daraus.

## Sich zurechtfinden

Die Seiten sind links auf dem Bildschirm in **6 Gruppen** geordnet. Die seltener genutzten (Terminal, Plugins, Integrations, Saved logins, Geteilte Links) liegen unter **Erweitert** ganz unten in dieser Liste. Zu jeder Seite gibt es eine Anleitung in [docs/en/](../../en/README.md).

| Gruppe | Seiten | Mehr lesen |
|---|---|---|
| Ganz oben (ohne Gruppennamen) | Brain map, Chat, Tasks, Office | [Chat und Sprache](../../en/02-chat-and-voice.md) · [Wissensgraph](../../en/03-knowledge-graph.md) · [Sitzungen](../../en/04-sessions.md) · [Aufgaben](../../en/21-kanban-work.md) · [Wiederkehrende Aufgaben und Erinnerungen](../../en/08-recurring-jobs.md) |
| **Kompetenzen** | Assistants, Teams, Chatbot, Skills, Browser | [Agenten und Workflows](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [Kundengespräche](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) · [Browser](../../en/38-browser.md) |
| **Knowledge** | Selbstlernen, Dateien | [Selbstlernen](../../en/22-self-learning.md) · [Dateien](../../en/05-file-manager.md) |
| **Verbindungen** | Connections, Admin-Kanäle, Naota Store | [Verbindungen und Geschäftsdaten](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **System** | Models, Einstellungen, Konto | [Modelle und Engines](../../en/10-models-and-engines.md) · [Erste Schritte](../../en/01-getting-started.md) · [Sicherheit und Konten](../../en/14-security-and-accounts.md) · [Verbrauch und Kosten](../../en/23-usage-and-cost.md) · [NAOTA CLI](../../en/24-cli.md) |
| **Erweitert** | Terminal, Plugins, Integrations, Saved logins, Geteilte Links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) · [Login-Tresor](../../en/33-login-vault.md) |

Auch interessant: [Second Brain: Gedächtnis, Wiki und INGEST](../../en/13-second-brain.md) · [GitHub-Backup](../../en/18-github-backup.md) · [Aufgaben und Dataview in Notizen](../../en/19-tasks-and-dataview.md) · [Eigene Marke und Domain](../../en/15-branding-and-domains.md) · [Fehlerbehebung](../../en/17-troubleshooting.md)

Zum Ausprobieren am ersten Tag:

- **Nach Zahlen fragen:** *„Wie laufen die Verkäufe heute im Vergleich zu gestern?"* NAOTA fragt die passende Verbindung ab und antwortet mit echten Zahlen und ein, zwei Vorschlägen.
- **Eine Datei geben:** Legen Sie ein Dokument oder eine Notiz ab. NAOTA fasst sie zusammen, zieht die Kernpunkte heraus, ergänzt das Wiki und schlägt nächste Schritte vor.
- **Eine Aufgabe übergeben:** Drücken Sie auf **Tasks** die Schaltfläche **Give Naota a task** (NAOTA eine Aufgabe geben) und schreiben Sie etwa *„fasse die Verkäufe dieser Woche zusammen, finde Ladenhüter, entwirf drei Beiträge, um sie loszuwerden"*. Es plant die Arbeit, führt sie aus und berichtet.
- **Eine Erinnerung setzen:** *„erinnere mich an jedem Werktag um 8:30, das Werbebudget zu prüfen"*. Sagen Sie es im Chat; Sie finden es in der Liste der wiederkehrenden Aufgaben auf der Seite Tasks.
- **Die Stimme nutzen:** Mikrofon drücken oder Freisprechen einschalten und einfach reden.

## Einstellungen in .env

NAOTA läuft auch, wenn jede Zeile leer bleibt. Kopieren Sie `env.example` nach `.env` und tragen Sie nur ein, was Sie brauchen. Jede Variable ist in [docs/en/16-env-configuration.md](../../en/16-env-configuration.md) erklärt.

| Variable | Wozu | Standard |
|---|---|---|
| `NAOTA_HOST` | Adresse, auf der gelauscht wird. `127.0.0.1` = nur dieser Rechner, `0.0.0.0` = offen fürs Netz | `127.0.0.1` |
| `NAOTA_PORT` | Port | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` oder `0`, um die Anmeldung zu erzwingen oder abzuschalten (standardmäßig an, wenn der Server öffentlich ist) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Admin beim Deploy anlegen | - |
| `NAOTA_ALLOWED_HOSTS` | Zusätzliche erlaubte Hostnamen (Schutz vor CSRF und DNS-Rebinding) | localhost + Ihre Domain |
| `NAOTA_STATE_DIR` | Wo Einstellungen, Sitzungen und der Verschlüsselungsschlüssel liegen | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Der Ordner, der alle Gehirne enthält | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` schaltet selbst hinzugefügte Plugins ab (sie führen echtes Python im Server aus) | *(an)* |
| `TTS_VOICE` / `TTS_RATE` | Welche Edge-TTS-Stimme spricht, und wie schnell | `en-US-EmmaMultilingualNeural` / `+5%` |

## Sicher bleiben

- Auf einem öffentlichen Server funktioniert nichts vor der Anmeldung, weil das Gehirn volle Rechte auf dem Rechner hat.
- 2FA mit einer Authenticator-App, Begrenzung fehlgeschlagener Anmeldungen, Passwörter ab 8 Zeichen, `Secure`-Cookies unter HTTPS und Sitzungen, die nach 30 Tagen enden.
- Schreibende Anfragen von unbekannter Herkunft werden abgelehnt (Schutz vor CSRF und DNS-Rebinding).
- API-Schlüssel, OAuth-Tokens und Bot-Tokens in `settings.json` sind mit einem rechnereigenen Schlüssel verschlüsselt.
- Selbst hinzugefügte Plugins werden standardmäßig geladen, aber jedes bleibt aus, bis Sie es in der App einschalten. `NAOTA_ENABLE_USER_PLUGINS=false` schaltet alle ab.
- Berechtigungsstufen von Verbindungen setzt NAOTA selbst durch, nicht das Modell. Ein Nur-Lese-Konto kann weder senden noch zahlen noch veröffentlichen.

Eine Sicherheitslücke gefunden? Bitte folgen Sie [SECURITY.md](../../../SECURITY.md), statt ein öffentliches Issue zu eröffnen.

## Updates

Drücken Sie in der App unten links auf **Updates**, um die **Versionshinweise** zu öffnen, dann auf **Update now**. Sie sehen einen Fortschrittsbalken und können zurückgehen, wenn die neue Version Probleme macht. Auf einem VPS: `cd naota && ./update.sh` holt das neue Image und startet neu. Ihre Daten in den Volumes bleiben erhalten.

## Wenn etwas schiefgeht

| Was Sie sehen | Was zu tun ist |
|---|---|
| Die Seite Models meldet ein fehlendes CLI, obwohl Sie es installiert haben | **Starten Sie NAOTA neu.** Das laufende Programm hat noch den alten PATH. |
| Port 7777 ist belegt und die neue Version startet nicht | Zuerst die alte beenden (`stop-naota.bat` oder ihren Prozess beenden), dann neu starten. |
| Hostinger kann das Image nicht laden | Das GHCR-Paket auf **Public** stellen und warten, bis der GitHub-Build fertig ist. |
| Ein Gehirn meldet, es sei nicht angemeldet | Gehen Sie zu **Models**, öffnen Sie die Karte dieses Anbieters und melden Sie sich an. |

Weitere Lösungen in [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

## Was in diesem Repo steckt

```
naota/
├── server/          # Das Backend: Gehirne, Verbindungen, Hintergrundaufgaben, Kanäle, Gedächtnis
├── dashboard/       # Die Oberfläche (einfaches JavaScript, kein Build)
│   └── i18n/        # Bildschirmtexte, eine JSON-Datei pro Sprache
├── brains/          # Alle Second Brains (das erste ist brains/Brain Default)
├── system/          # Mit der App geliefert: eingebaute Plugins, System-Skills, die Verbindungsliste
├── docs/            # Anleitungen: Englisch in docs/en/, Übersetzungen in docs/i18n/
├── tests/           # Python- und JavaScript-Tests (python tests/run.py)
├── install.sh, install.ps1, update.sh   # Installations- und Update-Skripte
├── Dockerfile, docker-compose*.yml      # die Container-Einrichtung
└── CLAUDE.md        # Der System-Prompt, mit dem NAOTA läuft
```

## Sprachen

| Bereich | Sprachen |
|---|---|
| **Antworten von NAOTA** | Jede Sprache. Es antwortet in der Sprache, in der Sie schreiben, oder in der, die Sie in Einstellungen festlegen |
| **Oberfläche und Servermeldungen** | 🇬🇧 English · 🇻🇳 Tiếng Việt, je Gerät gewählt, bis Sie eine festlegen |
| **Verbindungsliste, Plugins, Startdateien eines neuen Gehirns** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **Diese Seite und der Schnellstart** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Vollständige Anleitungen** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Eine neue Sprache braucht Daten, keinen Code: einen Eintrag in `server/lang_registry.py` und eine `dashboard/i18n/<code>.json`, dazu auf Wunsch `system/mcp-catalog.<code>.json`. Was noch nicht übersetzt ist, erscheint auf Englisch. Lust zu helfen? Siehe [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

## Mithelfen

Fehlerberichte, Ideen, Übersetzungen und Pull Requests sind willkommen, auf Englisch oder Vietnamesisch.

- [CONTRIBUTING.md](../../../CONTRIBUTING.md): eine Entwicklerkopie einrichten, die Tests laufen lassen (`python tests/run.py`), den Code-Stil einhalten.
- [ARCHITECTURE.md](../../../ARCHITECTURE.md): wie die Teile zusammenhängen, mit einer Karte der Servermodule.
- [Issue-Formulare](https://github.com/vuongtex/naota/issues/new/choose): einen Fehler melden, eine Funktion wünschen, eine Übersetzung anbieten.

Bitte halten Sie sich an den [Verhaltenskodex](../../../CODE_OF_CONDUCT.md) und melden Sie Sicherheitsprobleme vertraulich, wie [SECURITY.md](../../../SECURITY.md) es beschreibt.

Wenn NAOTA Ihnen hilft, hilft ein ⭐ im Repo anderen, es zu finden.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## Lizenz

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Alle Rechte vorbehalten. Mitglieder der NAOTA-Community dürfen NAOTA kostenlos herunterladen, installieren und nutzen. Siehe [LICENSE](../../../LICENSE).

NAOTA arbeitet mit Gehirnen und Werkzeugen anderer zusammen: [Claude Code](https://claude.com/claude-code) und das [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) von Anthropic, [Codex CLI](https://developers.openai.com/codex/cli) von OpenAI, [Grok Build](https://x.ai) von xAI, [Antigravity](https://antigravity.google) von Google sowie die APIs von [OpenRouter](https://openrouter.ai), [Google Gemini](https://ai.google.dev), [Groq](https://groq.com) und [Ollama](https://ollama.com). Alle Verbindungen laufen über das [Model Context Protocol](https://modelcontextprotocol.io).

<p align="center">Mit ☕ in Vietnam gemacht von <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b></p>
