<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logo de NAOTA">

# NAOTA

### Un agente de IA que vive en tu propio equipo. Le cambias el cerebro cuando quieras, y su Second Brain sabe un poco más cada día.

Funciona en tu portátil o en un VPS pequeño. Puedes hablarle en voz alta. Elige Claude, ChatGPT, Grok, Gemini u otro de los 15 proveedores. Si cambias de proveedor, no pierdes ninguna herramienta. Y mientras tú duermes, él sigue trabajando por detrás.

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<b>🌐 Disponible en 12 idiomas</b><br><br>
<a href="../../../README.en.md"><img src="../../assets/flags/gb.svg" width="30" alt="English" title="English"></a>
<a href="../vi/README.md"><img src="../../assets/flags/vn.svg" width="30" alt="Tiếng Việt" title="Tiếng Việt"></a>
<a href="../zh/README.md"><img src="../../assets/flags/cn.svg" width="30" alt="简体中文" title="简体中文"></a>
<img src="../../assets/flags/es.svg" width="30" alt="Español" title="Español">
<a href="../ja/README.md"><img src="../../assets/flags/jp.svg" width="30" alt="日本語" title="日本語"></a>
<a href="../hi/README.md"><img src="../../assets/flags/in.svg" width="30" alt="हिन्दी" title="हिन्दी"></a>
<a href="../pt-BR/README.md"><img src="../../assets/flags/br.svg" width="30" alt="Português" title="Português"></a>
<a href="../ko/README.md"><img src="../../assets/flags/kr.svg" width="30" alt="한국어" title="한국어"></a>
<a href="../ru/README.md"><img src="../../assets/flags/ru.svg" width="30" alt="Русский" title="Русский"></a>
<a href="../de/README.md"><img src="../../assets/flags/de.svg" width="30" alt="Deutsch" title="Deutsch"></a>
<a href="../fr/README.md"><img src="../../assets/flags/fr.svg" width="30" alt="Français" title="Français"></a>
<a href="../id/README.md"><img src="../../assets/flags/id.svg" width="30" alt="Bahasa Indonesia" title="Bahasa Indonesia"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · 🇪🇸 **Español** · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Ayuda a traducir](../../../CONTRIBUTING.md#translations)

[Empezar ya](#-empezar-ya) · [Por qué Naota](#-por-qué-elegir-naota) · [Cerebros](#-15-cerebros-y-las-mismas-herramientas) · [Qué hace](#-lo-que-puede-hacer) · [Instalar](#-cómo-instalarlo) · [Guías](../../en/README.md)


</div>

> 🌍 Esta página es una traducción de la versión en inglés ([README.en.md](../../../README.en.md)). Naota te responde en el idioma en que le escribas. La interfaz, de momento, está en inglés y en vietnamita. Las guías completas están en inglés ([docs/en](../../en/README.md)). Si encuentras un error, puedes ayudar a corregirlo ([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ Empezar ya

**Lo más fácil: que tu propia IA lo instale por ti.** Pasa el enlace de este repositorio a Claude Code o a Codex en tu equipo y dile *"install NAOTA for me"* (instálame NAOTA). Solo tiene que ejecutar un comando:

| Equipo | Un solo comando lo instala todo |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Luego abre **http://localhost:7777**. El instalador pone Python, los cuatro cerebros CLI de suscripción (`claude`, `codex`, `agy`, `grok`) y un archivo `.env`. Después arranca el servidor. Para entrar en cada cerebro ya no hace falta escribir comandos: lo haces **en la página Models del panel**.

> [!NOTE]
> ¿Has instalado otra CLI **cuando Naota ya estaba en marcha**? **Reinicia Naota.** Un proceso que ya corre guarda el PATH que tenía al empezar. Por eso no ve una CLI que se instaló más tarde.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Terminal animada: el instalador de una línea pone Python, los cuatro cerebros CLI de suscripción y un .env, y al final avisa de que Naota funciona en http://localhost:7777">
</p>

---

## 🤔 ¿Por qué elegir Naota?

NAOTA **no es** un simple chatbot. Es una **IA con agentes que tú mismo alojas**, en tu equipo o en tu VPS. Lee y escribe archivos. Usa herramientas a través de MCP. Ejecuta skills. Deja trabajos en cola para hacerlos por detrás y se pone tareas con horario. Todo eso se maneja desde un **panel que obedece a tu voz**. Y detrás hay un **Second Brain** (memoria + wiki) que guarda lo que va aprendiendo.

### La trampa de la que nadie habla

Imagina que usas la misma app de IA todos los días durante un año. Mira todo lo que se ha quedado dentro:

- **Cientos de chats**, con las decisiones y el contexto que fuiste aclarando.
- **Lo que recuerda de ti**: quién eres, cómo trabajas y qué vende tu negocio.
- **Instrucciones, asistentes y proyectos a medida**: horas de ajustes para que salgan bien.
- **Agentes y tareas automáticas** que solo corren dentro de esa plataforma.

Todo eso está en los servidores de esa empresa, guardado a su manera. Un día sale un modelo mejor en otra parte. Lo puedes probar, pero no puedes llevarte tu trabajo. La app nueva no sabe nada de ti. Tus instrucciones no pasan. Tu historial se queda atrás. Y si te dejan exportar, casi siempre recibes un montón de chats sueltos, no una memoria que otra herramienta pueda usar.

Así que te quedas. No porque el modelo viejo siga siendo el mejor, sino porque irte es volver a empezar de cero. Y si la empresa sube el precio, pone más límites, retira un modelo o bloquea tu cuenta, no tienes salida.

### Naota hace lo contrario: el modelo se alquila, el cerebro es tuyo

En Naota, el modelo es una pieza que se cambia. Todo lo que vas creando se queda contigo, en archivos que puedes abrir:

| Lo que vas creando | Dónde se guarda | Formato |
|---|---|---|
| **Chats** | `conversations.db` en tu equipo o tu VPS, un único almacén sin importar qué cerebro respondió | SQLite, con búsqueda en todo el texto |
| **Lo que sabe de ti** | `memory/` dentro de tu cerebro: `MEMORY.md` y un archivo por cada dato | Markdown |
| **Conocimiento** | las carpetas Wiki y Sources de tu cerebro | Markdown, se abre con Obsidian |
| **Skills** | `skills/<name>/SKILL.md` | Markdown |
| **Agentes y flujos de trabajo** | `agents/*.md`, `workflows/*.md` | Markdown con front matter |
| **Bucles y recordatorios** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Qué ganas con esto:

- **¿Sale un modelo nuevo? Lo eliges en la página Models y sigues.** Usa la misma memoria, los mismos skills, agentes y flujos, y las mismas conexiones del MCP Hub. No hay que mudar nada ni montar nada otra vez.
- **Varios cerebros a la vez.** Uno potente para charlar, otro más barato para el trabajo de fondo, y un modelo Ollama local para tus notas privadas. Todos sobre el mismo cerebro.
- **Se lee sin Naota.** Tu cerebro es una carpeta de archivos markdown. Ábrela con Obsidian o con cualquier editor. Si mañana Naota dejara de existir, tu conocimiento seguiría ahí, en texto normal.
- **Con versiones y fácil de mover.** Cada vez que aprende algo se guarda un commit de git, y lo deshaces con un toque. Además, el cerebro entero puede sincronizarse con un repositorio privado tuyo en GitHub, para usarlo en el portátil y en el VPS.
- **Tus datos no salen de tus máquinas.** No hay una nube de Naota en medio. Cada petición va solo al proveedor de modelo que elegiste para ella. Con un modelo Ollama local, ni siquiera sale de tu equipo.

### Naota comparado con un chatbot normal

| | Un chatbot normal | **NAOTA** |
|---|---|---|
| **Cerebro** | Atado a un solo modelo, cada mensaje es una llamada a la API que no recuerda nada | **Se cambia**: 15 proveedores, todos con las mismas herramientas, MCP, skills y sesiones, también modelos que corren en tu propio equipo con Ollama |
| **Memoria** | Lo olvida todo al cerrar la sesión | **Un Second Brain vivo** que te recuerda y crece con cada charla |
| **Datos** | Se los inventa o no los tiene | **Cifras reales** de las conexiones que añadas (ventas, anuncios, calendario, correo, mensajería) |
| **Trabajo** | Responde y se queda quieto | **Bucles de fondo, recordatorios y una cola de tareas que lleva la IA**, y luego te cuenta el resultado |
| **Interfaz** | Una caja de chat | Panel + grafo de conocimiento + **voz sin manos** + Telegram, Slack, WhatsApp, Zalo + una CLI |
| **Tu trabajo** | Se queda en los servidores de la empresa, a su manera | **Archivos normales en tu equipo**: historial, memoria, skills, agentes y flujos pasan a cualquier modelo nuevo |
| **Dónde corre** | En la nube de otro | **Alojado por ti**: [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) con un clic, Docker o cualquier VPS |

> 💡 **La idea de fondo: lo que sabe hacer está en Naota, no en el modelo.** Todos los cerebros reciben la misma caja de herramientas a través de un centro de conexiones común (el MCP Hub). Pasar de Claude a Gemini no te quita nada, salvo la terminal (shell), que solo tienen los motores CLI.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Diagrama animado: un mensaje de chat entra en Naota, que escoge la herramienta más pequeña que resuelve la tarea, desde responder directamente hasta poner una tarea en cola o crear un agente, un flujo de trabajo, un recordatorio o un bucle">
</p>

---

## 🧠 15 cerebros y las mismas herramientas

El cerebro se elige en la página **Models**, y puedes cambiarlo cuando quieras. Hoy Naota funciona con **15 proveedores**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Diagrama animado: el núcleo de Naota en el centro, rodeado de sus herramientas (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins); los cerebros se van conectando por turnos y todas las herramientas siguen encendidas">
</p>

| Cerebro | Cómo pagas | Terminal, web, subagentes |
|---|---|---|
| **Claude Code** | Tu plan de Claude, o una clave de API de Anthropic | ✅ |
| **ChatGPT** (con Codex) | Tu plan de ChatGPT | ✅ |
| **Grok Build** | Tu suscripción SuperGrok o X Premium+ | ✅ |
| **Antigravity CLI** | Tu plan de Google (los mismos modelos que el IDE Antigravity, Claude incluido) | Terminal ✅ |
| **OpenRouter** | Clave de API (cientos de modelos con una sola clave) | con las herramientas de Naota |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | Clave de API | con las herramientas de Naota |
| **Ollama Cloud** · **Ollama en este equipo** | Clave de API, o gratis en tu propio hardware | con las herramientas de Naota |
| **Cualquier endpoint compatible con OpenAI o con Anthropic** | Lo que pida ese endpoint o ese revendedor | con las herramientas de Naota |
| **Muse** (Meta, a través de Muse Gateway) | Tus cuentas de Muse, conectadas pegando una cookie (no oficial) | con las herramientas de Naota |

Cualquier cerebro puede usar tus servidores MCP conectados, leer y escribir en el cerebro, ejecutar skills, poner trabajo en el Kanban y crear agentes, flujos, bucles y recordatorios. Los motores CLI, además, ejecutan **comandos de terminal**, **buscan y leen páginas web** y **lanzan subagentes en paralelo**.

> [!WARNING]
> **Antes de dejar que una suscripción trabaje por detrás, lee esto.** Anthropic limita Claude Pro/Max a un **uso personal normal** de Claude Code. El trabajo de fondo continuo (bucles, recordatorios, tareas del Kanban, chatbots), usarlo en un VPS o compartir una cuenta entre varias personas queda fuera de ese uso. Por eso existe el riesgo de que **bloqueen la cuenta**, aunque de momento nadie lo ha contado con Naota. Si te pasa, avisa al desarrollador en [Issues](https://github.com/vuongtex/naota/issues/new/choose). Naota nunca lee tu token de sesión: ejecuta el binario `claude` real. Aun así, eso no convierte en legítimo un uso de fondo las 24 horas. Para ir sobre seguro, pon Claude Code a funcionar con una **clave de API** en la página Models, o manda el **modelo del trabajo de fondo** a otro proveedor. Lo mismo vale para el plan de xAI. Mira `server/claude_auth.py`.

---

## ✨ Lo que puede hacer

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Grafo de conocimiento animado: las notas y sus enlaces aparecen uno a uno mientras el Second Brain pasa de unas pocas notas a más de mil">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Habla con él
- **Voz sin manos**: tú hablas, Naota escucha y te contesta en voz alta (Edge TTS gratis por defecto, o OpenAI y ElevenLabs).
- **Sesiones de chat** que puedes guardar, volver a abrir y buscar por cualquier palabra. Las sesiones largas se resumen en lugar de cortarse.
- **Telegram, Slack, WhatsApp, Zalo, una CLI y un panel web**, todos hablando con el mismo Naota ([cómo configurar Slack y WhatsApp](../../en/29-slack-whatsapp.md)).
- **Cualquier idioma**: Naota te contesta en el idioma en que escribes. La interfaz viene en inglés y en vietnamita.

### 🧠 No se le olvida nada
- **Second Brain**: una carpeta de notas markdown (se abre con Obsidian) con memoria a largo plazo, una Wiki y las fuentes en bruto (Sources).
- **Grafo de conocimiento** con tus notas unidas por `[[wikilink]]`, sobre un lienzo claro que funciona sin internet.
- **Aprende solo**: después de cada charla, Naota saca recuerdos, conocimiento para la wiki y skills. Cada vez que aprende se guarda un commit de git, así que **se deshace con un toque**.
- **Copia en GitHub**: cada cerebro se sincroniza en los dos sentidos con un repositorio privado, para usarlo en el portátil y en el VPS.

</td>
<td width="50%" valign="top">

### ⚙️ Sigue trabajando mientras duermes
- **Tasks (Kanban)**: le das un objetivo con tus palabras. La IA escribe qué hay que hacer, elige quién lo hace, lo ejecuta por detrás y solo te llama si algo se tuerce.
- **Bucles y recordatorios**: trabajos de fondo cada cierto tiempo, a una hora fija o con una expresión cron. Cada uno revisa su propio trabajo.
- **Agentes y flujos de trabajo**: asistentes expertos con memoria propia, que se encadenan en flujos de varios pasos con comprobación.
- **Chatbots**: pon a un agente a atender a tus clientes en su propio bot de Telegram, Slack, WhatsApp, Lark o Zalo, con una bandeja común donde puedes tomar el control.

### 🔌 Lo conectas con todo
- **Tienda de conexiones MCP** con varias cuentas por servicio y tres niveles de permiso que Naota **hace cumplir sí o sí**.
- **Skills y plugins**: añades una carpeta y ya tienes un saber hacer nuevo (skill) o una herramienta Python nativa (plugin) para todos los motores.
- **Crea imágenes** con el plan de ChatGPT en el que ya tienes la sesión abierta.
- **Control del consumo**: tokens y coste por día y por proveedor, separando lo que pediste tú de lo que se ejecutó solo.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Tablero Kanban animado de noche: las tareas pasan solas de Queued a Running, a Review y a Done, y por la mañana llega un informe a Telegram">
</p>


## 🏗️ Cómo funciona por dentro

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

- **Servidor (backend):** Python FastAPI en `server/`. Motores (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), herramientas (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), trabajo de fondo (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), idiomas y formatos regionales (`lang.py`, `lang_registry.py`, `localefmt.py`).
- **Pantallas (frontend):** HTML/CSS/JS sencillo en `dashboard/`. Sin framework y sin paso de compilación, así va ligero en un VPS pequeño. Los textos de la interfaz están en `dashboard/i18n/`.
- **Second Brain:** una carpeta de notas markdown en `brains/<brain name>/`.

---

## 🚀 Cómo instalarlo

> [!IMPORTANT]
> Naota maneja un cerebro de IA con **todos los permisos** en la máquina. Cuando está abierto a internet (Docker, VPS, Hostinger), Naota **pide iniciar sesión por su cuenta**: al abrir la app ves una pantalla para crear una cuenta o entrar, y nadie puede usarlo sin contraseña.

<details open>
<summary><b>Opción 1: Docker Manager de Hostinger (dominio + HTTPS, con un clic)</b></summary>

> 🛒 **¿Aún no tienes VPS?** [Consigue un VPS de Hostinger aquí](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Ya trae Docker Manager, así que Naota se instala con un clic. Cuando esté listo, vuelve a estos pasos.

En tu VPS de Hostinger ve a **Docker Manager → Compose → URL**, pega el archivo de Hostinger y pulsa **Deploy** (desplegar):

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

En la caja **Environment** solo hacen falta tres campos: `DOMAIN_NAME`, `NAOTA_ADMIN_USER` y `NAOTA_ADMIN_PASSWORD`. Si quieres, añade también `NAOTA_AUTO_UPDATE` (ponlo en `true` y Naota se actualiza solo cada día).

Rellena `DOMAIN_NAME` para que el Traefik de Hostinger te dé HTTPS:
- **Enlace gratis** (sin comprar dominio): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud` (el nombre del host está en hPanel → VPS, por ejemplo `naota.srv1234567.hstgr.cloud`).
- **Tu propio dominio:** `DOMAIN_NAME=example.com` y crea un registro A que apunte a la IP del VPS.

Espera de 1 a 3 minutos a que llegue el certificado y abre `https://<DOMAIN_NAME>`. ¿Tu VPS no tiene Traefik (una imagen limpia de Ubuntu 26)? Usa el mismo enlace: el `naota-gateway` incluido (Caddy) saca el certificado él solo si los puertos 80/443 están libres.

**Solo tienes que hacer esto una vez (tres pasos):**
1. **Haz pública la imagen de GHCR:** GitHub → repositorio → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Crea la cuenta de administrador:** rellena `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` (lo más recomendable), o abre la app nada más desplegar y créala tú. Mientras no haya administrador, la primera persona que abra el enlace puede crearlo. Después **activa la 2FA** ([Seguridad y cuentas](../../en/14-security-and-accounts.md)).
3. **Entra en un cerebro** desde la página **Models**.

Más detalles y soluciones: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Opción 2: Docker en cualquier VPS (sin clonar nada)</b></summary>

> 🛒 **¿Te falta un VPS?** Un [VPS de Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) también sirve para esta opción.

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Abre `http://<vps-ip>:7777` y crea enseguida el usuario y la contraseña de administrador (8 caracteres como mínimo). También puedes dejar `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` puestos de antemano en el entorno. Luego activa la 2FA.

Para entrar desde fuera sin dominio: `docker compose --profile tunnel up -d`, y después `docker compose logs tunnel | grep trycloudflare` te muestra un enlace HTTPS.

</details>

<details>
<summary><b>Opción 3: Linux o macOS sin usar Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

El script instala Python, Node y los cerebros CLI. También crea un venv, deja un servicio que arranca al encender el equipo y te muestra la dirección.

🍎 **En macOS, ábrelo como una app:** haz doble clic en `NAOTA.app` (o en `Start NAOTA.command`). Con `./install.sh`, Naota arranca al iniciar sesión y abre el panel (para quitarlo: `./bin/naota-autostart.sh uninstall`). Detalles: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Opción 4: Windows (tu ordenador personal)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` lo hace todo de una vez: Python, el venv y las librerías, los cuatro cerebros CLI de suscripción (`claude`, `codex`, `agy`, `grok`), el `.env`, deja libre el puerto 7777 y arranca el servidor. Al final te enseña una tabla con los cerebros que ya están listos. Si no tienes `winget`, instala antes a mano Python 3.12 (marca "Add python.exe to PATH") y Node.js LTS, y vuelve a ejecutarlo.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Ábrelo como una app:** después de la primera vez, haz doble clic en **`NAOTA.bat`**. El servidor arranca por detrás y el panel se abre en **una ventana propia**, con su propio icono en la barra de tareas. El instalador hace que Naota arranque al iniciar sesión y abra el panel (para quitarlo: `naota-autostart.bat uninstall` o el botón en Settings).

</details>

<details>
<summary><b>Varias copias de Naota en un mismo VPS</b></summary>

Cada copia tiene sus propios cerebros, ajustes y cuentas, sin mezclarse. Entre una y otra solo cambian tres valores: `NAOTA_NAME`, `NAOTA_HOST_PORT` y `DOMAIN_NAME`.

- **Hostinger:** vuelve a desplegar `docker-compose.hostinger.yml` como una segunda pila (stack) y rellena esos tres campos.
- **VPS que gestionas tú:** pon en marcha una vez el proxy común `docker-compose.proxy.yml` para toda la máquina. Luego da a cada copia su propia carpeta con `docker-compose.multi.yml`. El proxy encuentra solo las copias nuevas y pide el SSL por su cuenta.
- **Sin Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Todos los pasos, uno a uno: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 La primera vez

Al abrir Naota, un asistente te guía paso a paso en el idioma de tu navegador:

1. **Cuenta de administrador**: obligatoria si está abierto a internet, para que no entren desconocidos.
2. **Elige un cerebro**: entra una vez con una suscripción o pega una clave de API. La tarjeta de Claude Code tiene un interruptor **"Runs on"** (funciona con) para elegir entre el plan con el que entraste y una clave de API de Anthropic.
3. **Elige un modelo**: si luego cambias de proveedor, no pierdes funciones (salvo los comandos de terminal, que solo tienen los motores CLI).
4. **Añade conexiones** (si quieres): abre **Connections**, elige un servicio y pega una clave o escanea un código QR. A partir de ahí, Naota te da cifras reales de ese servicio.

---

## 📖 Usar Naota en el día a día

La barra de la izquierda reparte las páginas en **6 grupos** y los enseña todos a la vez. Solo **Advanced** va plegado: haz clic en su nombre para abrirlo. Cada página tiene su guía en [docs/en/](../../en/README.md).

| Grupo | Páginas que incluye | Guía de cada una |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Chat y voz](../../en/02-chat-and-voice.md) · [Grafo de conocimiento](../../en/03-knowledge-graph.md) · [Sesiones](../../en/04-sessions.md) · [Archivos](../../en/05-file-manager.md) · [Aprendizaje automático](../../en/22-self-learning.md) |
| **Capabilities** | Partners (agentes y flujos), Teams, Chatbot, Skills | [Agentes y flujos de trabajo](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [Charlas con clientes](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) |
| **Work** | Tasks | [Tareas (Kanban)](../../en/21-kanban-work.md) · [Trabajos que se repiten y recordatorios](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Conexiones y datos de tu negocio](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) |
| **System** | Models, Settings, Account | [Modelos y motores](../../en/10-models-and-engines.md) · [Para empezar](../../en/01-getting-started.md) · [Seguridad y cuentas](../../en/14-security-and-accounts.md) · [Uso y gasto](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

Además: [Second Brain: memoria, Wiki e INGEST](../../en/13-second-brain.md) · [Copia en GitHub](../../en/18-github-backup.md) · [Tasks y Dataview dentro de las notas](../../en/19-tasks-and-dataview.md) · [Tu marca y tu propio dominio](../../en/15-branding-and-domains.md) · [Si algo falla](../../en/17-troubleshooting.md)

### Ideas para probar

- **Pide cifras:** *"¿Cómo van las ventas de hoy comparadas con las de ayer?"* Naota usa la conexión adecuada y responde con números reales y algunas sugerencias.
- **Dale algo para aprender:** suelta un archivo o una nota. Naota lo resume, saca lo importante, lo escribe en la Wiki y te propone tareas.
- **Encárgale trabajo de fondo:** **Tasks** → **+ Assign goal** → *"resume las ventas de esta semana, busca el stock que se mueve poco y escribe tres textos para darle salida"*. La IA lo detalla, lo hace y te cuenta el resultado.
- **Programa algo:** *"recuérdame de lunes a viernes a las 8:30 que revise el presupuesto de anuncios"*, en el chat o en la página **Scheduled**.
- **Usa la voz:** pulsa el micro (o activa el modo sin manos), habla, y Naota te contesta en voz alta.


## ⚙️ Ajustes (`.env`)

Puedes dejar todas las líneas vacías y Naota funciona igual. Copia `env.example` → `.env` y añade solo lo que necesites. La lista entera, con lo que hace cada variable, está en [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Variable | Para qué sirve | Valor por defecto |
|---|---|---|
| `NAOTA_HOST` | Dirección en la que escucha. `127.0.0.1` = solo este equipo, `0.0.0.0` = abierto a la red | `127.0.0.1` |
| `NAOTA_PORT` | Puerto | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` para obligar a iniciar sesión o no (por defecto: sí, cuando está abierto a la red) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Crea el administrador al desplegar | - |
| `NAOTA_ALLOWED_HOSTS` | Nombres de host extra que se aceptan (protección contra CSRF y DNS rebinding) | localhost + tu dominio |
| `NAOTA_STATE_DIR` | Dónde se guardan los ajustes, las sesiones y la clave de cifrado | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Carpeta que contiene todos los cerebros | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` apaga tus propios plugins (ejecutan Python de verdad dentro del servidor) | *(on)* |
| `TTS_VOICE` / `TTS_RATE` | Qué voz usa Edge TTS y a qué velocidad habla | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Cómo se protege

- **Hay que iniciar sesión** en un servidor abierto a internet antes de usar cualquier función, porque el cerebro tiene todos los permisos en la máquina.
- **2FA (TOTP)**, límite de intentos al entrar, contraseñas de 8 caracteres o más, cookies `Secure` con HTTPS y sesiones que caducan a los 30 días.
- **Protección contra CSRF y DNS rebinding**: se rechaza cualquier petición de escritura que venga de un origen desconocido.
- **Los secretos van cifrados** en `settings.json` (claves de API, tokens OAuth, tokens de bots), con una clave propia de cada máquina.
- **Tus propios plugins se cargan por defecto, pero cada uno sigue apagado hasta que lo actives** en la app. Con `NAOTA_ENABLE_USER_PLUGINS=false` se apagan todos.
- **Los permisos de cada conexión los hace cumplir** el hub, no el modelo: una cuenta de solo lectura no sirve para enviar, pagar ni publicar.

¿Has visto un fallo de seguridad? Sigue lo que dice [SECURITY.md](../../../SECURITY.md) en vez de abrir un issue público.

---

## 🔄 Cómo actualizar

Desde la app: **Settings → Updates → Update now**. Verás una barra de progreso y un botón para volver atrás si la versión nueva falla. En un VPS: `cd naota && ./update.sh` (baja la imagen nueva y reinicia; tus datos de los volúmenes se mantienen).

---

## 🩺 Si algo no va bien

| Lo que pasa | Qué hacer |
|---|---|
| La página Models dice que una CLI no está instalada, pero sí lo está | **Reinicia Naota**: el proceso que ya corre guarda el PATH de cuando arrancó. |
| El puerto 7777 está ocupado y la versión nueva no arranca | Primero para el proceso viejo (`stop-naota.bat`, o cierra su PID) y luego arranca otra vez. |
| Hostinger no consigue bajar la imagen | Pon el paquete de GHCR en **Public** y espera a que termine la compilación de GitHub Action. |
| Un cerebro dice que no has iniciado sesión | **Models** → la tarjeta de ese proveedor → inicia sesión. |

Hay más en [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

---

## 📂 Qué hay en el repositorio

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

## 🌍 En qué idiomas está

| Qué | Idiomas por ahora |
|---|---|
| **Respuestas de Naota** | Cualquiera: te responde en el idioma en que escribes, o en el que fijes en Settings |
| **Panel y mensajes del servidor** | 🇬🇧 English · 🇻🇳 Tiếng Việt, por dispositivo: cada navegador tiene su idioma hasta que tú elijas uno |
| **Tienda de conexiones, plugins y archivos iniciales de un cerebro nuevo** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README e inicio rápido** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Guías completas** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Para añadir un idioma no hay que tocar código, solo datos: una entrada en `server/lang_registry.py` y un `dashboard/i18n/<code>.json`, y si quieres, `system/mcp-catalog.<code>.json`. Lo que todavía no esté traducido sale en inglés. Si te gustaría echar una mano, mira [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

---

## 🤝 Cómo colaborar

Nos vienen bien los avisos de fallos, las ideas, las traducciones y los pull requests, en inglés o en vietnamita.

| Empieza aquí | Qué encontrarás |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Cómo prepararlo todo, cómo pasar las pruebas (`python tests/run.py`) y las normas del código |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Cómo encajan las piezas, con un mapa de los módulos del servidor |
| [Plantillas de issue](https://github.com/vuongtex/naota/issues/new/choose) | Avisar de un fallo, pedir una función, ofrecerte a traducir |

Respeta el [Código de conducta](../../../CODE_OF_CONDUCT.md). Los problemas de seguridad se avisan en privado, tal como explica [SECURITY.md](../../../SECURITY.md).

Si Naota te sirve, una ⭐ en el repositorio ayuda a que otras personas lo encuentren.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Agradecimientos

- **Cerebros:** [Claude Code](https://claude.com/claude-code) y el [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), y las API de [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) y [Ollama](https://ollama.com).
- **Estándar de herramientas:** [Model Context Protocol](https://modelcontextprotocol.io). Toda la tienda de conexiones de Naota funciona sobre él.
- Las ideas del Second Brain y del Bullet Journal digital.

## 📄 Licencia

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Reservados todos los derechos. Quien sea miembro de la comunidad NAOTA puede descargar, instalar y usar NAOTA gratis. Mira [LICENSE](../../../LICENSE).


<div align="center">
<br>
Hecho con ☕ en Vietnam por <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
