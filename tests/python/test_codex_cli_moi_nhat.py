"""Regression tests for selecting the newest installed Codex CLI.

    python tests/run.py codex_cli_moi_nhat

The CLI supplies the model catalog, so a stale binary can hide newer models.
Versions are mocked to keep the test independent of a real Codex installation."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
from pathlib import Path

import claude_cli as cc  # noqa: E402

_breaks = []


def verify(name, condition_val) -> None:
    print(('ok   ' if condition_val else 'FAIL ') + name)
    if not condition_val:
        _breaks.append(name)


def main():
    with tempfile.TemporaryDirectory() as scratch:
        base_dir = Path(scratch) / 'home'
        appdata = Path(scratch) / 'appdata'
        workstation = base_dir / '.codex' / '.sandbox-bin' / 'codex.exe'
        npm_val = appdata / 'npm' / 'codex.cmd'
        location_cli = base_dir / 'path-codex'
        on_device = base_dir / '.local' / 'bin' / 'codex'
        locations = [workstation, npm_val]
        if os.name != 'nt':
            locations.extend((location_cli, on_device))
        for path in locations:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('mock')

        prior_functions = (cc._home_dir, cc.tim_binary, cc._codex_version)
        prior_env = {name: os.environ.get(name) for name in ('APPDATA', 'NAOTA_CODEX_BIN')}
        versions_val = {}
        cc._home_dir = lambda: base_dir
        cc._codex_version = lambda path: versions_val.get(path)
        os.environ['APPDATA'] = str(appdata)
        os.environ.pop('NAOTA_CODEX_BIN', None)
        try:
            if os.name == 'nt':
                cc.tim_binary = lambda name: None
                versions_val.update({str(workstation): (0, 147, 0), str(npm_val): (0, 160, 0)})
                verify(
                    'newer npm CLI wins over older Desktop CLI', cc.find_codex_cli() == str(npm_val)
                )

                versions_val[str(workstation)] = (0, 161, 0)
                verify(
                    'newer Desktop CLI wins over npm CLI', cc.find_codex_cli() == str(workstation)
                )

                versions_val.clear()
                verify(
                    'unknown versions preserve the prior candidate order',
                    cc.find_codex_cli() == str(workstation),
                )

                npm_val.unlink()
                verify(
                    'a single installed CLI is selected', cc.find_codex_cli() == str(workstation)
                )
            else:
                cc.tim_binary = lambda name: str(location_cli)
                versions_val.update({str(location_cli): (0, 153, 4), str(on_device): (0, 162, 1)})
                verify(
                    'newer local CLI wins over stale PATH CLI',
                    cc.find_codex_cli() == str(on_device),
                )

                versions_val[str(location_cli)] = (0, 163, 0)
                verify('newer PATH CLI remains selected', cc.find_codex_cli() == str(location_cli))

                versions_val.clear()
                verify(
                    'unknown POSIX versions preserve PATH precedence',
                    cc.find_codex_cli() == str(location_cli),
                )

                on_device.unlink()
                versions_val[str(location_cli)] = (0, 153, 4)
                verify(
                    'PATH CLI works when no local CLI exists',
                    cc.find_codex_cli() == str(location_cli),
                )

                replace = base_dir / 'custom-codex'
                replace.write_text('mock')
                os.environ['NAOTA_CODEX_BIN'] = str(replace)
                verify(
                    'explicit CLI override remains authoritative',
                    cc.find_codex_cli() == str(replace),
                )
        finally:
            cc._home_dir, cc.tim_binary, cc._codex_version = prior_functions
            for name, val_item in prior_env.items():
                if val_item is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = val_item
    return 1 if _breaks else 0


if __name__ == '__main__':
    raise SystemExit(main())
