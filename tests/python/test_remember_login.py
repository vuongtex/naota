"""The "Keep me signed in" box of the sign-in screen (issue: a borrowed computer stayed signed in).

    python tests/run.py remember_login      (offline)

How long each kind of session lives is covered by test_login_sessions.py, the cookie by
test_account_wiring.py.
"""

from _paths import ROOT  # noqa: E402
import json
import os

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
recheck_fn = app_js[app_js.index('async function recheckLoginAfterRefusal(') :]
recheck_fn = recheck_fn[: recheck_fn.index('\n}\n')]
check(
    "'sign-in expired' appears only after this page was signed in",
    'if (signedInHere && failure' in recheck_fn
    and 'if (str.authed) {\n\t\tsignedInHere = true;' in app_js,
)
if failed_labels:
    raise SystemExit(f'{len(failed_labels)} check(s) failed')
print('all ok')
