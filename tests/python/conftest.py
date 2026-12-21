"""pytest hook, used only when someone runs a pytest-style file by hand (`pytest tests/python/<f>`).

The CI runner does not use pytest at all. It launches each test file as a separate script, because
plenty of them call `sys.exit()` at module level, and that would end a pytest run halfway through
collection. Scripts get two things just by importing `_paths`: server/ on sys.path and a private
temp folder that is removed when the process exits. Until every file is pytest style, this hook
hands the same setup to the pytest-style files.
"""

from os.path import join

from _paths import TEST_TMP


def pytest_configure(config):
    if config.option.basetemp:
        # A --basetemp given on the command line is respected as is.
        return
    # Otherwise tmp_path lives inside the private folder under a one-letter name, because
    # pytest's default `pytest-of-<user>/pytest-N/` nesting can make Windows paths longer than
    # 260 characters, at which point writing files fails.
    config.option.basetemp = join(TEST_TMP, 'p')
