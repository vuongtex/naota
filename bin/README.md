# NAOTA - starting it on a Mac

The scripts in this folder run NAOTA straight on macOS, without Docker, so it opens like any
other app.

## Before the first start

1. In the repository folder, run `./install.sh`. It makes `.venv`, installs the Python packages
   and the Claude Code CLI. On Apple Silicon without Homebrew, [uv](https://docs.astral.sh/uv/)
   can build the environment instead: `uv venv --python 3.12 .venv`, then
   `uv pip install -r requirements.txt`, and `npm install -g @anthropic-ai/claude-code` for the
   CLI.
2. Sign the brain in once: `claude auth login --claudeai`.

## Starting and stopping

| What | How to use it |
|---|---|
| **`NAOTA.app`** (in the repository folder) | Double-click it in Finder. It starts the server and opens `http://127.0.0.1:7777`. It looks for the repository next to itself, so leave the `.app` inside that folder. |
| **`Start NAOTA.command`** / **`Stop NAOTA.command`** | Start or stop the server by double-clicking one of these two files in Finder. |
| **`bin/naota-start.sh`** / **`bin/naota-stop.sh`** | The scripts the two above call. |
| **`bin/naota-autostart.sh [install\|uninstall]`** | Starts the server at every login through a macOS LaunchAgent. A second agent opens the dashboard in the browser once the server answers; `NAOTA_AUTOSTART_OPEN=0` leaves that out. `./install.sh` sets this up unless you pass `NAOTA_NO_AUTOSTART=1`. The plist files are written for your machine at install time; the repository holds no fixed paths. |

## Good to know

- Each script works out where the repository is from its own location, so the folder can sit
  anywhere.
- The port is `7777`. Set `NAOTA_PORT` to use another one.
- The server listens on `127.0.0.1` only. Because that is `localhost`, the browser lets the page
  use the microphone without HTTPS, so voice works. Speech recognition needs Chrome or Edge.
