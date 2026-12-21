<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logotipo de NAOTA">

# NAOTA

### Tu agente de IA autoalojado, con un cerebro que puedes cambiar y un Second Brain que aprende cada día.

Instálalo en tu portátil o en un VPS modesto. Dale órdenes con la voz. Conecta Claude, ChatGPT, Grok, Gemini o cualquiera de los 15 proveedores disponibles, conserva todas tus herramientas al cambiar de uno a otro y deja que siga trabajando en segundo plano mientras duermes.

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

[Inicio rápido](#-inicio-rápido) · [Por qué Naota](#-por-qué-naota) · [Cerebros](#-15-cerebros-un-solo-juego-de-herramientas) · [Funciones](#-funciones) · [Instalación](#-instalación) · [Documentación](../../en/README.md)

</div>

> 🌍 Este README es una traducción automática del original en inglés. Naota te contesta en el idioma en el que le escribas; por ahora la interfaz solo está en inglés y vietnamita, y la documentación completa está en inglés ([docs/en](../../en/README.md)). Si ves algo mejorable, se agradecen las correcciones ([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ Inicio rápido

**Lo más cómodo: que tu propia IA lo instale.** Pasa el enlace de este repositorio a Claude Code o a Codex en tu equipo y pídele *"instálame NAOTA"*. Le basta con ejecutar un solo comando:

| Equipo | Un comando lo instala todo |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Después abre **http://localhost:7777**. El instalador prepara Python, los cuatro cerebros CLI de suscripción (`claude`, `codex`, `agy`, `grok`) y un archivo `.env`, y luego arranca el servidor. El inicio de sesión en cada cerebro se hace **desde la página Models del panel**, sin escribir comandos.

> [!NOTE]
> ¿Instalaste otra CLI **cuando Naota ya estaba en marcha**? **Reinicia Naota.** Un proceso en ejecución conserva el PATH que tenía al arrancar, así que no ve las CLI instaladas después.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Terminal animado: el instalador de una línea prepara Python, los cuatro cerebros CLI de suscripción y un .env, y luego avisa de que Naota está funcionando en http://localhost:7777">
</p>

---

## 🤔 ¿Por qué Naota?

NAOTA **no** es un chatbot. Es una **IA agéntica autoalojada** que funciona en tu propio equipo o VPS: lee y escribe archivos, usa herramientas por MCP, ejecuta skills, pone trabajo en cola en segundo plano y se programa tareas a sí misma. Todo ello se maneja desde un **panel que se controla con la voz** y se apoya en un **Second Brain** (memoria + wiki) que va acumulando conocimiento.

### La dependencia de la que nadie te avisa

Elige una app de IA y úsala a diario durante un año. Luego mira todo lo que se ha quedado dentro:

- **Cientos de conversaciones**, con las decisiones y el contexto que fuiste construyendo por el camino.
- **Una memoria** sobre quién eres, cómo trabajas y qué vende tu negocio.
- **Instrucciones personalizadas, asistentes y proyectos**: conocimiento práctico que te costó horas afinar.
- **Automatizaciones y agentes** que solo funcionan en esa plataforma.

Todo eso vive en los servidores del proveedor y en su formato. Un día sale un modelo mejor en otra parte. Puedes probarlo, pero tu trabajo no viene contigo: la nueva app no sabe nada de ti, tus instrucciones no se trasladan y tu historial se queda atrás. Las exportaciones, cuando existen, suelen ser un volcado de chats, no una memoria que otra herramienta pueda aprovechar.

Así que te quedas. No porque el modelo antiguo siga siendo el mejor, sino porque irte significa empezar de cero. Y si el proveedor sube los precios, recorta los límites, retira un modelo o bloquea tu cuenta, no tienes alternativa.

### Naota le da la vuelta: alquila el modelo, quédate con el cerebro

En Naota el modelo es una pieza intercambiable. Todo lo que vas construyendo se queda contigo, en archivos que puedes abrir:

| Lo que vas acumulando | Dónde se guarda | Formato |
|---|---|---|
| **Conversaciones** | `conversations.db` en tu propio equipo o VPS, un único almacén sea cual sea el cerebro que respondió | SQLite, con búsqueda de texto completo |
| **La memoria sobre ti** | `memory/` dentro de tu cerebro: `MEMORY.md` más un archivo por cada dato | Markdown |
| **Conocimiento** | las carpetas Wiki y Sources de tu cerebro | Markdown, compatible con Obsidian |
| **Skills** | `skills/<name>/SKILL.md` | Markdown |
| **Agentes y flujos de trabajo** | `agents/*.md`, `workflows/*.md` | Markdown con front matter |
| **Bucles y recordatorios** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Lo que ganas con eso:

- **¿Sale un modelo nuevo? Cámbialo en la página Models y sigue trabajando.** Lee la misma memoria, ejecuta las mismas skills, agentes y flujos de trabajo, y usa las mismas conexiones a través del MCP Hub. No hay nada que migrar ni que reconstruir.
- **Usa varios cerebros a la vez.** Un modelo potente para conversar, otro más barato para el trabajo en segundo plano y un modelo local de Ollama para las notas privadas, todos sobre el mismo cerebro.
- **Se puede leer sin Naota.** Tu cerebro es una carpeta de archivos markdown. Ábrela en Obsidian o en cualquier editor. Si Naota desapareciera mañana, tu conocimiento seguiría ahí, en texto plano.
- **Con historial de versiones y fácil de mover.** Cada pasada de aprendizaje es un commit de git que se deshace con un toque, y el cerebro entero puede sincronizarse con tu propio repositorio privado de GitHub, compartido entre tu portátil y tu VPS.
- **Tus datos se quedan en tu hardware.** No hay ninguna nube de Naota por medio. Cada petición va solo al proveedor de modelos que elegiste para ella, y con un modelo local de Ollama ni siquiera sale de tu equipo.

### Naota frente a un chatbot corriente

| | Un chatbot corriente | **NAOTA** |
|---|---|---|
| **Cerebro** | Atado a un único modelo, una llamada a la API sin estado por cada mensaje | **Intercambiable**: 15 proveedores, cada uno con todas las herramientas, MCP, skills y sesiones, incluidos modelos que corren en tu propio equipo con Ollama |
| **Memoria** | Lo olvida todo al terminar cada sesión | **Un Second Brain vivo** que te recuerda y se enriquece con cada conversación |
| **Datos** | Inventados, o directamente no hay | **Cifras reales** de las conexiones que configures (ventas, anuncios, calendario, correo, mensajería) |
| **Trabajo** | Responde y se queda esperando | **Bucles en segundo plano, recordatorios y una cola de tareas que gestiona la IA**, que te informan del resultado |
| **Interfaz** | Un cuadro de chat | Panel + grafo de conocimiento + **voz manos libres** + Telegram, Slack, WhatsApp, Zalo + una CLI |
| **Tu trabajo** | Se queda en los servidores del proveedor, en su formato | **Archivos normales en tu equipo**: historial, memoria, skills, agentes y flujos de trabajo pasan tal cual a cualquier modelo nuevo |
| **Despliegue** | La nube de otro | **Autoalojado**: [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) en un clic, Docker o cualquier VPS |

> 💡 **La filosofía: las capacidades están en Naota, no en el modelo.** Todos los cerebros reciben las mismas herramientas a través de un único centro de conexiones compartido (el MCP Hub). Pasar de Claude a Gemini no te quita nada salvo el acceso a la shell, que solo tienen los motores CLI.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Diagrama animado: un mensaje de chat entra en Naota, que elige la herramienta más pequeña capaz de resolver la tarea, desde responder directamente hasta poner una tarea en cola o crear un agente, un flujo de trabajo, un recordatorio o un bucle">
</p>

---

## 🧠 15 cerebros, un solo juego de herramientas

Elige el cerebro en la página **Models** y cámbialo cuando quieras. Hoy Naota admite **15 proveedores**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Diagrama animado: el núcleo de Naota en el centro, rodeado de sus herramientas (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins), mientras los cerebros se van conectando por turnos y todas las herramientas siguen encendidas">
</p>

| Cerebro | Cómo se paga | Shell, web, subagentes |
|---|---|---|
| **Claude Code** | Tu plan de Claude, o una clave de API de Anthropic | ✅ |
| **ChatGPT** (mediante Codex) | Tu plan de ChatGPT | ✅ |
| **Grok Build** | Tu plan SuperGrok o X Premium+ | ✅ |
| **Antigravity CLI** | Tu plan de Google (los mismos modelos que el IDE Antigravity, Claude incluido) | Shell ✅ |
| **OpenRouter** | Clave de API (cientos de modelos con una sola clave) | con las herramientas de Naota |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | Clave de API | con las herramientas de Naota |
| **Ollama Cloud** · **Ollama en este equipo** | Clave de API, o gratis en tu propio hardware | con las herramientas de Naota |
| **Cualquier endpoint compatible con OpenAI o con Anthropic** | Lo que pida ese endpoint o revendedor | con las herramientas de Naota |
| **Muse** (Meta, a través de Muse Gateway) | Tus cuentas de Muse, conectadas pegando una cookie (no oficial) | con las herramientas de Naota |

Cualquier cerebro puede llamar a tus servidores MCP conectados, leer y escribir en el cerebro, ejecutar skills, poner trabajo en la cola Kanban y crear agentes, flujos de trabajo, bucles y recordatorios. Los motores CLI, además, ejecutan **comandos de shell**, **consultan y buscan en la web** y **lanzan subagentes en paralelo**.

> [!WARNING]
> **Antes de poner una suscripción a trabajar en segundo plano, ten esto en cuenta.** Anthropic limita Claude Pro/Max al **uso personal normal** de Claude Code. La ejecución continua en segundo plano (bucles, recordatorios, tareas Kanban, chatbots), el uso en un VPS o varias personas compartiendo una cuenta quedan fuera de ese uso, así que existe el riesgo de que **bloqueen la cuenta**, aunque de momento no hay ningún caso conocido entre los usuarios de Naota. Si te ocurre, avisa al desarrollador en [Issues](https://github.com/vuongtex/naota/issues/new/choose). Naota nunca lee tu token de inicio de sesión: ejecuta el binario `claude` auténtico, pero eso no convierte en legítimo el uso en segundo plano las 24 horas. Para ir sobre seguro, configura Claude Code para que use una **clave de API** en la página Models, o dirige el **modelo del trabajo en segundo plano** a otro proveedor. La misma precaución vale para el plan de xAI. Consulta `server/claude_auth.py`.

---

## ✨ Funciones

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Grafo de conocimiento animado: las notas y los enlaces aparecen uno a uno mientras el Second Brain crece de un puñado de notas a más de mil">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Háblale
- **Voz manos libres**: hablas, Naota escucha y responde en voz alta (Edge TTS gratis por defecto, u OpenAI y ElevenLabs).
- **Sesiones de chat** que puedes guardar, reabrir y buscar por texto completo. Las sesiones largas se condensan en resúmenes en vez de cortarse.
- **Telegram, Slack, WhatsApp, Zalo, una CLI y un panel web**, todos hablando con el mismo Naota ([configurar Slack y WhatsApp](../../en/29-slack-whatsapp.md)).
- **Cualquier idioma**: Naota responde en el idioma en que le escribas. La interfaz viene en inglés y vietnamita.

### 🧠 Lo recuerda todo
- **Second Brain**: un vault de markdown (compatible con Obsidian) con memoria a largo plazo, una Wiki y las fuentes en bruto (Sources).
- **Grafo de conocimiento** de tus notas unidas por `[[wikilink]]`, sobre un lienzo claro que funciona sin conexión.
- **Autoaprendizaje**: tras cada conversación, Naota extrae recuerdos, conocimiento para la wiki y skills. Cada pasada de aprendizaje es un commit de git, así que **se deshace con un toque**.
- **Copia de seguridad en GitHub**: sincronización en ambos sentidos de cada cerebro con un repositorio privado, compartido entre tu portátil y tu VPS.

</td>
<td width="50%" valign="top">

### ⚙️ Trabaja mientras duermes
- **Tareas (Kanban)**: describe un objetivo con tus palabras. La IA redacta la especificación, elige quién lo hace, lo ejecuta en segundo plano y solo te llama cuando hay alguna excepción.
- **Bucles y recordatorios**: trabajos en segundo plano cada cierto intervalo, a una hora fija o con una expresión cron, y cada uno comprueba su propio resultado.
- **Agentes y flujos de trabajo**: asistentes especializados con su propia memoria, encadenados en flujos de varios pasos con verificación.
- **Chatbots**: pon un agente a atender a tus clientes en su propio bot de Telegram, Slack, WhatsApp, Lark o Zalo, con una bandeja de entrada compartida desde la que puedes tomar el control.

### 🔌 Conéctalo con todo
- **Tienda de conexiones MCP** con varias cuentas por servicio y tres niveles de permiso que Naota **aplica de forma estricta**.
- **Skills y plugins**: añade una carpeta para sumar conocimiento práctico (skill) o una herramienta nativa en Python (plugin) disponible para todos los motores.
- **Generación de imágenes** con el plan de ChatGPT en el que ya has iniciado sesión.
- **Seguimiento del consumo**: tokens y coste por día y por proveedor, separando lo que escribiste tú de lo que se ejecutó por su cuenta.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Tablero Kanban animado de noche: las tareas pasan solas de En cola a En curso, Revisión y Hecho, y por la mañana llega un informe a Telegram">
</p>


## 🏗️ Cómo funciona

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

- **Backend:** Python FastAPI en `server/`: motores (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), herramientas (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), trabajo en segundo plano (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), idioma y formato regional (`lang.py`, `lang_registry.py`, `localefmt.py`).
- **Frontend:** HTML/CSS/JS sencillo en `dashboard/`. Sin framework ni paso de compilación, para que siga siendo ligero en un VPS pequeño. Los textos de la interfaz están en `dashboard/i18n/`.
- **Second Brain:** un vault de markdown en `brains/<brain name>/`.

---

## 🚀 Instalación

> [!IMPORTANT]
> Naota ejecuta un cerebro de IA con **todos los permisos** en el equipo. Cuando está expuesto al público (Docker, VPS, Hostinger), Naota **exige iniciar sesión por sí mismo**: al abrir la app aparece una pantalla para crear una cuenta o entrar, y nadie puede usarlo sin contraseña.

<details open>
<summary><b>Opción 1: Hostinger Docker Manager (dominio + HTTPS, en un clic)</b></summary>

> 🛒 **¿Todavía no tienes VPS?** [Consigue aquí un VPS de Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Incluye Docker Manager, así que Naota se instala en un clic. Cuando lo tengas listo, vuelve a estos pasos.

VPS de Hostinger → **Docker Manager → Compose → URL** → pega el archivo de Hostinger y pulsa **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

En el cuadro **Environment** solo hacen falta tres campos: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`, y de forma opcional `NAOTA_AUTO_UPDATE` (ponlo en `true` y Naota se actualizará solo cada día).

Rellena `DOMAIN_NAME` para que el Traefik de Hostinger emita el certificado HTTPS:
- **Enlace gratuito** (sin comprar dominio): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud` (el hostname está en hPanel → VPS, por ejemplo `naota.srv1234567.hstgr.cloud`).
- **Tu propio dominio:** `DOMAIN_NAME=example.com` y apunta un registro A a la IP del VPS.

Espera de 1 a 3 minutos a que llegue el certificado y abre `https://<DOMAIN_NAME>`. ¿Tu VPS no tiene Traefik (una imagen limpia de Ubuntu 26)? Usa el mismo enlace: el `naota-gateway` incluido (Caddy) emite el certificado por su cuenta si los puertos 80/443 están libres.

**Tres pasos que solo se hacen una vez:**
1. **Haz pública la imagen de GHCR:** GitHub → repositorio → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Crea la cuenta de administrador:** rellena `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` (recomendado), o abre la app justo después del despliegue y créala tú. Mientras no exista un administrador, el primero que abra el enlace puede crearlo. Después **activa la 2FA** ([Seguridad y cuentas](../../en/14-security-and-accounts.md)).
3. **Inicia sesión en un cerebro** en la página **Models**.

Detalles y solución de problemas: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Opción 2: Docker en cualquier VPS (sin clonar nada)</b></summary>

> 🛒 **¿Te hace falta un VPS?** Esta opción también funciona en un [VPS de Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Abre `http://<vps-ip>:7777` y define enseguida el usuario y la contraseña del administrador (al menos 8 caracteres), o deja preparados `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` en el entorno. Después activa la 2FA.

Acceso remoto sin dominio: `docker compose --profile tunnel up -d`, y luego `docker compose logs tunnel | grep trycloudflare` muestra un enlace HTTPS.

</details>

<details>
<summary><b>Opción 3: Linux o macOS, sin Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

El script instala Python, Node y los cerebros CLI, crea un venv, registra un servicio que arranca con el sistema y te muestra la dirección.

🍎 **macOS, ábrelo como una app:** haz doble clic en `NAOTA.app` (o en `Start NAOTA.command`). `./install.sh` hace que Naota arranque al iniciar sesión y abra el panel (para desactivarlo: `./bin/naota-autostart.sh uninstall`). Más detalles: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Opción 4: Windows (equipo personal)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` lo hace todo de una vez: Python, el venv y las librerías, los cuatro cerebros CLI de suscripción (`claude`, `codex`, `agy`, `grok`), el `.env`, libera el puerto 7777 y arranca el servidor. Al final muestra una tabla con los cerebros que están listos. Si no tienes `winget`, instala antes a mano Python 3.12 (marca "Add python.exe to PATH") y Node.js LTS, y vuelve a ejecutarlo.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Ábrelo como una app:** después del primer arranque, haz doble clic en **`NAOTA.bat`**. El servidor se inicia en segundo plano y el panel se abre en **su propia ventana**, con su propio botón en la barra de tareas. El instalador hace que Naota arranque al iniciar sesión y abra el panel (para desactivarlo: `naota-autostart.bat uninstall` o el botón de Settings).

</details>

<details>
<summary><b>Varias instancias de Naota en un mismo VPS</b></summary>

Los cerebros, los ajustes y las cuentas quedan totalmente separados en cada instancia. Solo cambian tres valores entre una y otra: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** vuelve a desplegar `docker-compose.hostinger.yml` como una segunda stack y rellena esos tres campos.
- **VPS gestionado por ti:** ejecuta una vez el proxy compartido `docker-compose.proxy.yml` para toda la máquina y luego dale a cada instancia su propia carpeta con `docker-compose.multi.yml`. El proxy detecta las instancias nuevas y solicita el SSL por su cuenta.
- **Nativo:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Paso a paso: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 Primer arranque

Al abrir Naota, el asistente de configuración te guía, en el idioma de tu navegador:

1. **Cuenta de administrador**: obligatoria cuando está expuesto al público, para que no entren desconocidos.
2. **Elige un cerebro**: inicia sesión una vez con una suscripción o pega una clave de API. La tarjeta de Claude Code tiene un interruptor **"Runs on"** para elegir entre tu plan con sesión iniciada y una clave de API de Anthropic.
3. **Elige un modelo**: si más adelante cambias de proveedor no pierdes ninguna función (salvo los comandos de shell, que solo tienen los motores CLI).
4. **Configura las conexiones** (opcional): abre **Connections**, elige un servicio y pega una clave o escanea un código QR. A partir de ahí Naota te informa con cifras reales de ese servicio.

---

## 📖 Usar Naota

La barra lateral izquierda reúne las páginas en **6 grupos** y los muestra todos a la vez; solo **Advanced** está plegado, haz clic en su nombre para abrirlo. Cada página tiene su guía en [docs/en/](../../en/README.md).

| Grupo | Páginas | Guías |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Chat y voz](../../en/02-chat-and-voice.md) · [Grafo de conocimiento](../../en/03-knowledge-graph.md) · [Sesiones](../../en/04-sessions.md) · [Gestor de archivos](../../en/05-file-manager.md) · [Autoaprendizaje](../../en/22-self-learning.md) |
| **Capabilities** | Partners (agentes y flujos de trabajo), Teams, Chatbot, Skills | [Agentes y flujos de trabajo](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [Conversaciones con clientes](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) |
| **Work** | Tasks | [Tareas (Kanban)](../../en/21-kanban-work.md) · [Trabajos periódicos y recordatorios](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Conexiones y datos del negocio](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) |
| **System** | Models, Settings, Account | [Modelos y motores](../../en/10-models-and-engines.md) · [Primeros pasos](../../en/01-getting-started.md) · [Seguridad y cuentas](../../en/14-security-and-accounts.md) · [Consumo y coste](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

Más: [Second Brain: memoria, Wiki e INGEST](../../en/13-second-brain.md) · [Copia de seguridad en GitHub](../../en/18-github-backup.md) · [Tareas y Dataview en las notas](../../en/19-tasks-and-dataview.md) · [Marca y dominios propios](../../en/15-branding-and-domains.md) · [Solución de problemas](../../en/17-troubleshooting.md)

### Algunas cosas para probar

- **Pide cifras:** *"¿Cómo van las ventas de hoy comparadas con las de ayer?"* Naota consulta la conexión adecuada y responde con datos reales y algunas sugerencias.
- **Procesa conocimiento:** suelta un archivo o una nota. Naota lo resume, saca las ideas clave, lo escribe en la Wiki y propone tareas.
- **Encarga trabajo en segundo plano:** **Tasks** → **+ Assign goal** → *"resume las ventas de esta semana, encuentra el stock que se mueve poco y redacta tres textos para darle salida"*. La IA lo especifica, lo ejecuta y te informa.
- **Programa algo:** *"recuérdame cada día laborable a las 8:30 que revise el presupuesto de anuncios"*, en el chat o en la página **Scheduled**.
- **Usa la voz:** pulsa el micrófono (o activa el modo manos libres), habla y Naota te contesta en voz alta.


## ⚙️ Configuración (`.env`)

Todas las líneas pueden quedarse vacías y Naota sigue funcionando. Copia `env.example` → `.env` y añade lo que necesites. La lista completa, con la explicación de cada variable, está en [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Variable | Qué hace | Valor por defecto |
|---|---|---|
| `NAOTA_HOST` | Dirección en la que escucha. `127.0.0.1` = solo este equipo, `0.0.0.0` = público | `127.0.0.1` |
| `NAOTA_PORT` | Puerto | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` para forzar o desactivar el inicio de sesión (por defecto: activado cuando escucha en público) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Crea el administrador al desplegar | - |
| `NAOTA_ALLOWED_HOSTS` | Nombres de host extra en la lista permitida (protección contra CSRF y DNS rebinding) | localhost + tu dominio |
| `NAOTA_STATE_DIR` | Dónde se guardan los ajustes, las sesiones y la clave de cifrado | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Carpeta que contiene todos los cerebros | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` desactiva tus propios plugins (ejecutan Python real dentro del servidor) | *(activado)* |
| `TTS_VOICE` / `TTS_RATE` | Voz y velocidad de Edge TTS | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Seguridad

- **Hay que iniciar sesión** en un servidor público antes de usar cualquier función, porque el cerebro tiene todos los permisos en el equipo.
- **2FA (TOTP)**, límite de intentos de inicio de sesión, contraseñas de al menos 8 caracteres, cookies `Secure` con HTTPS y sesiones que caducan a los 30 días.
- **Protección contra CSRF y DNS rebinding**: se rechaza cualquier petición de escritura que venga de un origen desconocido.
- **Los secretos se guardan cifrados** en `settings.json` (claves de API, tokens OAuth, tokens de bots) con una clave propia de cada equipo.
- **Tus propios plugins se cargan por defecto, pero cada uno queda apagado hasta que lo actives** en la app; pon `NAOTA_ENABLE_USER_PLUGINS=false` para desactivarlos todos.
- **Los permisos de las conexiones los aplica** el hub, no el modelo: una cuenta de solo lectura no sirve para enviar, pagar ni publicar.

¿Has encontrado una vulnerabilidad? Sigue las indicaciones de [SECURITY.md](../../../SECURITY.md) en lugar de abrir un issue público.

---

## 🔄 Actualizar

En la app: **Settings → Updates → Update now**, con barra de progreso y un botón para volver atrás si la nueva versión falla. En un VPS: `cd naota && ./update.sh` (descarga la imagen nueva y reinicia; tus datos en los volúmenes se conservan).

---

## 🩺 Solución de problemas

| Síntoma | Qué hacer |
|---|---|
| La página Models dice que una CLI no está instalada, pero sí lo está | **Reinicia Naota**: el proceso en marcha conserva el PATH del momento en que arrancó. |
| El puerto 7777 está ocupado y la nueva versión no arranca | Detén primero el proceso antiguo (`stop-naota.bat`, o termina el PID) y vuelve a arrancar. |
| Hostinger no consigue descargar la imagen | Pon el paquete de GHCR en **Public** y espera a que termine la compilación de GitHub Action. |
| Un cerebro dice que no tiene la sesión iniciada | **Models** → la tarjeta de ese proveedor → inicia sesión. |

Más en [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

---

## 📂 Estructura del repositorio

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

## 🌍 Idiomas

| Qué | Idiomas disponibles hoy |
|---|---|
| **Respuestas de Naota** | Cualquier idioma: responde en el idioma en que escribas, o en el que fijes en Settings |
| **Panel y mensajes del servidor** | 🇬🇧 English · 🇻🇳 Tiếng Việt, por dispositivo: cada navegador tiene su propio idioma hasta que eliges uno |
| **Tienda de conexiones, plugins y archivos iniciales de un cerebro nuevo** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README e inicio rápido** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Documentación completa** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Añadir un idioma es un cambio de datos, no de código: una entrada en `server/lang_registry.py` más un `dashboard/i18n/<code>.json`, y si quieres `system/mcp-catalog.<code>.json`. Lo que aún no esté traducido aparece en inglés. Si te apetece ayudar, consulta [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

---

## 🤝 Contribuir

Se agradecen los informes de errores, las ideas, las traducciones y los pull requests, en inglés o en vietnamita.

| Por dónde empezar | Qué encontrarás |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Cómo preparar el entorno, ejecutar las pruebas (`python tests/run.py`) y las convenciones de código |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Cómo encajan las piezas y un mapa de los módulos del servidor |
| [Plantillas de issues](https://github.com/vuongtex/naota/issues/new/choose) | Informe de error, petición de función, ofrecimiento de traducción |

Respeta el [Código de conducta](../../../CODE_OF_CONDUCT.md) y comunica los problemas de seguridad en privado, como se explica en [SECURITY.md](../../../SECURITY.md).

Si Naota te resulta útil, una ⭐ en el repositorio ayuda a que otras personas lo encuentren.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Créditos

- **Cerebros:** [Claude Code](https://claude.com/claude-code) y el [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), además de las API de [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) y [Ollama](https://ollama.com).
- **Estándar de herramientas:** [Model Context Protocol](https://modelcontextprotocol.io). Toda la tienda de conexiones de Naota funciona sobre él.
- Los patrones del Second Brain y del Bullet Journal digital.

## 📄 Licencia

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Todos los derechos reservados. Los miembros de la comunidad NAOTA pueden descargar, instalar y usar NAOTA de forma gratuita. Consulta [LICENSE](../../../LICENSE).


<div align="center">
<br>
Hecho con ☕ en Vietnam por <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
