"""Uploaded avatar pictures for agents and teams.

    python tests/run.py avatar_tai_len      (no network)

The ask: besides Naota's built-in avatar, allow uploading a picture, for agents and for teams.
Guarded here:
  1. The store takes only real images (PNG, JPEG, WEBP, GIF by their first bytes), no SVG or HTML
     dressed up as one, and has a size cap.
  2. The store names the file itself; an odd name never opens any other file (../ included).
  3. Agents: the picture is saved, kept across an edit that sends none, and removed back to the
     Naota shape, which is still there underneath.
  4. Teams: PATCH sets and clears the picture; a picture the store does not hold is refused.
  5. The upload and read routes.
"""

from _paths import ROOT  # noqa: E402  (also puts server/ on sys.path)
import contextlib, io, os, sys, tempfile

state_dir = tempfile.mkdtemp(prefix='naota-avatar-up-')
os.environ['NAOTA_STATE_DIR'] = state_dir
os.environ['BRAINS_DIR'] = os.path.join(state_dir, 'brains')
os.environ['NAOTA_SESSIONS_DB'] = os.path.join(state_dir, 'sessions.db')
with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

import avatar_upload, agent_avatar  # noqa: E402

failed = []


def check(label, passed, detail=''):
    suffix = f'  [{detail}]' if detail and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + suffix)
    if not passed:
        failed.append(label)


def expect_value_error(label, action, code):
    try:
        action()
    except ValueError as exc:
        check(label, str(exc) == code, exc)
    else:
        check(label, False)


PADDING = b'\x00' * 64
PNG = b'\x89PNG\r\n\x1a\n' + PADDING
JPG = b'\xff\xd8\xff\xe0' + PADDING
WEBP = b'RIFF\x24\x00\x00\x00WEBPVP8 ' + PADDING
GIF = b'GIF89a' + PADDING

# ---- 1. The type comes from the content ----
check(
    'PNG, JPEG, WEBP and GIF are told apart by their first bytes',
    [avatar_upload.loai_anh(raw) for raw in (PNG, JPG, WEBP, GIF)] == ['png', 'jpg', 'webp', 'gif'],
)
svg_with_script = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"
check(
    'CANARY: SVG (which can run script) and HTML are not images',
    avatar_upload.loai_anh(svg_with_script) == ''
    and avatar_upload.loai_anh(b'<html><script>') == '',
)
oversize_png = b'\x89PNG\r\n\x1a\n' + b'\x00' * (avatar_upload.MAX_BYTES + 1)
for raw, code in (
    (b'', 'avatar_empty'),
    (b'<svg/>', 'avatar_type'),
    (oversize_png, 'avatar_too_big'),
):
    expect_value_error('refused: ' + code, lambda raw=raw: avatar_upload.luu(raw), code)

# ---- 2. The store picks the name ----
stored = avatar_upload.luu(PNG)
check(
    'saving returns a 20-character hash plus the extension of the content',
    len(stored) == 24 and stored.endswith('.png'),
    stored,
)
check('uploading the same picture again gives the same file', avatar_upload.luu(PNG) == stored)
check(
    'the saved picture is valid and on disk',
    avatar_upload.hop_le(stored) and avatar_upload.duong_dan(stored).is_file(),
)
odd_names = ('../settings.json', 'a' * 20 + '.png', stored.upper(), stored + '/..', None, 5)
check(
    'odd names and directory climbing are invalid',
    not any(avatar_upload.hop_le(odd) for odd in odd_names),
)

# ---- 3. Agents ----
STAR_JADE = {'avatar': {'shape': 'star', 'palette': 'jade'}}
with_picture = agent_avatar.for_save(STAR_JADE, 'minh', image=stored)
check(
    'agent: the picture is saved and the Naota shape stays underneath',
    with_picture.get('image') == stored
    and with_picture['shape'] == 'star'
    and with_picture['palette'] == 'jade',
    with_picture,
)
check(
    'agent: reading it back gives the picture',
    agent_avatar.for_agent({'avatar': with_picture}, 'minh').get('image') == stored,
)
check(
    'agent: an edit that sends no picture (None) keeps it',
    agent_avatar.for_save({'avatar': with_picture}, 'minh').get('image') == stored,
)
cleared = agent_avatar.for_save({'avatar': with_picture}, 'minh', image='')
check(
    'agent: an empty value removes the picture and restores the old Naota shape',
    'image' not in cleared and cleared['shape'] == 'star',
    cleared,
)
expect_value_error(
    'agent: an odd picture name is refused',
    lambda: agent_avatar.for_save(STAR_JADE, 'minh', image='../../etc/passwd'),
    'avatar_image',
)
missing_picture = {'avatar': {'shape': 'star', 'image': '0' * 20 + '.png'}}
check(
    'agent: frontmatter pointing at a lost picture falls back to the Naota shape, no broken image',
    'image' not in agent_avatar.for_agent(missing_picture, 'minh'),
)

# ---- 4 and 5: the real routes on a bare app (no background jobs or engines) ----
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402

app = FastAPI()
app.post('/avatars/upload')(main.avatar_upload_post)
app.get('/avatars/{name}')(main.avatar_get)
app.post('/agents')(main.save_agent)
app.get('/agents')(main.list_agents)
client = TestClient(app)


def upload(filename, raw, content_type):
    return client.post('/avatars/upload', files={'file': (filename, io.BytesIO(raw), content_type)})


uploaded = upload('x.webp', WEBP, 'image/webp')
upload_body = uploaded.json()
check(
    'upload route: returns a WEBP picture name',
    uploaded.status_code == 200
    and upload_body.get('ok')
    and upload_body.get('image', '').endswith('.webp'),
    upload_body,
)
disguised = upload('x.png', b'<svg onload=alert(1)>', 'image/png')
check(
    'upload route: an SVG named .png is refused with 400',
    disguised.status_code == 400 and disguised.json().get('code') == 'avatar_type',
    disguised.text,
)
served = client.get('/avatars/' + upload_body.get('image', 'x'))
check(
    'read route: the right bytes, a long cache and nosniff',
    served.status_code == 200
    and served.content == WEBP
    and 'immutable' in served.headers.get('cache-control', '')
    and served.headers.get('x-content-type-options') == 'nosniff',
    served.headers,
)
check(
    'read route: odd names are 404',
    client.get('/avatars/' + 'f' * 20 + '.png').status_code == 404
    and client.get('/avatars/settings.json').status_code == 404,
)

picture = upload_body['image']
AGENT = {'name': 'Người viết', 'brain': 'brain'}
created = client.post(
    '/agents',
    data={**AGENT, 'avatar_shape': 'star', 'avatar_palette': 'jade', 'avatar_image': picture},
)
agent_slug = created.json().get('slug')


def listed_agent():
    agents = client.get('/agents', params={'brain': 'brain'}).json()['agents']
    return next(entry for entry in agents if entry['slug'] == agent_slug)


def save_agent(**fields):
    return client.post('/agents', data={**AGENT, 'slug': agent_slug, **fields})


check(
    'POST /agents: the picture is saved and listed with the Naota shape',
    listed_agent()['avatar'].get('image') == picture
    and listed_agent()['avatar']['shape'] == 'star',
    listed_agent(),
)
save_agent(role='Đổi vai')
check(
    'POST /agents: an older client that sends no avatar_image leaves the picture alone',
    listed_agent()['avatar'].get('image') == picture,
)
save_agent(avatar_image='none')
check(
    'POST /agents: none goes back to the Naota shape',
    'image' not in listed_agent()['avatar'] and listed_agent()['avatar']['shape'] == 'star',
    listed_agent(),
)
check(
    'POST /agents: an odd picture name is 400',
    save_agent(avatar_image='x.png').status_code == 400,
)

whole_app = TestClient(
    main.app, base_url='http://127.0.0.1:8080', headers={'origin': 'http://127.0.0.1:8080'}
)
made = whole_app.post(
    '/teams', params={'brain': 'brain'}, json={'name': 'Ra mắt', 'members': [agent_slug]}
).json()
team_url = f"/teams/{made['team']['team_id']}"


def patch_team(**fields):
    return whole_app.patch(team_url, params={'brain': 'brain'}, json=fields)


def team_picture():
    return whole_app.get(team_url, params={'brain': 'brain'}).json()['team']['avatar_image']


check('new team: no picture of its own yet', team_picture() == '')
check(
    'team: set a picture',
    patch_team(avatar_image=stored).json()['team']['avatar_image'] == stored
    and team_picture() == stored,
)
refused = [patch_team(avatar_image=odd) for odd in ('x.png', 'f' * 20 + '.png')]
check(
    'PATCH /teams: only pictures in the store',
    [answer.status_code for answer in refused] == [400, 400] and team_picture() == stored,
    [answer.text for answer in refused],
)
check(
    'PATCH /teams: a field that is not editable is left alone',
    patch_team(session_id='other', name='Ra mắt 2').json()['team']['session_id']
    == made['team']['session_id'],
)
check('team: clear the picture', patch_team(avatar_image='').status_code == 200 and team_picture() == '')
check('no em dash', chr(0x2014) not in open(__file__, encoding='utf-8').read())

print()
if failed:
    print(f'{len(failed)} FAIL: ' + ', '.join(failed))
    sys.exit(1)
print('ALL PASS')
