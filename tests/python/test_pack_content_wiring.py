"""Store pack content inside brains, through the app's wiring (server/pack_content_glue.py).

    python tests/run.py pack_content_wiring     (no network, no real brain)

The unit itself is covered by test_pack_content.py with stand-in helpers. Here it runs with the
real ones: the text normaliser shared with system skills, the YAML reader, the language picker
and the skill name check. Three parts:

1. A ledger and two brains exactly as releases 1.174.0 and 1.175.0 left them
   (fixtures/pack_content_old_ledger.json): the pack can still be updated and removed, and
   whatever the owner changed is still there afterwards.
2. What an owner sees when installing, updating and removing, in one brain and in several.
3. The callers: the installer, the Store routes, the Auto registry and the self-improvement guard.
"""

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import base64, json, os, shutil, sys, tempfile
from pathlib import Path

_SCRATCH = Path(tempfile.mkdtemp(prefix='naota-pack-content-'))
os.environ.setdefault('NAOTA_STATE_DIR', str(_SCRATCH / 'state'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import improvement_assets, pack_content_glue as glue, pack_install  # noqa: E402


def pack_content_glue_content(root):
    return glue.content().placed_agents(root)


OLD = json.loads(
    (Path(__file__).parent / 'fixtures' / 'pack_content_old_ledger.json').read_text(encoding='utf-8')
)
failures = []


def check(label, passed, detail=None):
    suffix = '' if passed or detail is None else f'  [{str(detail)[:600]}]'
    print(('ok   ' if passed else 'FAIL ') + label + suffix)
    if not passed:
        failures.append(label)


def text_of(path):
    return path.read_text(encoding='utf-8')


def files_of(root):
    return {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}


def lay_out(root: Path, tree: dict) -> Path:
    for relative, encoded in tree.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(encoded))
    return root


def use_state(name: str) -> Path:
    """Point the wiring at a fresh state folder and return it."""
    glue.DATA_DIR = _SCRATCH / name
    return glue.DATA_DIR


# ---------------------------------------------------------------- 1. data from 1.174 / 1.175

PACK_ID = OLD['pack_id']


def old_world(name: str, single_brain: bool = False):
    """Brains, pack and ledger as the old release left them, rebuilt under a new scratch folder."""
    base = _SCRATCH / name
    use_state(f'{name}-state')
    shop = lay_out(base / 'brains' / 'Shop', OLD['trees']['shop'])
    home = lay_out(base / 'brains' / 'Ca nhan', OLD['trees']['ca-nhan'])
    pack = lay_out(base / 'packs' / PACK_ID, OLD['trees']['pack'])
    ledger = OLD['ledger_text']
    if os.sep != OLD['path_separator']:
        # The old release wrote paths with the separator of the machine it ran on.
        ledger = ledger.replace('\\\\', '/')
    for mark, root in (('<<SHOP>>', shop), ('<<CA-NHAN>>', home)):
        ledger = ledger.replace(mark, json.dumps(str(root))[1:-1])
    if single_brain:
        # Before brains were recorded one by one, the file held only the two flat keys.
        whole = json.loads(ledger)
        ledger = json.dumps({'brain': whole['brain'], 'items': whole['items']}, indent=1)
    glue.ledger_file(PACK_ID).parent.mkdir(parents=True, exist_ok=True)
    glue.ledger_file(PACK_ID).write_text(ledger, encoding='utf-8')
    return base, shop, home, pack


def newer_pack(base: Path, pack: Path) -> Path:
    """Version 2 of the sample pack: every item has new text."""
    newer = base / 'packs-v2' / PACK_ID
    shutil.copytree(pack, newer)
    for path in (
        newer / 'agents' / 'ban-hang.md',
        newer / 'agents' / 'cham-soc.md',
        newer / 'workflows' / 'chot-don.md',
        newer / 'skills' / 'bao-cao' / 'SKILL.md',
        newer / 'skills' / 'tinh-gia' / 'tinh.py',
    ):
        path.write_bytes(path.read_bytes() + 'Dòng mới của bản 2.\n'.encode('utf-8'))
    return newer


def old_ledger_is_understood():
    base, shop, home, pack = old_world('old-read')
    unit = glue.content()
    state = unit.status(PACK_ID, str(shop))
    check(
        'old ledger: all ten items are counted, in both brains',
        (state['con'], state['tong']) == (10, 10)
        and state['brains'] == [str(shop), str(home)]
        and state['dang_mo'] is True,
        state,
    )
    check(
        'old ledger: the pack assistants of each brain are known, under the names they got',
        unit.placed_agents(str(shop)) == {'ban-hang': PACK_ID, 'cham-soc-2': PACK_ID}
        and unit.placed_agents(str(home)) == {'ban-hang': PACK_ID, 'cham-soc': PACK_ID},
        (unit.placed_agents(str(shop)), unit.placed_agents(str(home))),
    )
    plan = unit.preview_removal(PACK_ID)
    check(
        'old ledger: every stored hash still matches its untouched file (one-file items, and a '
        'skill with CRLF, a BOM, dates and an image, which always holds a lone carriage return)',
        len(plan['xoa']) == 10 and not plan['giu'],
        plan,
    )
    before = files_of(shop) | files_of(home)
    same = unit.install(PACK_ID, pack, str(shop))
    check(
        'old ledger: installing the same version again refreshes in place, nothing gets a new name',
        len(same['cap_nhat']) == 5
        and not same['them']
        and not same['doi_ten']
        and not same['bo_qua']
        and not same['loi']
        and files_of(shop) | files_of(home) == before,
        same,
    )


def old_pack_updates_and_leaves_cleanly():
    base, shop, home, pack = old_world('old-life')
    unit = glue.content()
    # What happened on the customer's machine between the old release and this update.
    (shop / 'skills' / '.disabled').mkdir()
    (shop / 'skills' / 'bao-cao').replace(shop / 'skills' / '.disabled' / 'bao-cao')
    edited_agent = shop / 'agents' / 'ban-hang.md'
    edited_agent.write_text(text_of(edited_agent) + '\nLuôn hỏi cỡ áo trước.\n', encoding='utf-8')
    edited_script = home / 'skills' / 'tinh-gia' / 'tinh.py'
    edited_script.write_text('print("giá của riêng tôi")\n', encoding='utf-8')
    own_agent, old_agent = shop / 'agents' / 'cham-soc.md', home / 'Naota' / 'agents' / 'thu-ky.md'
    own_text, old_text = text_of(own_agent), text_of(old_agent)

    report = unit.install(PACK_ID, newer_pack(base, pack), str(shop))
    check(
        'update: the edited assistant is left alone and named with a reason',
        [row['khoa'] for row in report['bo_qua']] == ['agents/ban-hang']
        and report['bo_qua'][0]['vi_sao']
        and 'Luôn hỏi cỡ áo trước.' in text_of(edited_agent)
        and 'bản 2' not in text_of(edited_agent),
        report,
    )
    renamed = text_of(shop / 'agents' / 'cham-soc-2.md')
    check(
        'update: the assistant that had been renamed is refreshed under that name, model kept',
        'bản 2' in renamed
        and 'slug: cham-soc-2' in renamed
        and 'model: opus' in renamed
        and 'model_provider: anthropic-cli' in renamed
        and not (shop / 'agents' / 'cham-soc-3.md').exists(),
        renamed,
    )
    check(
        'update: the switched-off skill is refreshed where it sits and stays off',
        'bản 2' in text_of(shop / 'skills' / '.disabled' / 'bao-cao' / 'SKILL.md')
        and not (shop / 'skills' / 'bao-cao').exists(),
    )
    check(
        'update: the multi-file skill is refreshed, every file still there',
        'bản 2' in text_of(shop / 'skills' / 'tinh-gia' / 'tinh.py')
        and (shop / 'skills' / 'tinh-gia' / 'vi-du' / 'hinh.png').read_bytes()
        == base64.b64decode(OLD['trees']['pack']['skills/tinh-gia/vi-du/hinh.png']),
    )
    check(
        'update: the other brain is refreshed too, in its old folder layout',
        report['brains_khac'] == ['Ca nhan']
        and 'bản 2' in text_of(home / 'Naota' / 'agents' / 'ban-hang.md')
        and 'model: opus' in text_of(home / 'Naota' / 'agents' / 'ban-hang.md')
        and not (home / 'agents').exists(),
        report,
    )
    check(
        'update: the skill the owner changed in the other brain keeps the owner version',
        text_of(edited_script) == 'print("giá của riêng tôi")\n',
    )
    check(
        "update: the owner's own files were never touched",
        text_of(own_agent) == own_text and text_of(old_agent) == old_text,
    )
    saved = json.loads(text_of(glue.ledger_file(PACK_ID)))
    check(
        'update: the record still has the flat keys of the first brain next to the per-brain ones',
        saved.get('brain') == str(shop)
        and set(saved.get('brains') or {}) == {str(shop), str(home)}
        and set(saved.get('items') or {}) == set(saved['brains'][str(shop)]['items']),
        saved.keys(),
    )

    # The app rebuilds the Claude Code mirror after an install; one skill has a stale one as well.
    fresh_mirror = shop / '.claude' / 'skills' / 'tinh-gia'
    shutil.copytree(shop / 'skills' / 'tinh-gia', fresh_mirror)
    stale_mirror = shop / '.claude' / 'skills' / '.disabled' / 'bao-cao'
    stale_mirror.mkdir(parents=True)
    (stale_mirror / 'SKILL.md').write_text('bản soi cũ\n', encoding='utf-8')

    plan = unit.preview_removal(PACK_ID)
    gone = unit.remove(PACK_ID)
    check(
        'removal: what was announced is what happened',
        sorted(gone['da_xoa']) == sorted({row['khoa'] for row in plan['xoa']})
        and sorted(gone['giu_lai']) == sorted({row['khoa'] for row in plan['giu']})
        and not gone['loi'],
        (plan, gone),
    )
    check(
        'removal: the two edited items are kept and named',
        sorted(gone['giu_lai']) == ['agents/ban-hang', 'skills/tinh-gia']
        and 'Luôn hỏi cỡ áo trước.' in text_of(edited_agent)
        and text_of(edited_script) == 'print("giá của riêng tôi")\n',
        gone,
    )
    in_brain = {p for p in files_of(shop) if not p.startswith('.claude/')}
    loaded_mirrors = {p for p in files_of(shop) if p.startswith('.claude/skills/')}
    check(
        'removal: every untouched item is gone from both brains, and no mirror is loaded any more',
        in_brain == {'agents/ban-hang.md', 'agents/cham-soc.md'}
        and not loaded_mirrors
        and {p for p in files_of(home) if not p.startswith('skills/tinh-gia/')}
        == {'Naota/agents/thu-ky.md'},
        (sorted(files_of(shop)), sorted(files_of(home))),
    )
    check(
        "removal: the owner's own files are still as they were, and the record is forgotten",
        text_of(own_agent) == own_text
        and text_of(old_agent) == old_text
        and not glue.ledger_file(PACK_ID).exists(),
    )


def single_brain_ledger_still_loads():
    base, shop, home, pack = old_world('old-flat', single_brain=True)
    unit = glue.content()
    shutil.rmtree(home)  # that ledger never knew a second brain
    state = unit.status(PACK_ID, str(shop))
    check(
        'flat ledger: the one brain and its five items are found',
        state['brains'] == [str(shop)] and (state['con'], state['tong']) == (5, 5),
        state,
    )
    second = base / 'brains' / 'Kho'
    second.mkdir()
    unit.install(PACK_ID, pack, str(second))
    check(
        'flat ledger: a second brain joins without dropping the first',
        glue.holders(PACK_ID) == [str(shop), str(second)] and unit.status(PACK_ID)['con'] == 10,
        glue.holders(PACK_ID),
    )
    gone = unit.remove(PACK_ID)
    check(
        'flat ledger: removal clears both brains',
        len(gone['da_xoa']) == 5
        and files_of(shop) == {'agents/cham-soc.md'}
        and not files_of(second),
        (gone, sorted(files_of(shop))),
    )


old_ledger_is_understood()
old_pack_updates_and_leaves_cleanly()
single_brain_ledger_still_loads()

# ---------------------------------------------------------------- 2. what the owner sees


def small_pack(root: Path, body='Nội dung gốc') -> Path:
    """One assistant, one workflow and one skill."""
    files = {
        root / 'agents' / 'tro-ly.md': f'---\ntype: agent\nname: Trợ lý\n---\n{body}\n',
        root / 'workflows' / 'quy-trinh.md': f'---\nname: Quy trình\nstatus: active\n---\n{body}\n',
        root / 'skills' / 'viet-email' / 'SKILL.md': (
            f'---\nname: Viết email\ndescription: Soạn thư\n---\nHướng dẫn. {body}\n'
        ),
    }
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
    return root


def one_brain_life(base: Path):
    unit = glue.content()
    pack = small_pack(base / 'goi')
    brain = base / 'brain'
    brain.mkdir()
    agent = brain / 'agents' / 'tro-ly.md'
    check(
        'the consent screen lists what the pack carries',
        glue.carried(pack)
        == {'agents': ['tro-ly'], 'workflows': ['quy-trinh'], 'skills': ['viet-email']},
        glue.carried(pack),
    )
    check('a folder that is not there carries nothing', not any(glue.carried(base / 'no').values()))
    done = unit.install('acme.x', pack, str(brain))
    check(
        'install puts the three items in the brain',
        len(done['them']) == 3
        and not done['loi']
        and agent.is_file()
        and (brain / 'workflows' / 'quy-trinh.md').is_file()
        and (brain / 'skills' / 'viet-email' / 'SKILL.md').is_file(),
        done,
    )
    newer = unit.install('acme.x', small_pack(base / 'goi2', 'Bản MỚI của gói'), str(brain))
    check(
        'an update replaces what nobody touched',
        len(newer['cap_nhat']) == 3 and 'MỚI' in text_of(agent),
        newer,
    )
    agent.write_text('---\ntype: agent\n---\nTÔI TỰ SỬA CÁI NÀY\n', encoding='utf-8')
    third = unit.install('acme.x', small_pack(base / 'goi3', 'Bản gói lần ba'), str(brain))
    check(
        'an update skips what the owner edited, says why, and still updates the rest',
        [row['khoa'] for row in third['bo_qua']] == ['agents/tro-ly']
        and 'TÔI TỰ SỬA' in text_of(agent)
        and 'lần ba' in text_of(brain / 'workflows' / 'quy-trinh.md'),
        third,
    )
    plan = unit.preview_removal('acme.x')
    check(
        'the removal preview splits deleted from kept',
        len(plan['xoa']) == 2 and [row['slug'] for row in plan['giu']] == ['tro-ly'],
        plan,
    )
    gone = unit.remove('acme.x')
    check(
        'removal deletes the untouched two, keeps the edited one, forgets the record',
        len(gone['da_xoa']) == 2
        and gone['giu_lai'] == ['agents/tro-ly']
        and agent.is_file()
        and not (brain / 'skills' / 'viet-email').exists()
        and not glue.ledger_file('acme.x').exists(),
        gone,
    )
    check(
        'no working folder is left in the brain',
        not (brain / '.naota-goi-tam').exists(),
        sorted(p.name for p in brain.iterdir()),
    )
    return pack


def name_already_taken(base: Path, pack: Path):
    unit = glue.content()
    brain = base / 'brain2'
    (brain / 'agents').mkdir(parents=True)
    mine, theirs = brain / 'agents' / 'tro-ly.md', brain / 'agents' / 'tro-ly-2.md'
    mine.write_text('CỦA NGƯỜI DÙNG\n', encoding='utf-8')
    done = unit.install('acme.y', pack, str(brain))
    check(
        "a taken name: the owner's file wins, the pack copy goes in beside it and says so",
        [row.get('slug') for row in done['doi_ten']] == ['tro-ly-2']
        and done['doi_ten'][0].get('goc') == 'tro-ly'
        and done['doi_ten'][0].get('loai') == 'agents'
        and 'slug: tro-ly-2' in text_of(theirs)
        and text_of(mine) == 'CỦA NGƯỜI DÙNG\n'
        and len(done['them']) == 2,
        done,
    )
    again = unit.install('acme.y', pack, str(brain))
    check(
        'installing again refreshes that copy instead of making a third',
        not again['doi_ten']
        and len(again['cap_nhat']) == 3
        and not (brain / 'agents' / 'tro-ly-3.md').exists(),
        again,
    )
    unit.remove('acme.y')
    check('removal takes only the pack copy', mine.is_file() and not theirs.exists())


def edited_then_reinstalled(base: Path, pack: Path):
    unit = glue.content()
    brain = base / 'brain4'
    brain.mkdir()
    unit.install('acme.vu', pack, str(brain))
    agent, copy = brain / 'agents' / 'tro-ly.md', brain / 'agents' / 'tro-ly-2.md'
    agent.write_text(text_of(agent).replace('name: Trợ lý', 'name: Bống'), encoding='utf-8')
    gone = unit.remove('acme.vu')
    back = unit.install('acme.vu', pack, str(brain))
    check(
        'edit, remove, install again: the edited file stays and the pack one returns beside it',
        gone['giu_lai'] == ['agents/tro-ly']
        and 'Bống' in text_of(agent)
        and copy.is_file()
        and [row['slug'] for row in back['doi_ten']] == ['tro-ly-2'],
        (gone, back),
    )
    state = unit.status('acme.vu')
    check('the Store counts three of three', (state['con'], state['tong']) == (3, 3), state)
    copy.unlink()
    (brain / 'workflows' / 'quy-trinh.md').unlink()
    shutil.rmtree(brain / 'skills' / 'viet-email')
    check('all deleted in the app: none left', unit.status('acme.vu')['con'] == 0)
    again = unit.install('acme.vu', pack, str(brain))
    check(
        'installing after that puts them back under the last names',
        copy.is_file() and len(again['them']) == 3 and not again['doi_ten'],
        again,
    )
    unit.remove('acme.vu')


def switched_off_skill(base: Path, pack: Path):
    unit = glue.content()
    brain = base / 'brain5'
    brain.mkdir()
    unit.install('acme.sk', pack, str(brain))
    off = brain / 'skills' / '.disabled'
    off.mkdir()
    (brain / 'skills' / 'viet-email').replace(off / 'viet-email')
    mirror = brain / '.claude' / 'skills' / 'viet-email'
    mirror.mkdir(parents=True)
    (mirror / 'SKILL.md').write_text('x', encoding='utf-8')
    check('a switched-off skill still counts as there', unit.status('acme.sk')['con'] == 3)
    done = unit.install('acme.sk', pack, str(brain))
    check(
        'updating it writes to the parked copy and adds no active one',
        not (brain / 'skills' / 'viet-email').exists()
        and not done['doi_ten']
        and (off / 'viet-email' / 'SKILL.md').is_file(),
        done,
    )
    unit.remove('acme.sk')
    check(
        'removal deletes the parked skill, and Claude Code stops loading its mirror',
        not (off / 'viet-email').exists() and not mirror.exists(),
    )


def old_layout_and_line_endings(base: Path, pack: Path):
    unit = glue.content()
    brain = base / 'brain6'
    old = brain / 'Naota' / 'agents'
    old.mkdir(parents=True)
    (old / 'cu.md').write_text('---\nname: Cũ\n---\nx\n', encoding='utf-8')
    unit.install('acme.old', pack, str(brain))
    check(
        'an old-layout brain gets the assistant in its old folder, the new folder is not created',
        (old / 'tro-ly.md').is_file() and not (brain / 'agents').exists(),
    )
    unit.remove('acme.old')
    check('and removal there leaves the older assistant', files_of(brain) == {'Naota/agents/cu.md'})

    brain = base / 'brain3'
    brain.mkdir()
    unit.install('acme.z', pack, str(brain))
    agent = brain / 'agents' / 'tro-ly.md'
    agent.write_bytes(agent.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
    plan = unit.preview_removal('acme.z')
    check(
        'a Windows editor re-saving the file is not an edit',
        any(row['slug'] == 'tro-ly' for row in plan['xoa']),
        plan,
    )
    unit.remove('acme.z')


def several_brains(base: Path):
    unit = glue.content()
    pid = 'naota.humanizer'

    def build(parent: Path, version: str) -> Path:
        folder = parent / pid
        (folder / 'skills' / 'humanizer').mkdir(parents=True)
        (folder / 'agents').mkdir()
        (folder / 'skills' / 'humanizer' / 'SKILL.md').write_text(
            f'---\nname: humanizer\ndescription: v{version}\n---\nBody {version}\n', encoding='utf-8'
        )
        (folder / 'agents' / 'bien-tap.md').write_text(
            f'---\nname: Bien tap\nslug: bien-tap\n---\nv{version}\n', encoding='utf-8'
        )
        return folder

    def skill(brain: Path) -> Path:
        return brain / 'skills' / 'humanizer' / 'SKILL.md'

    first, second = base / 'Thao M-Mola', base / 'EMBA'
    for brain in (first, second):
        (brain / 'agents').mkdir(parents=True)
        (brain / 'skills').mkdir()
    v1 = build(base / 'packs-v1', '1')

    unit.install(pid, v1, str(first))
    view = glue.seen_from(pid, str(second))
    check(
        'in brain A only, seen from B: B is offered the install and told where the items are',
        view['other'] is True and not view['here'] and view['name'] == 'Thao M-Mola',
        view,
    )
    seen_home = glue.seen_from(pid, str(first) + os.sep)
    check(
        'seen from A itself, however the path is written: nothing to offer',
        seen_home['other'] is False and seen_home['here'] and seen_home['names'] == ['Thao M-Mola'],
        seen_home,
    )
    check('with no brain named there is nothing to offer', glue.seen_from(pid)['other'] is False)
    unknown = glue.seen_from('naota.unknown', str(second))
    check(
        'a pack that placed nothing has no brain to name',
        unknown['other'] is False and unknown['name'] == '' and unknown['present'] == 0,
        unknown,
    )

    result = unit.install(pid, v1, str(second))
    check(
        'install from B writes into B and leaves A as it was',
        skill(second).is_file() and len(result['them']) == 2 and skill(first).is_file(),
        result,
    )
    check(
        'both brains hold it now, and B has nothing left to offer',
        glue.holders(pid) == [str(first), str(second)]
        and glue.seen_from(pid, str(second))['other'] is False
        and unit.status(pid)['con'] == 4,
        glue.holders(pid),
    )
    check(
        'the Auto registry finds the pack assistant in each brain',
        pack_content_glue_content(str(first)).get('bien-tap') == pid
        and pack_content_glue_content(str(second)).get('bien-tap') == pid,
    )
    label = 'a pack skill is protected from self-improvement, in the second brain too'
    try:
        improvement_assets.capture_source(
            second, 'skill', 'humanizer', pack_state_dir=glue.ledger_file(pid).parent
        )
    except improvement_assets.SourceError as error:
        check(label, str(error) == 'pack_source_protected', error)
    else:
        check(label, False)

    edited = second / 'agents' / 'bien-tap.md'
    edited.write_text('---\nname: Bien tap\nslug: bien-tap\n---\nmy own text\n', encoding='utf-8')
    check(
        'once edited, the assistant no longer counts as the untouched pack one',
        'bien-tap' not in pack_content_glue_content(str(second))
        and pack_content_glue_content(str(first)).get('bien-tap') == pid,
    )
    result = unit.install(pid, build(base / 'packs-v2', '2'), str(first))
    check(
        'an update pressed in A reaches B and names it, without touching the edited file',
        'Body 2' in text_of(skill(second))
        and result['brains_khac'] == ['EMBA']
        and 'my own text' in text_of(edited),
        result,
    )
    plan = unit.preview_removal(pid)
    check(
        'the removal preview covers both brains and says which brain each row is in',
        set(plan['brains']) == {str(first), str(second)}
        and {row['brain'] for row in plan['xoa'] + plan['giu']} == {str(first), str(second)},
        plan,
    )
    unit.remove(pid)
    check(
        'removal empties both brains and keeps the edited file',
        not (first / 'skills' / 'humanizer').exists()
        and not (second / 'skills' / 'humanizer').exists()
        and edited.is_file()
        and not glue.ledger_file(pid).exists(),
    )

    # A brain the owner emptied by hand is not refilled by the next update.
    unit.install(pid, v1, str(first))
    unit.install(pid, v1, str(second))
    shutil.rmtree(second / 'skills' / 'humanizer')
    (second / 'agents' / 'bien-tap-2.md').unlink()
    unit.install(pid, build(base / 'packs-v3', '3'), str(first))
    check(
        'an update from A does not refill a brain the owner emptied',
        glue.holders(pid) == [str(first)] and not (second / 'skills' / 'humanizer').exists(),
        glue.holders(pid),
    )
    unit.remove(pid)


behaviour = _SCRATCH / 'behaviour'
behaviour.mkdir()
use_state('behaviour-state')
sample = one_brain_life(behaviour)
name_already_taken(behaviour, sample)
edited_then_reinstalled(behaviour, sample)
switched_off_skill(behaviour, sample)
old_layout_and_line_endings(behaviour, sample)
several_brains(behaviour)

# ---------------------------------------------------------------- 3. the callers


def model_picker_is_wired(base: Path, pack: Path):
    """main hands the picker over through `AGENT_MODEL_HOOK`; a stand-in plays it here."""
    unit = glue.content()
    brain = base / 'brain7'
    brain.mkdir()
    agent = brain / 'agents' / 'tro-ly.md'
    calls = []

    def picker(path, keep):
        calls.append((Path(path).name, dict(keep)))
        text = text_of(Path(path))
        if '\nmodel:' not in text:
            Path(path).write_text(text.replace('\n---\n', '\nmodel: opus\n---\n', 1), encoding='utf-8')

    def broken(path, keep):
        raise RuntimeError('no model card')

    saved_hook, glue.AGENT_MODEL_HOOK = glue.AGENT_MODEL_HOOK, picker
    try:
        unit.install('acme.m', pack, str(brain))
        check(
            'a new pack assistant gets its model from the app picker',
            calls == [('tro-ly.md', {})] and 'model: opus' in text_of(agent),
            calls,
        )
        check(
            'and is still the untouched pack file afterwards',
            pack_content_glue_content(str(brain)) == {'tro-ly': 'acme.m'},
        )
        report = unit.install('acme.m', small_pack(base / 'goi-m2', 'Bản hai'), str(brain))
        check(
            'an update brings the new text and keeps that model',
            len(report['cap_nhat']) == 3
            and 'Bản hai' in text_of(agent)
            and 'model: opus' in text_of(agent)
            and calls[-1] == ('tro-ly.md', {'model': 'opus'}),
            (report, calls),
        )
        glue.AGENT_MODEL_HOOK = broken
        other = base / 'brain8'
        other.mkdir()
        report = unit.install('acme.m', pack, str(other))
        check(
            'a picker that fails does not stop the install, and the report says which assistant',
            (other / 'agents' / 'tro-ly.md').is_file()
            and len(report['them']) == 3
            and report['loi']
            and all('agents/tro-ly' in line for line in report['loi']),
            report,
        )
        glue.AGENT_MODEL_HOOK = None
        unit.remove('acme.m')
        check('removal still sees both as untouched', not agent.exists() and not files_of(other))
    finally:
        glue.AGENT_MODEL_HOOK = saved_hook


def installer_and_routes(base: Path, pack: Path):
    from routes import packs as packs_route

    brain = base / 'brain9'
    brain.mkdir()
    check(
        'the installer lists the brain items of a pack folder',
        pack_install._vault_contents(pack)
        == {'agents': ['tro-ly'], 'workflows': ['quy-trinh'], 'skills': ['viet-email']},
    )
    report = pack_install._write_to_brain('acme.r', pack, str(brain))
    check(
        'the installer copies them into the open brain',
        len(report.get('them') or []) == 3 and report.get('brains_khac') == [] and not report['loi'],
        report,
    )
    card = {'provides': {'agents': ['tro-ly']}}
    check(
        'a brain-only pack with items left is not offered again',
        not packs_route._gone_from_brain('acme.r', {}, card),
    )
    check('the Store knows which brains hold it', packs_route._pack_brains('acme.r') == [str(brain)])
    for folder in ('skills', 'agents', 'workflows'):
        shutil.rmtree(brain / folder)
    check(
        'once all its items are deleted it is offered again',
        packs_route._gone_from_brain('acme.r', {}, card),
    )
    elsewhere = packs_route._items_brain('acme.r', '')
    check(
        'and no card says its items sit in another brain',
        glue.seen_from('acme.r', str(base / 'brain8'))['other'] is False
        and elsewhere['other'] is False
        and elsewhere['present'] == 0,
        elsewhere,
    )
    check(
        'a pack with a connector stays installed whatever the brain holds',
        not packs_route._gone_from_brain('acme.r', {'connectors': ['x']}, card),
    )
    glue.content().remove('acme.r')


use_state('callers-state')
model_picker_is_wired(behaviour, sample)
installer_and_routes(behaviour, sample)


# ---------------------------------------------------------------- 4. given back after the review


def link_folder(link: Path, target: Path) -> bool:
    """A folder shortcut the way an owner makes one: junction on Windows, symlink elsewhere."""
    try:
        if os.name == 'nt':
            import subprocess

            made = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], capture_output=True)
            return made.returncode == 0
        os.symlink(target, link, target_is_directory=True)
        return True
    except OSError:
        return False


def what_customers_already_had(base: Path):
    """Full paths on screen and in the record, a kind folder kept elsewhere, an upper-case .MD."""
    pack = base / 'pack-back'
    files = {
        pack / 'agents' / 'thu-ky.MD': '---\ntype: agent\nname: Thư ký\n---\nGhi chép.\n',
        pack / 'workflows' / 'bao-cao.Md': '---\nname: Báo cáo\nstatus: active\n---\nBước 1.\n',
        pack / 'skills' / 'chot-don' / 'SKILL.md': '---\nname: chot-don\ndescription: Chốt đơn\n---\nHỏi rồi chốt.\n',
    }
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
    carried = glue.carried(pack)
    check(
        'an assistant and a workflow spelled .MD / .Md are carried',
        carried == {'agents': ['thu-ky'], 'workflows': ['bao-cao'], 'skills': ['chot-don']},
        carried,
    )
    brain = base / 'brain-back'
    (brain / 'agents').mkdir(parents=True)
    far = base / 'other-drive' / 'skills'
    far.mkdir(parents=True)
    linked = link_folder(brain / 'skills', far)
    if not linked:
        print('skip the linked skills folder: this machine cannot make a folder link')
        (brain / 'skills').mkdir()
    report = glue.content().install('acme.back', pack, str(brain))
    check('installing reports no problem', not report['loi'] and not report['bo_qua'], report)
    placed = {row['khoa']: row['duong'] for row in report['them']}
    check(
        'the install report names each item by its full path inside the brain',
        placed
        == {
            'agents/thu-ky': str(brain / 'agents' / 'thu-ky.md'),
            'workflows/bao-cao': str(brain / 'workflows' / 'bao-cao.md'),
            'skills/chot-don': str(brain / 'skills' / 'chot-don'),
        },
        placed,
    )
    check('the brain copies end in .md', (brain / 'agents' / 'thu-ky.md').is_file() and (brain / 'workflows' / 'bao-cao.md').is_file())
    if linked:
        check('the skill went through the link to the other place', (far / 'chot-don' / 'SKILL.md').is_file())
    body = json.loads(glue.ledger_file('acme.back').read_text(encoding='utf-8'))
    per_brain = body['brains'][body['brain']]['items']
    check(
        'the record keeps the same full paths in the per-brain part and in the flat pair',
        {key: row['duong'] for key, row in per_brain.items()} == placed and body['items'] == per_brain,
        body,
    )
    check('all three items count as present', glue.seen_from('acme.back', str(brain))['present'] == 3)
    gone = glue.content().remove('acme.back')
    left = [p for p in (brain / 'agents' / 'thu-ky.md', brain / 'workflows' / 'bao-cao.md', far / 'chot-don') if p.exists()]
    check('uninstalling removes all three, also behind the link', len(gone['da_xoa']) == 3 and not gone['loi'] and not left, (gone, left))
    if linked:
        check('the owner\'s link and its folder are still there', (brain / 'skills').exists() and far.is_dir())


use_state('given-back-state')
what_customers_already_had(behaviour)

print()
if failures:
    print(f'FAIL - test_pack_content_wiring: {len(failures)}: ' + '; '.join(failures))
    raise SystemExit(1)
print('OK - test_pack_content_wiring: all pass')
