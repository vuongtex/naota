"""Deploy contract: the Environment form only asks the installer for real decisions.

Run: python tests/run.py deploy_environment
"""

from _paths import ROOT  # puts server/ on sys.path as a side effect (see tests/python/_paths.py)
import re
import sys

import yaml


failures = []

HOSTINGER_COMPOSE = 'docker-compose.hostinger.yml'
VPS_COMPOSE = 'docker-compose.yml'

# Variables the image already sets; a compose file must not surface them again.
IMAGE_INTERNALS = {
    'BRAIN_PATH',
    'BRAINS_DIR',
    'CLAUDE_CWD',
    'NAOTA_DEPLOY_TARGET',
    'NAOTA_HOST',
    'NAOTA_PORT',
    'NAOTA_REQUIRE_LOGIN',
    'NAOTA_STATE_DIR',
    'OBSIDIAN_VAULT_PATH',
}
IMAGE_DEFAULTS = (
    'NAOTA_HOST=0.0.0.0',
    'NAOTA_PORT=7777',
    'NAOTA_STATE_DIR=/data/state',
    'BRAINS_DIR=/brains',
    'OBSIDIAN_VAULT_PATH=/data/vault',
    'CLAUDE_CWD=/app',
)
ADMIN_FIELDS = {'NAOTA_ADMIN_USER', 'NAOTA_ADMIN_PASSWORD'}

# Two knobs let one VPS host several Naota copies: NAOTA_NAME names the container and the
# Traefik router/service, NAOTA_HOST_PORT is the port on the host. The app itself never reads
# them, so they sit outside `environment`, but their `${...}` still makes Docker Manager draw an
# input box. That cost is accepted and kept low: only the machine knows which names and ports
# are free, so nothing can derive them. Both carry defaults, so a first install may leave them
# blank and behaves exactly as before.
MULTI_COPY_KNOBS = {'NAOTA_NAME', 'NAOTA_HOST_PORT'}
# The watchtower service added a third knob, NAOTA_AUTO_UPDATE, which lives in watchtower's
# environment rather than the app's. Unlike the token it is a real choice (restart on every
# release or wait for the button), the same kind of decision as the three main fields. Every
# input box has to justify itself.
AUTO_UPDATE_KNOB = {'NAOTA_AUTO_UPDATE'}
KNOB_DEFAULTS = (('NAOTA_NAME', 'naota'), ('NAOTA_HOST_PORT', '7777'))

DOC_FILES = ('docs/i18n/vi/README.md', 'DEPLOY.md', 'docs/16-cau-hinh-env.md')
HOSTINGER_DOC_FIELDS = ('DOMAIN_NAME', 'NAOTA_ADMIN_USER', 'NAOTA_ADMIN_PASSWORD')


def check(label, passed) -> None:
    print(('PASS' if passed else 'FAIL') + ': ' + label)
    if not passed:
        failures.append(label)


def run_checks(rows) -> None:
    for label, passed in rows:
        check(label, passed)


def repo_text(rel_path):
    return (ROOT / rel_path).read_text(encoding='utf-8')


def naota_service(compose_file):
    return yaml.safe_load(repo_text(compose_file))['services']['naota']


def env_keys(service):
    return set((service.get('environment') or {}).keys())


# --- Hostinger template ---
# A form field appears for each `${...}` reference, not for each environment key. The app does
# carry WATCHTOWER_TOKEN (it needs it to talk to Watchtower), but the value is written into the
# file, so Docker Manager offers no box for it.
hostinger = naota_service(HOSTINGER_COMPOSE)
hostinger_keys = env_keys(hostinger)
hostinger_yaml = repo_text(HOSTINGER_COMPOSE)
launch_line = ' '.join(hostinger.get('command') or [])
placeholders = set(re.findall(r'\$\{([A-Z0-9_]+)', hostinger_yaml))
allowed_placeholders = (hostinger_keys - {'WATCHTOWER_TOKEN'}) | MULTI_COPY_KNOBS | AUTO_UPDATE_KNOB
run_checks(
    [
        (
            'Hostinger shows only the three meaningful input fields',
            hostinger_keys == {'DOMAIN_NAME', 'WATCHTOWER_TOKEN'} | ADMIN_FIELDS,
        ),
        (
            'CANARY: the Watchtower token is fixed and no longer an input box',
            '${WATCHTOWER_TOKEN' not in hostinger_yaml,
        ),
        (
            'the Hostinger target variable is kept off the Environment form',
            'NAOTA_DEPLOY_TARGET=hostinger' in launch_line,
        ),
        ('Hostinger exposes no technical variable', not (hostinger_keys & IMAGE_INTERNALS)),
        (
            'Hostinger adds no COMPOSE_PROJECT_NAME field',
            '${COMPOSE_PROJECT_NAME' not in hostinger_yaml,
        ),
        (
            'Hostinger references only the three inputs, the two multi-copy knobs and the '
            'auto-update knob',
            placeholders == allowed_placeholders,
        ),
        (
            'NAOTA_AUTO_UPDATE defaults to OFF, so leaving it empty keeps the old behaviour '
            '(no surprise restarts)',
            '${NAOTA_AUTO_UPDATE:-false}' in hostinger_yaml,
        ),
    ]
)
run_checks(
    (
        f'{knob} has a default ({fallback}), so a first install left empty runs as before',
        f'${{{knob}:-{fallback}}}' in hostinger_yaml,
    )
    for knob, fallback in KNOB_DEFAULTS
)

# --- Plain VPS compose ---
# Here the block used to hold only WATCHTOWER_TOKEN, which meant compose users could not preset
# the admin and had to dig the setup code out of `docker compose logs naota`. The admin pair is
# installer input exactly like the Hostinger fields, so it belongs in this block too.
vps_keys = env_keys(naota_service(VPS_COMPOSE))
vps_yaml = repo_text(VPS_COMPOSE)
run_checks(
    [
        (
            'production VPS keeps the Watchtower token plus the two admin account fields',
            vps_keys == {'WATCHTOWER_TOKEN'} | ADMIN_FIELDS,
        ),
        (
            "production VPS still does not repeat the image's technical variables",
            not (vps_keys & IMAGE_INTERNALS),
        ),
        (
            'and the two admin fields come from the .env beside compose, defaulting to empty',
            '${NAOTA_ADMIN_USER:-}' in vps_yaml and '${NAOTA_ADMIN_PASSWORD:-}' in vps_yaml,
        ),
    ]
)

# --- Build compose and the Dockerfile ---
check(
    "the build compose does not repeat the Docker image's defaults",
    not naota_service('docker-compose.build.yml').get('environment'),
)
dockerfile_text = repo_text('Dockerfile')
run_checks(
    ('the Docker image still sets ' + line, line in dockerfile_text) for line in IMAGE_DEFAULTS
)

# --- Documentation ---
all_docs = '\n'.join(repo_text(rel_path) for rel_path in DOC_FILES)
check(
    'the docs spell out the three Hostinger fields',
    all(field in all_docs for field in HOSTINGER_DOC_FIELDS) and 'chỉ còn 3 trường' in all_docs,
)

if failures:
    print('\nFAILED:', ', '.join(failures))
    sys.exit(1)
print('\nOK - test_deploy_environment: all passed')
