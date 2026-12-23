"""Joins the bundled plugin naota-mine (tool `naota_mytask`) to the owner's task store.

The tool knows no store: it asks a port eleven questions. StorePort answers them from the running my_tasks
store, and turn_marks says whose turn is running. PluginContext hands both to the plugin when it registers.
"""

from __future__ import annotations

import my_tasks
import turn_context


class StorePort:
    """The store operations mytask_tool needs, answered by the running my_tasks store."""

    def live(self):
        store = my_tasks.current()
        if store is None:
            return False, None
        return True, store.deps.tz() if store.deps.tz else None

    def load(self, brain):
        return my_tasks.current().load(brain)

    def add(self, brain, fields):
        return my_tasks.current().create(brain, fields)

    def edit(self, brain, task_id, changes):
        return my_tasks.current().update(brain, {**changes, "id": task_id})

    def tick(self, brain, task_id, day, by, done):
        return my_tasks.current().check(brain, task_id, day, by, done)

    def remove(self, brain, task_id):
        return my_tasks.current().delete(brain, task_id)

    def new_tag(self, brain, name, color):
        made = my_tasks.current().project(brain, {"name": name, "color": color})
        return {"ok": bool(made.get("ok")), "tag": made.get("project"), "error": made.get("error")}

    def occurs(self, rule, anchor, day):
        return my_tasks.occurs_on(rule, anchor, day)

    def habit_state(self, task, day):
        state = my_tasks.habit_state(task, day)
        return {"streak": state["cur"], "frozen": state["frozen"]}

    def tags_of(self, task):
        return my_tasks.task_tags(task)

    def valid(self, kind, text):
        cleaned = my_tasks._clean_date(text) if kind == "date" else my_tasks._clean_time(text)
        return bool(cleaned)


def turn_marks(_ctx=None):
    """Marks of the running turn; None when no turn is bound (an engine that cannot carry one)."""
    turn = turn_context.current()
    if turn is None:
        return None
    return {"owner": bool(turn.get("la_chu")), "background": bool(turn.get("job"))}
