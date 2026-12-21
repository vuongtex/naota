"""Cut the query string off /tts requests before uvicorn writes them to its access log.

The words to read aloud are sent in that query string, so left alone every sentence the
assistant speaks would land in the server log as plain text.
"""

import logging

_ACCESS_LOGGER_NAME = 'uvicorn.access'
_SPOKEN_ROUTE = '/tts'
# An access record from uvicorn holds five positional values, in this order:
# client address, method, path with query, HTTP version, status code.
_ACCESS_ARG_COUNT = 5
_PATH_SLOT = 2


def _is_spoken_route(path: object) -> bool:
    return isinstance(path, str) and path.split('?', 1)[0] == _SPOKEN_ROUTE


class VoiceAccessFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        values = record.args
        shaped_like_access = isinstance(values, tuple) and len(values) == _ACCESS_ARG_COUNT
        if shaped_like_access and _is_spoken_route(values[_PATH_SLOT]):
            scrubbed = list(values)
            scrubbed[_PATH_SLOT] = _SPOKEN_ROUTE
            record.args = tuple(scrubbed)
        # Never drop the line: only the path inside it is rewritten.
        return True


def install() -> None:
    access_log = logging.getLogger(_ACCESS_LOGGER_NAME)
    if any(isinstance(existing, VoiceAccessFilter) for existing in access_log.filters):
        return
    access_log.addFilter(VoiceAccessFilter())
