"""Interface language picker at the foot of the sidebar (1.46.1).

    python tests/run.py rail_lang_picker      (no network)

1.3.0 moved the picker into Settings only and the owner could no longer find where to switch Vietnamese and English.
It is back above the version line. This test keeps it from being dropped again without anyone noticing."""

from _paths import ROOT  # noqa: E402
import re

DASH = ROOT / 'dashboard'


def _read(name):
    return (DASH / name).read_text(encoding='utf-8')


def test_picker_sits_in_the_sidebar_above_the_version_line():
    html = _read('index.html')
    rail = html.split('<nav', 1)[1].split('</nav>', 1)[0]
    assert 'id="cotNguBao" hidden' in rail and 'id="railLang"' in rail
    assert rail.index('id="cotNguBao"') < rail.index('id="cotVersion"')
    assert 'data-i18n-aria="settings.ui_lang.title"' in rail


def test_picker_stays_hidden_until_filled_and_in_the_icon_only_rail():
    css = _read('console.css')
    assert re.search(r'\.cot-ngu\[hidden\][^{]*\{\s*display:\s*none', css)
    assert re.search(r'\.rail\.collapsed \.cot-ngu[^{]*\{\s*display:\s*none', css)


def test_picker_uses_the_same_list_and_save_path_as_settings():
    con = _read('console.js')
    m = re.search(
        r"const (\w+) = document\.getElementById\('cotNguBao'\);\s*"
        r"const (\w+) = document\.getElementById\('railLang'\);",
        con,
    )
    assert m, 'the rail picker block is not found'
    wrap, sel = m.groups()
    langs = 'languages'
    assert f'const {langs} = window.NaotaSettingsPage.languages(settings);' in con
    block = con[m.start() : m.start() + 1500]
    assert f'{langs}.length > 1' in block
    assert f'NaotaI18n.setLang({sel}.value)' in block
    assert f"saveSetting('locale', {{ ui_lang: languageToSave({sel}.value) }})" in block
    assert f'{wrap}.hidden = false' in block


def test_the_picker_follows_the_language_in_use():
    con = _read('console.js')
    heard = con[con.index("window.addEventListener('naota:i18n'") :][:2500]
    assert "const sel = document.getElementById('railLang');" in heard and 'sel.value = NaotaI18n.lang()' in heard


if __name__ == '__main__':
    for name, fn in list(globals().items()):
        if name.startswith('test_') and callable(fn):
            fn()
    print('OK')
