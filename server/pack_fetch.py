"""Packs whose files may not be passed on: fetched from the official source, after the owner agrees.

Why this exists
---------------
Some third-party skills come under licences that do not let the NAOTA store hand out copies:
GitNexus (PolyForm Noncommercial), Remotion's skills (Remotion License: a paid company licence above
three people, no redistribution grant) and Anthropic's `claude-security` plugin (proprietary,
Anthropic products only). Shipping their files inside a store zip is redistribution by NAOTA.

So such a pack carries no third-party files at all, only its manifest and NAOTA's own docs. Two
optional manifest fields describe the rest:

    license_terms:              # shown on the consent screen; the owner must tick to accept
      name: "PolyForm Noncommercial 1.0.0"
      url: "https://polyformproject.org/licenses/noncommercial/1.0.0"
      vi: "..."                 # plain words: what the licence allows and forbids
      en: "..."
    fetch:                      # where THIS machine downloads the files from, at install time
      kind: github              # a pinned folder of skills in a GitHub repo
      repo: "owner/name"
      ref: "<commit sha or tag>"
      path: "folder/with/skills"
      only: [skill-a, skill-b]  # optional: take just these subfolders
    # or
    fetch:
      kind: claude-plugin       # installed into Claude Code itself, through its own marketplace
      plugin: "claude-security"
      marketplace: "anthropics/claude-plugins-official"

The download happens on the owner's own server when they press Install, straight from the
official source, so NAOTA never holds or passes on a copy. `pack_install.cai` refuses a pack that
has `license_terms` unless the request carries `license_ack`.

Archive rules
-------------
GitHub serves the folder as a zip (codeload). The same distrust as for uploaded packs applies:
only regular files under `path`, no symlinks, no `..`, no absolute paths, no sensitive names, no
executable code that Naota would load (`.py`, native libraries), size and count caps. Members are
written one by one; `extractall` is never called.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import localefmt

GITHUB_ZIP = 'https://codeload.github.com/{repo}/zip/{ref}'
MAX_DOWNLOAD = 200 * 1024 * 1024  # the whole repository zip
MAX_TAKEN = 40 * 1024 * 1024  # what is kept of it
MAX_FILE = 5 * 1024 * 1024
MAX_FILES = 2000
TIMEOUT_S = 120

# The only marketplaces a `claude-plugin` fetch may name. A pack written by anyone cannot make
# Claude Code install from an arbitrary source through Naota.
CLAUDE_MARKETPLACES = ('anthropics/claude-plugins-official',)

_REPO_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$')
_REF_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$')
_NAME_RE = re.compile(r'^[a-z0-9][a-z0-9._-]{0,79}$')
_BLOCKED_SUFFIXES = ('.py', '.pyc', '.pyo', '.so', '.dll', '.dylib', '.exe', '.pem', '.key')
_BLOCKED_NAMES = ('.env', '.git', 'id_rsa', 'id_ed25519')


def _say(vi: str, en: str) -> str:
    return localefmt.chu(vi, en)


def _text(value) -> str:
    return str(value or '').strip()


def _clean_rel(path: str) -> str:
    """A relative POSIX path with no `..`, no leading slash, no empty parts; '' when unsafe."""
    raw = _text(path).replace('\\', '/').strip('/')
    if not raw:
        return ''
    parts = PurePosixPath(raw).parts
    if any(part in ('', '.', '..') for part in parts) or ':' in raw:
        return ''
    return '/'.join(parts)


def license_terms(manifest: dict) -> tuple[dict | None, str]:
    """(terms, '') when the manifest declares valid licence terms, (None, '') when it has none,
    (None, reason) when the field is there but unusable."""
    raw = (manifest or {}).get('license_terms')
    if raw is None:
        return None, ''
    if not isinstance(raw, dict):
        return None, _say('license_terms phải là một object', 'license_terms must be an object')
    terms = {key: _text(raw.get(key)) for key in ('name', 'url', 'vi', 'en')}
    if not (terms['name'] and terms['vi'] and terms['en']):
        return None, _say(
            'license_terms cần đủ name, vi và en',
            'license_terms needs name, vi and en',
        )
    if terms['url'] and not terms['url'].startswith('https://'):
        return None, _say('license_terms.url phải là https://', 'license_terms.url must be https://')
    return terms, ''


def fetch_spec(manifest: dict) -> tuple[dict | None, str]:
    """(spec, '') for a valid `fetch`, (None, '') when absent, (None, reason) when invalid."""
    raw = (manifest or {}).get('fetch')
    if raw is None:
        return None, ''
    if not isinstance(raw, dict):
        return None, _say('fetch phải là một object', 'fetch must be an object')
    kind = _text(raw.get('kind'))
    if kind == 'github':
        repo, ref, path = _text(raw.get('repo')), _text(raw.get('ref')), _clean_rel(raw.get('path'))
        only = raw.get('only') or []
        names_ok = isinstance(only, list) and all(_NAME_RE.match(_text(n)) for n in only)
        if not (_REPO_RE.match(repo) and _REF_RE.match(ref) and '..' not in ref and path and names_ok):
            return None, _say(
                'fetch github cần repo owner/name, ref, path an toàn và only là danh sách tên',
                'a github fetch needs repo owner/name, a ref, a safe path and only as a list of names',
            )
        return {
            'kind': kind,
            'repo': repo,
            'ref': ref,
            'path': path,
            'only': [_text(n) for n in only],
            'url': f'https://github.com/{repo}/tree/{ref}/{path}',
        }, ''
    if kind == 'claude-plugin':
        plugin, market = _text(raw.get('plugin')), _text(raw.get('marketplace'))
        if not _NAME_RE.match(plugin) or market not in CLAUDE_MARKETPLACES:
            return None, _say(
                'fetch claude-plugin cần tên plugin và một kho plugin chính thức của Anthropic',
                "a claude-plugin fetch needs a plugin name and one of Anthropic's official marketplaces",
            )
        return {
            'kind': kind,
            'plugin': plugin,
            'marketplace': market,
            'url': f'https://github.com/{market}',
        }, ''
    return None, _say(f'fetch.kind không hỗ trợ: {kind!r}', f'unsupported fetch.kind: {kind!r}')


def _download(url: str, target: Path) -> str:
    """Stream `url` into `target`; '' on success, else a reason."""
    import httpx

    received = 0
    try:
        with httpx.stream('GET', url, timeout=TIMEOUT_S, follow_redirects=True) as reply:
            if reply.status_code != 200:
                return f'HTTP {reply.status_code}'
            with open(target, 'wb') as out:
                for chunk in reply.iter_bytes(1 << 20):
                    received += len(chunk)
                    if received > MAX_DOWNLOAD:
                        return _say('tệp tải về quá lớn', 'the download is too large')
                    out.write(chunk)
    except Exception as exc:  # network down, DNS, TLS...
        return f'{type(exc).__name__}: {exc}'
    return ''


def _member_target(name: str, prefix: str, only: list) -> tuple[str, str]:
    """(skill folder, path inside it) for a zip member under `prefix`, or ('', '') to skip it."""
    parts = PurePosixPath(name).parts
    if len(parts) < 2:
        return '', ''
    inner = '/'.join(parts[1:])  # drop GitHub's "<repo>-<ref>/" wrapper
    if not inner.startswith(prefix + '/'):
        return '', ''
    rest = _clean_rel(inner[len(prefix) + 1 :])
    if not rest or '/' not in rest:
        return '', ''
    skill, within = rest.split('/', 1)
    if not _NAME_RE.match(skill) or (only and skill not in only):
        return '', ''
    return skill, within


def _blocked(within: str) -> bool:
    lowered = within.lower()
    leaf = lowered.rsplit('/', 1)[-1]
    if lowered.endswith(_BLOCKED_SUFFIXES):
        return True
    return any(leaf == bad or leaf.startswith(bad + '.') for bad in _BLOCKED_NAMES) or any(
        part == '.git' for part in lowered.split('/')
    )


def _take_members(archive: Path, spec: dict, skills_dir: Path) -> tuple[list, str]:
    taken, total, count = set(), 0, 0
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            skill, within = _member_target(info.filename, spec['path'], spec['only'])
            if not skill:
                continue
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode) or _blocked(within):
                continue
            count += 1
            total += info.file_size
            if info.file_size > MAX_FILE or total > MAX_TAKEN or count > MAX_FILES:
                return [], _say('thư mục skill ở nguồn quá lớn', 'the skill folder at the source is too large')
            target = skills_dir / skill / within
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, 'wb') as out:
                shutil.copyfileobj(src, out)
            os.chmod(target, 0o644)
            taken.add(skill)
    missing = [name for name in spec['only'] if name not in taken]
    if missing:
        return [], _say(
            f'nguồn không có skill: {", ".join(missing)}',
            f'the source has no skill named: {", ".join(missing)}',
        )
    return sorted(taken), ''


def fetch_github(spec: dict, pack_dir: Path) -> dict:
    """Download the pinned folder and place its skills under `pack_dir/skills/`."""
    url = GITHUB_ZIP.format(repo=spec['repo'], ref=spec['ref'])
    with tempfile.TemporaryDirectory(prefix='naota-fetch-') as work:
        archive = Path(work) / 'source.zip'
        problem = _download(url, archive)
        if problem:
            return {'ok': False, 'error': _say(
                f'Không tải được từ nguồn chính thức ({spec["url"]}): {problem}. '
                'Kiểm tra mạng của máy chạy Naota rồi bấm Cài lại.',
                f'Could not download from the official source ({spec["url"]}): {problem}. '
                'Check the network of the machine running Naota, then press Install again.',
            )}
        staging = Path(work) / 'skills'
        try:
            names, problem = _take_members(archive, spec, staging)
        except zipfile.BadZipFile:
            names, problem = [], _say('nguồn trả về tệp hỏng', 'the source returned a broken file')
        if problem:
            return {'ok': False, 'error': problem}
        if not names:
            return {'ok': False, 'error': _say(
                f'Nguồn không có skill nào ở {spec["path"]}', f'The source has no skill under {spec["path"]}'
            )}
        skills_dir = pack_dir / 'skills'
        skills_dir.mkdir(parents=True, exist_ok=True)
        for name in names:
            dest = skills_dir / name
            if dest.exists():
                shutil.rmtree(dest, ignore_errors=True)
            shutil.move(str(staging / name), str(dest))
    return {'ok': True, 'skills': names, 'source': spec['url']}


def fetch_claude_plugin(spec: dict) -> dict:
    """Install the plugin into Claude Code on this machine, from Anthropic's own marketplace."""
    import claude_cli

    binary = claude_cli.find_claude_cli()
    if not binary:
        return {'ok': False, 'error': _say(
            'Gói này cài vào Claude Code, mà máy chạy Naota chưa có Claude Code. '
            'Cài Claude Code ở trang Chọn Models rồi bấm Cài lại.',
            'This pack installs into Claude Code, and the machine running Naota has no Claude Code. '
            'Set up Claude Code on the Models page, then press Install again.',
        )}
    argv = [binary, 'plugin', 'install', spec['plugin'], '--marketplace', spec['marketplace'], '--scope', 'user']
    try:
        done = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=TIMEOUT_S,
            stdin=subprocess.DEVNULL,
            creationflags=claude_cli._no_window(),
        )
    except Exception as exc:
        return {'ok': False, 'error': f'{type(exc).__name__}: {exc}'}
    if done.returncode != 0:
        tail = (done.stderr or done.stdout or '').strip()[-300:]
        return {'ok': False, 'error': _say(
            f'Claude Code không cài được plugin {spec["plugin"]}: {tail}',
            f'Claude Code could not install the plugin {spec["plugin"]}: {tail}',
        )}
    return {'ok': True, 'plugin': spec['plugin'], 'source': spec['url']}


def run(spec: dict, pack_dir: Path) -> dict:
    """Fetch what `spec` names onto this machine. {'ok': bool, 'error'?: str, ...}."""
    if spec['kind'] == 'github':
        return fetch_github(spec, pack_dir)
    with contextlib.suppress(Exception):
        return fetch_claude_plugin(spec)
    return {'ok': False, 'error': _say('cài plugin Claude Code không xong', 'installing the Claude Code plugin failed')}
