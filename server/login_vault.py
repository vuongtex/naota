"""The login vault: sessions the owner handed over, kept encrypted in SQLite.

Synchronous and safe from any thread. Nothing touches the disk until first use.
Two notes live in `meta` because older versions never read unknown keys there:
  rev:<id>   which copy of the cookies the owner last put in (see `stamp`)
  held:<id>  domains of this login still sitting in the AI browser
"""
import json
import os
import secrets
import sqlite3
import threading
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path

import login_cookies as jar
from gate_kit import UserError, phrase
from site_names import host_of, site_of, web_address

NAME_MAX = 80
NOTE_MAX = 300
STATUSES = ("unknown", "ok", "signed_out", "error")
_EVER = "browser_signed_in"
_TONES = "\u0300\u0301\u0303\u0309\u0323"
_COLUMNS = {
    "id": "TEXT PRIMARY KEY", "name": "TEXT NOT NULL", "domains": "TEXT NOT NULL DEFAULT '[]'",
    "cookies_enc": "TEXT NOT NULL DEFAULT ''", "origins_enc": "TEXT NOT NULL DEFAULT ''",
    "count": "INTEGER NOT NULL DEFAULT 0", "allow_ai": "INTEGER NOT NULL DEFAULT 1",
    "test_url": "TEXT NOT NULL DEFAULT ''", "status": "TEXT NOT NULL DEFAULT 'unknown'",
    "status_note": "TEXT NOT NULL DEFAULT ''", "checked_at": "REAL NOT NULL DEFAULT 0",
    "used_at": "REAL NOT NULL DEFAULT 0", "uses": "INTEGER NOT NULL DEFAULT 0",
    "expires_at": "REAL NOT NULL DEFAULT 0", "created_at": "REAL NOT NULL DEFAULT 0",
    "updated_at": "REAL NOT NULL DEFAULT 0", "allow_act": "INTEGER NOT NULL DEFAULT 0",
    "browser_at": "REAL NOT NULL DEFAULT 0"}


def _fold(name):
    return unicodedata.normalize("NFC", str(name or "")).strip().casefold()


def _by_name(login):
    """Sort key: Vietnamese reading order, whatever the letter case; a tone only breaks a tie."""
    name = _fold(login["name"])
    letters = unicodedata.normalize("NFD", name.replace("\u0111", "d\u0335"))
    return "".join(char for char in letters if char not in _TONES), name, login["id"]


def _clean_name(text):
    text = "".join(" " if unicodedata.category(char) in ("Cc", "Cs") else char
                   for char in str(text or ""))
    return " ".join(text.split())[:NAME_MAX].strip()


def _json_list(text):
    try:
        data = json.loads(text or "[]")
    except (ValueError, RecursionError):
        return []
    return data if isinstance(data, list) else []


def _domains(row):
    return [name for name in _json_list(row["domains"]) if isinstance(name, str) and name]


class LoginVault:
    def __init__(self, folder, encrypt, decrypt, can_encrypt, pick, words, now=time.time):
        self.path = Path(folder) / "login_vault.sqlite3"
        self._encrypt, self._decrypt, self._can_encrypt = encrypt, decrypt, can_encrypt
        self._pick, self._words, self._now = pick, words, now
        self._lock = threading.RLock()
        self._db = None
        self._ever = None

    # ---- storage ------------------------------------------------------------------

    def _open(self):
        if self._db is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # Created private first, so there is no moment when others could read it.
            os.close(os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600))
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
            db = sqlite3.connect(self.path, check_same_thread=False)
            db.row_factory = sqlite3.Row
            try:
                with db:
                    spec = ", ".join(f"{name} {kind}" for name, kind in _COLUMNS.items())
                    db.execute(f"CREATE TABLE IF NOT EXISTS logins ({spec})")
                    db.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
                    there = {row["name"] for row in db.execute("PRAGMA table_info(logins)")}
                    for name in ("allow_act", "browser_at"):
                        if name not in there:
                            db.execute(f"ALTER TABLE logins ADD COLUMN {name} {_COLUMNS[name]}")
            except BaseException:
                db.close()
                raise
            self._db = db
        return self._db

    @contextmanager
    def _change(self):
        """One transaction, alone; undone completely when anything fails."""
        with self._lock:
            db = self._open()
            with db:
                yield db

    def close(self):
        with self._lock:
            if self._db is not None:
                self._db.close()
                self._db = None

    def _rows(self):
        with self._lock:
            if self._db is None and not self.path.exists():
                return []  # an unused vault leaves no file behind
            return self._open().execute(
                "SELECT * FROM logins ORDER BY created_at DESC, id").fetchall()

    def _row(self, login_id):
        row = next((row for row in self._rows() if row["id"] == login_id), None)
        if row is None:
            raise self._refusal("gone")
        return row

    def _meta(self, key):
        row = self._open().execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone()
        return row["v"] if row else None

    def _set_meta(self, db, key, value):
        # Plain delete and insert: the table made by the first version may lack a unique key.
        db.execute("DELETE FROM meta WHERE k = ?", (key,))
        if value is not None:
            db.execute("INSERT INTO meta (k, v) VALUES (?, ?)", (key, value))

    def _update(self, db, login_id, **values):
        names = ", ".join(f"{name} = ?" for name in values)
        return db.execute(f"UPDATE logins SET {names} WHERE id = ?",
                          (*values.values(), login_id)).rowcount > 0

    # ---- words and secrets ----------------------------------------------------------

    def _no(self, vi, en):
        return UserError(self._pick(vi, en), en)

    def _refusal(self, reason, **values):
        """One of the app's own sentences, `lv.m.<reason>`; the AI gets the same words."""
        return UserError(phrase(self._words, "lv.m." + reason, **values))

    def can_encrypt(self):
        try:
            return bool(self._can_encrypt())
        except Exception:
            return False

    def _seal(self, data):
        if not data:
            return ""
        sealed = ""
        if self.can_encrypt():
            try:
                sealed = self._encrypt(json.dumps(data))
            except RuntimeError:
                pass
        if not str(sealed).startswith("enc:"):  # never fall back to plain text
            raise self._refusal("no_crypto")
        return sealed

    def _unseal(self, sealed):
        if not str(sealed or "").startswith("enc:"):
            return []
        try:
            return [item for item in _json_list(self._decrypt(sealed)) if isinstance(item, dict)]
        except Exception:
            return []

    def _cookies(self, row):
        """Stored cookies, tolerant of old data; [] when the copy cannot be opened."""
        return jar.clean_all(self._unseal(row["cookies_enc"]))

    def _locked(self, row):
        return self._no(
            f"Không mở được bản cookie đã cất của \"{row['name']}\" (khoá của máy đã đổi hoặc bản cất hỏng). "
            "Hãy bấm Làm mới trên thẻ đó và dán cookie mới.",
            f"The stored cookies of \"{row['name']}\" cannot be opened (the machine key changed or the copy is "
            "damaged). Refresh that card with new cookies.")

    # ---- what the page sees -----------------------------------------------------------

    def _public(self, row):
        names = ("id", "name", "count", "test_url", "status", "status_note", "checked_at", "used_at",
                 "uses", "expires_at", "created_at", "updated_at")
        out = {name: row[name] for name in names}
        out.update(domains=_domains(row), allow_ai=bool(row["allow_ai"]),
                   allow_act=bool(row["allow_act"]), in_browser=bool(row["browser_at"]),
                   expired=0 < (row["expires_at"] or 0) <= self._now())
        return out

    def list(self):
        return sorted((self._public(row) for row in self._rows()), key=_by_name)

    def get(self, login_id):
        return self._public(self._row(login_id))

    # ---- saving and refreshing ----------------------------------------------------------

    def add_paste(self, name="", text="", site="", test_url=""):
        cookies, origins = self._read(text, site)
        return self.add(name, cookies, test_url, origins)

    def _read(self, text, site):
        try:
            return jar.read_paste(text, site)
        except jar.Unreadable as why:
            if why.reason == "bad_site":
                raise self._no("Ô địa chỉ web chưa đúng. Hãy gõ tên miền, ví dụ shopee.vn.",
                               "The website is not valid. Type a domain, for example shopee.vn.") from None
            raise self._refusal(why.reason, n=why.count) from None

    def add(self, name, cookies, test_url="", origins=None):
        """Save a new login from stored-form cookies (also used by the Web browser page)."""
        cookies = self._usable(cookies)
        domains = jar.domains_of(cookies)
        test_url = self._test_url(test_url, domains)
        sealed = self._seal(cookies), self._seal(jar.clean_origins(origins))
        login_id, now = "lg_" + secrets.token_hex(8), self._now()
        with self._change() as db:
            row = {"id": login_id, "name": self._free_name(_clean_name(name) or domains[0][:NAME_MAX]),
                   "domains": json.dumps(domains), "cookies_enc": sealed[0], "origins_enc": sealed[1],
                   "count": len(cookies), "allow_ai": 1, "allow_act": 1, "test_url": test_url,
                   "expires_at": jar.latest_expiry(cookies), "created_at": now, "updated_at": now}
            db.execute(f"INSERT INTO logins ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                       tuple(row.values()))
            return self.get(login_id)

    def _usable(self, cookies):
        cookies = jar.clean_all(cookies)
        if not cookies:
            raise self._refusal("none_in_browser")
        if len(cookies) > jar.MAX_COOKIES:
            raise self._refusal("many_browser", n=len(cookies))
        return cookies

    def _free_name(self, name, but=""):
        if any(_fold(row["name"]) == _fold(name) and row["id"] != but for row in self._rows()):
            raise self._refusal("exists_rename" if but else "exists", name=name)
        return name

    def _test_url(self, text, domains):
        if not str(text or "").strip():
            return f"https://{domains[0]}/" if domains else ""
        found = web_address(text)
        if not found:
            raise self._refusal("bad_test")
        return found

    def _store(self, db, login_id, cookies, origins, **more):
        """Write a cookie copy; domains, count and expiry always follow it."""
        return self._update(db, login_id, cookies_enc=self._seal(cookies), origins_enc=self._seal(origins),
                            domains=json.dumps(jar.domains_of(cookies)), count=len(cookies),
                            expires_at=jar.latest_expiry(cookies), **more)

    def _owner_store(self, db, login_id, cookies, origins):
        """The owner's copy: a new stamp, unchecked, and what the browser holds is out of date."""
        held = self._held(self._row(login_id))
        self._store(db, login_id, cookies, origins, status="unknown", status_note="", checked_at=0,
                    updated_at=self._now(), browser_at=0)
        self._set_meta(db, "rev:" + login_id, secrets.token_hex(8))
        self._set_held(db, login_id, held)

    def replace_paste(self, login_id, text, site=""):
        self._row(login_id)
        cookies, origins = self._read(text, site)
        with self._change() as db:
            self._owner_store(db, login_id, cookies, origins)
            return self.get(login_id)

    def _merge(self, row, cookies, sites, origins):
        """(cookies, origins) of the login with only the named sites exchanged."""
        kept = [cookie for cookie in self._cookies(row) if site_of(cookie["domain"]) not in sites]
        stored = [item for item in self._unseal(row["origins_enc"])
                  if site_of(host_of(item.get("origin"))) not in sites]
        fresh = [item for item in jar.clean_origins(origins)
                 if site_of(host_of(item["origin"])) in sites]
        return kept + jar.in_sites(cookies, sites), stored + fresh

    def replace_sites(self, login_id, cookies, sites, origins=None):
        """The owner refreshed some sites of a login from the Web browser page."""
        sites = {site_of(site) for site in sites} - {""}
        cookies = jar.in_sites(jar.clean_all(cookies), sites)
        with self._change() as db:
            row = self._row(login_id)
            if not sites or sites - {site_of(cookie["domain"]) for cookie in cookies}:
                raise self._refusal("none_in_browser")
            if not self._cookies(row) and {site_of(name) for name in _domains(row)} - sites:
                raise self._locked(row)  # merging would silently lose the other sites
            cookies, origins = self._merge(row, cookies, sites, origins)
            if len(cookies) > jar.MAX_COOKIES:
                raise self._refusal("many_merged", max=jar.MAX_COOKIES)
            self._owner_store(db, login_id, cookies, origins)
            return self.get(login_id)

    def save_back(self, login_id, cookies, stamp="", sites=None):
        """Quietly keep cookies a site renewed by itself. True when written.
        The owner's newer paste always wins: an old stamp writes nothing."""
        cookies = jar.clean_all(cookies)
        with self._change() as db:
            row = next((row for row in self._rows() if row["id"] == login_id), None)
            if row is None or (stamp and stamp != self._stamp(login_id)):
                return False
            sites = {site_of(site) for site in (_domains(row) if sites is None else sites)}
            cookies = jar.in_sites(cookies, sites)
            sites = {site_of(cookie["domain"]) for cookie in cookies}
            if not cookies or (not self._cookies(row) and {site_of(n) for n in _domains(row)} - sites):
                return False
            old = self._unseal(row["origins_enc"])
            cookies, _ = self._merge(row, cookies, sites, None)
            if len(cookies) > jar.MAX_COOKIES:
                return False
            held = self._held(row)
            try:
                self._store(db, login_id, cookies, old)
            except UserError:
                return False
            if row["browser_at"]:  # these came from there, so new domains are there too
                self._set_held(db, login_id, set(held) | set(jar.domains_of(cookies)))
            return True

    # ---- the owner's switches -------------------------------------------------------------

    def rename(self, login_id, name):
        with self._change() as db:
            self._row(login_id)
            name = _clean_name(name)
            if not name:
                raise self._refusal("no_name")
            self._update(db, login_id, name=self._free_name(name, login_id), updated_at=self._now())
            return self.get(login_id)

    def set_test_url(self, login_id, text):
        with self._change() as db:
            self._update(db, login_id, test_url=self._test_url(text, _domains(self._row(login_id))),
                         status="unknown", status_note="", checked_at=0, updated_at=self._now())
            return self.get(login_id)

    def permit(self, login_id, ai=None, act=None):
        values = {name: int(value) for name, value in (("allow_ai", ai), ("allow_act", act))
                  if value is not None}
        with self._change() as db:
            self._update(db, login_id, updated_at=self._now(), **values)
            return self.get(login_id)

    def delete(self, login_id):
        """Forget a login. Returns the domains the AI browser still holds for it."""
        with self._change() as db:
            left = self.browser_leftovers(login_id)
            db.execute("DELETE FROM logins WHERE id = ?", (login_id,))
            self._set_meta(db, "rev:" + login_id, None)
            self._set_meta(db, "held:" + login_id, None)
            return left

    # ---- choosing a login ---------------------------------------------------------------------

    def _stamp(self, login_id):
        return self._meta("rev:" + login_id) or "0"

    def _chosen(self, row, cookies):
        with self._lock:
            return {"id": row["id"], "name": row["name"], "cookies": cookies,
                    "in_browser": bool(row["browser_at"]), "stamp": self._stamp(row["id"]),
                    "origins": self._unseal(row["origins_enc"]), "test_url": row["test_url"]}

    @staticmethod
    def _rank(row):
        """Known alive first, known dead last, then the one the owner is using."""
        return ({"ok": 0, "signed_out": 2}.get(row["status"], 1), -(row["used_at"] or 0),
                -(row["updated_at"] or 0), row["id"])

    def named(self, who):
        """The row for an id, an exact name, or a name in any letter case."""
        who, rows = str(who or "").strip(), self._rows()
        tests = (lambda row: row["id"] == who, lambda row: row["name"] == who,
                 lambda row: _fold(row["name"]) == _fold(who))
        for test in tests:
            for row in rows:
                if test(row):
                    return row
        raise self._refusal("none_named", name=who)

    def by_id(self, login_id):
        """For the Check button: works while the login is switched off."""
        row = self._row(login_id)
        cookies = self._cookies(row)
        if not cookies:
            raise self._locked(row)
        return self._chosen(row, cookies)

    def _refuse_use(self, row, act):
        if not row["allow_ai"]:
            return self._refusal("off", name=row["name"])
        if act and not row["allow_act"]:
            return self._refusal("read_only", name=row["name"])
        return None

    def choose(self, url, who="", act=False):
        """The login to use for an address, with its cookies and stamp."""
        host = host_of(url)
        if not host:
            raise self._no("Địa chỉ này không phải trang web. Hãy dùng địa chỉ đầy đủ bắt đầu bằng https://.",
                           "This is not a web address. Use the full address starting with https://.")
        if str(who or "").strip():
            row = self.named(who)
            refusal, cookies = self._refuse_use(row, act), self._cookies(row)
            if refusal:
                raise refusal
            if not cookies:
                raise self._locked(row)
            if not jar.matching(cookies, url, 0):
                raise self._refusal("other_site", name=row["name"])
            return self._chosen(row, cookies)
        refusal = None
        for row in sorted(self._rows(), key=self._rank):
            domains = _domains(row)
            if domains and not jar.covers(domains, host):
                continue
            cookies = self._cookies(row)
            if not cookies:
                if domains:  # it is for this site, it just cannot be opened
                    refusal = refusal or self._locked(row)
                continue
            if jar.matching(cookies, url, 0):
                blocked = self._refuse_use(row, act)
                if not blocked:
                    return self._chosen(row, cookies)
                # "Read-only" is one step from working, so it beats the other reasons.
                refusal = blocked if refusal is None or row["allow_ai"] else refusal
        raise refusal or self._refusal("none_for", host=host)

    def one_per_site(self):
        """For the owner's own Web browser page: {site: {id, name, cookies}}. The AI switch
        does not matter there."""
        best = {}
        for row in sorted(self._rows(), key=self._rank):
            cookies = self._cookies(row)
            for site in {site_of(cookie["domain"]) for cookie in cookies} - set(best):
                best[site] = {"id": row["id"], "name": row["name"],
                              "cookies": jar.in_sites(cookies, {site})}
        return best

    # ---- results, and what the AI browser holds --------------------------------------------------

    def record(self, login_id, status, note="", used=True, stamp=""):
        """Note how one page opening went."""
        values = {}
        with self._change() as db:
            if status in STATUSES and (not stamp or stamp == self._stamp(login_id)):
                note = " ".join(str(note or "").split())[:NOTE_MAX]
                values.update(status=status, status_note=note, checked_at=self._now())
            if used:
                db.execute("UPDATE logins SET uses = uses + 1 WHERE id = ?", (login_id,))
                values["used_at"] = self._now()
            if values:
                self._update(db, login_id, **values)

    def _held(self, row):
        note = self._meta("held:" + row["id"])
        if note is None:  # written before this note existed
            return _domains(row) if row["browser_at"] else []
        return _json_list(note)

    def _set_held(self, db, login_id, domains):
        self._set_meta(db, "held:" + login_id, json.dumps(sorted(domains)))

    def browser_received(self, login_id, stamp=""):
        """The AI browser took this login in. True only the very first time ever."""
        with self._change() as db:
            first = not self._meta(_EVER)
            if first:
                self._set_meta(db, _EVER, str(self._now()))
            for row in self._rows():
                if row["id"] == login_id:
                    mine = set(_domains(row))
                    current = not stamp or stamp == self._stamp(login_id)
                    self._update(db, login_id, browser_at=self._now() if current else 0)
                    self._set_held(db, login_id, mine | set(self._held(row)))
                    break
            else:
                mine = set()
            for row in self._rows():
                held = set(self._held(row))
                if row["id"] != login_id and held & mine:
                    self._update(db, row["id"], browser_at=0)
                    self._set_held(db, row["id"], held - mine)
        self._ever = True
        return first

    def browser_lost(self, login_id):
        with self._change() as db:
            self._update(db, login_id, browser_at=0)
            self._set_meta(db, "held:" + login_id, None)

    def browser_leftovers(self, login_id):
        """Domains to clear for this login, never one that now belongs to another."""
        with self._lock:
            mine = set(self._held(self._row(login_id)))
            for row in self._rows():
                if row["id"] != login_id:
                    mine -= set(self._held(row))
            return sorted(mine)

    def browser_ever_signed_in(self):
        """Asked for every customer bot turn, so the answer is kept in memory."""
        if self._ever is None:
            with self._lock:
                try:
                    self._ever = bool((self._db or self.path.exists()) and self._meta(_EVER))
                except (sqlite3.Error, OSError):
                    return True  # unsure: keep the browser away from customer bots
        return self._ever
