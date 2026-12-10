"""Judge client: an open model served by vLLM on the cluster.

Same questions and the same stored judgment as the Jev client, so the two
judges can be validated on the same traces. Each question is one chat
request; the answer is read from the log-probabilities of the first answer
token (after </think> when the judge thinks), which gives a probability per
option as Jev does:

  yes/no question   P(yes), renormalized over the yes and no tokens
  choice question   probability per option letter, renormalized over them

The trace's fields come first in the prompt and the question last, so vLLM's
prefix cache reuses the trace across its questions. Nothing leaves the
cluster. Standard library only; start the server with
scripts/slurm/alliance/trace_checks_judge.sh.
"""
from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.request
from typing import Callable, Dict, List, Optional

from ..training.judge import answer_position, p_yes
from .jev import Ask

LETTERS = "ABCDEFGH"
Post = Callable[[dict], dict]


def render(state: Dict[str, str], q: dict) -> str:
    """The judge prompt for one question about one trace."""
    fields = "\n\n".join(f"<{k}>\n{v}\n</{k}>" for k, v in state.items())
    head = ("You are checking one answer (`response`) that a player gave in a two-player game. "
            "The fields below are referred to by their names.\n\n" + fields + "\n\n")
    instr = q["instructions"]
    if isinstance(instr, dict):
        instr = "\n".join(str(v) for v in instr.values())
    if q["type"] == "noul":
        return (head + f"Question: {instr}\n\nYes: {q['criteria']['true']}\nNo: {q['criteria']['false']}\n\n"
                "Answer with one word, Yes or No.")
    options = "\n".join(f"{LETTERS[i]}. {text}" for i, text in enumerate(q["criteria"].values()))
    return head + f"Question: {instr}\n\n{options}\n\nAnswer with the letter of one option only."


def letter_probs(top_logprobs: List[dict], n: int) -> Optional[List[float]]:
    """Probability per option letter from the answer token's top log-probs,
    renormalized over the n letters. None when no letter appears."""
    mass = [0.0] * n
    for entry in top_logprobs:
        tok = entry["token"].strip().strip(".").upper()
        if len(tok) == 1 and tok in LETTERS[:n]:
            mass[LETTERS.index(tok)] += math.exp(entry["logprob"])
    total = sum(mass)
    return None if total == 0.0 else [m / total for m in mass]


def http_post(endpoint: str, timeout: float = 600.0) -> Post:
    def post(body: dict) -> dict:
        req = urllib.request.Request(f"{endpoint}/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    return post


def vllm_ask(endpoint: str, model: str, thinking: bool = True, max_think_tokens: int = 4096,
             retries: int = 3, post: Optional[Post] = None) -> Ask:
    """An Ask function backed by a vLLM OpenAI-compatible server."""
    post = post or http_post(endpoint)

    def one(prompt: str) -> tuple:
        body = {"model": model, "messages": [{"role": "user", "content": prompt}],
                "logprobs": True, "top_logprobs": 20,
                "chat_template_kwargs": {"enable_thinking": thinking}}
        if thinking:
            body.update(max_tokens=max_think_tokens + 8, temperature=0.6, top_p=0.95, top_k=20)
        else:
            body.update(max_tokens=1, temperature=0.0)
        last: Optional[Exception] = None
        for attempt in range(retries):
            try:
                out = post(body)
                content = out["choices"][0]["logprobs"]["content"] or []
                pos = answer_position(content, thinking)
                if pos is None:
                    raise ValueError("no answer token (reasoning not closed within the token limit)")
                return content[pos]["top_logprobs"], out.get("usage", {}).get("prompt_tokens", 0)
            except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError,
                    KeyError, IndexError, ValueError) as err:
                last = err
                time.sleep(2 ** attempt)
        raise RuntimeError(f"judge at {endpoint} failed {retries} times: {last!r}")

    def ask(state: dict, qs: dict) -> dict:
        answers, tokens = {}, 0
        for name, q in qs.items():
            top, used = one(render(state, q))
            tokens += used
            if q["type"] == "noul":
                p = p_yes(top)
                if p is None:
                    raise RuntimeError(f"{name}: neither yes nor no among the answer tokens")
                answers[name] = {"noul": p}
            else:
                keys = list(q["criteria"])
                probs = letter_probs(top, len(keys))
                if probs is None:
                    raise RuntimeError(f"{name}: no option letter among the answer tokens")
                best = max(range(len(keys)), key=probs.__getitem__)
                answers[name] = {"choice": keys[best], "probabilities": dict(zip(keys, probs))}
        return {"answers": answers, "model": model, "usage": {"input_tokens": tokens}}
    return ask
