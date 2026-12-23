"""Create and edit agent profiles: one Markdown file each, which the owner edits too.

Every write reads the file again inside the profile lock and changes only what was asked.
The accept lock is never taken here: callers may already hold it.
"""
import re
from pathlib import Path

from team_ports import safe
from team_texts import TeamError

DEFAULT_TAG = "Nhóm"


class AgentProfiles:
    def __init__(self, ports):
        self.ports = ports

    def _path(self, brain, slug):
        if not isinstance(slug, str) or not re.fullmatch(r"\w[\w.-]*", slug):
            raise TeamError("agent.missing", 404, slug=str(slug)[:80])
        return Path(self.ports.agents_dir(brain)) / f"{slug}.md"

    def exists(self, brain, slug):
        try:
            return self._path(brain, slug).is_file()
        except TeamError:
            return False

    def create(self, brain, name, role="", prompt="", model="", provider="", tags=None):
        """Write a new profile and return its slug. Never touches an existing agent."""
        ports = self.ports
        name = " ".join(str(name or "").split())
        if not name:
            raise TeamError("agent.name_empty")
        role, prompt = str(role or "").strip(), str(prompt or "").strip()
        model, provider = str(model or "").strip(), str(provider or "").strip()
        tags = ports.clean_tags(tags or []) or [DEFAULT_TAG]
        prompt = prompt or role or name
        if not model:
            model, provider = safe(ports.choose_model, name, role, tags, prompt,
                                   default=("", ""))
        elif provider and provider not in ports.providers():
            provider = ""
        taken = set(ports.reserved_slugs(brain))
        taken |= {agent["slug"] for agent in safe(ports.agents, brain, default=[])}
        base = ports.make_slug(name)
        with ports.profile_lock:
            slug, number = base, 1
            while slug in taken or self._path(brain, slug).exists():
                number += 1
                slug = f"{base}-{number}"
            front = {"type": "agent", "name": name, "slug": slug, "role": role, "skills": [],
                     "model": model or ""}
            if provider:
                front["model_provider"] = provider
            front.update(tags=tags, updated=ports.today())
            ports.write_profile(self._path(brain, slug), front, prompt)
        return slug

    def _edit(self, brain, slug, change):
        """Rewrite one profile; `change(front, body)` alters front and returns the body."""
        with self.ports.profile_lock:
            path = self._path(brain, slug)
            if not path.is_file():
                raise TeamError("agent.missing", 404, slug=slug)
            read = self.ports.read_profile(path)
            if not read or not read[0]:  # writing now would erase the name, role and model
                raise TeamError("agent.unreadable", slug=slug)
            front = dict(read[0])
            body = change(front, read[1])
            front["updated"] = self.ports.today()
            self.ports.write_profile(path, front, body)
        return front

    def set_model(self, brain, slug, model, provider=""):
        """An empty model means the main one, which has no provider of its own."""
        model, provider = str(model or "").strip(), str(provider or "").strip()
        known = self.ports.providers()
        if model and provider and provider not in known:
            raise TeamError("agent.provider", provider=provider, known=", ".join(known) or "-")

        def change(front, body):
            front["model"] = model
            front.pop("model_provider", None)
            if model and provider:
                front["model_provider"] = provider
            return body
        return self._edit(brain, slug, change)

    def set_prompt(self, brain, slug, prompt):
        prompt = str(prompt or "").strip()
        if not prompt:
            raise TeamError("agent.prompt_empty")
        return self._edit(brain, slug, lambda front, body: prompt)

    def set_auto(self, brain, slug, on, by):
        """Returns {on, wake_error}: waking the goals may fail while Auto stays on."""
        if not self.exists(brain, slug) and on:
            raise TeamError("agent.missing", 404, slug=str(slug)[:80])
        self.ports.set_auto(brain, slug, on, by)
        error = ""
        if on:
            try:
                self.ports.wake_goals(brain, slug)
            except Exception as problem:
                error = str(problem) or type(problem).__name__
        return {"on": on, "wake_error": error}
