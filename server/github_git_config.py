"""Which settings of a downloaded repository may stand beside the GitHub token.

Only what is known to be harmless passes. A setting that starts a program but can be overridden from outside is
let through as well: GitRunner overrides it. Everything else is refused by name, unknown settings included.
"""
import os

from github_common import ERROR_CHARS

PATH_CHARS = 4096     # the longest path Linux knows


def _words(text):
    return frozenset(text.split())


# Sections where no setting reaches the commands that carry the token: they are data, or read by other commands only,
# or belong to another tool, or GitRunner overrides what they could start (see _FIXED and _neutral there).
_FREE = _words("""
    user author committer branch pull advice color rerere init gc maintenance commit tag status stash log format pretty
    column grep blame i18n index pack feature checkout clean clone worktree repack rebase revert sequence interactive
    notes receive fsck am apply mailinfo mailmap trailer diff merge gpg credential credentialcache credentialstore pager
    alias help safe protocol submodule hook mergetool difftool gui guitool gitk gitg gitweb instaweb man web browser
    sendemail imap svn svn-remote git-p4 gitflow git-town gh gk hub github gitlab gitbutler gitkraken sourcetree magit
    forge lazygit vscode bugtraq tgit jj annex delta difftastic commitizen ghq absorb spice graphite""")
_FREE_BUT = {("gc", "recentobjectshook")}        # a list of programs, and a list cannot be emptied from outside
_NAMES = {
    "core": _words("""
        repositoryformatversion filemode bare logallrefupdates symlinks ignorecase precomposeunicode autocrlf eol safecrlf
        abbrev excludesfile attributesfile compression loosecompression bigfilethreshold packedgitlimit
        packedgitwindowsize packedrefstimeout filesreflocktimeout deltabasecachelimit quotepath longpaths protecthfs
        protectntfs whitespace untrackedcache splitindex preloadindex fscache multipackindex commitgraph
        sharedrepository trustctime checkstat checkroundtripencoding commentchar commentstring warnambiguousrefs
        sparsecheckout sparsecheckoutcone fsync fsyncmethod fsyncobjectfiles createobject maxtreedepth disambiguate
        hidedotfiles notesref hookspath fsmonitor fsmonitorhookversion askpass editor pager"""),
    "http": _words("""
        postbuffer lowspeedlimit lowspeedtime maxrequests minsessions version useragent noepsv keepaliveidle
        keepaliveinterval keepalivecount"""),
    "lfs": _words("""
        repositoryformatversion access locksverify concurrenttransfers fetchinclude fetchexclude fetchrecentrefsdays
        fetchrecentcommitsdays allowincompletepush skipdownloaderrors activitytimeout dialtimeout tlstimeout keepalive
        batch locksenforced"""),
    "fetch": _words("""
        all fsckobjects unpacklimit prune prunetags output negotiationalgorithm showforcedupdates parallel
        writecommitgraph recursesubmodules"""),
    "push": _words("""
        default autosetupremote followtags gpgsign pushoption recursesubmodules useforceifincludes negotiate
        usebitmaps"""),
    "transfer": _words("fsckobjects unpacklimit hiderefs credentialsinurl advertisesid"),
    "extensions": _words("""
        partialclone worktreeconfig objectformat compatobjectformat refstorage noop preciousobjects relativeworktrees
        submodulepathconfig"""),
    "filter": _words("clean smudge process required"),
}
_REMOTE = _words("url fetch tagopt prune prunetags skipdefaultupdate skipfetchall followremotehead gh-resolved")
_REMOTE_OF = {"origin": _REMOTE | {"promisor", "partialclonefilter"}}    # a second promisor would be asked for files too
_REMOTE_ELSE = _REMOTE | {"pushurl", "push", "mirror"}


def split_config(text):
    """`git config --list -z` as (key, value) pairs; section and name are lower case already."""
    rows = []
    for item in text.split("\0"):
        if item:
            key, _nl, value = item.partition("\n")
            rows.append((key, value))
    return rows


def split_key(key):
    """(section, subsection, name). The subsection is None when there is none, which is not the same as an empty one."""
    section, _dot, rest = key.partition(".")
    sub, dot, name = rest.rpartition(".")
    return section.lower(), sub if dot else None, name.lower()


def harmless(key, value):
    section, sub, name = split_key(key)
    if sub == "":                                # [filter ""]: nobody needs it, and git runs it like any other
        return False
    if section == "remote":
        return name == "pushdefault" if sub is None else name in _REMOTE_OF.get(sub, _REMOTE_ELSE)
    if key.lower() == "extensions.partialclone":
        return value == "origin"
    if section == "submodule" and name == "update":
        return not value.lstrip().startswith("!")
    if section in _NAMES:
        return name in _NAMES[section]
    return section in _FREE and (section, name) not in _FREE_BUT


def config_bytes(path):
    """The file as it is. Names that are not UTF-8 are refused: an override could not spell them like git does."""
    if not os.path.isfile(path):                 # a pipe would hang us
        raise OSError(path)
    with open(path, "rb") as handle:
        data = handle.read()
    try:
        data.decode("utf-8")
    except ValueError as exc:
        raise OSError(f"{path}: {exc}"[:ERROR_CHARS]) from exc
    return data


def _pointer(path, opening=b""):
    """The folder a one line file of git names, read as git does: only line ends go, a blank at the end is part of it."""
    with open(path, "rb") as handle:
        data = handle.read(PATH_CHARS + 1)
    line = data.rstrip(b"\r\n")
    if len(data) > PATH_CHARS or not line.startswith(opening) or any(c in line for c in b"\0\r\n"):
        raise OSError("not a git folder")
    try:
        return os.fsdecode(line[len(opening):])
    except ValueError as exc:
        raise OSError("not a git folder") from exc


def git_dirs(folder):
    """(own git folder, shared git folder) of a clone or one of its worktrees, without running git.

    GitRunner hands exactly these two to git, so git cannot settle on others by itself.
    """
    dot = os.path.join(folder, ".git")
    own = os.path.realpath(dot if os.path.isdir(dot) else os.path.join(folder, _pointer(dot, b"gitdir: ")))
    link = os.path.join(own, "commondir")
    if not os.path.lexists(link):
        return own, own
    shared = os.path.realpath(os.path.join(own, _pointer(link)))
    if os.path.normcase(os.path.dirname(own)) != os.path.normcase(os.path.join(shared, "worktrees")):
        raise OSError("not a worktree of that folder")
    return own, shared
