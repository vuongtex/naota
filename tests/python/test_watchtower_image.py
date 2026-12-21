"""Every compose file must ship a Watchtower build that today's Docker Engine still accepts.

Run: python tests/run.py watchtower_image

Why this exists: on fresh installs the "Cập nhật ngay" (update now) button stopped working. The
`naota-watchtower` container on a Hostinger VPS kept printing

    client version 1.25 is too old. Minimum supported API version is 1.40

because the old `containrrr/watchtower` image only speaks Docker API 1.25 and is no longer
maintained. It restarted forever, `watchtower:8080` never answered, and the button was dead on
every new server. The `nicholas-fedor/watchtower` fork picks a supported API version by itself.
"""

from _paths import ROOT  # noqa: E402,F401  - puts server/ on sys.path (see tests/python/_paths.py)
import sys

import yaml

COMPOSE_FILES = ('docker-compose.yml', 'docker-compose.hostinger.yml')
MAINTAINED_FORK = 'ghcr.io/nicholas-fedor/watchtower'

failed_labels = []


def report(label, passed):
    print(f'{"PASS" if passed else "FAIL"}: {label}')
    if not passed:
        failed_labels.append(label)


def watchtower_service(compose_name):
    """Return (image, environment) of the `watchtower` service in one compose file."""
    text = (ROOT / compose_name).read_text(encoding='utf-8')
    service = yaml.safe_load(text)['services']['watchtower']
    return str(service['image']), service.get('environment') or {}


def enabled_endpoints(environment):
    """The HTTP API endpoints Watchtower turns on; the variable takes commas or spaces."""
    raw = str(environment.get('WATCHTOWER_HTTP_API_ENDPOINTS', ''))
    return raw.replace(',', ' ').split()


def rules_for(image, environment):
    """(label suffix, passed) for each rule one compose file has to satisfy, in report order."""
    return [
        (
            'not the archived containrrr/watchtower (stuck on Docker API 1.25)',
            'containrrr' not in image,
        ),
        ('uses the maintained fork', image.startswith(MAINTAINED_FORK)),
        # `:latest` would pull v2, which drops the old HTTP API settings and kills the button.
        ('pinned to major 1, not floating on latest', image.endswith(':1')),
        # server/main.py calls POST http://watchtower:8080/v1/update with a Bearer token.
        ('the HTTP API update endpoint is enabled', 'update' in enabled_endpoints(environment)),
        ('the HTTP API has a token', bool(environment.get('WATCHTOWER_HTTP_API_TOKEN'))),
        # Pinning DOCKER_API_VERSION just postpones the break until Docker raises its floor.
        ('DOCKER_API_VERSION is not hard-pinned', 'DOCKER_API_VERSION' not in environment),
    ]


for compose_name in COMPOSE_FILES:
    image, environment = watchtower_service(compose_name)
    for position, (suffix, passed) in enumerate(rules_for(image, environment)):
        prefix = 'CANARY ' if position == 0 else ''
        report(f'{prefix}{compose_name}: {suffix}', passed)

if failed_labels:
    print('\nFAILED:', ', '.join(failed_labels))
    sys.exit(1)
print('\nOK - test_watchtower_image: tất cả pass')
