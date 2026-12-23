"""Stand-ins for cloudflared and tailscale, really run as programs:
python tunnel_fake_programs.py <home> <name> <args...>. Behaviour comes from <home>/<name>.json."""
import json
import os
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "server"))
from tunnel_tools import Tools  # noqa: E402


def main():
    home, name, *args = sys.argv[1:]

    def rules():
        for _ in range(50):
            try:
                with open(os.path.join(home, name + ".json"), encoding="utf-8") as source:
                    return json.load(source)
            except (OSError, ValueError):
                time.sleep(0.01)
        return {}

    def say(*lines):
        for line in lines:
            sys.stdout.buffer.write((line + "\n").encode())
        sys.stdout.buffer.flush()

    def leave(path, data):
        """Put a file in place whole, so nobody reads half of it."""
        with open(path + ".half", "w", encoding="utf-8") as out:
            json.dump(data, out)
        os.replace(path + ".half", path)
    now, birth = rules(), Tools(None, None).birth
    note = {"name": name, "args": args, "pid": os.getpid(), "birth": birth(os.getpid()),
            "env": {key: value for key, value in os.environ.items() if key.startswith(("TUNNEL_", "TAILSCALE_"))}}
    # One file per call, put in place whole: two programs appending to one file can mix.
    leave(os.path.join(home, f"{time.time_ns()}-{os.getpid()}.call"), note)
    if name == "cloudflared":
        if args == ["--version"]:
            sys.exit(now.get("version", 0))
        if now.get("stubborn"):
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
        if now.get("child"):
            kid = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
            leave(os.path.join(home, "kid"), [kid.pid, birth(kid.pid)])
        say(*now.get("lines", []), *(["noise " * 20] * now.get("flood", 0)))
        if now.get("exit") is not None:
            sys.exit(now["exit"])
        said = 0
        while True:
            more = rules().get("later", [])
            say(*more[said:])
            said = max(said, len(more))
            time.sleep(0.05)
    served = os.path.join(home, "served")
    if args == ["status", "--json"]:
        if now.get("hang"):
            time.sleep(60)
        if now.get("nodaemon"):
            say("failed to connect to local tailscaled; is it running?")
            sys.exit(1)
        say("# a warning first", json.dumps({
            "BackendState": now.get("backend", "Running"),
            "Self": {"DNSName": "May.Net.ts.net.", "TailscaleIPs": ["fd7a::1", "100.64.0.9"]}}, indent=1))
    elif args[-1] == "off":
        if now.get("off") == "fail":
            say("permission denied")
            sys.exit(1)
        if not os.path.exists(served):
            say("error: failed to remove web serve: handler does not exist")
            sys.exit(1)
        os.unlink(served)
    else:
        if now.get("serve") == "fail":
            say("access denied")
            sys.exit(1)
        if now.get("serve") == "https":
            say("Serve is not enabled on your tailnet.", "To enable, visit:", "  https://login.tailscale.com/f/serve?node=abc")
            time.sleep(60)
        with open(served, "w") as out:
            out.write(args[-1])
        if now.get("link", True):
            say("Available within your tailnet:", "https://may.net.ts.net/", "|-- proxy " + args[-1])


main()
