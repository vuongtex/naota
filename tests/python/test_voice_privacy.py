"""Access log lines must never carry the words a user sent to the speech endpoint.

The voice filter trims the query string off /tts requests. Every other route, and the
status code at the end of the line, has to reach the log exactly as uvicorn wrote it.
"""

from _paths import SERVER  # noqa: F401
import logging
import unittest
import voice_privacy

CLIENT_IP = '127.0.0.1'
ACCESS_LOGGER = 'uvicorn.access'

# Requested URL -> the only path the logged line may show for it.
LOGGED_PATH_FOR = {
    '/tts?text=private+words&voice=vi': '/tts',
    '/tts?text=secret%20words': '/tts',
    '/health': '/health',
    '/tts/voices': '/tts/voices',
}


def access_record(url):
    """A log record shaped like uvicorn's own line for a GET that returned 200."""
    args = (CLIENT_IP, 'GET', url, '1.1', 200)
    fmt = '%s - "%s %s HTTP/%s" %d'
    return logging.LogRecord(ACCESS_LOGGER, logging.INFO, '', 1, fmt, args, None)


class VoicePrivacyFilterTest(unittest.TestCase):
    def test_installing_twice_leaves_a_single_filter(self):
        for _attempt in range(2):
            voice_privacy.install()
        installed = logging.getLogger(ACCESS_LOGGER).filters
        voice_filters = [f for f in installed if isinstance(f, voice_privacy.VoiceAccessFilter)]
        self.assertEqual(len(voice_filters), 1)

    def test_query_is_cut_but_line_and_status_survive(self):
        for url, logged_path in LOGGED_PATH_FOR.items():
            record = access_record(url)
            # A falsy return would drop the whole line; the filter must only rewrite it.
            voice_filter = voice_privacy.VoiceAccessFilter()
            self.assertTrue(voice_filter.filter(record))
            wanted = f'{CLIENT_IP} - "GET {logged_path} HTTP/1.1" 200'
            self.assertEqual(record.getMessage(), wanted)


if __name__ == '__main__':
    unittest.main()
