"""How the browser presents itself: name, system, language, screen."""
from __future__ import annotations

import math
import platform
import re
import sys
from dataclasses import dataclass
from typing import Any

MAX_WIDTH, MAX_HEIGHT = 3840, 2400
PHONE_COLUMN = 412  # a phone page on a wide screen is one column
DESKTOP_PAGE = 1280  # a computer page on a narrow screen


@dataclass(frozen=True)
class View:
    """The frame on the owner's screen."""

    w: float = 1280
    h: float = 720  # 16:9, like nearly every computer screen
    dpr: float = 1
    narrow: bool = False
    mode: str = "desktop"
    theme: str = "light"

    @classmethod
    def read(cls, message: dict[str, Any]) -> "View | None":
        w, h, dpr = (number(message.get(k)) for k in ("w", "h", "dpr"))
        if w is None or h is None or w < 1 or h < 1:
            return None
        return cls(min(w, MAX_WIDTH), min(h, MAX_HEIGHT), dpr if dpr and dpr > 0 else 1, message.get("narrow") is True,
                   "mobile" if message.get("mode") == "mobile" else "desktop", "dark" if message.get("theme") == "dark" else "light")

    def page_size(self) -> tuple[int, int, int]:
        """Width and height of the web page in its own points, and pixels per point."""
        if self.mode == "mobile":
            width = self.w if self.narrow else min(self.w, PHONE_COLUMN)
            return round(width), round(self.h), 2 if self.dpr >= 2 else 1
        if self.narrow:
            return DESKTOP_PAGE, max(1, round(DESKTOP_PAGE * self.h / self.w)), 1
        return round(self.w), round(self.h), 1


def number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _system() -> tuple[str, str, str]:
    """(platform hint, platform version hint, navigator.platform) of this machine."""
    if sys.platform == "win32":
        build = sys.getwindowsversion().build
        # Chrome reports the version of a Windows contract here, not the build.
        contract = next((c for b, c in ((26100, 19), (22621, 15), (22000, 14)) if build >= b), 10)
        return "Windows", f"{contract}.0.0", "Win32"
    if sys.platform == "darwin":
        parts = (platform.mac_ver()[0].split(".") + ["0", "0"])[:3]
        return "macOS", ".".join(parts), "MacIntel"
    match = re.match(r"\d+(?:\.\d+){0,2}", platform.release())
    return "Linux", match[0] if match else "", f"Linux {platform.machine()}"


def _brands(name: str, version: str, major: int) -> list[dict[str, str]]:
    """Chrome's own recipe: a deliberately odd brand, and an order that changes per version."""
    signs, odd_versions = [" ", "(", ":", "-", ".", "/", ")", ";", "=", "?", "_"], ["8", "99", "24"]
    odd_version = odd_versions[major % 3]
    odd = {"brand": f"Not{signs[major % 11]}A{signs[(major + 1) % 11]}Brand",
           "version": odd_version if version == str(major) else f"{odd_version}.0.0.0"}
    order = ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0))[major % 6]
    result: list[dict[str, str]] = [{}, {}, {}]
    for place, brand in zip(order, (odd, {"brand": "Chromium", "version": version}, {"brand": name, "version": version})):
        result[place] = brand
    return result


class Identity:
    """Built from what the running browser says; only the word "Headless" is dropped."""

    def __init__(self, user_agent: str, product: str, languages: str) -> None:
        self._agent = re.sub(r"Headless(?=[A-Z])", "", user_agent)
        self._version = product.rpartition("/")[2] or "0"
        edge = re.search(r"Edg/([\d.]+)", self._agent)
        self._name = "Microsoft Edge" if edge else "Google Chrome"
        # Chrome wants the plain list and adds the weights itself.
        self.languages = ",".join(p.partition(";")[0].strip() for p in languages.split(",") if p.strip())

    def agent(self, mobile: bool) -> dict[str, Any]:
        major = int(re.match(r"\d*", self._version)[0] or 0)
        system, system_version, navigator = _system()
        arm = platform.machine().lower() in ("arm64", "aarch64")
        agent = self._agent
        if mobile:
            system, system_version, navigator = "Android", "10.0.0", "Linux armv81"
            agent = re.sub(r"\([^)]*\)", "(Linux; Android 10; K)", agent, count=1)
            agent = re.sub(r"(Chrome/[\d.]+)", r"\1 Mobile", agent, count=1).replace("Edg/", "EdgA/")
        return {
            "userAgent": agent, "acceptLanguage": self.languages, "platform": navigator,
            "userAgentMetadata": {
                "brands": _brands(self._name, str(major), major), "fullVersionList": _brands(self._name, self._version, major),
                "fullVersion": self._version, "platform": system, "platformVersion": system_version,
                "architecture": "" if mobile else ("arm" if arm else "x86"), "model": "K" if mobile else "", "mobile": mobile,
                "bitness": "" if mobile else "64", "wow64": False}}

    def commands(self, view: View) -> list[tuple[str, dict[str, Any]]]:
        """Everything a page must be told about its screen."""
        width, height, density = view.page_size()
        mobile = view.mode == "mobile"
        commands = [
            ("Emulation.setUserAgentOverride", self.agent(mobile)),
            ("Emulation.setDeviceMetricsOverride", {
                "width": width, "height": height, "deviceScaleFactor": density, "mobile": mobile,
                "screenWidth": width, "screenHeight": height,
                "screenOrientation": {"type": "portraitPrimary", "angle": 0} if height >= width else {"type": "landscapePrimary", "angle": 90 if mobile else 0}}),
            ("Emulation.setTouchEmulationEnabled", {"enabled": mobile, "maxTouchPoints": 5} if mobile else {"enabled": False}),
            ("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": view.theme}]}),
        ]
        if self.languages:
            commands.append(("Emulation.setLocaleOverride", {"locale": self.languages.split(",")[0]}))
        return commands


# The light build lacks what a windowed Chrome has; fill it in before any page code.
FIRST_SCRIPT = """(() => {
  if (!window.chrome) Object.defineProperty(window, 'chrome', {value: {}, writable: true, configurable: true});
  if (!window.outerHeight) for (const [outer, inner] of [['outerWidth', 'innerWidth'], ['outerHeight', 'innerHeight']])
    Object.defineProperty(window, outer, {get: () => window[inner], configurable: true});
})()"""
