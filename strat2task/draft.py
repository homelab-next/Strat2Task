"""s2t draft: ask a model to finish above or below a record, and keep its answer only when every check passes.

The one thing written is a suggestions file in a folder the person names, outside the strategy folder. Nothing is added
to the chain: s2t suggest does that, and nothing counts until a person accepts it. The prompt holds document lines and
records; the endpoint is this machine unless the person names another, is told before anything is sent, and a remote
one is refused where roles.toml says forbid_remote_models.
"""

import re
import tomllib
from pathlib import Path

from . import brief as briefs
from . import checks, llm, sources, suggest
from .model import Refused

_FENCE = re.compile(r"```(?:toml)?[ \t]*\n(.*?)```", re.DOTALL)
_SHOWN = 30                     # problems told back in one retry


def author(model):
    """model:<name> as a record can hold it."""
    return "model:" + (re.sub(r"[^A-Za-z0-9._/-]+", "-", model).strip("-./_") or "unnamed")[:100]


def _read(content):
    """(the file's text, its data or None, why it is none)."""
    found = _FENCE.search(content)
    text = found[1] if found else content
    if len(text.encode("utf-8", "replace")) > checks.MAX_FILE:
        return "", None, f"not taken: over {checks.MAX_FILE} bytes of TOML"
    try:
        return text, tomllib.loads(text), None
    except (ValueError, RecursionError) as error:
        return text, None, f"not TOML ({str(error)[:120]})"


def _ask(endpoint, asked, who):
    """The file's data once it has no problem; Refused after two retries, with what was wrong."""
    messages = [{"role": "system", "content": briefs.rules(asked, who)},
                {"role": "user", "content": f"{briefs.context(asked)}\n\nDOCUMENT LINES\n{briefs.line_text(asked)}"}]
    wrong = []
    for _ in range(llm.RETRIES + 1):
        try:
            content = llm.chat(endpoint, messages)
        except llm.ModelError as error:
            raise Refused(f"the model gave no answer, and nothing is written: {error}") from None
        text, data, why = _read(content)
        wrong, data = ([why], None) if data is None else briefs.problems(asked, data, who)
        if not wrong:
            return data
        messages = [*messages[:2], {"role": "assistant", "content": text[:20_000]},
                    {"role": "user", "content": "The checks refused this answer:\n- " + "\n- ".join(wrong[:_SHOWN])
                     + "\nAnswer with the whole corrected TOML file and nothing else. A statement you cannot quote is "
                       'basis = "inferred" with no at, where the rules allow it.'}]
    error = Refused(f"refused after {llm.RETRIES + 1} answers, and nothing is written: " + "; ".join(wrong[:5]))
    error.lines = wrong[:_SHOWN]
    raise error


def run(asked, base_url, model, out, token_env=None, timeout=600, pack_forbids_remote=False, say=None):
    """Draft what a brief asks for into out/; the path written. out: a folder outside the strategy folder."""
    endpoint = llm.endpoint(base_url, model, token_env, timeout)
    local = llm.loopback(endpoint.base_url)
    if not local and asked.chain.roles["forbid_remote_models"]:
        raise Refused("roles.toml says forbid_remote_models, and --base-url is not this machine: nothing is sent")
    if not local and pack_forbids_remote:
        raise Refused("a private folder is named and its pack does not say forbid_remote_models = false, and the "
                      "endpoint is not this machine: nothing is sent")
    out = Path(out)
    where, folder = out.resolve(), Path(asked.folder).resolve()
    if out.is_symlink() or where == folder or folder in where.parents:
        raise Refused("--out is a folder outside the strategy folder, and not a link: a draft is not part of the chain")
    path = out / asked.name
    if path.exists() or path.is_symlink():
        raise Refused(f"{path.name} exists in --out; it is not overwritten")
    (say or print)(f"sending {len(asked.lines)} document lines of {', '.join(asked.documents) or 'no document'} and the records "
        f"to {endpoint.base_url} ({'this machine' if local else 'REMOTE: they leave this machine'}), model {model!r}",
        flush=True)
    data = _ask(endpoint, asked, author(model))
    out.mkdir(parents=True, exist_ok=True)
    sources.write_text(path, suggest.render(data))
    return path
