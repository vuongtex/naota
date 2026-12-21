"""Host model selection and native runtime pins, worked out from invented files only.

The CLI never runs, nobody signs in and no model is called: ``subprocess`` and the settings
decryptor are both patched to fail loudly at the first attempt.

test_improvement_binary_observation attaches ``SelectionTests.setUp``, ``write`` and ``pin`` to
a class of its own, so these three may rely only on module helpers and on what setUp assigns.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import ast
import contextlib
import io
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

TEST_ROOT = Path(tempfile.mkdtemp(prefix='trial-selection-'))
ISOLATED_PATHS = (
    ('NAOTA_STATE_DIR', 'state'),
    ('BRAIN_PATH', 'brain'),
    ('BRAINS_DIR', 'brains'),
    ('OBSIDIAN_VAULT_PATH', 'vault'),
    ('SOURCES_PATH', 'sources'),
    ('NAOTA_SESSIONS_DB', 'state/sessions.sqlite3'),
)
os.environ.update({name: str(TEST_ROOT / place) for name, place in ISOLATED_PATHS})

import improvement_claude as native  # noqa: E402

SELECTION_MODULE = 'improvement_trial_selection'
selection = (
    importlib.import_module(SELECTION_MODULE)
    if importlib.util.find_spec(SELECTION_MODULE)
    else None
)

INERT_BINARY = b'synthetic inert runtime; never executable'
CHANGED_BINARY = b'changed inert runtime'
PROFILE = 'a' * 64
SUPPORTED_EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
BROKEN_SETTINGS_FILES = (
    b'',
    b'{',
    b'[]',
    b'null',
    b'{}',
    b'{"model":{},"model":{}}',
    b'{"model":{"main":{"provider":"anthropic-cli","provider":"openai","model":"x"}}}',
    b'{"unrelated":NaN}',
    b'{"unrelated":Infinity}',
    b'{"unrelated":1e9999}',
    b'\xff',
)
# Settings that seem selectable yet have no exact native counterpart.
UNMAPPED_OPTIONS = (
    ('reasoning', 'off'),
    ('reasoning', 'ultra'),
    ('reasoning', 'Medium'),
    ('reasoning', ' medium '),
    ('fast', True),
    ('claude_auth', 'api_key'),
)
WRONG_TYPED_OPTIONS = (
    ('reasoning', (None, False, 3, [], {})),
    ('fast', (None, 0, 1, 'false', [])),
    ('claude_auth', (None, '', 'unexpected', [], 1)),
)
# Edits to claude_cli.py that the resolver has to treat as altered discovery.
REORDERED_WHICH = (
    b'hit = shutil.which(ten) or shutil.which(ten, path=_duong_dan_tim_binary())',
    b'hit = shutil.which(ten, path=_duong_dan_tim_binary()) or shutil.which(ten)',
)
DROPPED_CONSTANT = (b"_BIN_NHO_FILE = 'bin_paths.json'", b'# absent discovery constant')
DISCOVERY_CHANGED = 'discovery_changed'
NO_NATIVE_RUN = 'No native execution permitted'


def default_config():
    return {
        'model': {
            'main': {'provider': 'anthropic-cli', 'model': 'claude-opus-5-5'},
            'reasoning': 'medium',
            'fast': False,
            'claude_auth': 'subscription',
        }
    }


def start_patch(patcher):
    """Activate a patcher; each test undoes all of them through patch.stopall."""
    patcher.start()


def forbidden(message):
    return AssertionError(message)


def guard_patches(*targets_and_messages):
    """Patchers that make each named callable raise its message the moment it is used."""
    return [
        patch(target, side_effect=forbidden(message)) for target, message in targets_and_messages
    ]


def source_rewriter(read_stable, old, new):
    """Stand-in for ``_read_stable`` that alters claude_cli.py while it is being read."""

    def rewriting_read(path, limit, **kwargs):
        content, identity = read_stable(path, limit, **kwargs)
        if Path(path).name == 'claude_cli.py':
            content = content.replace(old, new)
        return content, identity

    return rewriting_read


def nth_call_hook(original, number, action, *, after=False):
    """Wrap ``original`` so that ``action`` runs on call number ``number``.

    By default ``action`` runs before that call; with ``after`` it runs once the call returned.
    The wrapper counts its calls in ``calls`` so a test can verify how often it was reached.
    """

    def counted(*args):
        counted.calls += 1
        due = counted.calls == number
        if due and not after:
            action()
        value = original(*args)
        if due and after:
            action()
        return value

    counted.calls = 0
    return counted


class StatWrapper:
    """A stat result where only the given attributes are replaced."""

    def __init__(self, real, **overrides):
        self.real = real
        self.__dict__.update(overrides)

    def __getattr__(self, name):
        return getattr(self.real, name)


def counting(original):
    """Wrap ``original`` and keep the number of calls made so far in ``calls``."""

    def counted(*args):
        counted.calls += 1
        return original(*args)

    counted.calls = 0
    return counted


def lstat_override(real_lstat, should_fake, overrides):
    """Path.lstat replacement that fakes some attributes whenever should_fake(path) holds."""

    def fake_lstat(path, *args, **kwargs):
        genuine = real_lstat(path, *args, **kwargs)
        return StatWrapper(genuine, **overrides(genuine)) if should_fake(path) else genuine

    return fake_lstat


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(selection, 'Strict host selection reader is not implemented')
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.settings = self.root / 'settings.json'
        self.binary = self.root / 'synthetic-claude.exe'
        self.binary.write_bytes(INERT_BINARY)
        self.digest = hashlib.sha256(INERT_BINARY).hexdigest()
        self.config = default_config()
        self.write()
        self.addCleanup(patch.stopall)
        runtimes = {(sys.platform, 'synthetic-version', self.digest, 'synthetic-sdk')}
        for patcher in (
            patch.object(native, 'VERIFIED_NATIVE_RUNTIMES', runtimes),
            patch.object(selection.importlib.metadata, 'version', return_value='synthetic-sdk'),
            patch.object(native, 'profile_hash', return_value=PROFILE),
            *guard_patches(
                ('subprocess.run', 'No binary or authentication execution permitted'),
                ('config.read_settings', 'No config fallback/decryption permitted'),
            ),
        ):
            start_patch(patcher)

    def write(self, value=None):
        document = self.config if value is None else value
        self.settings.write_text(json.dumps(document), encoding='utf-8')

    def expected(self):
        return dict(
            provider='anthropic-cli',
            model='claude-opus-5-5',
            reasoning='medium',
            auth_mode='subscription',
            fast=False,
        )

    def pin(self):
        return selection.create_pin(self.settings, self.binary)

    def edit_model(self, **changes):
        """Apply the changes to the stored config's ``model`` section and save it."""
        self.config['model'].update(changes)
        self.write()

    def write_changed(self, field, value):
        """Save a copy of the config in which one ``model`` field holds a new value."""
        changed = copy.deepcopy(self.config)
        changed['model'][field] = value
        self.write(changed)

    def write_main(self, field, value):
        changed = copy.deepcopy(self.config)
        changed['model']['main'][field] = value
        self.write(changed)

    def selected(self):
        return selection.read_selection(self.settings)

    def selected_hash(self):
        return selection.selection_hash(self.selected())

    def assert_pin_refused(self):
        self.assertRaises(ValueError, self.pin)

    def assert_read_refused(self):
        self.assertRaises(ValueError, selection.read_selection, self.settings)

    def test_main_choice_beats_a_different_explicit_legacy_engine(self):
        self.edit_model(engine='openrouter', claude_model='other-legacy-model')
        self.assertEqual(self.selected(), self.expected())

    def test_explicit_legacy_cli_model_is_used_only_when_fully_given(self):
        for empty_main in (None, {}, {'provider': '', 'model': ''}):
            self.edit_model(main=empty_main, engine='cli', claude_model='explicit-legacy-alias')
            self.assertEqual(self.selected()['model'], 'explicit-legacy-alias')
        for partial in (
            {'engine': 'cli'},
            {'engine': 'cli', 'claude_model': ''},
            {'claude_model': 'explicit-but-no-engine'},
            {'engine': 'openrouter', 'claude_model': 'model'},
        ):
            self.write({'model': partial})
            self.assert_read_refused()

    def test_half_filled_main_choice_never_falls_back_to_legacy(self):
        for main in (
            {'provider': 'anthropic-cli', 'model': ''},
            {'provider': '', 'model': 'stray-model'},
            {'provider': 3, 'model': 'model'},
            [],
            'anthropic-cli',
        ):
            self.edit_model(main=main, engine='cli', claude_model='fallback-model')
            self.assert_read_refused()

    def test_absent_options_get_only_their_documented_defaults(self):
        for optional in ('reasoning', 'fast', 'claude_auth'):
            self.config['model'].pop(optional)
        self.write()
        self.assertEqual(self.selected(), {**self.expected(), 'reasoning': 'off'})
        self.assert_pin_refused()

    def test_selection_hash_ignores_stray_secrets_but_moves_with_real_choices(self):
        hash_at_start, pin_at_start = self.selected_hash(), self.pin()
        self.config['model']['anthropic_api_key'] = 'synthetic-unrelated-secret-a'
        self.config['auth'] = {'token': 'synthetic-unrelated-secret-b'}
        self.write()
        self.assertEqual(hash_at_start, self.selected_hash())
        self.assertEqual(pin_at_start, self.pin())
        for field, value in (('reasoning', 'high'), ('fast', True), ('claude_auth', 'api_key')):
            self.write_changed(field, value)
            self.assertNotEqual(hash_at_start, self.selected_hash())
        self.write_main('model', 'different-explicit-model')
        self.assertNotEqual(hash_at_start, self.selected_hash())

    def test_pin_names_the_allowlisted_runtime_and_never_runs_or_edits_files(self):
        taken = self.pin()
        self.assertEqual(
            taken,
            {
                'version': 1,
                'provider': 'anthropic-cli',
                'engine_id': 'claude-sdk',
                'model': 'claude-opus-5-5',
                'reasoning': 'medium',
                'cli_path': str(self.binary),
                'cli_hash': self.digest,
                'cli_version': 'synthetic-version',
                'sdk_version': 'synthetic-sdk',
                'profile_version': native.PROFILE_VERSION,
                'profile_hash': PROFILE,
            },
        )
        self.assertEqual(native.ClaudeTrialAdapter(taken).pin, taken)

        def both_files():
            return self.settings.read_bytes(), self.binary.read_bytes()

        untouched = both_files()
        self.pin()
        self.assertEqual(untouched, both_files())

    def test_unmapped_options_are_reported_as_written_and_then_refused(self):
        for field, value in UNMAPPED_OPTIONS:
            self.write_changed(field, value)
            shown_as = 'auth_mode' if field == 'claude_auth' else field
            self.assertEqual(self.selected()[shown_as], value)
            self.assert_pin_refused()
        self.write_main('provider', 'openai')
        self.assertEqual(self.selected()['provider'], 'openai')
        self.assert_pin_refused()

    def test_every_supported_effort_reaches_the_pin_unchanged(self):
        for effort in SUPPORTED_EFFORTS:
            self.edit_model(reasoning=effort)
            self.assertEqual(self.pin()['reasoning'], effort)

    def test_unreadable_settings_are_errors_and_never_silent_defaults(self):
        for content in BROKEN_SETTINGS_FILES:
            self.settings.write_bytes(content)
            self.assert_read_refused()
        oversized = b' ' * (selection.MAX_SETTINGS_BYTES + 1)
        self.settings.write_bytes(oversized)
        self.assert_read_refused()
        self.settings.unlink()
        self.assert_read_refused()

    def test_wrong_value_types_and_unknown_auth_mode_are_refused(self):
        for field, bad_values in WRONG_TYPED_OPTIONS:
            for bad in bad_values:
                self.write_changed(field, bad)
                self.assert_read_refused()

    def test_file_swapped_in_during_the_read_is_detected(self):
        def swap_in_copy():
            stand_in = self.root / 'alternate.json'
            stand_in.write_text(json.dumps(self.config), encoding='utf-8')
            os.replace(stand_in, self.settings)

        swapping_fstat = nth_call_hook(selection.os.fstat, 2, swap_in_copy, after=True)
        with patch.object(selection.os, 'fstat', side_effect=swapping_fstat):
            self.assert_read_refused()
        self.assertEqual(swapping_fstat.calls, 2)

    def test_changed_path_identity_with_identical_bytes_is_detected(self):
        counting_fstat = counting(selection.os.fstat)
        faked = []

        def second_open_of_settings(path):
            hit = path == self.settings and counting_fstat.calls == 2
            if hit:
                faked.append(path)
            return hit

        new_inode = lstat_override(
            selection.Path.lstat,
            second_open_of_settings,
            overrides=lambda genuine: {'st_ino': genuine.st_ino + 1},
        )
        with (
            patch.object(selection.os, 'fstat', counting_fstat),
            patch.object(selection.Path, 'lstat', new_inode),
        ):
            self.assertRaisesRegex(
                ValueError, 'source_changed', selection.read_selection, self.settings
            )
        self.assertTrue(faked)

    def test_settings_edited_while_the_pin_is_taken_are_detected(self):
        def change_reasoning_then_profile():
            self.edit_model(reasoning='high')
            return PROFILE

        with patch.object(native, 'profile_hash', side_effect=change_reasoning_then_profile):
            self.assert_pin_refused()

    def test_binary_edited_while_the_pin_is_taken_is_detected(self):
        def replace_binary_then_profile():
            self.binary.write_bytes(CHANGED_BINARY)
            return PROFILE

        with patch.object(native, 'profile_hash', side_effect=replace_binary_then_profile):
            self.assert_pin_refused()

    def test_profile_or_sdk_version_moving_between_reads_is_detected(self):
        with patch.object(native, 'profile_hash', side_effect=[PROFILE, 'b' * 64]):
            self.assert_pin_refused()
        drifting = ['synthetic-sdk', 'changed-sdk']
        with patch.object(selection.importlib.metadata, 'version', side_effect=drifting):
            self.assert_pin_refused()

    def test_edit_made_during_the_final_profile_check_is_still_caught(self):
        for target in (self.settings, self.binary):
            self.write()
            self.binary.write_bytes(INERT_BINARY)

            def change_target(target=target):
                if target == self.settings:
                    self.write_changed('reasoning', 'high')
                else:
                    target.write_bytes(CHANGED_BINARY)

            late_edit = nth_call_hook(lambda: PROFILE, 2, change_target)
            with patch.object(native, 'profile_hash', side_effect=late_edit):
                self.assert_pin_refused()

    def test_unlisted_ambiguous_sdkless_or_replaced_runtime_cannot_be_pinned(self):
        ambiguous = {
            (sys.platform, label, self.digest, 'synthetic-sdk') for label in ('one', 'two')
        }
        for runtimes in (set(), ambiguous):
            with patch.object(native, 'VERIFIED_NATIVE_RUNTIMES', runtimes):
                self.assert_pin_refused()
        metadata = selection.importlib.metadata
        with patch.object(metadata, 'version', side_effect=metadata.PackageNotFoundError):
            self.assert_pin_refused()
        self.binary.write_bytes(b'unverified replacement')
        self.assert_pin_refused()

    def test_binary_path_must_be_absolute_existing_and_a_file(self):
        for wrong in (Path('relative-claude.exe'), self.root / 'missing.exe', self.root):
            self.assertRaises(ValueError, selection.create_pin, self.settings, wrong)

    def test_reparse_point_on_a_source_or_parent_folder_is_refused(self):
        # A faked Windows reparse attribute stands in for a junction, so no admin right is needed.
        for marked in (self.settings, self.root, self.binary):
            reparse = lstat_override(
                selection.Path.lstat,
                lambda path, marked=marked: path == marked,
                overrides=lambda _genuine: {'st_file_attributes': 0x400},
            )
            with patch.object(selection.Path, 'lstat', reparse):
                self.assert_pin_refused()

    def test_hash_refuses_extra_fields_and_errors_never_quote_the_file(self):
        with_secret = {**self.expected(), 'synthetic_secret': 'never-output-this'}
        self.assertRaises(ValueError, selection.selection_hash, with_secret)
        with self.assertRaises(ValueError) as caught:
            self.settings.write_text('{"model":,"synthetic":"never-output-this"}', encoding='utf-8')
            selection.read_selection(self.settings)
        self.assertNotIn('never-output-this', str(caught.exception))


def sandbox_environment(root, state, old_binary, current_binary):
    """All variables the CLI finder consults, each aimed inside the temp folder."""
    return {
        'NAOTA_STATE_DIR': str(state),
        'NAOTA_CLAUDE_CLI': '',
        'NAOTA_CLAUDE_BIN': str(old_binary),
        'PATH': str(current_binary.parent),
        'PATHEXT': '.EXE',
        'HOME': str(root),
        'USERPROFILE': str(root),
        'APPDATA': str(root / 'appdata'),
        'LOCALAPPDATA': str(root / 'local'),
        'ProgramFiles': str(root / 'programs'),
        'ProgramFiles(x86)': str(root / 'programs86'),
        'ProgramData': str(root / 'programdata'),
        'NVM_HOME': str(root / 'nvm'),
        'NVM_SYMLINK': str(root / 'nvm-link'),
    }


def find_cli_branch(source):
    """The ``if 'cli_path' in fields:`` statement inside ClaudeSDK._options."""

    def named(nodes, kind, name):
        return next(node for node in nodes if isinstance(node, kind) and node.name == name)

    sdk_class = named(ast.parse(source).body, ast.ClassDef, 'ClaudeSDK')
    options_method = named(sdk_class.body, ast.FunctionDef, '_options')
    condition = ast.dump(ast.parse("'cli_path' in fields", mode='eval').body)
    return next(
        node
        for node in options_method.body
        if isinstance(node, ast.If) and ast.dump(node.test) == condition
    )


class SDKResolverTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(
            callable(getattr(selection, 'resolve_sdk_cli', None)),
            'Read-only ordinary SDK CLI resolver is not implemented',
        )
        import claude_cli
        import claude_sdk_engine

        self.cli = claude_cli
        self.sdk = claude_sdk_engine
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.root / 'state'
        self.state.mkdir()
        self.current = self.executable('current')
        self.old = self.executable('old')
        self.extra = self.executable('.local/bin')
        self.remembered = self.state / 'bin_paths.json'
        self.addCleanup(patch.stopall)
        for patcher in (
            patch.dict(
                os.environ, sandbox_environment(self.root, self.state, self.old, self.current)
            ),
            patch.object(self.cli, '_BIN_NHO', {'data': None}),
            *guard_patches(
                ('subprocess.run', NO_NATIVE_RUN),
                ('subprocess.Popen', NO_NATIVE_RUN),
                ('config.read_settings', 'No decrypted settings permitted'),
            ),
        ):
            start_patch(patcher)

    def executable(self, directory):
        target = self.root / directory / ('claude.exe' if os.name == 'nt' else 'claude')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'inert synthetic executable; never execute')
        target.chmod(0o700)
        return target

    def resolved_cli(self):
        return selection.resolve_sdk_cli(self.cli, self.sdk, self.state)

    def assert_resolution_fails(self, pattern=None):
        if pattern is None:
            self.assertRaises(ValueError, self.resolved_cli)
        else:
            self.assertRaisesRegex(ValueError, pattern, self.resolved_cli)

    def memory(self):
        """The in-process path cache claude_cli is holding right now."""
        return self.cli._BIN_NHO['data']

    def set_memory(self, binary):
        self.cli._BIN_NHO['data'] = None if binary is None else {'claude': str(binary)}

    def hide_path_and_extra(self, *, drop_extra=True):
        os.environ['PATH'] = str(self.root / 'empty')
        if drop_extra:
            self.extra.unlink()

    def remember_on_disk(self, binary):
        self.remembered.write_text(json.dumps({'claude': str(binary)}), encoding='utf-8')
        return self.remembered.read_bytes()

    def ordinary_turn_choice(self):
        # Run nothing but the CLI path branch of the real ClaudeSDK._options. That shows what an
        # ordinary turn would choose without constructing an engine.
        engine_file = SERVER / 'claude_sdk_engine.py'
        branch = ast.Module(body=[find_cli_branch(engine_file.read_bytes())], type_ignores=[])
        namespace = {'fields': {'cli_path': None}, 'kw': {}, 'os': os}
        with contextlib.redirect_stderr(io.StringIO()):
            exec(compile(branch, str(engine_file), 'exec'), namespace)
        if 'cli_path' not in namespace['kw']:
            return None
        return Path(namespace['kw']['cli_path'])

    def test_current_path_wins_over_remembered_and_other_finder_override_without_writes(self):
        saved = self.remember_on_disk(self.old)
        self.assertEqual(self.resolved_cli(), self.current)
        self.assertIsNone(self.memory())
        self.assertEqual(self.remembered.read_bytes(), saved)
        self.assertEqual(self.ordinary_turn_choice(), self.current)

    def test_sdk_override_wins_and_invalid_override_never_falls_back(self):
        os.environ['NAOTA_CLAUDE_CLI'] = f'  {self.old}  '
        self.assertEqual(self.resolved_cli(), self.old)
        self.assertEqual(self.ordinary_turn_choice(), self.old)
        for override in (
            str(self.root / 'missing.exe'),
            'relative.exe',
            str(self.root / '_bundled' / 'claude.exe'),
        ):
            os.environ['NAOTA_CLAUDE_CLI'] = override
            self.assert_resolution_fails()

    def test_real_extra_directories_precede_remembered_cache(self):
        self.hide_path_and_extra(drop_extra=False)
        self.set_memory(self.old)
        self.assertEqual(self.resolved_cli(), self.extra)
        self.assertEqual(self.memory(), {'claude': str(self.old)})
        self.assertFalse(self.remembered.exists())
        self.assertEqual(self.ordinary_turn_choice(), self.extra)

    def test_loaded_cache_wins_over_different_disk_without_cache_mutation(self):
        self.hide_path_and_extra()
        self.set_memory(self.old)
        saved = self.remember_on_disk(self.current)
        self.assertEqual(self.resolved_cli(), self.old)
        self.assertEqual(self.ordinary_turn_choice(), self.old)
        self.assertEqual(self.remembered.read_bytes(), saved)

    def test_cold_cache_is_read_without_loading_it_and_unresolved_has_no_sdk_fallback(self):
        self.hide_path_and_extra()
        self.remember_on_disk(self.old)
        self.assertEqual(self.resolved_cli(), self.old)
        self.assertIsNone(self.memory())
        self.assertEqual(self.ordinary_turn_choice(), self.old)
        self.set_memory(None)
        self.remembered.unlink()
        self.assert_resolution_fails('unavailable')
        self.assertIsNone(self.memory())
        self.assertFalse(self.remembered.exists())

    def test_unknown_current_binary_cannot_choose_old_allowlisted_binary(self):
        self.set_memory(self.old)
        chosen = self.resolved_cli()
        self.assertEqual(chosen, self.current)
        settings_file = self.root / 'settings.json'
        settings_file.write_text(
            json.dumps(
                {
                    'model': {
                        'main': {'provider': 'anthropic-cli', 'model': 'selected'},
                        'reasoning': 'medium',
                        'claude_auth': 'subscription',
                        'fast': False,
                    }
                }
            ),
            encoding='utf-8',
        )
        self.old.write_bytes(b'different old inert allowlisted executable')
        old_runtime = (
            sys.platform,
            'old',
            hashlib.sha256(self.old.read_bytes()).hexdigest(),
            'sdk',
        )
        with (
            patch.object(native, 'VERIFIED_NATIVE_RUNTIMES', {old_runtime}),
            patch.object(selection.importlib.metadata, 'version', return_value='sdk'),
        ):
            self.assertRaisesRegex(
                ValueError, 'runtime_unverified', selection.create_pin, settings_file, chosen
            )

    def test_concrete_loaded_modules_and_unmodified_runtime_discovery_required(self):
        self.assertRaises(
            ValueError,
            selection.resolve_sdk_cli,
            types.ModuleType('claude_cli'),
            self.sdk,
            self.state,
        )
        old_location = str(self.old)
        # The engine is handed in bound, so ``engine.old`` is looked up on the SDK object.
        for tampering in (
            patch.object(self.cli, '_THU_MUC_BIN_THEM', (str(self.old.parent),)),
            patch.object(self.cli, 'tim_binary', lambda name: old_location),
            patch.object(
                self.sdk.ClaudeSDK, '_options', lambda engine: {'cli_path': str(engine.old)}
            ),
        ):
            with tampering:
                self.assert_resolution_fails(DISCOVERY_CHANGED)
        self.assertRaises(
            ValueError, selection.resolve_sdk_cli, self.cli, self.sdk, self.root / 'different-state'
        )

    def test_source_runtime_disagreement_cannot_claim_actual_ordinary_priority(self):
        reordered = source_rewriter(selection._read_stable, *REORDERED_WHICH)
        with patch.object(selection, '_read_stable', side_effect=reordered):
            self.assert_resolution_fails(DISCOVERY_CHANGED)

    def test_current_binary_replacement_between_resolution_passes_is_rejected(self):
        second_pass_swap = nth_call_hook(
            selection._discovery_guard,
            2,
            lambda: self.current.write_bytes(b'changed inert executable'),
        )
        with patch.object(selection, '_discovery_guard', side_effect=second_pass_swap):
            self.assert_resolution_fails(DISCOVERY_CHANGED)
        self.assertEqual(second_pass_swap.calls, 2)

    def test_missing_discovery_source_constant_returns_a_safe_unavailable_error(self):
        without_constant = source_rewriter(selection._read_stable, *DROPPED_CONSTANT)
        with patch.object(selection, '_read_stable', side_effect=without_constant):
            self.assert_resolution_fails('trial_selection_discovery_unavailable')

    def test_loaded_cache_and_environment_change_between_passes_is_rejected(self):
        genuine_guard = selection._discovery_guard
        for late_change in (
            lambda: os.environ.__setitem__('NAOTA_CLAUDE_CLI', str(self.current)),
            lambda: self.set_memory(self.current),
        ):
            os.environ.update(NAOTA_CLAUDE_CLI='', PATH=str(self.root / 'empty'))
            self.extra.unlink(missing_ok=True)
            self.set_memory(self.old)
            hooked = nth_call_hook(genuine_guard, 2, late_change)
            with patch.object(selection, '_discovery_guard', side_effect=hooked):
                self.assert_resolution_fails(DISCOVERY_CHANGED)

    def test_cold_malformed_or_dead_remembered_file_is_unavailable_without_writes(self):
        self.hide_path_and_extra()
        for content in (
            b'{',
            b'{"claude":"missing"}',
            b'{"claude":3}',
            b'{"claude":"one","claude":"two"}',
        ):
            self.remembered.write_bytes(content)
            self.assert_resolution_fails()
            self.assertIsNone(self.memory())
            self.assertEqual(self.remembered.read_bytes(), content)


if __name__ == '__main__':
    unittest.main()
