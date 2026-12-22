"""Edge voice picker: the real names Hoài My / Nam Minh plus all five multilingual voices.

Why this exists: Edge ships only two native Vietnamese voices (HoaiMy, NamMinh). The five
newer multilingual voices (Ava, Emma, Andrew, Brian, William) also speak Vietnamese and sound
smoother. They use the same /tts route and need nothing on the server, so the only thing that
can break is the UI: an option without a value, a label missing from one of the two
dictionaries (the raw key shows up instead of text), or a voice-test page that no longer matches.
The default female voice must be labelled with her real name "Hoài My" (it used to say
"Minh Thư", which was corrected on request).

The seven radio cards became a single select (#voiceSel), because seven stacked cards took
almost 600px for one choice. The contract is unchanged: seven values, a label in both
dictionaries. Only where it is read moved, from <input type=radio> to <option value=...>.
"""

import json
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = ROOT / 'dashboard'


def read_text(*parts):
    return DASHBOARD.joinpath(*parts).read_text(encoding='utf-8')


INDEX = read_text('index.html')
VOICE_TEST = read_text('voice-test.html')
VI = json.loads(read_text('i18n', 'vi.json'))
EN = json.loads(read_text('i18n', 'en.json'))

failures: list[str] = []


def check(label: str, passed: bool) -> None:
    print(('PASS: ' if passed else 'FAIL: ') + label)
    if not passed:
        failures.append(label)


def in_both_dictionaries(key):
    return bool(VI.get(key)) and bool(EN.get(key))


NATIVE_VOICES = ['vi-VN-HoaiMyNeural', 'vi-VN-NamMinhNeural']
# voice id -> (display name, i18n key of its option label)
MULTILINGUAL_VOICES = {
    'en-US-AvaMultilingualNeural': ('Ava', 'qs.voice_opt_ava'),
    'en-US-EmmaMultilingualNeural': ('Emma', 'qs.voice_opt_emma'),
    'en-US-AndrewMultilingualNeural': ('Andrew', 'qs.voice_opt_andrew'),
    'en-US-BrianMultilingualNeural': ('Brian', 'qs.voice_opt_brian'),
    'en-AU-WilliamMultilingualNeural': ('William', 'qs.voice_opt_william'),
}

class SelectOptions(HTMLParser):
    """The <option> tags of one <select id=...>, in page order, each as its attribute dict.

    Attributes are read by name, so neither their order nor line breaks inside a tag matter.
    """

    def __init__(self, select_id):
        super().__init__(convert_charrefs=True)
        self.select_id = select_id
        self.inside = False
        self.options: list[dict] = []

    def handle_starttag(self, tag, attrs):
        if tag == 'select':
            self.inside = dict(attrs).get('id') == self.select_id
        elif tag == 'option' and self.inside:
            self.options.append({name: value or '' for name, value in attrs})

    def handle_endtag(self, tag):
        if tag == 'select':
            self.inside = False


def options_of(page, select_id):
    reader = SelectOptions(select_id)
    reader.feed(page)
    reader.close()
    return reader.options


# Only the options inside the voice select count; the rest of the page is ignored.
picker = options_of(INDEX, 'voiceSel')
option_values = [opt.get('value', '') for opt in picker]
label_key_of = {opt.get('value'): opt.get('data-i18n') for opt in picker}
check('every option of the voice picker has a value', all(option_values))
# The voice-test page lists bare options: a value and its text, nothing else.
test_page_values = [
    opt['value'] for opt in options_of(VOICE_TEST, 'voiceSelect') if set(opt) == {'value'}
]

# The eighth option "auto" lets the voice follow the language being read (voice-lang.js). It is
# not an Edge voice and has to sit last, so the first option, the default, stays the same.
check(
    "voice picker: the last option is 'auto' (follows the language)", option_values[-1:] == ['auto']
)
edge_voices = [value for value in option_values if value != 'auto']
check(
    'voice picker lists exactly 7 Edge voices, no repeats',
    len(edge_voices) == 7 and len(set(edge_voices)) == 7,
)
check('both native Vietnamese voices are still there', all(v in edge_voices for v in NATIVE_VOICES))
check('all 5 multilingual voices are present', set(MULTILINGUAL_VOICES).issubset(edge_voices))
# No "checked" attribute is needed: the first option is the default, and app.js falls back to it
# when a saved voice has left the list.
check('the default voice is Emma (first option)', edge_voices[0] == 'en-US-EmmaMultilingualNeural')
check(
    'the female voice is labelled Hoài My, Minh Thư is gone',
    'Hoài My' in VI.get('qs.voice_opt_hoaimy', '') and 'Minh Thư' not in INDEX,
)
check('the Nam Minh label is unchanged', 'Nam Minh' in VI.get('qs.voice_opt_namminh', ''))
for native_key in ('qs.voice_opt_hoaimy', 'qs.voice_opt_namminh'):
    check(f'{native_key} exists in BOTH vi.json and en.json', in_both_dictionaries(native_key))

for voice_id, (name, label_key) in MULTILINGUAL_VOICES.items():
    vi_label = VI.get(label_key, '')
    check(f'{name}: its option uses key {label_key}', label_key_of.get(voice_id) == label_key)
    check(
        f'{name}: key {label_key} exists in BOTH vi.json and en.json',
        in_both_dictionaries(label_key),
    )
    check(
        f'{name}: the Vietnamese label names the voice and says it is multilingual',
        name in vi_label and 'đa ngôn ngữ' in vi_label,
    )
    check(f'{name}: listed on the voice-test page', voice_id in test_page_values)

check(
    'the multilingual note line has an i18n key in both dictionaries',
    'data-i18n="qs.voice_ml_note"' in INDEX and in_both_dictionaries('qs.voice_ml_note'),
)
check('voice-test says Hoài My as well', 'Hoài My' in VOICE_TEST and 'Minh Thư' not in VOICE_TEST)

# Project rule: no em dash in any voice string.
EM_DASH = '\u2014'
voice_strings = [text for key, text in VI.items() if key.startswith('qs.voice_')]
voice_strings += [text for key, text in EN.items() if key.startswith('qs.voice_')]
check('voice strings contain no em dash', all(EM_DASH not in text for text in voice_strings))

if failures:
    print(f'\n{len(failures)} FAIL')
    sys.exit(1)
print('\nOK')
