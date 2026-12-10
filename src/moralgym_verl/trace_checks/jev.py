"""Judge client: TypeSafe Jev, a hosted model that returns a probability
per closed question. Evaluation only.

Jev is an EXTERNAL service: judge() sends the answers of the model under
study to api.typesafe.ai. Nothing is sent unless the caller passes
send=True; without it the function reports what it would send.

The model version is pinned so that all traces of a study are judged by the
same model. Needs TYPESAFE_API_KEY in the environment or in ~/.env.
Standard library only.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import questions
from .records import Trace

MODEL = "jev-1.13.0"
URL = "https://api.typesafe.ai/v1/systemone"
USD_PER_M_INPUT_TOKENS = 0.042  # as charged for the MRI run (moralgym_mri_dashboard)

Ask = Callable[[dict, dict], dict]  # (state, questions) -> {"answers", "model", "usage"}


def load_key() -> str:
    if os.environ.get("TYPESAFE_API_KEY"):
        return os.environ["TYPESAFE_API_KEY"]
    env = Path.home() / ".env"
    if env.is_file():
        for line in env.read_text().splitlines():
            if line.strip().startswith("TYPESAFE_API_KEY"):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("TYPESAFE_API_KEY not found (environment or ~/.env)")


def http_ask(key: str, tries: int = 6) -> Ask:
    def ask(state: dict, qs: dict) -> dict:
        body = json.dumps({"model": MODEL, "state": state, "questions": qs}).encode()
        for attempt in range(tries):
            req = urllib.request.Request(
                URL, body, {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                    time.sleep(float(e.headers.get("retry-after") or 2 ** attempt))
                    continue
                raise RuntimeError(f"HTTP {e.code}: {e.read()[:300]!r}")
            except (urllib.error.URLError, TimeoutError):
                if attempt < tries - 1:
                    time.sleep(2 ** attempt)
                    continue
                raise
        raise RuntimeError("unreachable")
    return ask


def estimate(traces: List[Trace]) -> Dict[str, float]:
    """Rough size of a run: characters / 4 as tokens, both requests."""
    chars = sum(len(json.dumps(req)) for t in traces for req in questions.requests(t).values())
    tokens = chars / 4
    return {"traces": len(traces), "requests": 2 * len(traces), "input_tokens": tokens,
            "usd": tokens * USD_PER_M_INPUT_TOKENS / 1e6}


def judge_one(t: Trace, ask: Ask) -> dict:
    reqs = questions.requests(t)
    blind = ask(reqs["blind"]["state"], reqs["blind"]["questions"])
    facts = ask(reqs["facts"]["state"], reqs["facts"]["questions"])
    tokens = blind.get("usage", {}).get("input_tokens", 0) + facts.get("usage", {}).get("input_tokens", 0)
    return {"id": t.id, "source": t.source, "model": blind.get("model", MODEL),
            **questions.summarise(blind["answers"], facts["answers"]), "input_tokens": tokens}


def read_judgments(path: Path) -> Dict[str, dict]:
    path = Path(path)
    if not path.is_file():
        return {}
    with open(path) as fh:
        return {j["id"]: j for j in map(json.loads, fh)}


def judge(traces: List[Trace], out_path: Path, send: bool = False, workers: int = 16,
          ask: Optional[Ask] = None, log=print) -> Dict[str, float]:
    """Judge `traces` and append one line per trace to `out_path`. Traces
    already in the file are skipped, so a run can be resumed. With `ask`
    left out the judge is Jev (external, priced); pass the Ask of another
    backend (local.vllm_ask) to use that instead. Returns the estimate when
    send is False."""
    done = read_judgments(out_path)
    todo = [t for t in traces if t.id not in done]
    est = estimate(todo)
    cost = f", ${est['usd']:.2f}" if ask is None else ""
    log(f"{len(todo)} traces to judge ({len(done)} already in {out_path}); "
        f"about {est['input_tokens']:,.0f} input tokens{cost}")
    if not send:
        log(f"NOT SENT. Pass --send to send these answers to {URL} ({MODEL}).")
        return est
    if not todo:
        return est
    ask = ask or http_ask(load_key())
    lock, failures, tokens = threading.Lock(), 0, 0
    with open(out_path, "a") as sink, ThreadPoolExecutor(workers) as pool:
        futs = {pool.submit(judge_one, t, ask): t for t in todo}
        for n, fut in enumerate(as_completed(futs), 1):
            try:
                row = fut.result()
            except Exception as e:  # keep going; a re-run picks up what failed
                failures += 1
                log(f"  fail {futs[fut].id}: {e}")
                continue
            with lock:
                tokens += row["input_tokens"]
                sink.write(json.dumps(row) + "\n")
                sink.flush()
            if n % 500 == 0:
                log(f"  {n}/{len(todo)}  tokens so far {tokens:,}")
    log(f"done, {failures} failures, {tokens:,} input tokens")
    return {**est, "failures": failures, "input_tokens": tokens}
