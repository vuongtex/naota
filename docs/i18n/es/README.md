<!-- translated-from: README.en.md sha256:127f6018f46f -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logo de NAOTA">

# NAOTA

### Una IA que trabaja por ti, en tu propia máquina. Tú eliges el cerebro. Tus notas y tu memoria siguen siendo tuyas.

Creado por **[Hoàng Ngọc Vương](https://vuong.ai)** · [naota.vuong.ai](https://naota.vuong.ai)

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)

<!-- flags:start -->
<p align="center">
<strong>🌐 Disponible en 12 idiomas</strong><br><br>
<a href="../../../README.en.md" title="English"><img src="../../assets/flags/gb.svg" alt="English" width="30"></a>
<a href="../vi/README.md" title="Tiếng Việt"><img src="../../assets/flags/vn.svg" alt="Tiếng Việt" width="30"></a>
<a href="../zh/README.md" title="简体中文"><img src="../../assets/flags/cn.svg" alt="简体中文" width="30"></a>
<img src="../../assets/flags/es.svg" alt="Español" title="Español" width="30">
<a href="../ja/README.md" title="日本語"><img src="../../assets/flags/jp.svg" alt="日本語" width="30"></a>
<a href="../hi/README.md" title="हिन्दी"><img src="../../assets/flags/in.svg" alt="हिन्दी" width="30"></a>
<a href="../pt-BR/README.md" title="Português"><img src="../../assets/flags/br.svg" alt="Português" width="30"></a>
<a href="../ko/README.md" title="한국어"><img src="../../assets/flags/kr.svg" alt="한국어" width="30"></a>
<a href="../ru/README.md" title="Русский"><img src="../../assets/flags/ru.svg" alt="Русский" width="30"></a>
<a href="../de/README.md" title="Deutsch"><img src="../../assets/flags/de.svg" alt="Deutsch" width="30"></a>
<a href="../fr/README.md" title="Français"><img src="../../assets/flags/fr.svg" alt="Français" width="30"></a>
<a href="../id/README.md" title="Bahasa Indonesia"><img src="../../assets/flags/id.svg" alt="Bahasa Indonesia" width="30"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · 🇪🇸 **Español** · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Ayuda a traducir](../../../CONTRIBUTING.md#translations)

</div>

> Esta página es una traducción. El original en inglés está en [README.en.md](../../../README.en.md).

## Instalación

Elige la línea de tu máquina y pégala en una terminal. Esa sola línea hace todo el trabajo.

| Tu máquina | Pega esto |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux o macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

¿No quieres escribir nada? Abre Claude Code o Codex, pásale el enlace de este repositorio y dile *"instálame NAOTA"*. Ejecutará la misma línea.

Cuando termine, abre **http://localhost:7777**. El instalador trae Python, un archivo `.env` y cuatro cerebros que funcionan con planes que quizá ya pagas: `claude`, `codex`, `agy` y `grok`. Inicias sesión en cada uno desde la página **Models**. Nada de comandos.

¿Prefieres un icono de aplicación normal? Los instaladores de escritorio para Windows y macOS están en [QUICKSTART.md](QUICKSTART.md).

> **Conviene saberlo:** ¿instalaste un CLI nuevo con NAOTA ya en marcha? **Reinicia NAOTA.** Un programa en ejecución solo conoce el PATH con el que arrancó, así que no verá el CLI nuevo hasta que vuelva a arrancar.

![Una terminal muestra la instalación de una línea: entran Python, cuatro cerebros de suscripción y un .env, y NAOTA avisa que ya funciona en http://localhost:7777](../../assets/diagrams/install-terminal.svg)

## Qué es NAOTA

NAOTA no es una caja de chat. Es una IA que hace el trabajo. Lee y escribe archivos. Llama a los servicios que conectaste. Ejecuta habilidades. Acepta tareas que corren en segundo plano y puede programar cosas.

La usas desde un solo panel. Puedes escribir o hablar. Detrás hay un **Second Brain**: una carpeta de notas, memoria y páginas de wiki que crece cada vez que la usas.

Tres ideas atraviesan todo:

- **Tú eliges el cerebro y puedes cambiarlo cuando quieras.** Usa un plan de Claude, ChatGPT, Grok o Google que ya tengas, o solo una clave API.
- **Las capacidades son de NAOTA, no del modelo.** Todos los cerebros reciben las mismas herramientas. Cambiar no te cuesta nada.
- **Solo cifras reales.** Conecta tu sistema de ventas, anuncios, calendario o correo, y NAOTA informa a partir de ellos. Si una fuente no está conectada, lo dice en vez de adivinar.

![Un mensaje de chat entra en NAOTA, que elige la forma más ligera de resolverlo: una respuesta directa, una tarea en cola, un agente nuevo, un flujo de trabajo, un recordatorio o un bucle](../../assets/diagrams/chat-to-action.svg)

## Tu trabajo sigue siendo tuyo

La mayoría de las apps de IA guardan dentro lo que construyes. Tus chats, lo que recuerdan de ti, tus instrucciones y tus automatizaciones viven en sus servidores. Cuando sale un modelo mejor en otro sitio, empiezas de cero. Cuando suben los precios o retiran un modelo, no tienes adónde ir.

NAOTA le da la vuelta. El modelo lo alquilas. El cerebro es tuyo. Todo lo que construyes es un archivo en tu propio disco:

| Lo que acumulas | Dónde se guarda | Tipo de archivo |
|---|---|---|
| Historial de chats | `conversations.db` en tu máquina o VPS, compartido por todos los cerebros | SQLite con búsqueda de texto completo |
| Lo que sabe de ti | `memory/` dentro de tu cerebro: `MEMORY.md` y un archivo por dato | Markdown |
| Conocimiento | las carpetas Wiki y Sources de tu cerebro | Markdown que Obsidian puede abrir |
| Habilidades | `skills/<name>/SKILL.md` | Markdown |
| Agentes y flujos de trabajo | `agents/*.md` y `workflows/*.md` | Markdown con front matter |
| Bucles y recordatorios | `Naota/loops/*.md` y `Naota/reminders.json` | Markdown y JSON |

Lo que ganas con eso:

- **¿Sale un modelo nuevo? Cámbialo en la página Models y sigue.** El nuevo cerebro lee la misma memoria y ejecuta las mismas habilidades, agentes y flujos.
- **Combina cerebros.** Un modelo potente para conversar, uno más barato para el trabajo de fondo, un modelo local de Ollama para notas privadas. Todos trabajan sobre un mismo cerebro.
- **Lo puedes leer sin NAOTA.** Es markdown simple. Si NAOTA desapareciera mañana, tus notas seguirían ahí.
- **Todo cambio se puede deshacer.** Cada pasada de aprendizaje es un commit de git. El cerebro entero puede sincronizarse con tu repositorio privado de GitHub, y así tu portátil y tu VPS lo comparten.
- **No hay nube de NAOTA en medio.** Cada petición va solo al proveedor de modelo que elegiste. Con un modelo local de Ollama, nada sale de tu máquina.

## Cerebros que puedes conectar

NAOTA funciona hoy con **15 proveedores**. Eliges en la página **Models**.

![El núcleo de NAOTA está en el centro con sus herramientas alrededor: MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins. Los cerebros se conectan uno tras otro y todas las herramientas siguen encendidas](../../assets/diagrams/swappable-brain.svg)

**Con un plan que ya pagas** (sin comprar clave API):

- **Claude Code**: tu plan de Claude, o una clave API de Anthropic si lo prefieres.
- **ChatGPT a través de Codex**: tu plan de ChatGPT.
- **Grok Build**: tu plan SuperGrok o X Premium+.
- **Antigravity CLI**: tu plan de Google, con la misma lista de modelos que el IDE Antigravity, incluidos los de Claude.

**Con una clave API:** OpenRouter (cientos de modelos con una sola clave), OpenAI API, Anthropic API, Google Gemini, Groq, DeepSeek y Ollama Cloud.

**Otras vías:** Ollama en tu propia máquina (gratis), cualquier endpoint que hable el formato de OpenAI o de Anthropic, y Muse de Meta a través de Muse Gateway (una vía no oficial que usa una cookie pegada).

Cualquier cerebro puede usar tus conexiones, leer y escribir en tu cerebro, ejecutar habilidades, poner tareas en cola y crear agentes, flujos, bucles y recordatorios. Los cerebros por API reciben una terminal real y búsqueda web mediante las herramientas propias de NAOTA. Los cerebros CLI suman su terminal nativa, sus herramientas web y subagentes en paralelo, y pueden retomar una sesión anterior.

> ⚠️ **Antes de dejar que una suscripción trabaje todo el día.** Anthropic vende Claude Pro y Max para uso personal normal. El trabajo de fondo sin parar (bucles, recordatorios, colas de tareas, chatbots), usarlo en un VPS o que varias personas compartan una cuenta va más allá de eso. La cuenta podría bloquearse, aunque hasta ahora ningún usuario de NAOTA lo ha reportado. Si te pasa, avísanos en [Issues](https://github.com/vuongtex/naota/issues/new/choose). NAOTA no lee tu token de sesión; ejecuta el programa `claude` real. Aun así, eso no vuelve permitido el uso 24/7. Para estar tranquilo, pasa Claude Code a una **clave API** en la página Models, o manda el trabajo de fondo a otro proveedor. Lo mismo vale para el plan de xAI. Consulta `server/claude_auth.py`.

## Qué hace

![Un grafo de conocimiento se va llenando: notas y enlaces aparecen uno a uno mientras el Second Brain pasa de unas pocas notas a más de mil](../../assets/diagrams/second-brain-grows.svg)

**Háblale**

- Habla y te responde en voz alta, sin manos. Edge TTS es gratis y viene activado; también funcionan las voces de OpenAI y ElevenLabs.
- Los chats se guardan, se pueden reabrir y buscar palabra por palabra. Los chats largos se resumen en vez de cortarse.
- Llega al mismo NAOTA desde el panel web, Telegram, Slack, WhatsApp, Zalo o una terminal ([configurar Slack y WhatsApp](../../en/29-slack-whatsapp.md)).
- Responde en el idioma en que escribas. Las pantallas vienen en inglés y vietnamita.

**Recuerda las cosas**

- Tu cerebro es una carpeta markdown con memoria a largo plazo, una Wiki y fuentes en bruto (Sources). Obsidian puede abrirla.
- Un grafo de conocimiento muestra cómo se enlazan tus notas con `[[wikilink]]`. Funciona sin conexión.
- Después de cada chat, NAOTA anota lo que vale la pena guardar: recuerdos, páginas de wiki, habilidades. Cada pasada es un commit de git, así que un toque lo deshace.
- Respalda cada cerebro en un repositorio privado de GitHub, en ambos sentidos.

**Trabaja mientras no estás**

- **Tasks**: describe un objetivo con palabras normales. La IA lo redacta, elige quién lo hace, lo ejecuta en segundo plano y solo te pregunta si algo va mal.
- **Bucles y recordatorios**: tareas con temporizador, a una hora fija o con un horario cron. Cada una revisa su propio resultado.
- **Agentes y flujos de trabajo**: ayudantes con su propia memoria, encadenados en pasos que se revisan entre sí.
- **Chatbots**: pon un agente frente a tus clientes en Telegram, Slack, WhatsApp, Lark o Zalo. Sus chats llegan a una sola bandeja y puedes tomar el control cuando quieras.

**Conecta tus herramientas**

- Una tienda de conexiones. Un servicio puede tener varias cuentas, cada una con su propio nivel de permiso, y NAOTA bloquea lo que pase de ese nivel.
- Añade conocimiento como habilidad (skill) o una herramienta Python real como plugin. Todos los cerebros pueden usar ambas.
- Crea imágenes con el plan de ChatGPT en el que iniciaste sesión.
- Mira tokens y coste por día y por proveedor, con tus propios chats separados del trabajo de fondo.

![Un tablero de tareas de noche: las tarjetas pasan solas de Queued a Running, a Review y a Done, y por la mañana llega un informe a Telegram](../../assets/diagrams/background-work.svg)

**Cómo encajan las piezas**

```mermaid
flowchart TB
    In["Tú: panel, voz, Telegram, Zalo, CLI"] --> Core["Servidor NAOTA (FastAPI)"]
    Jobs["Tareas, bucles, recordatorios"] --> Core
    Core --> Pick{"¿Qué cerebro?"}
    Pick --> Plans["CLI de planes: Claude Code, Codex, Grok Build, Antigravity"]
    Pick --> Keys["Cerebros por API: OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama"]
    Plans --> Hub["MCP Hub: una caja de herramientas para todos los cerebros"]
    Keys --> Hub
    Hub --> Brain[("Second Brain: memoria, wiki, fuentes")]
    Hub --> Apps["Tus servicios: ventas, anuncios, calendario, correo"]
```

El servidor vive en `server/`. El panel es HTML, CSS y JavaScript simples en `dashboard/`, sin paso de compilación, así que sigue siendo ligero en un VPS pequeño. Los textos de pantalla están en `dashboard/i18n/`. Cada cerebro es una carpeta en `brains/<brain name>/`.

## Otras formas de instalar

> 🔒 El cerebro de IA tiene **todos los permisos** en la máquina donde corre. Por eso, cuando NAOTA es accesible desde internet (Docker, VPS, Hostinger), **siempre pide iniciar sesión**. La primera pantalla te pide crear una cuenta o entrar.

### Hostinger Docker Manager: tu propio dominio y HTTPS en un clic

> 🛒 **¿Aún no tienes VPS?** [Consigue un VPS de Hostinger aquí](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Trae Docker Manager, así que NAOTA se instala en un clic.

En el VPS, abre **Docker Manager → Compose → URL**, pega este enlace y pulsa **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

El cuadro **Environment** necesita tres campos: `DOMAIN_NAME`, `NAOTA_ADMIN_USER` y `NAOTA_ADMIN_PASSWORD`. Puedes añadir `NAOTA_AUTO_UPDATE=true` si quieres que NAOTA se actualice solo cada día.

`DOMAIN_NAME` permite que el Traefik de Hostinger te dé HTTPS:

- **Dirección gratis:** `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. El hostname está en hPanel → VPS, por ejemplo `naota.srv1234567.hstgr.cloud`.
- **Tu propio dominio:** `DOMAIN_NAME=example.com`, y luego apunta un registro A a la IP del VPS.

Dale de uno a tres minutos para el certificado y abre `https://<DOMAIN_NAME>`. Un VPS Ubuntu limpio sin Traefik puede usar el mismo enlace: el `naota-gateway` incluido (Caddy) obtiene el certificado por su cuenta cuando los puertos 80 y 443 están libres.

Haz estas tres cosas una sola vez:

1. **Haz pública la imagen:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Crea el administrador:** rellena `NAOTA_ADMIN_USER` y `NAOTA_ADMIN_PASSWORD`, o abre la app justo después de desplegar y créalo. Mientras no exista un administrador, quien abra el enlace primero puede crearlo. Luego activa 2FA ([Seguridad y cuentas](../../en/14-security-and-accounts.md)).
3. **Conecta un cerebro:** abre la página **Models** e inicia sesión.

Más ayuda: [DEPLOY.en.md](../../../DEPLOY.en.md).


### Docker en cualquier VPS, sin clonar nada

> 🛒 **¿Necesitas un VPS?** Un [VPS de Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) también sirve para esto.

```bash
# Necesita Docker. ¿Aún no lo tienes?  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # opcional: entra en Claude una vez
docker compose up -d                                          # descarga la imagen y arranca
```

Abre `http://<vps-ip>:7777` y define de inmediato el nombre y la contraseña del administrador (8 caracteres o más). También puedes fijar `NAOTA_ADMIN_USER` y `NAOTA_ADMIN_PASSWORD` de antemano. Después activa 2FA.

¿Sin dominio pero quieres entrar desde fuera? Ejecuta `docker compose --profile tunnel up -d` y luego `docker compose logs tunnel | grep trycloudflare` te muestra un enlace HTTPS.


### Linux o macOS sin Docker

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

El script instala Python, Node y los cerebros CLI, crea un venv, hace que NAOTA arranque con la máquina e imprime la dirección que debes abrir.

🍎 **En un Mac, ábrelo como una app:** haz doble clic en `NAOTA.app` (o `Start NAOTA.command`). `./install.sh` también hace que NAOTA arranque al iniciar sesión y abra el panel. Para quitarlo: `./bin/naota-autostart.sh uninstall`. Más en [bin/README.md](../../../bin/README.md).


### Windows, en tu propio PC

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` lo hace todo de una vez: Python, el venv y las librerías, los cuatro cerebros de plan (`claude`, `codex`, `agy`, `grok`), el archivo `.env`, liberar el puerto 7777 y arrancar el servidor. Al final muestra una tabla con los cerebros listos. Si tu PC no tiene `winget`, instala tú mismo Python 3.12 (marca "Add python.exe to PATH") y Node.js LTS, y vuelve a ejecutarlo.

```
Start with a window and a live log:  setup.bat
Start quietly after that:            start-naota.vbs   (log in server\naota.log)
Stop:                                stop-naota.bat
Dashboard:                           http://localhost:7777
```

🪟 **Ábrelo como una app:** después de la primera vez, haz doble clic en **`NAOTA.bat`**. El servidor arranca sin verse y el panel se abre en **su propia ventana**, con su propio botón en la barra de tareas. El instalador también hace que NAOTA arranque al iniciar sesión. Para quitarlo, ejecuta `naota-autostart.bat uninstall` o usa el botón en Settings (Ajustes).


### Más de un NAOTA en el mismo VPS

Cada copia guarda sus propios cerebros, ajustes y cuentas. Solo cambian tres valores de una copia a otra: `NAOTA_NAME`, `NAOTA_HOST_PORT` y `DOMAIN_NAME`.

- **Hostinger:** despliega `docker-compose.hostinger.yml` otra vez como un stack nuevo y rellena esos tres.
- **Tu propio VPS:** arranca el proxy compartido `docker-compose.proxy.yml` una vez para toda la máquina. Luego dale a cada copia su propia carpeta con `docker-compose.multi.yml`. El proxy encuentra las copias nuevas y consigue su SSL por su cuenta.
- **Sin Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

La guía completa está en [DEPLOY.en.md](../../../DEPLOY.en.md).


## Primeros pasos tras instalar

La primera vez que abres NAOTA, una guía corta te lleva por cuatro pasos, en el idioma de tu navegador:

1. **Cuenta de administrador.** Obligatoria en un servidor público, para que los extraños se queden fuera.
2. **Elige un cerebro.** Entra una vez con un plan, o pega una clave API. La tarjeta de Claude Code tiene un interruptor **Powered by** (Funciona con): tu plan con sesión iniciada, o una clave API de Anthropic.
3. **Elige un modelo.** Puedes cambiar de proveedor más tarde y conservar todas las funciones.
4. **Añade conexiones** si quieres. Abre **Connections**, elige un servicio y pega una clave o escanea un código QR. Desde entonces NAOTA informa con cifras reales de ese servicio.

## Cómo moverte por la app

Las páginas se reparten en **6 grupos** en el lado izquierdo de la pantalla. Las menos usadas (Command line, Plugins, Integrations, Saved logins, Shared links) esperan bajo **Advanced** en el menú de la cuenta, abajo. Cada página tiene una guía en [docs/en/](../../en/README.md).

| Grupo | Páginas | Para leer más |
|---|---|---|
| **Your brain** | Brain map, Chat, Documents, Memory | [Chat y voz](../../en/02-chat-and-voice.md) · [Grafo de conocimiento](../../en/03-knowledge-graph.md) · [Sesiones](../../en/04-sessions.md) · [Archivos](../../en/05-file-manager.md) · [Autoaprendizaje](../../en/22-self-learning.md) |
| **Your team** | Assistants, Team chats, Chatbots, Know-how, Web browser | [Agentes y flujos](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [Conversaciones con clientes](../../en/28-customer-conversations.md) · [Habilidades](../../en/06-skills.md) · [Navegador](../../en/38-browser.md) |
| **Jobs** | Tasks, Office | [Tareas](../../en/21-kanban-work.md) · [Tareas periódicas y recordatorios](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, My channels | [Conexiones y datos del negocio](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Command line, Plugins, Integrations, Saved logins, Shared links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) · [Bóveda de sesiones](../../en/33-login-vault.md) |
| **Setup** | Models, Preferences, My account | [Modelos y motores](../../en/10-models-and-engines.md) · [Primeros pasos](../../en/01-getting-started.md) · [Seguridad y cuentas](../../en/14-security-and-accounts.md) · [Uso y coste](../../en/23-usage-and-cost.md) · [NAOTA CLI](../../en/24-cli.md) |

También vale la pena: [Second Brain: memoria, Wiki e INGEST](../../en/13-second-brain.md) · [Respaldo en GitHub](../../en/18-github-backup.md) · [Tareas y Dataview en notas](../../en/19-tasks-and-dataview.md) · [Marca y dominio propio](../../en/15-branding-and-domains.md) · [Solución de problemas](../../en/17-troubleshooting.md)

Cosas para probar el primer día:

- **Pregunta por cifras:** *"¿Cómo van las ventas hoy frente a ayer?"* NAOTA consulta la conexión adecuada y responde con cifras reales y alguna sugerencia.
- **Dale un archivo:** suelta un documento o una nota. NAOTA lo resume, saca los puntos clave, los añade a la Wiki y propone los siguientes pasos.
- **Delega un trabajo:** en **Tasks**, pulsa **Give Naota a task** (Dale una tarea a Naota) y escribe algo como *"resume las ventas de esta semana, busca el stock que se mueve lento y escribe tres publicaciones para venderlo"*. Planifica el trabajo, lo ejecuta y te informa.
- **Crea un recordatorio:** *"cada día laborable a las 8:30, recuérdame revisar el presupuesto de anuncios"*. Dilo en el chat; lo verás en la lista de tareas periódicas de la página Tasks.
- **Usa tu voz:** pulsa el micrófono, o activa el modo manos libres, y habla.

## Ajustes en .env

NAOTA funciona con todas las líneas vacías. Copia `env.example` a `.env` y añade solo lo que necesites. Cada variable está explicada en [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Variable | Qué hace | Valor por defecto |
|---|---|---|
| `NAOTA_HOST` | Dirección donde escucha. `127.0.0.1` = solo esta máquina, `0.0.0.0` = abierta a la red | `127.0.0.1` |
| `NAOTA_PORT` | Puerto | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` o `0` para forzar el inicio de sesión o quitarlo (por defecto está activo cuando el servidor es público) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Crea el administrador al desplegar | - |
| `NAOTA_ALLOWED_HOSTS` | Nombres de host extra que se aceptan (protege contra CSRF y DNS rebinding) | localhost + tu dominio |
| `NAOTA_STATE_DIR` | Dónde se guardan ajustes, sesiones y la clave de cifrado | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | La carpeta que contiene todos los cerebros | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` desactiva los plugins que añadiste tú (ejecutan Python real en el servidor) | *(activo)* |
| `TTS_VOICE` / `TTS_RATE` | Qué voz de Edge TTS habla y a qué velocidad | `en-US-EmmaMultilingualNeural` / `+5%` |

## Seguridad

- En un servidor público, nada funciona hasta que inicias sesión, porque el cerebro tiene todos los permisos en la máquina.
- 2FA con una app de autenticación, límite de intentos fallidos, contraseñas de 8 caracteres o más, cookies `Secure` bajo HTTPS y sesiones que caducan a los 30 días.
- Las peticiones de escritura desde un origen desconocido se rechazan (protección contra CSRF y DNS rebinding).
- Las claves API, los tokens OAuth y los tokens de bots en `settings.json` se cifran con una clave propia de cada máquina.
- Los plugins que añades se cargan por defecto, pero cada uno sigue apagado hasta que lo enciendes en la app. `NAOTA_ENABLE_USER_PLUGINS=false` los apaga todos.
- Los niveles de permiso de las conexiones los aplica NAOTA, no se dejan en manos del modelo. Una cuenta de solo lectura no puede enviar, pagar ni publicar.

¿Encontraste un fallo de seguridad? Sigue [SECURITY.md](../../../SECURITY.md) en vez de abrir un issue público.

## Actualizaciones

En la app, pulsa el número de versión abajo a la izquierda para abrir **Releases** y luego pulsa **Update right away**. Verás una barra de progreso y podrás volver atrás si la versión nueva da problemas. En un VPS: `cd naota && ./update.sh` descarga la imagen nueva y reinicia. Tus datos en los volúmenes se quedan.

## Cuando algo falla

| Lo que ves | Qué hacer |
|---|---|
| La página Models dice que falta un CLI, pero lo instalaste | **Reinicia NAOTA.** El programa en marcha todavía tiene su PATH antiguo. |
| El puerto 7777 está ocupado y la versión nueva no arranca | Detén primero la anterior (`stop-naota.bat`, o termina su proceso) y vuelve a arrancar. |
| Hostinger no puede descargar la imagen | Haz **Public** el paquete de GHCR y espera a que termine la compilación en GitHub. |
| Un cerebro dice que no tiene sesión iniciada | Ve a **Models**, abre la tarjeta de ese proveedor e inicia sesión. |

Más soluciones en [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

## Qué hay en este repositorio

```
naota/
├── server/          # El backend: cerebros, conexiones, tareas de fondo, canales, memoria
├── dashboard/       # Las pantallas (JavaScript simple, sin compilación)
│   └── i18n/        # Textos de pantalla, un archivo JSON por idioma
├── brains/          # Todos los Second Brain (el primero es brains/Brain Default)
├── system/          # Viene con la app: plugins incluidos, habilidades del sistema, lista de conexiones
├── docs/            # Guías: inglés en docs/en/, traducciones en docs/i18n/
├── tests/           # Pruebas en Python y JavaScript (python tests/run.py)
├── install.sh, install.ps1, update.sh   # scripts de instalación y actualización
├── Dockerfile, docker-compose*.yml      # la configuración de contenedores
└── CLAUDE.md        # El prompt de sistema con el que funciona NAOTA
```

## Idiomas

| Parte | Idiomas |
|---|---|
| **Respuestas de NAOTA** | Cualquier idioma. Responde en el idioma en que escribes, o en el que fijes en Preferences |
| **Pantallas y mensajes del servidor** | 🇬🇧 English · 🇻🇳 Tiếng Việt, elegido por dispositivo hasta que escojas uno |
| **Lista de conexiones, plugins, archivos iniciales de un cerebro nuevo** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **Esta página y la guía rápida** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Guías completas** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Un idioma nuevo necesita datos, no código: una entrada en `server/lang_registry.py` y un `dashboard/i18n/<code>.json`, más `system/mcp-catalog.<code>.json` si quieres. Lo que aún no esté traducido se muestra en inglés. ¿Quieres ayudar? Mira [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

## Cómo colaborar

Los reportes de errores, ideas, traducciones y pull requests son bienvenidos, en inglés o vietnamita.

- [CONTRIBUTING.md](../../../CONTRIBUTING.md): prepara una copia de desarrollo, ejecuta las pruebas (`python tests/run.py`) y sigue el estilo del código.
- [ARCHITECTURE.md](../../../ARCHITECTURE.md): cómo se conectan las piezas, con un mapa de los módulos del servidor.
- [Formularios de issues](https://github.com/vuongtex/naota/issues/new/choose): reporta un error, pide una función, ofrece una traducción.

Respeta el [Código de conducta](../../../CODE_OF_CONDUCT.md) y reporta los problemas de seguridad en privado, como explica [SECURITY.md](../../../SECURITY.md).

Si NAOTA te sirve, una ⭐ en el repositorio ayuda a que otros lo encuentren.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## Licencia

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Todos los derechos reservados. Los miembros de la comunidad NAOTA pueden descargar, instalar y usar NAOTA gratis. Consulta [LICENSE](../../../LICENSE).

NAOTA se comunica con cerebros y herramientas hechos por otros: [Claude Code](https://claude.com/claude-code) y el [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) de Anthropic, [Codex CLI](https://developers.openai.com/codex/cli) de OpenAI, [Grok Build](https://x.ai) de xAI, [Antigravity](https://antigravity.google) de Google, y las API de [OpenRouter](https://openrouter.ai), [Google Gemini](https://ai.google.dev), [Groq](https://groq.com) y [Ollama](https://ollama.com). Todas las conexiones funcionan sobre el [Model Context Protocol](https://modelcontextprotocol.io).

<p align="center">Hecho con ☕ en Vietnam por <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b></p>
