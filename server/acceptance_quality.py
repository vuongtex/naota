"""A team's quality settings: on or off, how limits behave, the acceptance template."""
import math

import acceptance_check as check
from team_texts import TeamError, say

DEFAULT = {"enabled": False, "cost_behavior": "observe_only", "limit_migration": "retain",
           "reference_usd": None, "limit_migration_selected": False}
READ_ONLY = ("limit_migration_selected", "limit_migrated_at", "limit_migrated_event")


class QualityError(TeamError):
    """A refusal with a general sentence, a precise one and a code for the page."""

    def __init__(self, code, detail=None, status=400, **values):
        super().__init__("quality.refused", status, **values)
        self.code, self.detail = code, detail

    def payload(self, pick):
        detail = (self.detail.text(pick) if self.detail
                  else say(pick, "quality." + self.code, **self.values))
        return {**super().payload(pick), "detail": detail, "quality_code": self.code}


class QualitySettings:
    def __init__(self, store, service):
        self.store = store
        self.service = service

    def policy(self, team_id):
        saved = self.store.policy(team_id)
        if saved is None:
            return dict(DEFAULT)
        # Rows older than the choice were saved by an owner who had already made it.
        return {**DEFAULT, "limit_migration_selected": True, **saved}

    def enabled(self, team_id):
        return bool(self.policy(team_id)["enabled"])

    def save_policy(self, team_id, patch):
        """Apply the items that were sent. Returns (new policy, whether anything changed)."""
        if not isinstance(patch, dict) or set(patch) - set(DEFAULT) - set(READ_ONLY):
            raise QualityError("invalid_policy")
        patch = {key: value for key, value in patch.items() if key not in READ_ONLY}
        if "enabled" in patch and not isinstance(patch["enabled"], bool):
            raise QualityError("invalid_enabled")
        if patch.get("cost_behavior", "observe_only") != "observe_only":
            raise QualityError("invalid_cost_behavior")
        if "limit_migration" in patch and patch["limit_migration"] not in ("retain", "observe"):
            raise QualityError("invalid_limit_migration")
        if "reference_usd" in patch:
            patch["reference_usd"] = self._reference(patch["reference_usd"])
        latest = self.service.store.latest_event_id(team_id)
        with self.store.write():
            old = self.policy(team_id)
            turned_on = bool(patch.get("enabled")) and not old["enabled"]
            if turned_on and "limit_migration" not in patch:
                raise QualityError("limit_migration_required")
            new = {**old, **patch}
            if turned_on or new["limit_migration"] != old["limit_migration"]:
                new.update(limit_migration_selected=True, limit_migrated_at=self.store.now(),
                           limit_migrated_event=latest)
            if new != old:
                self.store.save_policy(team_id, new)
        return new, new != old

    @staticmethod
    def _reference(value):
        if value is None or value == "":
            return None
        try:
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                number = float(value)
                if math.isfinite(number) and number >= 0:
                    return value
        except OverflowError:
            pass
        raise QualityError("invalid_reference")

    def turn_limit_only_observed(self, team_id, opened_by_owner):
        """Whether a job goes on past `task_turns`: the owner chose to observe, gave the
        job in person, and has not set that limit again since the choice."""
        policy = self.policy(team_id)
        if not (policy["enabled"] and policy["limit_migration"] == "observe" and opened_by_owner):
            return False
        since = policy.get("limit_migrated_event") or 0
        return "task_turns" not in self.service.store.owner_caps(team_id, since)

    def template(self, team_id):
        return self.store.template(team_id)

    def save_template(self, team_id, body):
        expected = body.get("expected_version")
        if not isinstance(expected, int) or isinstance(expected, bool):
            raise QualityError("expected_version_required")
        try:
            clean = {
                "criteria": check.clean_criteria(body.get("criteria")),
                "expected_outputs": check.clean_refs(body.get("expected_outputs"),
                                                     "what.outputs", allow_message=True),
                "source_refs": check.clean_refs(body.get("source_refs"), "what.sources"),
                "fix_rounds": check.clean_rounds(body.get("fix_rounds")),
            }
        except check.CriteriaError as error:
            raise QualityError("invalid_quality_setting", error) from error
        with self.store.write():
            current = self.store.template(team_id)
            version = current["version"] if current else 0
            if version != expected:
                raise QualityError("version_conflict", status=409, version=version)
            self.store.add_template(team_id, version + 1, clean)
        self.service.changed(team_id)
        return self.store.template(team_id)
