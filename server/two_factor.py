"""The second factor of the owner's account: turn on, check, turn off, rescue.

State lives in the app's settings under auth.totp and is written only through
the app's own save. When the stored secret can no longer be decrypted the
second factor stays demanded, and recovery codes are the way in.
"""
import copy
import os
import re
import threading
import time
import unicodedata

import client_address
import totp
from account_texts import Refused
from security_log import is_number

EMPTY = {"enabled": False, "secret": "", "recovery": [], "last_step": 0}
PENDING_SECONDS = 30 * 60
AHEAD_SECONDS = 5 * 60
LABEL_CHARS = 24
PLACEHOLDER_NAMES = ("bạn", "ban", "you", "user")
NO_RESET = ("", "0", "false", "no", "off")


def _label(text):
    """A name safe inside the QR text; NFC so one accented letter is one."""
    text = unicodedata.normalize("NFC", str(text or "")).replace(":", " ")
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Cs") else c for c in text)
    return " ".join(text.split())[:LABEL_CHARS].strip()


class TwoFactor:
    """note_failure(ip) counts one wrong try and slows it down; is_locked(ip)
    tells whether that address is shut out. Both belong to the sign-in part."""

    def __init__(self, read_settings, write_settings, read_raw_settings, check_password,
                 note_failure, is_locked, log, end_all_sessions, clock=time.time):
        self._read, self._write, self._read_raw = read_settings, write_settings, read_raw_settings
        self._check_password = check_password
        self._note_failure, self._is_locked = note_failure, is_locked
        self._log, self._end_all, self._clock = log, end_all_sessions, clock
        self._lock = threading.RLock()
        self._pending = None  # (secret, when): in memory only until confirmed
        self._unsaved = None  # (step, hashes) spent while the disk refused writes

    # ---- state

    def _totp(self):
        auth = (self._read() or {}).get("auth")
        stored = auth.get("totp") if isinstance(auth, dict) else None
        stored = stored if isinstance(stored, dict) else {}
        codes, step = stored.get("recovery"), stored.get("last_step")
        state = {
            "enabled": stored.get("enabled") is True,
            "secret": stored["secret"] if isinstance(stored.get("secret"), str) else "",
            "recovery": [{"hash": c["hash"], "salt": c["salt"]}
                         for c in (codes if isinstance(codes, list) else ()) if isinstance(c, dict)
                         and isinstance(c.get("hash"), str) and isinstance(c.get("salt"), str)],
            "last_step": int(step) if is_number(step) else 0}
        if self._unsaved:
            state["last_step"] = self._unsaved[0] or state["last_step"]
            state["recovery"] = [c for c in state["recovery"] if c["hash"] not in self._unsaved[1]]
        return state

    def _save(self, state, **more):
        """Write auth.totp (and nothing else of auth) through the app."""
        settings = copy.deepcopy(self._read() or {})
        if not isinstance(settings.get("auth"), dict):
            settings["auth"] = {}
        settings["auth"].update(totp=state, **more)
        if self._write(settings) is False:
            raise OSError("settings not saved")
        self._unsaved = None

    def is_on(self):
        state = self._totp()
        return state["enabled"] and bool(state["secret"])

    def is_broken(self):
        """The file says on and holds a secret, yet it cannot be decrypted."""
        return self._broken(self._totp())

    def _broken(self, state):
        if state["secret"]:
            return False
        try:
            raw = self._read_raw()["auth"]["totp"]
            return raw.get("enabled") is True and bool(raw.get("secret"))
        except Exception:
            return False  # unreadable file: no verdict

    def is_required(self):
        """Ask for a second factor at sign-in. Also true when the settings say
        "on" and the file cannot be read to learn more: closed, not open."""
        return self._totp()["enabled"] or self.is_broken()

    def recovery_left(self):
        return len(self._totp()["recovery"]) if self.is_required() else 0

    def status(self):
        """Fields for GET /auth/status."""
        return {"totp_enabled": self.is_on(), "totp_broken": self.is_broken(),
                "totp_recovery_left": self.recovery_left()}

    def carry_over(self):
        """What must be copied into a rebuilt auth block ({} when nothing)."""
        auth = (self._read() or {}).get("auth")
        auth = auth if isinstance(auth, dict) else {}
        kept = {"totp": self._totp()} if self.is_required() else {}
        if auth.get("reset_2fa_applied"):
            kept["reset_2fa_applied"] = copy.deepcopy(auth["reset_2fa_applied"])
        return kept

    def label(self):
        """(workspace, owner) as the Authenticator app shows them."""
        settings = self._read() or {}
        auth = settings.get("auth") if isinstance(settings.get("auth"), dict) else {}
        owner = _label(os.environ.get("USER_NAME"))
        if owner.casefold() in PLACEHOLDER_NAMES:
            owner = ""
        return (_label(settings.get("workspace_name")) or "NAOTA",
                owner or _label(auth.get("username")) or "admin")

    # ---- turning on

    def start(self):
        with self._lock:
            if self.is_on():
                raise Refused(400, "tfa_already_on")
            secret = totp.new_secret()
            self._pending = (secret, self._clock())
            uri = totp.key_uri(*self.label(), secret)
        return {"secret": secret, "uri": uri, "qr_svg": totp.qr_svg(uri)}

    def enable(self, code, request=None):
        """Confirm the pending key with one code; returns the recovery codes."""
        code = self._typed(code)
        with self._lock:
            if self.is_on():
                raise Refused(400, "tfa_already_on")
            if not self._pending or self._clock() - self._pending[1] > PENDING_SECONDS:
                self._pending = None
                raise Refused(400, "tfa_start_again")
            step = totp.matching_step(self._pending[0], code, self._clock())
            if step is None:
                raise Refused(400, "tfa_bad_setup_code")
            codes = totp.new_recovery_codes()
            self._save({"enabled": True, "secret": self._pending[0], "last_step": step,
                        "recovery": [totp.salted(c) for c in codes]})
            self._pending = None
        self._log.record_request(request, "2fa_enabled")
        return codes

    # ---- checking

    @staticmethod
    def _typed(text):
        text = unicodedata.normalize("NFKC", str(text or ""))[:64]
        return "".join(c for c in text if not c.isspace() and unicodedata.category(c) != "Pd").upper()

    def verify(self, text):
        """Check what the owner typed and mark it used.

        Returns {"kind": "app" | "recovery" | "", "left": recovery codes left};
        kind "" means wrong. Of two requests with one code only one gets in.
        """
        typed = self._typed(text)
        with self._lock:
            state = self._totp()
            required = state["enabled"] or self._broken(state)
            kind = ""
            if required and re.fullmatch(r"[0-9]{6}", typed) and state["secret"]:
                kind = self._use_app_code(state, typed)
            elif required and re.fullmatch(f"[{totp.RECOVERY_ALPHABET}]{{8}}", typed):
                kind = self._use_recovery_code(state, f"{typed[:4]}-{typed[4:]}")
            return {"kind": kind, "left": len(state["recovery"]) if required else 0}

    def _use_app_code(self, state, code):
        now = self._clock()
        try:
            step = totp.matching_step(state["secret"], code, now)
        except ValueError:
            return ""  # a secret that is not base32
        # A mark far in the future was made by a clock that ran fast (L3-2).
        mark = 0 if state["last_step"] * totp.STEP_SECONDS - now > AHEAD_SECONDS else state["last_step"]
        if step is None or step <= mark:
            return ""
        state["last_step"] = step
        self._spend(state, step, set())
        return "app"

    def _use_recovery_code(self, state, code):
        used = [c for c in state["recovery"] if totp.is_salted(code, c)]
        if not used:
            return ""
        state["recovery"] = [c for c in state["recovery"] if c not in used]
        self._spend(state, 0, {c["hash"] for c in used})
        return "recovery"

    def _spend(self, state, step, hashes):
        before = self._unsaved or (0, set())
        try:
            # Broken secret: enabled stays true with secret "", so the app's
            # save keeps the encrypted value that is already in the file.
            self._save({**state, "enabled": True})
        except Exception:
            # A full disk must not lock the owner out; memory blocks reuse.
            self._unsaved = (step or before[0], before[1] | hashes)

    # ---- turning off, new recovery codes

    def _guard(self, request, right):
        """Run one check of the owner's identity under the guessing brake."""
        ip = client_address.real_ip(request)
        if self._is_locked(ip):
            raise Refused(429, "slow_down")
        for check, name in right:
            if not check():
                self._note_failure(ip)
                raise Refused(401, name)

    def disable(self, password, code, request):
        """True when it was on; False when there was nothing to turn off."""
        if not self.is_required():
            return False
        self._guard(request, ((lambda: self._check_password(password), "tfa_bad_password"),
                              (lambda: self.verify(code)["kind"], "tfa_bad_code")))
        with self._lock:
            self._save(copy.deepcopy(EMPTY))
        self._log.record_request(request, "2fa_disabled")
        return True

    def new_codes(self, password, request):
        """Replace the recovery codes; the Authenticator app is not affected."""
        if not self.is_required():
            raise Refused(400, "tfa_off")
        self._guard(request, ((lambda: self._check_password(password), "tfa_bad_password"),))
        codes = totp.new_recovery_codes()
        salted = [totp.salted(c) for c in codes]
        with self._lock:
            state = self._totp()
            if not (state["enabled"] or self._broken(state)):
                raise Refused(400, "tfa_off")
            self._save({**state, "enabled": True, "recovery": salted})
        self._log.record_request(request, "2fa_recovery_regenerated")
        return codes

    # ---- rescue

    @staticmethod
    def reset_wanted():
        return os.environ.get("NAOTA_RESET_2FA", "").strip().lower() not in NO_RESET

    def apply_reset_env(self):
        """At start-up: NAOTA_RESET_2FA turns the second factor off, once per value."""
        if not self.reset_wanted():
            return False
        value = os.environ["NAOTA_RESET_2FA"]
        with self._lock:
            auth = (self._read() or {}).get("auth")
            done = auth.get("reset_2fa_applied") if isinstance(auth, dict) else None
            try:
                if totp.is_salted(value, done):
                    return False
            except (KeyError, TypeError, AttributeError):
                pass  # never applied, or a damaged mark
            was_on = self.is_required()
            self._save(copy.deepcopy(EMPTY) if was_on else self._totp(),
                       reset_2fa_applied={**totp.salted(value), "ts": self._clock()})
        if was_on:
            self._end_all()
            self._log.record("env_2fa_reset", source="env",
                             detail="2FA turned off, all sessions ended")
        return was_on
