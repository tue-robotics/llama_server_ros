"""
Whether the model server is up and has loaded its model, and what it serves: from the server's own endpoints /health,
/v1/models and /props.
"""

import time

import requests


class ServerState(object):
    """What a model server said about itself"""

    def __init__(self, ready, status, models=(), context=None, modalities=None):
        """
        :param ready: True when it answers requests
        :param status: one line on its state, e.g. "ok" or "loading the model" or "no connection: ..."
        :param models: the model names it serves (its alias)
        :param context: tokens of context per request (per slot)
        :param modalities: dict of what it takes besides text, e.g. {"vision": True}
        """
        self.ready = ready
        self.status = status
        self.models = list(models)
        self.context = context
        self.modalities = modalities or {}

    def describe(self):
        """
        One line for a log.

        Example: "ready: models local, context 16384 tokens per request, vision yes"
        """
        if not self.ready:
            return "not ready: {}".format(self.status)
        return "ready: models {}, context {} tokens per request, vision {}".format(
            ", ".join(self.models) or "?", self.context or "?", "yes" if self.modalities.get("vision") else "no"
        )


class ModelServer(object):
    """
    A model server at an address, to ask how it is: up, loading its model, or ready with which model.

    Example:
        server = ModelServer("http://localhost:8080")
        server.state().describe()          # "ready: models local, context 16384 tokens per request, vision yes"
        server.wait_until_ready(120)       # after a start, while the model loads
    """

    def __init__(self, url, timeout=3.0, session=None):
        """
        :param url: its address without /v1, e.g. http://localhost:8080
        :param timeout: seconds per request
        :param session: requests.Session (tests give a fake); default requests
        """
        self.url = url.rstrip("/")
        self._timeout = timeout
        self._http = session or requests

    def state(self):
        """
        Ask the server once how it is, from /health, /v1/models and /props.

        :return: ServerState
        """
        try:
            health = self._get("/health")
        except requests.RequestException as e:
            return ServerState(False, "no connection: {}".format(e))
        if health.status_code == 503:
            return ServerState(False, "loading the model")
        if health.status_code != 200:
            return ServerState(False, "HTTP {} on /health".format(health.status_code))

        models, context, modalities = [], None, {}
        try:
            models = [m["id"] for m in self._get("/v1/models").json().get("data", [])]
            props = self._get("/props").json()
            context = (props.get("default_generation_settings") or {}).get("n_ctx")
            modalities = props.get("modalities") or {}
        except (requests.RequestException, ValueError, KeyError, TypeError):
            pass  # /health is what counts; the details are for the log
        return ServerState(True, "ok", models, context, modalities)

    def wait_until_ready(self, seconds, interval=1.0):
        """
        Ask until the server answers requests, e.g. while it loads its model after a start.

        :param seconds: how long to wait at most
        :param interval: seconds between tries
        :return: the last ServerState; ready is False when the time ran out
        """
        end = time.time() + seconds
        while True:
            state = self.state()
            if state.ready or time.time() >= end:
                return state
            time.sleep(interval)

    def _get(self, path):
        return self._http.get(self.url + path, timeout=self._timeout)
