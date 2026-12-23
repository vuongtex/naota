"""The checks NAOTA runs in a repository before a push see none of the server's keys.

    python tests/run.py push_checks_get_no_keys
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile  # noqa: E401

import github_gate as gate  # noqa: E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


SECRETS = ('NAOTA_ADMIN_PASSWORD', 'OPENAI_API_KEY', 'GEMINI_API_KEY', 'GITHUB_TOKEN', 'ELEVENLABS_API_KEY')
os.environ.update(dict.fromkeys(SECRETS, 'hidden-value'), SHOP_MODE='open')
with tempfile.TemporaryDirectory(prefix='naota-pushcheck-', ignore_cleanup_errors=True) as repo:
    with open(os.path.join(repo, 'show.py'), 'w', encoding='utf-8') as script:
        script.write("import os\nfor k in sorted(os.environ): print(k + '=' + os.environ[k])\n")
    folder, program = os.path.split(sys.executable)
    os.environ['PATH'] = folder + os.pathsep + os.environ.get('PATH', '')
    result = gate.run_checks(repo, [{'name': 'env', 'run': f'{program} show.py'}])[0]
    seen = result.get('output') or ''
check('the check ran', result['status'] == 'pass')
check('no key reaches it', 'hidden-value' not in seen and not any(name in seen for name in SECRETS))
check('ordinary settings still do', 'SHOP_MODE=open' in seen and 'CI=true' in seen)
check('so does the program path', 'PATH=' in seen.upper())

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
