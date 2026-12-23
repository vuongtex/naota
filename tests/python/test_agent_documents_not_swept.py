"""The clean-up of old uploads never deletes a document attached to an assistant.

    python tests/run.py agent_documents_not_swept
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile, time  # noqa: E401
from pathlib import Path

base = Path(tempfile.mkdtemp(prefix='naota-agentdoc-'))
os.environ.update(NAOTA_STATE_DIR=str(base / 'state'), BRAINS_DIR=str(base / 'brains'))
brain = base / 'brains' / 'shop'
for folder in ('attachments', 'agents'):
    (brain / folder).mkdir(parents=True)
(base / 'state').mkdir()

import main, media_gc  # noqa: E401,E402

failed = []


def check(name, passed):
    print(("ok   " if passed else "FAIL ") + name)
    if not passed:
        failed.append(name)

old = time.time() - 400 * 86400
for name in ('bang-gia.pdf', 'hop dong.pdf', 'rac.pdf'):
    target = brain / 'attachments' / name
    target.write_bytes(b'%PDF')
    os.utime(target, (old, old))
(brain / 'agents' / 'lan.md').write_text(
    '---\nname: Lan\nassets:\n  files:\n  - id: f1\n    path: attachments/bang-gia.pdf\n    name: Bảng giá\n---\nx\n',
    encoding='utf-8',
)
(brain / 'agents' / 'hong.md').write_text(
    '---\nname: "Hồng\nassets:\n  files:\n  - path: "attachments/hop dong.pdf"\n---\nx\n', encoding='utf-8'
)
keep = main._kept_files(str(brain))
found = {Path(path).name for path in keep}
check('the document of an assistant is kept', 'bang-gia.pdf' in found)
check('also when the header of its file is broken', 'hop dong.pdf' in found)
entries = [(str(p), p.stat().st_mtime, p.stat().st_size) for p in (brain / 'attachments').iterdir()]
doomed = {Path(path).name for path in media_gc.plan_deletions(entries, time.time(), 30, 0, giu_path=keep)}
check('only the forgotten file goes', doomed == {'rac.pdf'})

print("\n" + ("FAILED: " + ", ".join(failed) if failed else "All checks passed."))
sys.exit(1 if failed else 0)
