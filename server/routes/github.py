"""The /github web addresses on FastAPI.

The answers come from github_routes.GitHubRoutes, which lists what each address takes and gives.
Here a request becomes plain text fields plus who sent it, for the security log. Two addresses
belong to installing git and answer from git_setup. The endpoint names and their order are pinned
by tests/python/route_table.json.
"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

import client_address
import config
import git_setup
import github_repos
from github_routes import GitHubRoutes

_SESSION = '/github/session/{sid}'
ADDRESSES = (
    ('GET', '/github/status', 'gh_status'),
    ('GET', '/github/git', 'gh_git'),
    ('POST', '/github/git/install', 'gh_git_install'),
    ('POST', '/github/connect', 'gh_connect'),
    ('POST', '/github/oauth/start', 'gh_oauth_start'),
    ('POST', '/github/oauth/poll', 'gh_oauth_poll'),
    ('POST', '/github/oauth/cancel', 'gh_oauth_cancel'),
    ('POST', '/github/disconnect', 'gh_disconnect'),
    ('GET', '/github/repos', 'gh_repos'),
    ('GET', '/github/local', 'gh_local'),
    ('POST', '/github/local/remove', 'gh_local_remove'),
    ('GET', '/github/local/checks', 'gh_checks'),
    ('POST', '/github/local/checks', 'gh_checks_set'),
    ('POST', '/github/local/automerge', 'gh_automerge'),
    ('POST', '/github/local/review', 'gh_review_setting'),
    ('GET', '/github/reviewers', 'gh_reviewers'),
    ('GET', '/github/local/metrics', 'gh_metrics'),
    ('GET', '/github/icons', 'gh_icons'),
    ('POST', _SESSION + '/merge', 'gh_merge'),
    ('POST', _SESSION + '/push', 'gh_push'),
    ('POST', _SESSION + '/review', 'gh_review_now'),
    ('POST', _SESSION + '/review/fix', 'gh_review_fix'),
    ('POST', _SESSION + '/review/skip', 'gh_review_skip'),
    ('POST', _SESSION + '/next', 'gh_next'),
    ('GET', _SESSION, 'gh_session'),
    ('POST', _SESSION + '/repos', 'gh_session_repos'),
    ('GET', '/github/branches', 'gh_branches'),
    ('POST', _SESSION + '/base', 'gh_session_base'),
    ('POST', _SESSION + '/detach', 'gh_session_detach'),
)
_GIT = {'gh_git': git_setup.state, 'gh_git_install': git_setup.start}


def _sender(request: Request) -> dict:
    key = str(getattr(request.state, 'api_token_id', '') or '')
    owner = '' if key else str((config.read_settings().get('auth') or {}).get('username') or '')
    return {'ip': client_address.real_ip(request), 'device': client_address.user_agent(request),
             'actor': f'api token {key}' if key else owner, 'source': ''}


async def _answer(request: Request):
    fields = {key: str(value) for key, value in request.query_params.items()}
    if request.method == 'POST':
        fields.update({key: value for key, value in (await request.form()).items() if isinstance(value, str)})
    path = request.scope['path']
    status, body = await GitHubRoutes(github_repos.hub()).handle(request.method, path, fields, _sender(request))
    return JSONResponse(body, status_code=status)


def _git_answer(job):
    async def answer():
        return {'ok': True, **await run_in_threadpool(job)}
    return answer


def register(app) -> APIRouter:
    router = APIRouter()
    for method, path, name in ADDRESSES:
        router.add_api_route(path, _git_answer(_GIT[name]) if name in _GIT else _answer, methods=[method], name=name)
    app.include_router(router)
    return router
