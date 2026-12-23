# Third-party software licences

*[Tiếng Việt](../giay-phep-ben-thu-ba.md) · **English***

NAOTA is made and owned by Hoàng Ngọc Vương ([LICENSE](../../LICENSE)), except the parts made by others, which keep their own licences. This page lists the parts we know of: the name, the licence, where it sits, and what NAOTA does to respect that licence. If something is missing, tell us on GitHub Issues and we will add it. Checked on 2026-12-23 from each package's own metadata and licence files and from the authors' official pages.

There are three groups, and the difference is **who brings the software to your machine**:

- **NAOTA ships it**: it sits in the repository or in the public Docker image. It must allow redistribution.
- **Your machine downloads it** from the official source at install or run time (pip, npm, the vendor's script). NAOTA does not redistribute it; you use it under the vendor's own terms.
- **Not redistributable**: Claude Code and a few Store packs. NAOTA ships no copy; your machine fetches it from the vendor, with a licence consent screen where needed.

## 1. In the NAOTA repository

| Component | Licence | Notes |
|---|---|---|
| Alpine.js, force-graph, three.js, xterm.js, Tabler and Lucide icons, provider logos | MIT, ISC, CC0 | Full list with copyright lines: [dashboard/vendor/LICENSES.md](../../dashboard/vendor/LICENSES.md) |
| Be Vietnam Pro, Montserrat, Oswald fonts | SIL OFL 1.1 | `dashboard/fonts/OFL.txt` |
| CMUdict pronunciation dictionary | CMU BSD-2-Clause style | `server/data_phien_am/LICENSE-cmudict` |
| Some code adapted from Hermes Agent (Nous Research) | MIT | In the current code. File by file: [NOTICE](../../third_party/hermes-agent/NOTICE.md) |
| Some code adapted from Harness2 (Google Research) | Apache-2.0 | In releases up to 1.174.0. Removed or written anew since, apart from a few short labels that stored data depends on: [NOTICE](../../third_party/harness2/NOTICE.md) |
| Some code adapted from OpenMuse | MIT | In releases up to 1.174.0, written anew since: [NOTICE](../../third_party/openmuse/NOTICE.md) |
| KaTeX, Mermaid (loaded from a CDN for formulas and diagrams) | MIT | Not in the repository; the browser loads them at run time |
| turndown 7.2.0, turndown-plugin-gfm 1.0.2 (loaded from a CDN when the visual note editor saves) | MIT, Copyright (c) 2017 Dom Christie | Not in the repository; the browser loads them at run time |

## 2. In the Docker image `ghcr.io/vuongtex/naota`

| Component | Licence | Redistributable? | What NAOTA does |
|---|---|---|---|
| Debian (base image `python:3.12-slim`): bash, coreutils, the C library | Mixed: GPL-2/3, LGPL, MIT... | Yes | Keeps each copyright file in `/usr/share/doc/<package>/copyright` |
| Python 3.12 | PSF-2.0 | Yes | Part of the base image |
| ca-certificates | MPL-2.0 (data), GPL-2+ | Yes | As above |
| curl | curl licence (MIT-like) | Yes | As above |
| **git** | **GPL-2.0** | Yes, with a source offer | [third_party/debian/README.md](../../third_party/debian/README.md) |
| ripgrep | Unlicense or MIT | Yes | Nothing more needed |
| tini | MIT | Yes | As above |
| **FFmpeg** (Debian build with x264, x265...) | **GPL-2.0-or-later** | Yes, with a source offer | NAOTA only runs it as a separate program and links none of its code. Source offer in third_party/debian |
| Libraries and fonts for Chromium (`playwright install-deps`) | LGPL, MPL, MIT, OFL, GPL with font exception | Yes | Like every other Debian package |
| Node.js 22 | MIT, plus OpenSSL, V8, ICU | Yes | The image also copies `/usr/local/share/doc/node/LICENSE` |
| npm | Artistic-2.0, its own dependencies ISC, MIT, BSD | Yes | The npm folder is copied whole, notices included |
| **Codex CLI** `@openai/codex` (and its Linux binary) | **Apache-2.0** | Yes, with the licence and NOTICE | The npm package ships neither file, so NAOTA keeps them in [third_party/openai-codex](../../third_party/openai-codex/README.md) |
| zsh inside the Codex package | Zsh licence (MIT-like) | Yes | `third_party/openai-codex/zsh-LICENCE.txt` |
| bubblewrap (`bwrap`) inside the Codex package | **LGPL-2.0-or-later** | Yes, with the source | Source pointers in third_party/openai-codex |
| Python packages (section 4) | See section 4 | Yes | Each keeps its licence files in `site-packages/*.dist-info` |

**Claude Code is no longer in the image, starting with version 1.175.0.** See section 3. Images up to 1.174.0 were built while Claude Code was still installed in them.

## 3. Not redistributable: your machine fetches it from the vendor

| Component | Licence | How NAOTA handles it |
|---|---|---|
| **Claude Code** (`@anthropic-ai/claude-code`) | Anthropic proprietary, "All rights reserved", used under the Commercial Terms | Not in the Docker image. On its first start the container installs it from Anthropic's official npm package, or from Anthropic's own `downloads.claude.ai` when npm is out of reach, into `/data` (a new version is downloaded on the side and has to run before it replaces the one in use), and the Claude Code card on the Models page says it is installing. The image still pins one version, as before. Offline, an installed copy keeps working. On a plain install (Windows, macOS, Linux) the installer runs `npm install -g` on your machine |
| The Claude Code copy inside the pip package `claude-agent-sdk` (`_bundled/claude`) | Anthropic proprietary | The Docker image deletes the `_bundled` folder right after installing. Naota always gives the SDK the path of the Claude Code installed on the machine |
| Antigravity CLI (`agy`), Grok Build (`grok`) | Google's and xAI's own terms | The container and the installers fetch them with the vendors' own scripts |
| Store pack **GitNexus** | PolyForm Noncommercial 1.0.0: noncommercial use only | The Store ships no files. When you press Install: read the warning, tick to accept, and your machine downloads it from the author's GitHub |
| Store pack **Remotion** | Remotion License: companies of more than 3 people need a paid company licence | As above, downloaded from Remotion's GitHub |
| **claude-security** plugin | Anthropic proprietary, for use with Anthropic products only | Tick to accept, then Claude Code on your machine installs it from Anthropic's official plugin marketplace |

How the Store does this: the pack manifest carries `license_terms` (the terms, in Vietnamese and English) and `fetch` (the official source; the server only accepts a full 40-character commit id). Without the tick the server refuses to install. The code is in `server/pack_fetch.py`.

## 4. Python packages (requirements.txt)

Read from the metadata of the 67 packages of a fresh install on 2026-12-22 (Python 3.11, Windows). The Linux Docker image has no pywin32 and adds uvloop (MIT or Apache-2.0).

| Package | Version | Licence |
|---|---|---|
| aiohappyeyeballs | 2.7.1 | PSF-2.0 |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT |
| aiosignal | 1.4.0 | Apache-2.0 |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| certifi | 2026.11.20 | **MPL-2.0** |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.3 | MIT |
| claude-agent-sdk | 0.2.202 | MIT (Python code). The bundled Claude Code: proprietary, see section 3 |
| click | 8.5.1 | BSD-3-Clause |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| **edge-tts** | 7.4.2 | **LGPL-3.0-only** (srt.py: MIT) |
| et_xmlfile | 2.0.0 | MIT |
| fastapi | 0.141.1 | MIT |
| frozenlist | 1.8.0 | Apache-2.0 |
| gpsoauth | 3.0.1 | MIT |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httptools | 0.9.0 | MIT |
| httpx | 0.27.2 | BSD-3-Clause |
| httpx-sse | 0.4.3 | MIT |
| idna | 3.22 | BSD-3-Clause |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| lxml | 6.2.1 | BSD-3-Clause (wheel may bundle libiconv, LGPL-2.1) |
| mcp | 1.30.0 | MIT |
| multidict | 7.3.0 | Apache-2.0 |
| openpyxl | 3.1.5 | MIT |
| packaging | 26.2 | Apache-2.0 OR BSD-2-Clause |
| pillow | 13.0.0 | MIT-CMU (bundled libraries are all permissive) |
| pip | 24.0 | MIT |
| propcache | 0.5.4 | Apache-2.0 |
| pycparser | 3.12 | BSD-3-Clause |
| pycryptodomex | 3.24.2 | BSD-2-Clause and public domain parts |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| PyJWT | 2.15.1 | MIT |
| pypdf | 6.21.4 | BSD-3-Clause |
| python-docx | 1.2.0 | MIT |
| python-dotenv | 1.2.2 | BSD-3-Clause |
| python-multipart | 0.0.31 | Apache-2.0 |
| python-pptx | 1.0.2 | MIT |
| pywin32 (Windows only) | 312 | PSF-2.0 |
| PyYAML | 6.0.5 | MIT |
| referencing | 0.37.0 | MIT |
| requests | 2.34.2 | Apache-2.0 |
| rpds-py | 2026.9.1 | MIT |
| segno | 1.6.6 | BSD-3-Clause |
| setuptools | 65.5.0 | MIT |
| sniffio | 1.3.1 | MIT OR Apache-2.0 |
| sse-starlette | 2.4.1 | BSD-3-Clause |
| starlette | 1.6.0 | BSD-3-Clause |
| tabulate | 0.10.0 | MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| urllib3 | 2.8.1 | MIT |
| uv | 0.14.0 | MIT OR Apache-2.0 |
| uvicorn | 0.51.0 | BSD-3-Clause |
| watchfiles | 1.3.0 | MIT |
| websockets | 13.1 | BSD-3-Clause |
| xlsxwriter | 3.3.7 | BSD-2-Clause |
| yarl | 1.25.1 | Apache-2.0 |
| yt-dlp | 2026.12.12 | Unlicense |

**No package is under the GPL or the AGPL.**

## 5. Packages that need care, and what NAOTA does

- **edge-tts (LGPL-3.0).** NAOTA uses it through `import` as a separate pip package and neither copies nor changes its code (`server/routes/voice.py`, `server/stt_upgrade.py`, `server/voice_note.py`). Under the LGPL that is allowed in closed software, on four conditions NAOTA keeps:
  1. The licence comes along: the LGPL-3.0 and GPL-3.0 files sit in `site-packages/edge_tts-*.dist-info/licenses/`, plus this page.
  2. The library stays separate and anyone can swap it for another version (`pip install edge-tts==...`).
  3. Source: the matching release on PyPI (https://pypi.org/project/edge-tts/) and https://github.com/rany2/edge-tts.
  4. NAOTA's [LICENSE](../../LICENSE) says it does not forbid modifying or replacing an LGPL library.
  Moving edge-tts into a separate process is not needed. A different note, not about the licence: edge-tts relies on Microsoft Edge's undocumented read-aloud service, which could stop working at any time.
- **certifi (MPL-2.0).** Used unmodified. Source on PyPI.
- **lxml** may bundle libiconv (LGPL-2.1) in its wheel. Used unmodified through python-docx and python-pptx, and replaceable.
- **yt-dlp** (Unlicense) must stay the plain name. `yt-dlp[default]` would pull in mutagen (GPL-2.0), so requirements.txt carries a reminder.
- **git, FFmpeg and the other GPL and LGPL packages in the Docker image** only run as separate programs. The source offer and the package list of each image: [third_party/debian/README.md](../../third_party/debian/README.md).

## 6. Downloaded by your machine at install or run time (not redistributed by NAOTA)

- The Windows installer (`Naota-Setup.exe`, built with Inno Setup, under the Inno Setup licence) and the macOS `.dmg` hold only NAOTA's scripts and icons. Git for Windows (GPL-2), Python (PSF), Node.js (MIT), uv (MIT/Apache-2.0) and the pip and npm packages are all downloaded by your machine from their official sites.
- Chromium for Playwright (BSD-3) and cloudflared (Apache-2.0): downloaded when you turn that feature on.
- MCP connections run through `npx` or `uvx` (mcp-server-gsc, workspace-mcp, google-ads-mcp, @playwright/mcp...): downloaded when you connect that source, each under its own licence (MIT or Apache-2.0).
- Packs in the NAOTA Store: each shows its own licence on the Store page.
