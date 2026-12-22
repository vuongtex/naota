<!-- translated-from: QUICKSTART.en.md sha256:b8c936522aba -->
# NAOTA - Inicio rápido

*[English](../../../QUICKSTART.en.md) · [Tiếng Việt](../../../QUICKSTART.md) · [简体中文](../zh/QUICKSTART.md) · **Español** · [日本語](../ja/QUICKSTART.md) · [हिन्दी](../hi/QUICKSTART.md) · [Português](../pt-BR/QUICKSTART.md) · [한국어](../ko/QUICKSTART.md) · [Русский](../ru/QUICKSTART.md) · [Deutsch](../de/QUICKSTART.md) · [Français](../fr/QUICKSTART.md) · [Bahasa Indonesia](../id/QUICKSTART.md)*

> Esta guía es una traducción automática de la versión en inglés.

Con esta página pasas de no tener nada a tener NAOTA funcionando en pocos minutos. Cada función tiene su propia guía en [docs/en/](../../en/README.md).

## Ordenador personal (Windows, macOS) - descarga el instalador

En un ordenador que usas a diario, NAOTA se instala como cualquier otra app. Ejecutas un archivo y, a partir de ahí, lo abres con un icono de NAOTA. El instalador revisa lo que ya tiene el equipo (Git, Python, Node, los cerebros de IA) y solo añade lo que falta.

- **Windows 10/11:** descarga [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe), haz doble clic y ve pulsando Next. Cada paso de la instalación aparece dentro de la propia ventana de Setup, sin ninguna ventana negra adicional, y todo tarda unos minutos. Al acabar tendrás un icono de NAOTA en el Escritorio y en el menú Inicio.
- **macOS 11 o posterior:** abre **Terminal** (desde Launchpad, escribe Terminal), pega la línea de abajo y pulsa Enter. Si instalas la app de esta forma, macOS no muestra ninguna advertencia:
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  El script descarga NAOTA, coloca **NAOTA** en **Applications** y termina la instalación en esa misma ventana de Terminal. Puede que te pida una sola vez crear una cuenta de administrador de NAOTA y la contraseña de tu Mac. Después, abre NAOTA desde Launchpad.

  También puedes usar un archivo: descarga [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg), ábrelo, arrastra **NAOTA** a **Applications** y ábrelo desde Launchpad. La app todavía no lleva la firma de un Apple Developer ID, así que macOS rechaza la primera apertura; más abajo, en las notas sobre bloqueos, verás cómo permitirla.

El icono abre NAOTA en una ventana propia, sin barra de direcciones. NAOTA también se inicia solo al encender el ordenador, y el botón **Update** de la app funciona igual que en cualquier otra instalación. Tus datos se guardan en la carpeta `Naota` dentro de tu carpeta de usuario, y si desinstalas la app esa carpeta se queda donde está.

**Windows: el camino sin pantalla de advertencia (recomendado).** El instalador de Windows aún no tiene firma de código, así que el navegador lo bloquea la primera vez que lo descargas. Un comando de una sola línea obtiene el mismo instalador, con el logo de NAOTA incluido, sin ese bloqueo. Pulsa Inicio, escribe `PowerShell`, ábrelo, pega esta línea y pulsa Enter:
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

Si el navegador bloqueó la descarga:
- Edge o Chrome dice "Naota-Setup.exe isn't commonly downloaded" y no guarda nada: en la lista de Descargas, sitúa el ratón sobre esa línea, pulsa los tres puntos, elige **Keep**, luego **Show more** y **Keep anyway**.
- Windows dice "Windows protected your PC": pulsa **More info** y después **Run anyway**.
- El antivirus elimina el archivo, o Windows lo bloquea sin ofrecer **Run anyway** (Smart App Control está activado): olvídate del .exe. Instala [Git](https://git-scm.com/download/win), abre PowerShell, pega esta línea y pulsa Enter. Cuando termine, NAOTA estará en http://localhost:7777 y se iniciará con el ordenador:
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS se niega a abrir la app: abre **System Settings → Privacy & Security**, baja hasta el final, pulsa **Open Anyway** y vuelve a abrir NAOTA.

## Opción 1 - Un VPS de Hostinger con Docker Manager (en un clic)

> 🛒 **¿Todavía no tienes VPS?** [Tienes un VPS de Hostinger aquí](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Viene con Docker Manager, que instala NAOTA en un clic. Cuando el VPS esté listo, sigue los pasos de abajo.

1. En hPanel, ve a VPS → **Docker Manager** → **Compose** → **Compose from URL**.
2. Pega esta dirección:
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. (Opcional, para tener un dominio con HTTPS) escribe esto en el cuadro **Environment**:
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   (El hostname aparece en hPanel → VPS, por ejemplo `naota.srv1234567.hstgr.cloud`.)
4. Pulsa **Deploy** y espera de 1 a 3 minutos. Después, el botón **Open** (o `https://<DOMAIN_NAME>`) abre la app.
5. La primera pantalla te pide crear una cuenta de administrador. A continuación, inicia sesión en Claude Code una vez desde el terminal del contenedor: `claude auth login --claudeai`.

En un VPS con **Ubuntu 26**, o en un sistema limpio sin el Traefik de Hostinger, pega la misma dirección y, si quieres, deja `DOMAIN_NAME` vacío. **Open** te llevará entonces a `https://naota.srvXXXX.hstgr.cloud` o a `https://srvXXXX.hstgr.cloud`, y **Preferences → Domain** te avisa cuando esa dirección ya funciona. El contenedor `naota-gateway` de la stack obtiene un certificado HTTPS para `DOMAIN_NAME` siempre que los puertos 80 y 443 estén libres, así que ábrelos los dos en el cortafuegos.

Para actualizar: pulsa **⬆ Update right away** en la página Releases de la app, o **Redeploy** en Docker Manager (la imagen es `:latest` con `pull_policy: always`). En cualquiera de los dos casos, los datos del cerebro se quedan en su volumen.

## Opción 2 - Docker en cualquier ordenador o VPS

> 🛒 **¿Buscas un VPS?** Esta opción también funciona en un [VPS de Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```
docker compose -f docker-compose.yml up -d
```
Luego abre http://localhost:7777. Para tener HTTPS mediante Caddy, añade `-f docker-compose.https.yml` al comando.

## Opción 3 - Directamente en Windows, sin Docker

1. Instala Python 3.12 y Node 22.
2. Ejecuta `setup.bat` una vez en la carpeta del proyecto. Crea el .venv, instala las dependencias y también instala los dos motores CLI, Claude Code y Codex.
3. Ejecuta `start-naota.bat` para iniciar NAOTA en segundo plano, y `stop-naota.bat` para detenerlo.
4. Entra en http://localhost:7777 desde un navegador.

## Cuando ya está en marcha

- **Elige un motor y un modelo** en la página **Models** (Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama).
- **Conecta tus datos** (TPV, anuncios, calendario, Zalo...) en la página **Connections**, para que los informes usen cifras reales. Consulta [docs/09](../../en/09-connections-and-business-data.md).
- **Haz una copia de seguridad del cerebro en GitHub** desde la página **Memory**, para no perder datos. Consulta [docs/18](../../en/18-github-backup.md).
- **Vigila el consumo de tokens** en la pestaña **Amount used** de **Preferences**. Consulta [docs/23](../../en/23-usage-and-cost.md).

## Todas las guías

[docs/en/README.md](../../en/README.md) reúne una guía por función: chat y voz, el grafo de conocimiento, skills, agentes, flujos de trabajo, trabajos periódicos, Kanban, autoaprendizaje, conexiones, Telegram, Zalo, plugins, seguridad, copias de seguridad y más. Las guías en vietnamita están en [docs/README.md](../../README.md).

## Problemas frecuentes

- **El botón Update no hace nada en Hostinger.** Depende del contenedor `naota-watchtower`, que viene incluido en la stack. Si la stack indica "Partially running", revisa el log de ese contenedor. Si no se puede arreglar, actualiza con **Redeploy** en Docker Manager.
- **ChatGPT/Codex responde "model not supported".** Elige un modelo de Codex en la página Models, por ejemplo `gpt-5.5`. `gpt-5-mini` y `gpt-4o` son modelos de API, y una cuenta de Codex no puede ejecutarlos.
- Para todo lo demás: [docs/17 - Solución de problemas](../../en/17-troubleshooting.md).
