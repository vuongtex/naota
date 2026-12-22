# OpenAI Codex CLI (in the Docker image)

The NAOTA Docker image installs `@openai/codex` from npm (version pinned by the release build,
`CODEX_CLI_VERSION` in the Dockerfile). NAOTA does not change it. The npm package itself ships no
licence or notice file, so they are kept here, as the Apache License 2.0 (section 4) asks.

| Part | Licence | Text |
|---|---|---|
| `@openai/codex` and its native binary `@openai/codex-linux-x64` | Apache-2.0, Copyright 2025 OpenAI | `LICENSE-Apache-2.0.txt`, `NOTICE` (copied from https://github.com/openai/codex) |
| `zsh` shipped inside that package (`codex-resources/zsh`) | Zsh licence (MIT-like) | `zsh-LICENCE.txt` (copied from https://github.com/zsh-users/zsh) |
| `bwrap` (bubblewrap) shipped inside that package (`codex-resources/bwrap`) | LGPL-2.0-or-later | Full text in the image at `/usr/share/common-licenses/LGPL-2` and `LGPL-2.1`. Source: https://github.com/openai/codex/tree/rust-v<version>/codex-rs/vendor/bubblewrap and https://github.com/containers/bubblewrap |
| `rg` (ripgrep) shipped inside that package (`codex-path/rg`) | Unlicense OR MIT | https://github.com/BurntSushi/ripgrep |

Source code of the exact build: https://github.com/openai/codex, tag `rust-v<version>`, where
`<version>` is the Codex version printed by `codex --version` in the container.
