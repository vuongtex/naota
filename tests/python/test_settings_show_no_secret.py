"""GET /settings shows no stored key or token in full, whatever section it is in.

    python tests/run.py settings_show_no_secret
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json, os, sys, tempfile  # noqa: E401

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-nosecret-')

from fastapi.testclient import TestClient  # noqa: E402
import config, main  # noqa: E401,E402

settings = config.read_settings()
planted = {}
for number, dotted in enumerate(config._SECRET_PATHS):
    *branch, leaf = dotted.split('.')
    holder = settings
    for step in branch:
        if not isinstance(holder.get(step), dict):
            holder[step] = {}
        holder = holder[step]
    planted[dotted] = f'secret-{number:03d}-abcdefghij'
    holder['one' if leaf == '*' else leaf] = planted[dotted]
main.cfgmod.read_settings = lambda: json.loads(json.dumps(settings))

web = TestClient(main.app, base_url='http://localhost')
import routes.settings_page as page  # noqa: E402

view = page.settings_get()
shown = json.dumps(view, ensure_ascii=False)
leaked = [dotted for dotted, value in planted.items() if value in shown]
print(('ok   ' if not leaked else 'FAIL ') + f'no secret in full ({len(planted)} places tried)', leaked)
flagged = view['zalo_bot'].get('token_set') is True and view['telegram']['token_set'] is True
print(('ok   ' if flagged else 'FAIL ') + 'the page still knows a token is there')
sys.exit(0 if flagged and not leaked else 1)
