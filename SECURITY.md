# Reporting security problems in NAOTA

NAOTA gives an AI brain full control of the machine it runs on. A security hole here can hurt a real business, so we take every report seriously. Thank you for helping.

## How to report

**Do not put security problems in a public issue.** Send them privately:

1. Use **[Security → Report a vulnerability](https://github.com/vuongtex/naota/security/advisories/new)** on this repository. The report is visible only to you and the maintainers.
2. If that page does not open for you, create an ordinary issue that says nothing more than "I have a security report, please give me a private contact". Leave out every detail. The maintainer will answer with a private way to reach them.

A good report tells us:

- which version you run (see **Settings → Updates**, or the `VERSION` file);
- how NAOTA is deployed: Docker, a VPS, or a local machine;
- the steps that reproduce the problem;
- what an attacker could achieve with it.

## After you report

- You hear back within a few days.
- The fix ships as a new release once it is ready. NAOTA installs updates from its Updates page, so users get fixes quickly.
- If you want, we thank you by name in the changelog.

## Which versions get fixes

Security fixes go into the newest release only. Before reporting, please confirm the problem still happens on the current `main`.

## Things that are meant to work this way

Some powers are deliberate and documented:

- the CLI brains can run shell commands on the host;
- user plugins run real Python inside the server. Once a plugin's manifest enables it, it loads by default. Setting `NAOTA_ENABLE_USER_PLUGINS=false` turns every user plugin off;
- a connection set to **Full access** can act on real accounts.

What we do want to hear about is any way around the safeguards that fence those powers in: login, protection against CSRF and DNS rebinding, the plugin gate, and the permission levels on connections.
