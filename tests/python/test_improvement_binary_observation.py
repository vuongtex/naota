"""Within one bounded observation the CLI binary is hashed at most twice, and a reused hash is
verified again instead of being trusted.

Everything works on scratch files: no real program starts and no model is asked anything.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import asyncio
import concurrent.futures
import hashlib
import os
import threading
import unittest
from unittest import mock

import improvement_claude
import improvement_trial_selection as selection
import test_improvement_trial_selection as scaffolds


def spy_on_stable_reads():
    """Patch _read_stable with a mock that still runs the real code but records every call."""
    return mock.patch.object(selection, '_read_stable', wraps=selection._read_stable)


class BoundedBinaryHashTests(unittest.TestCase):
    # The selection suite already sets up a fake brain (settings, binary, profile stub); borrow it.
    setUp = scaffolds.SelectionTests.setUp
    write = scaffolds.SelectionTests.write
    pin = scaffolds.SelectionTests.pin

    def in_scope(self, body):
        """Wrap `body` in the observation scope, failing with a clear message when it is missing."""
        bounded = getattr(selection, '_bounded_binary_reads', None)
        self.assertTrue(callable(bounded), 'Bounded fresh CLI observation is absent')
        return bounded(body)

    def pin_repeatedly(self, times):
        return [self.pin() for _ in range(times)]

    def full_binary_reads(self, spy):
        """Only full digest reads of the binary count; reading any other file is free."""
        return [
            call
            for call in spy.call_args_list
            if call.kwargs.get('digest') and call.args[0] == self.binary
        ]

    def assert_binary_hashed(self, spy, times, message=None):
        self.assertEqual(len(self.full_binary_reads(spy)), times, message)

    # How often the binary is hashed.

    def test_twelve_pins_hash_the_binary_twice_yet_check_everything_else_each_time(self):
        twelve = self.in_scope(lambda: self.pin_repeatedly(12))
        sdk_version = selection.importlib.metadata.version

        with spy_on_stable_reads() as spy:
            views = twelve()
            self.assert_binary_hashed(spy, 2)
            self.assertEqual(views, [views[0]] * 12)
            # The cheap checks are never cached: each pin runs both of them.
            self.assertEqual(improvement_claude.profile_hash.call_count, 24)
            self.assertEqual(sdk_version.call_count, 24)
            twelve()
            self.assert_binary_hashed(spy, 4, 'No cache across view resolutions')

    def test_reusing_the_hash_still_reopens_the_file_and_checks_its_descriptor(self):
        def pin_then_pin_under_fstat_spy():
            self.pin()
            with mock.patch.object(selection.os, 'fstat', wraps=selection.os.fstat) as fstat:
                self.pin()
                # With the hash reused, both settings files and the binary are still reopened.
                self.assertGreaterEqual(fstat.call_count, 6)

        with spy_on_stable_reads() as spy:
            self.in_scope(pin_then_pin_under_fstat_spy)()
        self.assert_binary_hashed(spy, 2)

    # What must never be cached.

    def test_settings_profile_and_sdk_are_read_fresh_next_to_a_cached_binary_hash(self):
        fresh_profile = 'c' * 64

        def change_everything_except_the_binary():
            before = self.pin()
            self.config['model']['main']['model'] = 'new-owner-selected-model'
            self.write()
            improvement_claude.profile_hash.return_value = fresh_profile
            after = self.pin()
            self.assertNotEqual(before['model'], after['model'])
            self.assertEqual(after['profile_hash'], fresh_profile)
            unverified_sdk = mock.patch.object(
                selection.importlib.metadata, 'version', return_value='unverified-sdk'
            )
            with unverified_sdk, self.assertRaisesRegex(ValueError, 'runtime_unverified'):
                self.pin()

        self.in_scope(change_everything_except_the_binary)()

    def test_digests_of_other_files_are_never_cached_inside_the_scope(self):
        side_file = self.root / 'source.py'
        side_file.write_bytes(b'first source')

        def digest_of_source():
            return selection._read_stable(side_file, 1024, digest=True)[0]

        def rewrite_source():
            self.pin()
            earlier = digest_of_source()
            side_file.write_bytes(b'other source')
            later = digest_of_source()
            self.assertNotEqual(earlier, later)
            self.assertEqual(later, hashlib.sha256(b'other source').hexdigest())

        self.in_scope(rewrite_source)()

    # The binary changes while its hash sits in the cache.

    def test_same_size_edit_with_metadata_restored_is_caught_by_the_final_full_read(self):
        real_identity = selection._identity
        original_stat = self.binary.stat()
        original_identity = real_identity(original_stat)

        def identity_ignoring_the_edit(info):
            # For the same inode, keep answering with the identity from before the edit.
            return original_identity if info.st_ino == original_stat.st_ino else real_identity(info)

        def two_pins_then_one_changed_byte():
            self.pin_repeatedly(2)
            content = self.binary.read_bytes()
            self.binary.write_bytes(b'X' + content[1:])
            os.utime(self.binary, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
            return 'must not escape'

        edit = self.in_scope(two_pins_then_one_changed_byte)
        with (
            mock.patch.object(selection, '_identity', side_effect=identity_ignoring_the_edit),
            spy_on_stable_reads() as spy,
            self.assertRaisesRegex(ValueError, 'source_changed'),
        ):
            edit()
        self.assert_binary_hashed(spy, 2)

    def test_losing_read_access_on_a_cached_hash_surfaces_immediately(self):
        os_open = selection.os.open

        def deny_the_binary(path, *args, **kwargs):
            if path != self.binary:
                return os_open(path, *args, **kwargs)
            raise PermissionError('Synthetic read revocation')

        def revoke_between_pins():
            self.pin()
            with mock.patch.object(selection.os, 'open', side_effect=deny_the_binary):
                self.pin()
            self.fail('A pin must not escape the permission denial')

        with self.assertRaisesRegex(ValueError, 'source_unavailable'):
            self.in_scope(revoke_between_pins)()

    def test_a_replaced_or_deleted_binary_cannot_use_the_cached_hash(self):
        def swap_in_identical_copy():
            self.pin()
            copy_path = self.binary.with_name('replacement.exe')
            copy_path.write_bytes(self.binary.read_bytes())
            copy_path.replace(self.binary)
            self.pin()

        def delete_binary():
            self.pin()
            self.binary.unlink()
            self.pin()

        swapped = self.in_scope(swap_in_identical_copy)
        deleted = self.in_scope(delete_binary)
        with self.assertRaisesRegex(ValueError, 'source_changed'):
            swapped()
        with self.assertRaisesRegex(ValueError, 'source_unavailable'):
            deleted()

    # Where a scope ends, and which scopes are allowed at all.

    def test_errors_and_cancellation_drop_the_cache_and_propagate_unchanged(self):
        for raised in (RuntimeError('original failure'), asyncio.CancelledError()):

            def pin_then_raise(raised=raised):
                self.pin()
                raise raised

            broken = self.in_scope(pin_then_raise)
            with spy_on_stable_reads() as spy:
                with self.assertRaises(type(raised)) as context:
                    broken()
                self.assertIs(context.exception, raised)
                # A pin after the failed scope starts hashing afresh; no cache survives the error.
                self.pin()
                self.assert_binary_hashed(spy, 2)

    def test_a_scope_inside_another_is_refused_and_leaks_nothing(self):
        nested = self.in_scope(lambda: self.pin())

        def outer_scope():
            self.pin()
            nested()

        with self.assertRaisesRegex(ValueError, 'observation_nested'):
            self.in_scope(outer_scope)()
        self.pin()

    def test_one_thread_never_reuses_a_hash_taken_by_another(self):
        both_pinned = threading.Barrier(2)
        genuine_read = selection._read_stable
        hashes_per_thread = {}
        guard = threading.Lock()

        def counting_read(path, *args, **kwargs):
            hashing_binary = path == self.binary and kwargs.get('digest')
            if hashing_binary:
                with guard:
                    thread_id = threading.get_ident()
                    hashes_per_thread[thread_id] = hashes_per_thread.get(thread_id, 0) + 1
            return genuine_read(path, *args, **kwargs)

        def per_thread(_index):
            self.pin()
            both_pinned.wait(timeout=10)
            return self.pin_repeatedly(11)

        scoped = self.in_scope(per_thread)
        with (
            mock.patch.object(selection, '_read_stable', side_effect=counting_read),
            concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor,
        ):
            first_views, second_views = executor.map(scoped, (1, 2))
        self.assertEqual(sorted(hashes_per_thread.values()), [2, 2])
        self.assertEqual(first_views, second_views)

    def test_only_plain_sync_functions_may_be_wrapped(self):
        async def coroutine_body():
            self.pin()

        def generator_body():
            yield self.pin()

        async def async_generator_body():
            yield self.pin()

        for body in (coroutine_body, generator_body, async_generator_body):
            with self.assertRaisesRegex(TypeError, 'requires_sync'):
                self.in_scope(body)


if __name__ == '__main__':
    unittest.main()
