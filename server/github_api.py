"""Talking to the GitHub API. Every call hands back GitHub's own JSON."""
import itertools
from urllib.parse import quote, urljoin, urlsplit

import httpx

from github_common import NAME_CHARS, GitHubError, valid_repo

PAGE = 100          # the most GitHub gives per page
HOPS = 5            # redirects followed, the most RFC 2068 asks a client to follow
CONNECT_S = 10      # a lost handshake is sent again after 1, 3 and 7 s: three may get lost
ANSWER_S = 20       # GitHub gives up on a request after 10 s, and the way back may take as long as the way there


def _origin(url):
    parts = urlsplit(url)
    return parts.scheme, parts.hostname, parts.port or {"https": 443, "http": 80}.get(parts.scheme)


def _reason(response):
    try:
        body = response.json()
    except ValueError:
        return " ".join(response.text.split())[:NAME_CHARS] or f"HTTP {response.status_code}"
    if not isinstance(body, dict):
        return f"HTTP {response.status_code}"
    text = str(body.get("message") or f"HTTP {response.status_code}")
    errors = body.get("errors")
    first = errors[0] if isinstance(errors, list) and errors else None
    if isinstance(first, dict):
        first = first.get("message") or " ".join(str(first[k]) for k in ("resource", "field", "code") if first.get(k))
    return f"{text}: {first}" if first else text


class GitHubApi:
    def __init__(self, token, pick, api_url="https://api.github.com", transport=None):
        self._token = token
        self._pick = pick
        self.base = api_url.rstrip("/")
        self._http = httpx.Client(transport=transport, timeout=httpx.Timeout(ANSWER_S, connect=CONNECT_S),
                                  follow_redirects=False)

    def close(self):
        self._http.close()

    def _clean(self, text, token):
        return text.replace(token, "***") if token else text

    def send(self, method, path, token, json=None, params=None, timeout=None, form=None):
        """One request, redirects followed by hand so that the token never leaves the API address."""
        url = path if "://" in path else self.base + path
        extra = {"timeout": timeout} if timeout else {}
        try:
            for _hop in range(HOPS + 1):
                headers = {"User-Agent": "Naota", "Accept": "application/json" if form else "application/vnd.github+json",
                           "X-GitHub-Api-Version": "2022-11-28"}
                home = _origin(url) == _origin(self.base)
                if token and home:
                    headers["Authorization"] = "Bearer " + token
                response = self._http.request(method, url, headers=headers, json=json, params=params, data=form, **extra)
                target = response.headers.get("location")
                if response.status_code not in (301, 302, 303, 307, 308) or not target:
                    break
                url = urljoin(url, target)
                if urlsplit(url).query or _origin(url) != _origin(self.base):
                    params = None
                if method != "GET" and _origin(url) != _origin(self.base):
                    raise GitHubError(response.status_code, "redirected away from GitHub")
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError, ValueError) as exc:
            raise GitHubError(0, self._pick("Không gọi được GitHub. Kiểm tra mạng rồi thử lại.",
                                            "Could not reach GitHub. Check the network and try again.")) from exc
        if response.status_code >= 400:
            raise GitHubError(response.status_code, self._clean(_reason(response), token))
        return response

    def call(self, method, path, json=None, params=None, timeout=None):
        token = self._token()
        if not token:
            raise GitHubError(401, self._pick("Chưa nối GitHub. Vào trang Kết nối dữ liệu để nối.",
                                              "GitHub is not connected. Connect it on the Data connections page."))
        return self.send(method, path, token, json=json, params=params, timeout=timeout)

    def request(self, method, path, json=None, params=None):
        """Any API address."""
        response = self.call(method, path, json=json, params=params)
        try:
            return response.json() if response.content else {}
        except ValueError:
            return {}

    def _repo(self, name, tail=""):
        if not valid_repo(name):
            raise GitHubError(422, self._pick("Tên kho không hợp lệ.", "Invalid repository name."))
        return f"/repos/{name}{tail}"

    def _pages(self, path, field=None, **params):
        rows, part = [], []
        for page in itertools.count(1):
            response = self.call("GET", path, params={**params, "per_page": PAGE, "page": page})
            try:
                body = response.json()
            except ValueError:
                raise GitHubError(response.status_code, "unexpected answer") from None
            before, part = part, body.get(field) if field and isinstance(body, dict) else body
            part = part if isinstance(part, list) else []
            if not part or part == before:       # a server that repeats itself would never end
                break
            rows += part
            if 'rel="next"' not in response.headers.get("link", "") and len(part) < PAGE:
                break
        return rows

    # repositories and branches
    def repo(self, name):
        return self.request("GET", self._repo(name))

    def repos(self):
        return self._pages("/user/repos", sort="pushed", direction="desc",
                           affiliation="owner,collaborator,organization_member")

    def branches(self, name):
        return [str(b.get("name") or "") for b in self._pages(self._repo(name, "/branches"))]

    def branch_head(self, name, branch):
        try:
            body = self.request("GET", self._repo(name, "/branches/" + quote(branch, safe="")))
        except GitHubError as exc:
            if exc.status == 404:
                return ""
            raise
        return str((body.get("commit") or {}).get("sha") or "")

    def required_checks(self, name, branch):
        """Names the branch insists on; [] when none; None when GitHub will not let us see."""
        found, hidden = set(), False
        try:
            body = self.request("GET", self._repo(name, f"/branches/{quote(branch, safe='')}"
                                                        "/protection/required_status_checks"))
            found.update(body.get("contexts") or [])
            found.update(c.get("context") for c in body.get("checks") or [] if isinstance(c, dict))
        except GitHubError as exc:
            if exc.status == 403:
                hidden = True
            elif exc.status != 404:
                raise
        try:                                 # rulesets are the newer way and readable by anyone who can read the repo
            rules = self.request("GET", self._repo(name, "/rules/branches/" + quote(branch, safe="")))
            for rule in rules if isinstance(rules, list) else []:
                if rule.get("type") == "required_status_checks":
                    listed = (rule.get("parameters") or {}).get("required_status_checks") or []
                    found.update(c.get("context") for c in listed)
        except GitHubError as exc:
            if exc.status not in (403, 404):
                raise
        found.discard(None)
        return sorted(found) if found or not hidden else None

    # checks of a commit
    def check_runs(self, name, sha):
        return self._pages(self._repo(name, f"/commits/{sha}/check-runs"), "check_runs", filter="latest")

    def statuses(self, name, sha):
        return self._pages(self._repo(name, f"/commits/{sha}/status"), "statuses")

    def rerun_job(self, name, job_id):
        return self.request("POST", self._repo(name, f"/actions/jobs/{int(job_id)}/rerun"))

    def job_log(self, name, job_id):
        return self.call("GET", self._repo(name, f"/actions/jobs/{int(job_id)}/logs")).text

    # pull requests
    def pull(self, name, number):
        return self.request("GET", self._repo(name, f"/pulls/{int(number)}"))

    def find_pull(self, name, branch):
        rows = self._pages(self._repo(name, "/pulls"), head=f"{name.split('/')[0]}:{branch}", state="all")
        rows = [r for r in rows if (r.get("head") or {}).get("ref", branch) == branch]
        return next((r for r in rows if r.get("state") == "open"), rows[0] if rows else None)

    def open_pull(self, name, title, body, head, base, draft=True):
        return self.request("POST", self._repo(name, "/pulls"),
                            json={"title": title, "body": body, "head": head, "base": base, "draft": draft})

    def comment(self, name, number, body):
        return self.request("POST", self._repo(name, f"/issues/{int(number)}/comments"), json={"body": body})

    def update_branch(self, name, number, head):
        return self.request("PUT", self._repo(name, f"/pulls/{int(number)}/update-branch"),
                            json={"expected_head_sha": head})

    def merge(self, name, number, sha, method):
        return self.request("PUT", self._repo(name, f"/pulls/{int(number)}/merge"),
                            json={"sha": sha, "merge_method": method})

    def mark_ready(self, node_id):
        """Only GraphQL can do this, and it reports failure with status 200."""
        root = self.base[:-3].rstrip("/") if self.base.endswith("/api/v3") else self.base    # Enterprise: /api/v3 beside /api/graphql
        query = ("mutation($id:ID!){markPullRequestReadyForReview(input:{pullRequestId:$id})"
                 "{pullRequest{id isDraft}}}")
        body = self.request("POST", root + "/graphql", json={"query": query, "variables": {"id": node_id}})
        errors = body.get("errors")
        if errors:
            first = errors[0] if isinstance(errors[0], dict) else {}
            raise GitHubError(403 if first.get("type") == "FORBIDDEN" else 422, str(first.get("message") or "GraphQL"))
        return body
