# Notes on docker-compose.hostinger.yml

This page holds the reasoning behind `docker-compose.hostinger.yml`, so that the file itself can
stay small.

## Why the comments in the file are so short

The compose editor in hPanel will not Deploy a file longer than 32,768 characters (reported by the
owner on 2026-11-14). Hostinger never says what it counts. It could be characters, bytes, or the
text after it is encoded for sending.

That last case hurt first. Once encoded, each non-ASCII letter takes six characters, so the old
Vietnamese comments blew the size up. On disk the file was 28,386 characters; encoded it was
35,485. This came to light on 2026-11-21: the Hostinger link failed again while
`docker-compose.yml` deployed without trouble.

It hurt a second time with an installer who was setting up a domain. The same 32,768 message
appeared, yet the file was 23,847 characters and passed every count above. The missing count was
base64, which many tools use to put a file inside a request and which grows text by a third.
23,847 bytes turn into 31,796, so one small edit in the hPanel editor pushed it over. The fix was
to cut the comments down to a few lines (17,172 characters, 22,896 as base64). The test now checks
base64 as well, and it checks the file with CRLF line endings, the way a browser may send it.

Rules for the compose file:

- Comments stay short, in English, ASCII only. `tests/python/test_hostinger_compose_size.py`
  fails on any non-ASCII character, and fails when any of the counts goes over budget.
- Explanations go on this page, not into the compose file.
- Never trim the settings themselves to win space.
- The `guard` service carries a compact copy of `docker/guard.py`, produced by
  `tools/sync_guard.py`. Change `docker/guard.py`, then run that tool.

## The `naota` service

**Names follow `NAOTA_NAME`.** The container name, the Traefik router name and the Traefik service
name all come from `${NAOTA_NAME:-naota}`. A second instance on the same VPS needs its own name,
for example `naota-shop`. Without it, Docker refuses because the container name is taken. Traefik
is worse: router names are global to the machine, so with two routers of the same name it keeps
one and the other domain stops working.

**The Hostinger target sits in `command`.** `NAOTA_DEPLOY_TARGET=hostinger` is written on the
command line, not under `environment`, so that Docker Manager does not show it as a pointless field
in its Environment form. For the same reason the environment block only lists what an installer
has to fill in. Port, paths, state and brain already have correct defaults inside the image.

**`WATCHTOWER_TOKEN` is a fixed value.** Each `${...}` in the file becomes one more field in the
Environment form, and no one has a reason to change this token. Watchtower's port 8080 is not
published, so only containers in the same stack can talk to it. An installer who wants a private
token can use `docker-compose.yml`, which takes `WATCHTOWER_TOKEN` from the environment.

**The published port (security incident of 2026-11-09).** Port `7777` is the way in of last
resort: the hPanel Open button, and `http://<ip>:7777`. As soon as `DOMAIN_NAME` has a value, the
port binds to `127.0.0.1` only. Traefik talks to Naota over the Docker network and the Caddy
gateway talks to it over `127.0.0.1`, so HTTPS still works. What closes is plain
`http://<ip>:7777`, where the password would cross the network unencrypted. When `DOMAIN_NAME` is
empty the port stays open to the outside, since it is then the only entrance. If the domain has no
HTTPS yet and someone needs in right away, empty `DOMAIN_NAME` and Redeploy; the port opens again.
A second instance needs a different host port (`NAOTA_HOST_PORT=7778`).

**Traefik labels and the Open button.** The Open button in hPanel follows the literal `Host(...)`
rule found in the labels. Old versions wrote `Host(`localhost`)` when `DOMAIN_NAME` was empty, so
Open sent people to localhost on their own computer (owner report, 2026-10-24). Now an empty
`DOMAIN_NAME` leaves both `traefik.enable` and the router rule empty. Traefik ignores the
container, there is no route for "localhost", and hPanel falls back to the published port,
`http://<vps-ip>:7777`. In compose, `${VAR:+text}` outputs the text only when the variable is set.

## The `watchtower` service

This service is what makes the **Update now** button inside the app work. It has been part of the
file since 0.55.56.

Some history, because it explains why the block was gone for a while. The 2026-07-18 version added
it and then pulled it out again: on Docker Manager the Watchtower container kept restarting and the
stack showed "Partially running". The guess back then was "it cannot reach the Docker socket", and
that guess was wrong. Measured again on a Hostinger VPS on 2026-10-01, the real log said:

```
client version 1.25 is too old. Minimum supported API version is 1.40
```

The old `containrrr/watchtower` image talks Docker API 1.25 by default, and today's Docker Engine
turns that down. That repository is archived (read-only since 12/2025) and will never get a fix.
The file now uses the maintained fork `nicholas-fedor/watchtower`. It agrees on an API version
with Docker, and it keeps port 8080 and the `POST /v1/update` call with a Bearer token that the app
already uses. The image is pinned to major version `:1`, so a v2, which removes the old HTTP API
variables, cannot slip in by itself and break the button again. Do not prop up the old image with
`DOCKER_API_VERSION=1.40`: Docker keeps moving its minimum up.

One thing stays true: Naota works normally even when Watchtower is broken. Watchtower is its own
container, so a failure only takes away the button. On "Partially running", read the log of the
`naota-watchtower` container. If it cannot be fixed, update with Redeploy as before. The Updates
page in the app says the same thing.

Settings worth knowing:

- `WATCHTOWER_HTTP_API_PERIODIC_POLLS: ${NAOTA_AUTO_UPDATE:-false}` is the fourth field in the
  Environment form and the only `${...}` that Watchtower adds. It is for the installer to decide,
  not a technical default. When it is on, Naota restarts every time a new version appears, which
  cuts off background work and open chats. Empty means off, and updates go through the button.
- `WATCHTOWER_HTTP_API_UPDATE_TIMEOUT: 30m`: the default of 10 minutes was too short on a slow
  disk.
- There are no `traefik.*` routing labels. The container is internal and has nothing to publish.
- `command: ${NAOTA_NAME:-naota}` makes it watch only this instance's container. With a hard-coded
  `naota`, one instance's Watchtower would update and restart another instance's container.

## The `gateway` service

This answers an owner question from 2026-10-24. Hostinger's "Ubuntu 24 + Docker" template comes
with Traefik on ports 80 and 443 and gets SSL through the `traefik.*` labels. The plain Ubuntu 26
template has no Traefik. Before the gateway existed, pasting the compose link on Ubuntu 26 gave a
working Naota, but `DOMAIN_NAME` never got HTTPS because nothing read the labels, and the installer
had to know how to add a Caddy file by hand. Now the same link covers every case:

- Some other proxy already holds 80/443 (Hostinger's Traefik): the gateway sits idle and Traefik
  handles SSL.
- Ports 80/443 are free (Ubuntu 26, a bare VPS): the gateway runs Caddy. Caddy requests and renews
  a Let's Encrypt certificate for `DOMAIN_NAME` and forwards traffic to Naota on the instance's
  host port.
- `DOMAIN_NAME` is empty: the gateway uses the VPS's own host name (`srv<id>.hstgr.cloud`) if it
  has one. If not, it stays idle and Naota is reached at `http://<ip>:7777`.

**Why `network_mode: host` instead of published ports.** If the file published `80:80` and
`443:443` while Traefik already held them, Docker would say "port is already allocated" and the
whole stack would fail to deploy on Ubuntu 24. On the host network Docker reserves no ports. The
script looks at the ports itself and starts Caddy only when both are free. While they are taken it
checks again every 10 minutes, so if Traefik is removed later the gateway takes over with no
Redeploy.

**Certificates.** Caddy asks for a certificate for `DOMAIN_NAME` and nothing else, never on demand.
Someone who points random DNS names at the IP therefore cannot make it request certificates. The
`gateway-data` volume keeps the issued certificates across Redeploys, which avoids fresh requests
and the Let's Encrypt rate limit.

**No extra Environment field.** The gateway only reads `DOMAIN_NAME`, `NAOTA_HOST_PORT` and
`NAOTA_NAME`, which are already there.

**The status volume.** The gateway writes its current state (idle, busy or serving, and the names
it serves) into `gateway-status`. Naota mounts that volume read-only. This lets the page opened by
IP redirect to a name that Caddy really has a certificate for, and lets Settings, Domain show which
step the gateway has reached.

**The VPS's own name (`uts: host`).** Sharing the host's UTS namespace lets the gateway read the
VPS host name (`srv<id>.hstgr.cloud`). Hostinger never hands that name to a pasted compose at
install time, so this is how an empty `DOMAIN_NAME` still ends up with a link. An earlier version
checked the name with `getent`, which looks at the VPS's `/etc/hosts` first, and Ubuntu maps the
host name to 127.0.1.1 there. The result: Caddy requested a certificate for `srv<id>.hstgr.cloud`
while Naota sent people to `naota.srv<id>.hstgr.cloud`, and nobody got HTTPS. Since then the
gateway no longer guesses through DNS. Caddy serves both names (`<name>.<host>`, plus the bare host
name for the default instance), whichever name DNS points at the VPS gets a certificate, and the
list is written to the status file so Naota can try those names.

**How it detects busy ports.** It reads `/proc/net/tcp` and `/proc/net/tcp6` looking for a socket
in listen state (`0A`) on port 80 (`0050`) or 443 (`01BB`). It also tries `nc` against 127.0.0.1,
for Docker setups that rely only on iptables rules.

**Several instances on a VPS with no Traefik.** The first instance's gateway takes 80/443 and the
later gateways stay idle, so the later instances go through the shared proxy
`docker-compose.proxy.yml`. See `DEPLOY.md`.

## Several instances on one Hostinger VPS

In Docker Manager, deploy the compose again as a new stack and give it three new values:

- Stack 1: `DOMAIN_NAME` = `shop.srv1234567.hstgr.cloud`, `NAOTA_NAME` empty, `NAOTA_HOST_PORT`
  empty.
- Stack 2: `DOMAIN_NAME` = `home.srv1234567.hstgr.cloud`, `NAOTA_NAME` = `naota-home`,
  `NAOTA_HOST_PORT` = `7778`.

All three values must be different from one stack to the next. A repeated `NAOTA_NAME` makes
Docker say the container name is in use. A repeated `NAOTA_HOST_PORT` makes it say the port is
taken. A repeated `DOMAIN_NAME` leaves two instances fighting over one link. Hostinger already has
wildcard DNS for `*.hstgr.cloud`, so any subdomain resolves immediately.

Every stack gets its own volumes, which keeps state, brain, admin account and the Claude sign-in
token apart. Sign in to Claude once per instance, from that stack's App terminal.
