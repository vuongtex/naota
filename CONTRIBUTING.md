# How to contribute to NAOTA

*You are reading the English guide. Vietnamese version: [Tiếng Việt](docs/i18n/vi/CONTRIBUTING.md)*

Thanks for wanting to help. A small team in Vietnam builds Naota, and we now welcome contributors from anywhere. Write issues, pull requests and reviews in English whenever you like.

Taking part means you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems the way [SECURITY.md](SECURITY.md) describes, never in a public issue.

## What you can do

- **Found a bug or want a feature?** Open an [issue](https://github.com/vuongtex/naota/issues/new/choose) from one of the templates.
- **Translate.** The interface, the docs and the connection store can all go into your language (see [Translations](#translations)). It is the easiest place to start.
- **Extend Naota.** Add a connector to the connection store, a **plugin** (a native Python tool every brain can call), or a **skill** (know-how written as a markdown file).
- **Fix code.** Start with [ARCHITECTURE.md](ARCHITECTURE.md). The code base began in Vietnamese, so you will meet identifiers like `chuan_hoa` (normalise) or `nhac_hen` (reminder).

Planning something larger than a small fix? Open an issue first, so we agree on the direction before you spend time on code.

## Setting up a dev copy

```bash
git clone https://github.com/<you>/naota.git && cd naota
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m uvicorn main:app --app-dir server --port 7777   # open http://localhost:7777
```

For the complete app, CLI brains included, use `install.sh` on Linux or macOS and `install.ps1` on Windows. Point `NAOTA_STATE_DIR` and `BRAINS_DIR` at a scratch folder so your experiments never touch your real data.

## Tests

```bash
python tests/run.py          # the whole suite, Python and JS, roughly 7 minutes
python tests/run.py --py     # Python files only
python tests/run.py --js     # JS files only (needs node)
python tests/run.py i18n     # only files with "i18n" in their name
```

`tests/run.py` finds `.venv` on its own and works from any folder in the repo. Each test is a plain script that prints `ok` and `FAIL` lines. To see one file in detail, run it directly: `python tests/python/test_<name>.py`. CI runs this same suite on every pull request.

## From branch to merge

1. **Fork** the repo. Name your branch after the work, for example `fix-mobile-zoom` or `add-spanish-ui`.
2. Make your change and run the tests on your machine. PRs that skip this step usually stumble on small things that only CI then catches.
3. Open the PR against `main` of `vuongtex/naota`. The template asks **why** the change is needed. The diff already shows what changed.
4. CI has to be green. The maintainer reviews every PR by hand. Outside contributions are never merged automatically.

**About versions and changelogs:** every merge to `main` ships a new version. That means a bump in `VERSION` and an entry in two changelogs: [CHANGELOG.md](CHANGELOG.md) in Vietnamese and [CHANGELOG.en.md](CHANGELOG.en.md) in English. Outside contributors should not touch any of these three files. The maintainer bumps the version and writes the entries at merge time.

## How we write code

- **Do only what the PR is for.** No unrelated refactors, no bonus features.
- **Comments say why**: a constraint you cannot see, a workaround, a bug from the past. They never repeat what the next line plainly does.
- **Never use the em dash (U+2014) or the en dash (U+2013)**, not in code, docs or strings. Use a hyphen, a comma or a colon. Those dashes make text-to-speech stumble, and tests scan the text Naota shows and speaks for them.
- **Which language the code is in:** write new modules, identifiers and comments in English. When editing an existing file, match the language that file already uses. There is no need to translate code you are not changing.
- **On-screen text is never fixed to one language:**
  - Dashboard: add the key to both `dashboard/i18n/vi.json` and `dashboard/i18n/en.json`, then call `t("your.key")`. `tests/js/test_i18n.mjs` fails if Vietnamese text shows up in running JS code.
  - Server: write `localefmt.chu("Vietnamese text", "English text")`. If you do not write Vietnamese, put the English text in both places and mention it in the PR. The maintainer will translate it.
  - Prompts and tool descriptions sent to the AI model are the exception. They stay in Vietnamese. The model reads them fine and answers in whatever language the user writes.
- **Commit messages and PR descriptions:** English is preferred.

The maintainer's own working rules (reserving a version number, when to merge, how changelog entries are worded) are written in Vietnamese in [docs/quy-uoc-dev.md](docs/quy-uoc-dev.md).

## Translations

Naota already **answers** in the language you write to it. A translation goes further and brings the interface, the docs and the voice into that language. You can help at three sizes:

1. **The README.** The READMEs and quick starts in `docs/i18n/<code>/` (Chinese, Spanish, Japanese, Hindi, Portuguese, Korean, Russian, German, French, Indonesian) are machine translations. Native speakers are very welcome to correct them. Just keep the `translated-from` marker on the first line. To add a new language:
   - translate [README.en.md](README.en.md) and [QUICKSTART.en.md](QUICKSTART.en.md) into `docs/i18n/<code>/`, for example `docs/i18n/fr/README.md`;
   - fix the relative links, which climb three folders: `../../../`;
   - add a row for the language to `LANGS` in `tools/check_translations.py`, and its flag as `docs/assets/flags/<country>.svg`;
   - run `python tools/check_translations.py --bars`, which rewrites the language bar and the flag row in every README and quick start;
   - make `<!-- translated-from: README.en.md sha256:000000 -->` the first line of the page (name `QUICKSTART.en.md` in the quick start), then run `python tools/check_translations.py --stamp <file>`, which fills in the right value;
   - run `python tests/python/test_translated_pages.py`. It needs nothing installed and lists dead links and missing sections.
2. **The dashboard.** Copy `dashboard/i18n/en.json` to `dashboard/i18n/<code>.json` and translate the values. Never translate the keys. An unfinished file is fine: every key you have not done yet simply shows in English.
3. **The full language.** Register it in `server/lang_registry.py` so the voice, date formats and currency follow it as well. If you like, add `system/mcp-catalog.<code>.json` for the connection store.

The README and the quick start are written in English first. When either one changes, the **Translations** workflow lists the translations that have fallen behind. That is a warning, never a failed build. After you update one, run `python tools/check_translations.py --stamp <file>`.

The server, the voice and the full-language handbook exist only in English and Vietnamese. A dashboard translation (item 2) is still worth doing by itself. Readers whose browser uses that language see it, and it shows up in the language pickers. For those readers, everything the server says (Telegram, background work, the voice) stays in English.

## Need help?

Ask in an issue, or leave a comment on the PR you are working on. English and Vietnamese questions are both fine.
