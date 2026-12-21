"""An uploaded picture can dress the pet and also serve as the browser tab icon.

The owner's request, word for word: "thêm chức năng có thể upload hình riêng của pet, và hình
đó sẽ có thể đổi được favicon luôn để người ta phân biệt khi có nhiều naota". This goes through
the real settings save and the real icon routes and pins three things:
  - dashboard.pet.image only keeps a name the /avatars store really holds; "" clears it, and a
    path or other junk never lands in settings.
  - /pet-icon, /favicon.ico and the page itself show the picture while `favicon` is on, and
    fall back to the logo when it is off.
  - /pet-icon is reachable without a session, because the login screen shows the tab icon too.
"""

import _paths  # noqa: F401
import json
import os
import tempfile

state_dir = tempfile.mkdtemp(prefix='naota-pet-picture-')
os.environ['NAOTA_STATE_DIR'] = state_dir
os.environ['BRAINS_DIR'] = os.path.join(state_dir, 'brains')
os.environ['NAOTA_SESSIONS_DB'] = os.path.join(state_dir, 'sessions.db')

import main  # noqa: E402
import avatar_upload  # noqa: E402
import config  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

# Only the four handlers this test talks to, mounted on a bare app.
HANDLERS = (
    ('post', '/settings', main.settings_set),
    ('get', '/pet-icon', main.pet_icon),
    ('get', '/favicon.ico', main.favicon_ico),
    ('get', '/', main.root),
)
bare_app = FastAPI()
for verb, route, handler in HANDLERS:
    getattr(bare_app, verb)(route)(handler)
client = TestClient(bare_app)

PICTURE = b'\x89PNG\r\n\x1a\n' + b'\x00' * 64
stored_name = avatar_upload.luu(PICTURE)
icon_href = '/pet-icon?v=' + stored_name.split('.')[0]


def save_pet(fields):
    """Post pet settings the way the dashboard does, then read back what was kept."""
    form = {'section': 'dashboard', 'data': json.dumps({'pet': fields})}
    reply = client.post('/settings', data=form)
    assert reply.status_code == 200, reply.text
    return config.read_settings()['dashboard']['pet']


def page_html():
    return client.get('/').text


def logo_on_tab():
    """True while no pet picture is picked as the tab icon."""
    return main._pet_icon_file() is None


# Nothing uploaded yet: the tab carries the logo.
assert logo_on_tab()
assert '/pet-icon' not in page_html()

# A stored picture is accepted and the tab icon follows it (the switch starts out on).
pet = save_pet({'image': stored_name, 'favicon': True})
assert pet['image'] == stored_name and pet['favicon'] is True, pet
icon_reply = client.get('/pet-icon')
assert icon_reply.status_code == 200 and icon_reply.content == PICTURE, icon_reply.status_code
assert client.get('/favicon.ico').content == PICTURE
page = page_html()
assert f'<link rel="icon" href="{icon_href}">' in page, 'page icon link'
assert f'<link rel="apple-touch-icon" href="{icon_href}">' in page, 'apple icon link'

# Junk (a path, a name the store lacks, markup, a number) must not replace the good name.
for junk in ('../settings.json', '0123456789abcdef0123.png', 'x"><script>', 42):
    pet = save_pet({'image': junk})
    assert pet['image'] == stored_name, (junk, pet)

# Switch off: the pet still wears the picture while the tab returns to the logo.
pet = save_pet({'favicon': False})
assert pet['image'] == stored_name and pet['favicon'] is False, pet
assert logo_on_tab()
assert client.get('/pet-icon').content != PICTURE
assert '/pet-icon' not in page_html()

# Saving an empty name drops the picture altogether.
pet = save_pet({'image': '', 'favicon': True})
assert pet['image'] == '' and logo_on_tab(), pet

# Public like /brand-logo, so the login screen can load the icon as well.
assert '/pet-icon' in main._AUTH_PUBLIC_EXACT
print(
    'OK - pet own picture: stored by name only, junk rejected, tab icon follows the switch, '
    'public route'
)
