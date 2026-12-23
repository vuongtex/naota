"""Where the app keeps the owner's marks on finished jobs (Done, deleted from the archive).

`routes/team_share.py` opens the one store at startup. The Jobs tab of an assistant, the badge on
its card and the Jobs tab of a team all read their marks here, so the three always agree.
"""

import job_marks
import localefmt

_shelf: list = []


def open_in(state_dir, brain_key) -> None:
    """Use the store of this state folder from now on; `brain_key` names a brain one way."""
    _shelf[:] = [job_marks.JobMarks(state_dir, brain_key)]


def of_brain(brain) -> dict:
    """The marks of one brain, {job id: {state, at}}; none before a store is opened."""
    return _shelf[0].read(brain) if _shelf else {}


def answer(body) -> tuple:
    """(status, reply) of one `POST /jobs/marks` body, worded in the owner's language."""
    return _shelf[0].handle(body, localefmt.chu)
