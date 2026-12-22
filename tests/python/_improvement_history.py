"""Stand-ins for improvement-schema versions 7 to 10 that never shipped, used by migration tests.

Those versions only lived on an engineering branch that was squash-merged, so CI cannot fetch
them with `git show`. Each fixture under fixtures/improvement_history/<id>/ is NAOTA's own
rebuild of what a test needs from that version:

- the schema blocks (`improvement_*_schema`) are frozen snapshots of their SCHEMA and IMMUTABLE
  constants (and `statements()` for the recipe block), one statement per line;
- `improvement_store` is a minimal `ensure()` that leaves a database at exactly that version,
  with the same backups, statements and version row the old build wrote, and nothing else;
- `improvement_improver_inputs` builds the improver input the way it was built before the
  sealed history moved into improvement_tuning_history.

The SHA-256 values below pin every file, so an edited fixture fails loudly instead of quietly
testing something else. They are stored as .py.txt so nothing imports or lints them as live
code. The ids keep the short commit names the tests already use."""

from __future__ import annotations

import hashlib
import sys
import types
from pathlib import Path

FIXTURE_DIR = Path(__file__).with_name('fixtures') / 'improvement_history'
COMMIT_ALIASES = {
    '79e5985c': '79e5985c',
    '3fad8de8': '3fad8de8',
    'c93cb71825accbb7f07cb5633902d706ce0f51c9': 'c93cb718',
    'c93cb718': 'c93cb718',
    'dbdec4eb622bc46a0b025753a079b5f8821ef4a6': 'dbdec4eb',
    'dbdec4eb': 'dbdec4eb',
}
PINNED_SHA256 = {
    (
        '3fad8de8',
        'improvement_store',
    ): '3d87f43a0b820d4ebe7b5b99e5f49bf89d5980c2d8ba7e59d20c89da5fc559cd',
    (
        '79e5985c',
        'improvement_candidate_schema',
    ): '50b4c5d5940e5ba293c01abcb3794f06c485cabae90c381bf97c5d6181b76bba',
    (
        '79e5985c',
        'improvement_case_schema',
    ): 'cd467f3f7721ba783ec83801e508ef534001c7437d4ac338c8203d6717cc484e',
    (
        '79e5985c',
        'improvement_experiment_schema',
    ): '48e4005810e978a899279473ca68baba29661b1dac85c0adce457eefc49f6e69',
    (
        '79e5985c',
        'improvement_operation_schema',
    ): '0414dc855d5791e2c8d9ef60602816fc8ac31f720dd6a1950a9f80d5a521792c',
    (
        '79e5985c',
        'improvement_store',
    ): 'fcac3035db6e6a7dc8f156adaa4ad7d13af8866f108747121b80a70d185a9556',
    (
        '79e5985c',
        'improvement_trial_schema',
    ): '3efd6d36cce88d1a971df3c367c731f2ce598454dbd83e06310c0700633a49d6',
    (
        '79e5985c',
        'improvement_view_schema',
    ): 'fbb2a878959e5dfcd147ade5aae8bcf2cdd86047fb9960b7a342f949b63f4a7d',
    (
        'c93cb718',
        'improvement_recipe_schema',
    ): '82f3d95a07dfb515252439be00bd9c52edd57555970aebe493f8022d7e530ae2',
    (
        'c93cb718',
        'improvement_store',
    ): 'b509443b53aed6c730b0b91356ee18f86106e2e560e94efff27e2116c1a206c6',
    (
        'dbdec4eb',
        'improvement_improver_inputs',
    ): '728afb4f7d2ef88b132bd4cdb91977f41c709496014bb03953de9ac90b45e359',
}


def source(rev: str, module_file: str) -> bytes:
    short_id = COMMIT_ALIASES[rev]
    blob = (FIXTURE_DIR / short_id / (module_file + '.py.txt')).read_bytes()
    if hashlib.sha256(blob).hexdigest() != PINNED_SHA256[(short_id, module_file)]:
        raise AssertionError(f'historical fixture {short_id}/{module_file} changed')
    return blob


def load(rev: str, module_file: str, mod_name: str):
    mod = types.ModuleType(mod_name)
    sys.modules[mod_name] = mod
    short_id = COMMIT_ALIASES[rev]
    exec(
        compile(source(rev, module_file), f'{short_id}/server/{module_file}.py', 'exec'),
        mod.__dict__,
    )
    return mod
