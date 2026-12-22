"""Packs whose files may not be passed on: fetched from the official source, after the owner agrees.

Why this exists
---------------
Some third-party skills come under licences that do not let the NAOTA store hand out copies:
GitNexus (PolyForm Noncommercial), Remotion's skills (Remotion License: a paid company licence above
three people, no redistribution grant) and Anthropic's `claude-security` plugin (proprietary,
Anthropic products only). Shipping their files inside a store zip is redistribution by NAOTA.

So such a pack carries no third-party files at all, only its manifest and NAOTA's own docs. Two
optional manifest fields describe the rest (`fetch` is refused without `license_terms`):

    license_terms:              # shown on the consent screen; the owner must tick to accept
      name: "PolyForm Noncommercial 1.0.0"
      url: "https://polyformproject.org/licenses/noncommercial/1.0.0"
      vi: "..."                 # plain words: what the licence allows and forbids
      en: "..."
    fetch:                      # where THIS machine downloads the files from, at install time
      kind: github              # a pinned folder of skills in a GitHub repo
      repo: "owner/name"
      ref: "<full 40-character commit id>"   # a branch or tag can move after the owner agreed
      path: "folder/with/skills"
      only: [skill-a, skill-b]  # optional: take just these subfolders
    # or
    fetch:
      kind: claude-plugin       # installed into Claude Code itself, through its own marketplace
      plugin: "claude-security"
      marketplace: "anthropics/claude-plugins-official"

The download happens on the owner's own server when they press Install, straight from the
official source, so NAOTA never holds or passes on a copy. `pack_install.cai` refuses a pack that
has `license_terms` unless the request carries `license_ack`. What gets installed is exactly the
list on the consent screen (`provides.skills`): a skill missing at the source stops the install, one
the pack never mentioned is left out.

Archive rules
-------------
GitHub serves the folder as a zip (codeload). The same distrust as for uploaded packs applies:
only regular files under `path`, no symlinks, no `..`, no absolute paths, no sensitive names, no
executable code that Naota would load (`.py`, native libraries), size and count caps. Members are
written one by one; `extractall` is never called.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urljoin, urlsplit

import localefmt

GITHUB_ZIP = 'https://codeload.github.com/{repo}/zip/{ref}'
MAX_DOWNLOAD = 200 * 1024 * 1024  # the whole repository zip
MAX_TAKEN = 40 * 1024 * 1024  # what is kept of it
MAX_FILE = 5 * 1024 * 1024
MAX_FILES = 2000
TIMEOUT_S = 120  # one `claude plugin` command
READ_TIMEOUT_S = 30  # silence from the source
TOTAL_TIMEOUT_S = 300  # the whole download, however steadily it trickles
# GitHub's own hosts. A redirect anywhere else is refused.
_SOURCE_HOSTS = ('codeload.github.com', 'github.com')
_MAX_REDIRECTS = 3

# The only marketplaces a `claude-plugin` fetch may name. A pack written by anyone cannot make
# Claude Code install from an arbitrary source through Naota.
CLAUDE_MARKETPLACES = ('anthropics/claude-plugins-official',)

_REPO_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$')
_COMMIT_RE = re.compile(r'^[0-9a-f]{40}$')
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
        if not (_REPO_RE.match(repo) and _COMMIT_RE.match(ref) and path and names_ok):
            return None, _say(
                'fetch github cần repo owner/name, ref là mã commit đủ 40 ký tự, path an toàn và only là danh sách tên',
                'a github fetch needs repo owner/name, ref as a full 40-character commit id, a safe path and only as a list of names',
            )
        promised = [_text(n) for n in ((manifest.get('provides') or {}).get('skills') or [])]
        if not promised or not all(_NAME_RE.match(n) for n in promised):
            return None, _say(
                'gói có fetch github phải kể tên skill ở provides.skills',
                'a pack with a github fetch must list its skills in provides.skills',
            )
        if only and {_text(n) for n in only} != set(promised):
            return None, _say(
                'fetch.only khác danh sách ở provides.skills',
                'fetch.only differs from the list in provides.skills',
            )
        return {
            'kind': kind,
            'repo': repo,
            'ref': ref,
            'path': path,
            'only': promised,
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


def _source_url(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == 'https' and parts.hostname in _SOURCE_HOSTS and parts.port in (None, 443)


def _too_slow() -> str:
    return _say(
        f'tải quá {TOTAL_TIMEOUT_S // 60} phút chưa xong',
        f'the download did not finish within {TOTAL_TIMEOUT_S // 60} minutes',
    )


def _download(url: str, target: Path) -> str:
    """Stream `url` into `target`; '' on success, else a reason."""
    import httpx

    deadline = time.monotonic() + TOTAL_TIMEOUT_S
    try:
        with httpx.Client(timeout=READ_TIMEOUT_S, follow_redirects=False) as client:
            for _hop in range(_MAX_REDIRECTS + 1):
                if not _source_url(url):
                    return _say('nguồn chuyển sang một máy lạ', 'the source redirected to an unknown host')
                with client.stream('GET', url) as reply:
                    if reply.is_redirect:
                        url = urljoin(url, reply.headers.get('location', ''))
                        continue
                    if reply.status_code != 200:
                        return f'HTTP {reply.status_code}'
                    return _save(reply, target, deadline)
    except Exception as exc:  # network down, DNS, TLS...
        return f'{type(exc).__name__}: {exc}'
    return _say('nguồn chuyển hướng quá nhiều lần', 'the source redirected too many times')


def _save(reply, target: Path, deadline: float) -> str:
    received = 0
    with open(target, 'wb') as out:
        for chunk in reply.iter_bytes(1 << 16):
            received += len(chunk)
            if received > MAX_DOWNLOAD:
                return _say('tệp tải về quá lớn', 'the download is too large')
            if time.monotonic() > deadline:
                return _too_slow()
            out.write(chunk)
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


def _take_members(archive: Path, spec: dict, skills_dir: Path) -> tuple[list, list, str]:
    """(skills taken, files left out, problem)."""
    taken, left_out, total, count = set(), [], 0, 0
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            skill, within = _member_target(info.filename, spec['path'], spec['only'])
            if not skill:
                continue
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode) or _blocked(within):
                left_out.append(f'{skill}/{within}')
                continue
            count += 1
            total += info.file_size
            if info.file_size > MAX_FILE or total > MAX_TAKEN or count > MAX_FILES:
                return [], [], _say('thư mục skill ở nguồn quá lớn', 'the skill folder at the source is too large')
            target = skills_dir / skill / within
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, 'wb') as out:
                shutil.copyfileobj(src, out)
            os.chmod(target, 0o644)
            taken.add(skill)
    missing = [name for name in spec['only'] if name not in taken]
    if missing:
        return [], [], _say(
            f'nguồn không có skill: {", ".join(missing)}',
            f'the source has no skill named: {", ".join(missing)}',
        )
    return sorted(taken), left_out, ''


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
        names, left_out, problem = _take_members(archive, spec, staging)
        if problem:
            return {'ok': False, 'error': problem}
        skills_dir = pack_dir / 'skills'
        skills_dir.mkdir(parents=True, exist_ok=True)
        for name in names:
            dest = skills_dir / name
            if dest.exists():
                shutil.rmtree(dest)
            shutil.move(str(staging / name), str(dest))
    return {'ok': True, 'skills': names, 'left_out': left_out, 'source': spec['url']}


def _claude_plugin(binary: str, *arguments: str) -> tuple[bool, str]:
    """Run `claude plugin <arguments>`: (worked, output or the reason it did not)."""
    import claude_cli

    try:
        done = subprocess.run(
            [binary, 'plugin', *arguments],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=TIMEOUT_S,
            stdin=subprocess.DEVNULL,
            creationflags=claude_cli._no_window(),
        )
    except Exception as exc:  # noqa: BLE001 - a missing binary or a timeout is a reason, not a crash
        return False, f'{type(exc).__name__}: {exc}'
    if done.returncode != 0:
        return False, (done.stderr or done.stdout or '').strip()[-300:]
    return True, done.stdout or ''


def _claude_binary() -> str:
    import claude_cli

    return claude_cli.find_claude_cli() or ''


def plugin_id(spec: dict) -> str:
    """Claude Code's own name for the plugin: <plugin>@<marketplace name>."""
    return f"{spec['plugin']}@{spec['marketplace'].rsplit('/', 1)[-1]}"


def _plugin_present(binary: str, name: str) -> bool | None:
    """Whether Claude Code has this plugin at user scope; None when it cannot be told."""
    worked, said = _claude_plugin(binary, 'list', '--json')
    if not worked:
        return None
    try:
        rows = json.loads(said)
        return any(row.get('id') == name and row.get('scope') == 'user' for row in rows)
    except (ValueError, TypeError, AttributeError):
        return None


def fetch_claude_plugin(spec: dict) -> dict:
    """Install the plugin into Claude Code on this machine, from Anthropic's own marketplace."""
    binary = _claude_binary()
    if not binary:
        return {'ok': False, 'error': _say(
            'Gói này cài vào Claude Code, mà máy chạy Naota chưa có Claude Code. '
            'Cài Claude Code ở trang Chọn Models rồi bấm Cài lại.',
            'This pack installs into Claude Code, and the machine running Naota has no Claude Code. '
            'Set up Claude Code on the Models page, then press Install again.',
        )}
    name = plugin_id(spec)
    before = _plugin_present(binary, name)
    worked, said = _claude_plugin(
        binary, 'install', spec['plugin'], '--marketplace', spec['marketplace'], '--scope', 'user'
    )
    if not worked:
        return {'ok': False, 'error': _say(
            f'Claude Code không cài được plugin {spec["plugin"]}: {said}',
            f'Claude Code could not install the plugin {spec["plugin"]}: {said}',
        )}
    # Only a plugin that certainly was not there before counts as added by Naota: removing the pack
    # must never take away one the owner installed themselves.
    return {'ok': True, 'plugin': name, 'added': before is False, 'source': spec['url']}


def remove_claude_plugin(name: str) -> str:
    """Take a plugin Naota added out of Claude Code again; '' when it is gone, else a reason."""
    binary = _claude_binary()
    if not binary:
        why = _say('không tìm thấy Claude Code', 'Claude Code was not found')
    else:
        if _plugin_present(binary, name) is False:
            return ''  # the owner removed it already
        worked, why = _claude_plugin(binary, 'uninstall', name, '--scope', 'user')
        if worked:
            return ''
    return _say(
        f'Chưa gỡ được plugin {name} khỏi Claude Code ({why}). Gỡ tay: claude plugin uninstall {name}',
        f'The plugin {name} could not be removed from Claude Code ({why}). By hand: claude plugin uninstall {name}',
    )


def run(spec: dict, pack_dir: Path) -> dict:
    """Fetch what `spec` names onto this machine. {'ok': bool, 'error'?: str, ...}. Never raises.

    Blocking, for minutes on a slow line: call it from a worker thread."""
    try:
        return fetch_github(spec, pack_dir) if spec['kind'] == 'github' else fetch_claude_plugin(spec)
    except zipfile.BadZipFile:
        why = _say('nguồn trả về tệp hỏng', 'the source returned a broken file')
    except Exception as exc:  # noqa: BLE001 - disk full, a file where a folder should be...
        why = f'{type(exc).__name__}: {exc}'
    return {'ok': False, 'error': _say(
        f'Tải xong nhưng không đặt được vào máy: {why}. Chưa có gì thay đổi, bạn bấm Cài lại được.',
        f'Downloaded, but it could not be put in place: {why}. Nothing was changed, you can press Install again.',
    )}
