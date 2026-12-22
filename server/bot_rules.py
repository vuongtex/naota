"""Built-in rules NAOTA adds to every customer bot, and the owner's per-bot switch for each one.

Every rule is ON unless the owner switched it off for that bot. The bot record keeps only the ids
that are OFF (`rules_off`), so a bot saved before this existed, or a rule added later, reads as ON.

One rule is locked: `ai_truth`. When a customer asks whether they are talking to a person, the bot
says it is an AI assistant, and the prompt forbids it to pose as a person. Vietnam's AI Law
(Law 134/2025, art. 11.1) and Decree 142/2026 (art. 16.2) put that duty on the provider of the AI
system, which is NAOTA itself, so no setting can remove it. The shop may only reword the sentence
(bot_disclosure.wording_problem keeps the meaning).

`ai_first_message` (the sentence on the first reply of a chat) keeps its older storage field
`ai_disclosure`, so bots that switched it off before keep it off.
"""

from __future__ import annotations

import json
from typing import Any, Iterable, Optional

LOCKED = 'ai_truth'
FIRST_MESSAGE = 'ai_first_message'

# Display order. `field` = an older bot field that stores this switch instead of `rules_off`.
RULES: tuple = (
    {'id': LOCKED, 'locked': True},
    {'id': FIRST_MESSAGE, 'locked': False, 'field': 'ai_disclosure'},
    {'id': 'reply_language', 'locked': False},
    {'id': 'zalo_personal_quiet', 'locked': False},
    {'id': 'group_quiet', 'locked': False},
    {'id': 'call_owner', 'locked': False},
    {'id': 'honest_delivery', 'locked': False},
    {'id': 'send_images', 'locked': False},
    {'id': 'split_messages', 'locked': False},
    {'id': 'reactions', 'locked': False},
)
RULE_IDS = tuple(rule['id'] for rule in RULES)
SWITCHABLE = tuple(rule['id'] for rule in RULES if not rule['locked'])
_BY_ID = {rule['id']: rule for rule in RULES}


def catalog() -> list:
    """The rule list for the dashboard, in display order. Every rule defaults to ON."""
    return [{'id': rule['id'], 'locked': rule['locked'], 'default_on': True} for rule in RULES]


def _items(value: Any) -> Iterable:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return value
    text = str(value).strip()
    if not text:
        return []
    if text.startswith('['):
        try:
            parsed = json.loads(text)
        except ValueError:
            return []
        return parsed if isinstance(parsed, list) else []
    return text.split(',')


def clean_off(value: Any) -> list:
    """OFF ids as a sorted list of known, switchable rules. The locked rule and unknown ids are dropped,
    so no form, old file or hand edit can switch `ai_truth` off."""
    wanted = {str(item).strip() for item in _items(value)}
    return [rule_id for rule_id in SWITCHABLE if rule_id in wanted]


def _field_on(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() not in ('0', 'false', 'off', 'no', '')
    return bool(value)


def is_on(bot: Optional[dict], rule_id: str) -> bool:
    """Whether `rule_id` applies to this bot. The locked rule and unknown ids are always ON."""
    rule = _BY_ID.get(rule_id)
    if rule is None or rule['locked']:
        return True
    record = bot or {}
    field = rule.get('field')
    if field:
        return _field_on(record.get(field))
    return rule_id not in clean_off(record.get('rules_off'))


def off_list(bot: Optional[dict]) -> list:
    """Every switchable rule that is OFF for this bot, the ones kept in older fields included."""
    return [rule_id for rule_id in SWITCHABLE if not is_on(bot, rule_id)]


def apply_off(record: dict, value: Any) -> None:
    """Store an OFF list on a bot record: rules with their own field write that field, the rest
    go to `rules_off`."""
    off = clean_off(value)
    for rule in RULES:
        field = rule.get('field')
        if field:
            record[field] = rule['id'] not in off
    record['rules_off'] = [rule_id for rule_id in off if not _BY_ID[rule_id].get('field')]
