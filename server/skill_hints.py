"""The skills that fit what the owner asks: skill_picker wired to this app's skill folders.

skill_router reads the folders, skill_picker chooses. Inside an improvement trial the choice is made
among the frozen skills of that trial, never among the files on disk.
"""

from __future__ import annotations

import atexit
import contextvars

import skill_picker
import skill_router

strip_block = skill_picker.strip_block

# The brain and language of the question being answered: a trial is bound to one brain.
_asked = contextvars.ContextVar('naota_skill_question', default=None)


def _frozen():
    asked = _asked.get()
    return None if asked is None else skill_router._task_metadata(*asked)


PICKER = skill_picker.SkillPicker(
    skill_router.list_enabled_meta,
    lambda brain, _lang: skill_router.skill_manifest_signature(brain),
    lambda text: skill_router.split_frontmatter(text)[1],
    _frozen,
)
atexit.register(PICKER.flush)


def _about(brain, lang, ask, empty):
    if not brain:
        return empty
    token = _asked.set((brain, lang))
    try:
        return ask()
    finally:
        _asked.reset(token)


def suggest(brain, text, before=(), session='', lang='', skip=(), descriptions=None) -> str:
    """The block that opens an owner's turn, "" when nothing fits. Counts as shown."""
    return _about(
        brain, lang,
        lambda: PICKER.suggest(str(brain), text, before, session, lang, skip, descriptions), '',
    )


def decide(brain, text, before=(), session='', lang='', skip=(), descriptions=None) -> dict:
    """{action: load, suggest or none, slug, suggested, score, second_score, coverage}."""
    return _about(
        brain, lang,
        lambda: PICKER.decide(str(brain), text, before, session, lang, skip, descriptions),
        skill_picker._nothing(),
    )


def judge(manifests, text) -> dict:
    """The same decision over bare descriptions, for trying out another wording."""
    return PICKER.judge(manifests or [], text)


def find(brain, query, limit=5, lang='', strict=False) -> list:
    """Skills for a search the model makes itself; `strict` asks for as much evidence as a hint."""
    return _about(brain, lang, lambda: PICKER.find(str(brain), query, limit, lang, strict), [])


def loaded(brain, slug, session) -> None:
    """The model loaded a skill in an owner's turn: what the picker learns from."""
    _about(brain, '', lambda: PICKER.loaded(str(brain), slug, session), None)
