"""The "Keep me signed in" box of the sign-in screen (issue: a borrowed computer stayed signed in).

    python tests/run.py remember_login      (offline)

How long each kind of session lives is covered by test_login_sessions.py, the cookie by
test_account_wiring.py.
"""

from _paths import ROOT  # noqa: E402
import json
import os

from _chat_frame import run_case  # noqa: E402

failed_labels = []


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failed_labels.append(label)


def dashboard_text(*parts):
    with open(os.path.join(ROOT, 'dashboard', *parts), encoding='utf-8') as handle:
        return handle.read()


index_html = dashboard_text('index.html')
sign_in_form = index_html[
    index_html.index('id="authOverlay"') : index_html.index('id="dangnhapGui2"')
]
check(
    'the sign-in screen has the checkbox, ticked by default',
    'id="dangnhapRemember"' in sign_in_form
    and 'type="checkbox" id="dangnhapRemember" checked' in sign_in_form,
)
check(
    'its explanation lives in an (i) block',
    'class="chuthich-than" hidden data-i18n="auth.remember_info"' in sign_in_form,
)
app_js = dashboard_text('app.js')
submit_handler = app_js[app_js.index("getElementById('dangnhapGui2').addEventListener") :]
submit_handler = submit_handler[: submit_handler.index('/auth/login')]
check(
    'the sign-in button posts the choice',
    "form.append('remember'" in submit_handler and 'dangnhapRemember' in submit_handler,
)
for lang in ('vi', 'en'):
    strings = json.loads(dashboard_text('i18n', f'{lang}.json'))
    check(
        f'{lang}.json has the new labels',
        all(
            strings.get(key)
            for key in ('auth.remember', 'auth.remember_info', 'sec.not_remembered')
        ),
    )
# A browser that never held a session (the borrowed device) must not greet the user with "your sign-in
# has expired": the refused socket check only says so once this page has seen a valid session.
# (`expired` is told apart by tests/js/test_chat_races.js, M20.)
wrong = run_case("""
const source = require('node:fs').readFileSync('../../dashboard/app.js', 'utf8');
const from = source.indexOf('async openLogin(expired) {');
const job = source.slice(from, source.indexOf('\\n\\t\\t},', from) + 4);
const said = async (expired, shown) => {
  const line = { textContent: '' };
  let gates = 0;
  const parts = {
    setupAuthGate: async () => { gates += 1; }, document: { getElementById: () => line },
    authOverlay: { classList: { contains: () => shown } }, window: { t: (key) => key },
  };
  await new Function(...Object.keys(parts), `return { ${job} };`)(...Object.values(parts)).openLogin(expired);
  return [gates, line.textContent];
};
eq(await said(true, true), [1, 'app.ws_login_lost']);
eq(await said(false, true), [1, '']);
eq(await said(true, false), [1, '']);
""")
check("'sign-in expired' appears only after this page was signed in" + wrong, not wrong)
if failed_labels:
    raise SystemExit(f'{len(failed_labels)} check(s) failed')
print('all ok')
