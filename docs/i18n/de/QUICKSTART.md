<!-- translated-from: QUICKSTART.en.md sha256:03eacd648382 -->
# NAOTA - Schnellstart

*[English](../../../QUICKSTART.en.md) · [Tiếng Việt](../../../QUICKSTART.md) · [简体中文](../zh/QUICKSTART.md) · [Español](../es/QUICKSTART.md) · [日本語](../ja/QUICKSTART.md) · [हिन्दी](../hi/QUICKSTART.md) · [Português](../pt-BR/QUICKSTART.md) · [한국어](../ko/QUICKSTART.md) · [Русский](../ru/QUICKSTART.md) · **Deutsch** · [Français](../fr/QUICKSTART.md) · [Bahasa Indonesia](../id/QUICKSTART.md)*

> Diese Seite wurde automatisch aus der englischen Schnellstart-Anleitung übersetzt.

Mit dieser Seite kommst du in wenigen Minuten von null zu einem laufenden NAOTA. Zu jeder Funktion gibt es eine eigene Anleitung in [docs/en/](../../en/README.md).

## Privater Computer (Windows, macOS) - Installationsprogramm herunterladen

Auf einem Rechner, den du täglich nutzt, wird NAOTA wie eine ganz normale App installiert. Du startest eine einzige Datei, und ab dann öffnest du NAOTA über ein Symbol. Das Installationsprogramm schaut nach, was schon vorhanden ist (Git, Python, Node, die KI-Gehirne), und ergänzt nur, was noch fehlt.

- **Windows 10/11:** Lade [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe) herunter, doppelklicke darauf und klicke immer weiter auf Next. Jeder Installationsschritt wird direkt im Setup-Fenster angezeigt, ein zusätzliches schwarzes Fenster gibt es nicht, und insgesamt dauert es ein paar Minuten. Am Ende findest du ein NAOTA-Symbol auf dem Desktop und im Startmenü.
- **macOS 11 oder neuer:** Öffne das **Terminal** (im Launchpad einfach Terminal eingeben), füge die folgende Zeile ein und drück Enter. Bei einer so installierten App zeigt macOS keine Warnung:
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  Das Skript lädt NAOTA herunter, legt **NAOTA** unter **Applications** ab und schließt die Installation im selben Terminal-Fenster ab. Unter Umständen fragt es einmal nach einem NAOTA-Admin-Konto und nach deinem Mac-Passwort. Danach startest du NAOTA aus dem Launchpad.

  Es geht auch mit einer Datei: Lade [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg) herunter, öffne sie, zieh **NAOTA** nach **Applications** und starte es aus dem Launchpad. Die App trägt noch keine Signatur mit Apple Developer ID, deshalb verweigert macOS den ersten Start; wie du sie trotzdem zulässt, steht unten bei den Hinweisen zu blockierten Dateien.

Das Symbol öffnet NAOTA in einem eigenen Fenster ohne Adressleiste. Außerdem startet NAOTA von selbst, wenn der Computer hochfährt, und die Schaltfläche **Update** in der App funktioniert genauso wie bei jeder anderen Installation. Deine Daten liegen im Ordner `Naota` in deinem Benutzerordner, und wenn du die App entfernst, bleibt dieser Ordner bestehen.

**Windows: der Weg ohne Warnbildschirm (empfohlen).** Das Windows-Installationsprogramm hat noch keine Codesignatur, deshalb blockiert der Browser es beim ersten Herunterladen. Ein Befehl in einer Zeile holt dasselbe Installationsprogramm samt NAOTA-Logo, ohne dass etwas blockiert wird. Drück Start, gib `PowerShell` ein, öffne es, füge diese Zeile ein und drück Enter:
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

Falls ein Download im Browser blockiert wurde:
- Edge oder Chrome meldet "Naota-Setup.exe isn't commonly downloaded" und behält nichts: Zeig in der Downloadliste auf diesen Eintrag, klick auf die drei Punkte, wähl **Keep**, danach **Show more** und **Keep anyway**.
- Windows meldet "Windows protected your PC": Klick auf **More info** und anschließend auf **Run anyway**.
- Der Virenschutz entfernt die Datei, oder Windows blockiert sie und bietet kein **Run anyway** an (Smart App Control ist eingeschaltet): Lass die .exe weg. Installiere [Git](https://git-scm.com/download/win), öffne PowerShell, füge diese Zeile ein und drück Enter. Wenn alles durchgelaufen ist, erreichst du NAOTA unter http://localhost:7777, und es startet mit dem Computer:
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS will die App nicht öffnen: Geh zu **System Settings → Privacy & Security**, scroll ganz nach unten, klick auf **Open Anyway** und starte NAOTA noch einmal.

## Option 1 - Ein Hostinger VPS mit Docker Manager (per Klick)

> 🛒 **Du hast noch keinen VPS?** [Einen Hostinger VPS bekommst du hier](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Er kommt mit Docker Manager, der NAOTA per Klick installiert. Sobald der VPS bereitsteht, folge den Schritten unten.

1. Geh in hPanel zu VPS → **Docker Manager** → **Compose** → **Compose from URL**.
2. Füge diese Adresse ein:
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. (Optional, für eine Domain mit HTTPS) Trag Folgendes in das Feld **Environment** ein:
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   (Den Hostnamen findest du in hPanel → VPS, zum Beispiel `naota.srv1234567.hstgr.cloud`.)
4. Klick auf **Deploy** und gib dem Ganzen 1 bis 3 Minuten. Danach öffnet die Schaltfläche **Open** (oder `https://<DOMAIN_NAME>`) die App.
5. Auf dem ersten Bildschirm legst du ein Admin-Konto an. Anschließend meldest du Claude Code einmal im Terminal des Containers an: `claude auth login --claudeai`.

Auf einem VPS mit **Ubuntu 26** oder einem schlichten System ohne das Traefik von Hostinger fügst du dieselbe Adresse ein und kannst `DOMAIN_NAME` leer lassen, wenn du möchtest. **Open** bringt dich dann zu `https://naota.srvXXXX.hstgr.cloud` oder `https://srvXXXX.hstgr.cloud`, und unter **Einstellungen → Allgemein → Domain & SSL** siehst du, wann diese Adresse erreichbar ist. Der Container `naota-gateway` im Stack besorgt ein HTTPS-Zertifikat für `DOMAIN_NAME`, solange die Ports 80 und 443 frei sind, also gib beide in der Firewall frei.

Aktualisieren: Klick auf der Seite Versionshinweise in der App auf **Update now** oder in Docker Manager auf **Redeploy** (das Image ist `:latest` mit `pull_policy: always`). Die Daten des Brains bleiben in beiden Fällen in seinem Volume erhalten.

## Option 2 - Docker auf einem beliebigen Computer oder VPS

> 🛒 **Auf der Suche nach einem VPS?** Auch diese Variante läuft auf einem [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```
docker compose -f docker-compose.yml up -d
```
Öffne dann http://localhost:7777. Für HTTPS über Caddy hängst du `-f docker-compose.https.yml` an den Befehl an.

## Option 3 - Direkt unter Windows, ohne Docker

1. Installiere Python 3.12 und Node 22.
2. Führe im Projektordner einmal `setup.bat` aus. Es erstellt die .venv, installiert die Abhängigkeiten und richtet zusätzlich die beiden CLI-Engines Claude Code und Codex ein.
3. Mit `start-naota.bat` startest du NAOTA im Hintergrund, mit `stop-naota.bat` hältst du es an.
4. Ruf im Browser http://localhost:7777 auf.

## Nach dem Start

- **Engine und Modell wählen** auf der Seite **Models** (Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama).
- **Deine Daten anbinden** (Kassensystem, Werbung, Kalender, Zalo...) auf der Seite **Connections**, damit Berichte auf echten Zahlen beruhen. Siehe [docs/09](../../en/09-connections-and-business-data.md).
- **Das Brain auf GitHub sichern** auf der Seite **Selbstlernen**, damit keine Daten verloren gehen. Siehe [docs/18](../../en/18-github-backup.md).
- **Den Tokenverbrauch im Auge behalten** im Reiter **Verbrauch** unter **Einstellungen**. Siehe [docs/23](../../en/23-usage-and-cost.md).

## Alle Anleitungen

[docs/en/README.md](../../en/README.md) führt für jede Funktion eine Anleitung auf: Chat und Sprache, Wissensgraph, Skills, Agents, Workflows, wiederkehrende Jobs, Kanban, Selbstlernen, Verbindungen, Telegram, Zalo, Plugins, Sicherheit, Sicherung und mehr. Die vietnamesischen Anleitungen findest du in [docs/README.md](../../README.md).

## Häufige Probleme

- **Die Schaltfläche Update tut auf Hostinger nichts.** Sie braucht den Container `naota-watchtower`, der im Stack enthalten ist. Steht beim Stack "Partially running", sieh dir das Log dieses Containers an. Lässt es sich nicht beheben, aktualisierst du über **Redeploy** in Docker Manager.
- **ChatGPT/Codex antwortet mit "model not supported".** Wähl auf der Seite Models ein Codex-Modell aus, etwa `gpt-5.5`. `gpt-5-mini` und `gpt-4o` sind API-Modelle, die ein Codex-Konto nicht ausführen kann.
- Alles andere: [docs/17 - Fehlerbehebung](../../en/17-troubleshooting.md).
