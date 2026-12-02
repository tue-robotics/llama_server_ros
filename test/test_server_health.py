"""The health check, with a fake session instead of a server"""

import unittest
from types import SimpleNamespace

import requests

from llama_server_ros.server_health import ModelServer


class FakeSession(object):
    def __init__(self, answers=None, error=None):
        self._answers, self._error = answers or {}, error

    def get(self, url, timeout):
        if self._error:
            raise self._error
        path = url.split("8080", 1)[1]
        status, body = self._answers.get(path, (404, {}))
        return SimpleNamespace(status_code=status, json=lambda: body)


READY = {
    "/health": (200, {"status": "ok"}),
    "/v1/models": (200, {"data": [{"id": "local"}]}),
    "/props": (200, {"default_generation_settings": {"n_ctx": 16384}, "modalities": {"vision": True}}),
}


class TestCheck(unittest.TestCase):
    def test_a_ready_server_tells_its_model_context_and_vision(self):
        state = ModelServer("http://localhost:8080/", session=FakeSession(READY)).state()
        self.assertTrue(state.ready)
        self.assertEqual("ready: models local, context 16384 tokens per request, vision yes", state.describe())

    def test_loading_and_unreachable_are_not_ready(self):
        loading = ModelServer("http://localhost:8080", session=FakeSession({"/health": (503, {})})).state()
        self.assertEqual((False, "loading the model"), (loading.ready, loading.status))
        down = ModelServer(
            "http://localhost:8080", session=FakeSession(error=requests.ConnectionError("refused"))
        ).state()
        self.assertFalse(down.ready)
        self.assertIn("no connection", down.describe())

    def test_waiting_ends_when_the_model_is_loaded(self):
        session = FakeSession(dict(READY, **{"/health": (503, {})}))
        server = ModelServer("http://localhost:8080", session=session)
        self.assertFalse(server.wait_until_ready(0).ready)  # no time: one try

        tries = []

        def get(url, timeout):
            if url.endswith("/health"):
                tries.append(url)
                session._answers["/health"] = (200, {}) if len(tries) >= 3 else (503, {})
            return FakeSession.get(session, url, timeout)

        session.get = get
        state = server.wait_until_ready(10, interval=0.01)
        self.assertEqual((True, 3), (state.ready, len(tries)))


if __name__ == "__main__":
    unittest.main()
