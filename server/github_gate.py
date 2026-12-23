"""The door to the local checks: run commands in a worktree without any key of the server."""
import github_app
from github_checks import Checker


def run_checks(tree, commands) -> list:
    checker = Checker(None, github_app.pick, github_app.HostApp.yaml_load, github_app.HostApp.clean_env)
    return checker.run(str(tree), commands)
