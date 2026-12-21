"""The compact GitHub REST client that GitHub-in-chat runs on (spec github-trong-chat-spec).

Why it is built into Naota's server instead of sitting behind an MCP connector: section 4.1 of the
spec wants every exchange with GitHub to happen in our own code, so the status icons and every step
that follows a push react to GitHub's real answers and never to what a model says it did. It is
also part of the core (5.1), meaning no Store pack and no outside MCP.

How it behaves:
- Synchronous and small, using only the standard library and httpx (already a dependency). Callers
  put it on a worker thread.
- `NAOTA_GITHUB_API` or the `base` argument picks the API root, which lets tests aim it at a local
  fake instead of api.github.com.
- No log line and no exception ever contains the token. Failures report the HTTP status together
  with GitHub's `message`, the two things a person needs to fix a token or a permission.
- It imports neither FastAPI nor main, so it can be tested on its own."""

import os
from collections.abc import Callable, Iterator
from typing import Any

import httpx

DEFAULT_BASE = 'https://api.github.com'
TIMEOUT = 20.0
# Repositories come 100 per page. Someone driving GitHub by hand rarely needs more than three pages;
# past 300 repos the search box reaches the rest, since the list is sorted by most recent push.
MAX_REPO_PAGES = 3

_PER_PAGE = 100
_API_VERSION = '2022-11-28'
_DEFAULT_ACCEPT = 'application/vnd.github+json'
# REST has no endpoint that takes a PR out of draft, so this one step goes through GraphQL.
_READY_MUTATION = (
    'mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id}) '
    '{ clientMutationId } }'
)

JsonObject = dict[str, Any]


class GitHubError(Exception):
    """A failed GitHub call. Fine to show to a user: it holds the status and GitHub's message only,
    never the token."""

    def __init__(self, status: int, message: str):
        super().__init__(f'GitHub {status}: {message}' if status else message)
        self.status = status
        self.message = message


def api_base() -> str:
    return (os.environ.get('NAOTA_GITHUB_API') or DEFAULT_BASE).rstrip('/')


def _first_error_detail(errors: Any):
    """The text of the first entry in GitHub's `errors` list, or None when there is none."""
    if not isinstance(errors, list) or not errors:
        return None
    head = errors[0]
    return head.get('message') if isinstance(head, dict) else str(head)


def _error_text(response: httpx.Response) -> str:
    """Explain a failed call the way GitHub did: its `message`, with the first `errors` entry."""
    try:
        body = response.json()
        message = str(body.get('message') or '')
        detail = _first_error_detail(body.get('errors'))
    except Exception:
        return (response.text or '')[:200]
    if not detail:
        return message
    if not message:
        return str(detail)
    return f'{message} ({detail})'


def _as_list(body: Any) -> list | None:
    if isinstance(body, list):
        return body
    return None


def _check_run_rows(body: Any) -> list:
    return (body or {}).get('check_runs') or []


def _method_shortcut(method: str):
    """Make the `get`, `post`, `put` or `patch` method that forwards to `request`."""

    def call(self, path: str, **options):
        return self.request(method, path, **options)

    call.__name__ = method.lower()
    return call


class GitHub:
    """A token plus a base URL. Creating one costs nothing, so use a new one per operation."""

    def __init__(self, token: str, base: str | None = None, timeout: float = TIMEOUT):
        self.token = (token or '').strip()
        self.base = (base or api_base()).rstrip('/')
        self.timeout = timeout

    # ---- HTTP plumbing

    def _headers(self, accept: str | None = None) -> dict[str, str]:
        headers = {
            'Accept': accept or _DEFAULT_ACCEPT,
            'X-GitHub-Api-Version': _API_VERSION,
            'User-Agent': 'naota',
        }
        if self.token:
            headers['Authorization'] = f'Bearer {self.token}'
        return headers

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json: Any = None,
        accept: str | None = None,
        raw: bool = False,
    ):
        url = path if path.startswith('http') else f'{self.base}{path}'
        headers = self._headers(accept)
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                response = client.request(method, url, params=params, json=json, headers=headers)
        except httpx.HTTPError as exc:
            raise GitHubError(0, f'cannot reach GitHub ({type(exc).__name__})') from None
        status = response.status_code
        if status >= 400:
            raise GitHubError(status, _error_text(response) or response.reason_phrase)
        if raw:
            return response
        if status == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            return response.text

    get = _method_shortcut('GET')
    post = _method_shortcut('POST')
    put = _method_shortcut('PUT')
    patch = _method_shortcut('PATCH')

    def _pages(
        self,
        path: str,
        limit: int,
        extract: Callable[[Any], list | None] = _as_list,
        extra: dict | None = None,
    ) -> Iterator[list]:
        """Walk the pages of `path` in order. A short page ends the walk, and so does `extract`
        returning None."""
        page = 0
        while page < limit:
            page += 1
            params = {'per_page': _PER_PAGE, 'page': page, **(extra or {})}
            rows = extract(self.get(path, params=params))
            if rows is None:
                break
            yield rows
            if len(rows) < _PER_PAGE:
                break

    def _collect(self, path: str, limit: int, **options) -> list:
        collected: list = []
        for rows in self._pages(path, limit, **options):
            collected += rows
        return collected

    @staticmethod
    def _pull_path(full_name: str, number: int, suffix: str = '') -> str:
        return f'/repos/{full_name}/pulls/{int(number)}{suffix}'

    # ---- account and repositories

    def user(self) -> JsonObject:
        """Who owns the token. Classic tokens also come with their scopes, when GitHub sends them."""
        response = self.request('GET', '/user', raw=True)
        profile = response.json()
        scope_header = response.headers.get('x-oauth-scopes')
        scopes = None
        if scope_header is not None:
            scopes = [s.strip() for s in scope_header.split(',') if s.strip()]
        profile['_scopes'] = scopes
        return profile

    def repos(self) -> list[JsonObject]:
        filters = {'sort': 'pushed', 'affiliation': 'owner,collaborator,organization_member'}
        return self._collect('/user/repos', MAX_REPO_PAGES, extra=filters)

    def repo(self, full_name: str) -> JsonObject:
        return self.get(f'/repos/{full_name}')

    # ---- pull requests

    def find_pull(self, full_name: str, head_branch: str) -> JsonObject | None:
        owner = full_name.partition('/')[0]
        params = {'head': f'{owner}:{head_branch}', 'state': 'all', 'per_page': 10}
        for candidate in _as_list(self.get(f'/repos/{full_name}/pulls', params=params)) or []:
            if (candidate.get('head') or {}).get('ref') == head_branch:
                return candidate
        return None

    def create_pull(
        self,
        full_name: str,
        head: str,
        base: str,
        title: str,
        body: str,
        draft: bool = False,
    ) -> JsonObject:
        payload = {'head': head, 'base': base, 'title': title, 'body': body, 'draft': draft}
        return self.post(f'/repos/{full_name}/pulls', json=payload)

    def pull(self, full_name: str, number: int) -> JsonObject:
        return self.get(self._pull_path(full_name, number))

    def mark_ready(self, full_name: str, pull_node_id: str) -> None:
        """Move a draft PR to ready for review (GraphQL only, see _READY_MUTATION)."""
        variables = {'id': pull_node_id}
        self.post('/graphql', json={'query': _READY_MUTATION, 'variables': variables})

    def merge_pull(self, full_name: str, number: int, sha: str, method: str) -> JsonObject:
        path = self._pull_path(full_name, number, '/merge')
        return self.put(path, json={'sha': sha, 'merge_method': method})

    def update_branch(self, full_name: str, number: int, expected_head: str) -> None:
        """Merge the base branch into the PR branch, for protection rules that demand it be
        up to date."""
        path = self._pull_path(full_name, number, '/update-branch')
        self.put(path, json={'expected_head_sha': expected_head})

    def comment(self, full_name: str, number: int, body: str) -> None:
        self.post(f'/repos/{full_name}/issues/{int(number)}/comments', json={'body': body})

    # ---- checks, statuses, branches, Actions jobs

    def check_runs(self, full_name: str, sha: str) -> list[JsonObject]:
        path = f'/repos/{full_name}/commits/{sha}/check-runs'
        return self._collect(path, 3, extract=_check_run_rows)

    def statuses(self, full_name: str, sha: str) -> list[JsonObject]:
        summary = self.get(f'/repos/{full_name}/commits/{sha}/status') or {}
        return list(summary.get('statuses') or [])

    def required_checks(self, full_name: str, branch: str) -> list[str] | None:
        """Names of the checks a branch requires. None when the token cannot read branch
        protection."""
        try:
            protection = self.get(
                f'/repos/{full_name}/branches/{branch}/protection/required_status_checks'
            )
        except GitHubError as exc:
            # A 404 is "no protection", so nothing is required. A 403 or anything else: unknown.
            if exc.status == 404:
                return []
            return None
        protection = protection or {}
        required = list(protection.get('contexts') or [])
        for check in protection.get('checks') or []:
            context = check.get('context') if isinstance(check, dict) else None
            if context and context not in required:
                required.append(context)
        return required

    def branches(self, full_name: str) -> list[str]:
        """Branch names in the order GitHub lists them, fetched page by page, 1000 at most."""
        rows = self._collect(f'/repos/{full_name}/branches', 10)
        return [str(row.get('name')) for row in rows if isinstance(row, dict) and row.get('name')]

    def branch_sha(self, full_name: str, branch: str) -> str:
        """SHA of the newest commit on a branch, "" if there is no such branch."""
        try:
            details = self.get(f'/repos/{full_name}/branches/{branch}') or {}
        except GitHubError as exc:
            if exc.status == 404:
                return ''
            raise
        return str((details.get('commit') or {}).get('sha') or '')

    def job_log(self, full_name: str, job_id: int, strict: bool = False) -> str:
        """An Actions job's log as plain text, "" if GitHub has none.

        `strict` re-raises the GitHubError instead, so the caller can separate a token that lacks
        Actions access (403) from a job that never ran (404/410)."""
        path = f'/repos/{full_name}/actions/jobs/{int(job_id)}/logs'
        try:
            response = self.request('GET', path, raw=True)
        except GitHubError:
            if not strict:
                return ''
            raise
        return response.text or ''

    def rerun_job(self, full_name: str, job_id: int) -> None:
        self.post(f'/repos/{full_name}/actions/jobs/{int(job_id)}/rerun')
