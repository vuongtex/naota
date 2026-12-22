# Debian packages in the Docker image, and the source offer

The NAOTA Docker image is built on `python:3.12-slim` (Debian) and adds these Debian packages:
ca-certificates, curl, git, ripgrep, ffmpeg, tini, plus the libraries and fonts that
`playwright install-deps chromium` asks for. NAOTA runs them as separate programs and does not
change them.

- The licence and copyright of every package is in the image at `/usr/share/doc/<package>/copyright`.
  The full GPL and LGPL texts are in `/usr/share/common-licenses/`.
- Some of them are under the GNU GPL or LGPL, notably git (GPL-2.0) and FFmpeg, which Debian builds
  with GPL components (GPL-2.0-or-later as built).
- The exact package list and versions of each image are written at build time to
  `/usr/share/doc/naota-debian-packages.txt` inside that image.

**Source offer.** The complete corresponding source code of every GPL or LGPL package in a NAOTA
image is available from https://snapshot.debian.org for the versions listed in that file. For at
least three years after NAOTA last distributes an image, NAOTA will also supply that source on
request, for no more than the cost of performing the distribution: open an issue at
https://github.com/vuongtex/naota/issues and name the image tag.
