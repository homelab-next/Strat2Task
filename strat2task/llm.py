"""The one way a model is called: one POST to an OpenAI-compatible <base>/chat/completions. Only s2t draft calls it.

The default address is this machine. No proxy is taken from the environment and no redirect is followed, so the prompt
goes to the given address only. A bearer token, when one is wanted, is read from the environment variable --token-env
names; it is sent in the Authorization header and nowhere else, and is taken out of whatever the endpoint says.

The calling is HUNT's.
"""

import http.client
import ipaddress
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from .model import Refused

DEFAULT_BASE_URL = "http://127.0.0.1:11434/v1"
ANSWER_CAP = 4_000_000     # bytes read of one answer
RETRIES = 2


class ModelError(Exception):
    """The endpoint gave no usable answer. The message holds no token."""


@dataclass(frozen=True)
class Endpoint:
    base_url: str
    model: str
    timeout: float = 600
    token: str | None = field(default=None, repr=False)

    def hide(self, text):
        return text.replace(self.token, "[token]") if self.token else text


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def loopback(url):
    """Whether an address is this machine by its own words: "localhost" or a loopback number. No name is looked up."""
    try:
        host = urllib.parse.urlsplit(url).hostname or ""
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def endpoint(base_url, model, token_env=None, timeout=600):
    """The Endpoint a person names. No message repeats the address or the variable: either may hold a secret."""
    try:
        parts = urllib.parse.urlsplit(base_url)
        plain = base_url.isprintable() and " " not in base_url and parts.scheme in ("http", "https") \
            and parts.hostname and parts.username is None and parts.password is None and not parts.query \
            and not parts.fragment
    except ValueError:
        plain = False
    if not plain:
        raise Refused("--base-url: an http or https address up to and including /v1, with no user, password or query")
    if not 0 < len(model) <= 100 or not model.isprintable():
        raise Refused("--model: a printable name of at most 100 characters")
    token = None
    if token_env is not None:
        token = os.environ.get(token_env, "").strip()
        if not re.fullmatch(r"[\x21-\x7e]+", token):
            raise Refused("the environment variable --token-env names does not hold a token")
    return Endpoint(base_url.rstrip("/"), model, timeout, token)


def chat(endpoint, messages):
    """The answer's text."""
    body = {"model": endpoint.model, "messages": messages, "temperature": 0.2, "stream": False}
    headers = {"Content-Type": "application/json"}
    if endpoint.token:
        headers["Authorization"] = f"Bearer {endpoint.token}"
    try:
        request = urllib.request.Request(endpoint.base_url + "/chat/completions",
                                         data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
        with opener.open(request, timeout=endpoint.timeout) as response:
            data = response.read(ANSWER_CAP + 1)
    except urllib.error.HTTPError as error:
        error.close()
        raise ModelError(endpoint.hide(f"the endpoint answered {error.code} {error.reason}")) from None
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise ModelError(f"no answer: {endpoint.hide(str(error))[:300]}") from None
    if len(data) > ANSWER_CAP:
        raise ModelError("the answer is too large")
    try:
        content = json.loads(data)["choices"][0]["message"].get("content") or ""
        if not isinstance(content, str):
            raise TypeError
        return endpoint.hide(content)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
        raise ModelError("the answer is not a chat completion") from None
