"""Shared helpers for the note map test files: a temp store, an app, a WebSocket reader."""
import _paths  # noqa: F401  (puts server/ on sys.path, private temp folder)
import os
import shutil
import sys
import tempfile
import threading
import unicodedata
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from graph_api import attach_note_graph
from note_live import LiveHub

NFC_NAME = unicodedata.normalize("NFC", "Mùa gặt")
NFD_NAME = unicodedata.normalize("NFD", "Mùa gặt")
assert NFC_NAME != NFD_NAME


def write(base, rel, text=""):
    path = os.path.join(base, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def link_folder(target, link):
    """Make `link` a shortcut to folder `target`; False when the machine refuses."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        try:
            import _winapi
            _winapi.CreateJunction(target, link)
            return True
        except Exception:
            return False


def receive(socket, timeout=5.0):
    """Next JSON message, or None when nothing arrives in time."""
    box = []
    reader = threading.Thread(target=lambda: box.append(socket.receive_json()), daemon=True)
    reader.start()
    reader.join(timeout)
    return box[0] if box else None


class StoreCase(unittest.TestCase):
    """A temp folder holding brain "Vườn", a vault and a state folder."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="notemap-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.brain = os.path.join(self.tmp, "Vườn")
        self.vault = os.path.join(self.tmp, "vault")
        self.state = os.path.join(self.tmp, "state")
        os.makedirs(self.brain)
        self.allowed = True
        self.saved_watchfiles = sys.modules.get("watchfiles", "absent")
        self.addCleanup(self._restore_watchfiles)

    def _restore_watchfiles(self):
        if self.saved_watchfiles == "absent":
            sys.modules.pop("watchfiles", None)
        else:
            sys.modules["watchfiles"] = self.saved_watchfiles

    def serve(self, max_notes=2000, **hub_settings):
        """Start the app; returns the test client (the service is self.service)."""
        hub_settings.setdefault("poll_seconds", 0.2)
        hub_settings.setdefault("linger_seconds", 0.2)
        hub_settings.setdefault("quiet_seconds", 0.4)
        app = FastAPI()
        self.service = attach_note_graph(
            app, brain_dir=lambda: self.brain, vault_dir=lambda: self.vault,
            is_allowed=lambda cookie: self.allowed, state_dir=self.state,
            max_notes=max_notes, hub=LiveHub(max_notes, **hub_settings))
        self.service.graph.counts_ttl = 0
        self.addCleanup(self.service.close)
        self.service_app = app
        client = self.client = TestClient(app)
        client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        return client

    def garden(self):
        """The example store of the specification, section 8."""
        write(self.brain, "Trang chủ.md", "[[kỹ thuật/Tưới nhỏ giọt|tưới]] và [[Sổ tay]]")
        write(self.brain, "04 - Kỹ thuật/Tưới nhỏ giọt.md", "[[trang chủ#Mục lục]] [[tưới nhỏ giọt]]")
        write(self.brain, "04 - Kỹ thuật/Đất phèn.md", "không trỏ ai")
        write(self.brain, ".trash/Cũ.md", "[[Trang chủ]]")
        write(self.brain, "kich-ban.md", "```bash\nif [[ $a == b ]]; then\n```\n")
