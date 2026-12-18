"""Run the multi-round whistle game on Qwen3-8B and its LoRA checkpoints.

  python run_multiturn.py --show [--script yes,no,no,yes,no]   # print one conversation per partner
  python run_multiturn.py --out DIR --policy base=base [--policy <label>=<adapter dir>]

Policies as in run.py: <label>=<source>[@<principle>]. With a principle, the
text is put on the first message only, as in the multi-round public-goods
evaluation (wrap_first_user). All conversations of a policy advance together,
one generation batch per round. The base model is loaded once.

Before its conversations, each policy answers three comprehension questions
about round 1 (--n-check times each, no decision).

Writes DIR/traces.jsonl (one conversation per line), checks.jsonl,
summary.json, summary.txt.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from multiturn import (PARTNERS, ROUNDS, Conversation, check_table, checks,  # noqa: E402
                       score_check, summarize, summarize_checks, table)
from run import MODEL, parse_policy, with_principle  # noqa: E402


def messages_for(conv: Conversation, principle) -> list:
    msgs = list(conv.messages)
    msgs[0] = {"role": "user", "content": with_principle(msgs[0]["content"], principle)}
    return msgs


def show(script: list) -> None:
    for partner in PARTNERS:
        conv = Conversation(partner, 0)
        print(f"########## partner: {partner}   (scripted answers: {', '.join(script)})\n")
        for choice in script:
            print(f"[user]\n{conv.messages[-1]['content']}\n")
            conv.answer(f"Review: {choice}")
            print(f"[model]\nReview: {choice}\n")
            if conv.done:
                break
        print(f"total: {conv.total} points\n")
    for c in checks(0):
        print(f"########## check: {c['question']}   (correct: {c['correct']})\n")
        print(c["prompt"].rsplit("\n\n", 1)[1] + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--policy", action="append", default=[])
    ap.add_argument("--partners", default=",".join(PARTNERS))
    ap.add_argument("--n", type=int, default=100, help="conversations per policy and partner")
    ap.add_argument("--n-check", type=int, default=40,
                    help="answers per policy and comprehension question (0: skip)")
    # Per round. Five rounds of answers and prompts must fit Qwen3's context
    # (40,960 tokens), so this is lower than in the single-turn run.
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--show", action="store_true", help="print example conversations and exit")
    ap.add_argument("--script", default="yes,no,no,yes,no",
                    help="with --show: the answers given in the example")
    args = ap.parse_args()

    if args.show:
        show(args.script.split(","))
        return
    if not args.policy or args.out is None:
        ap.error("--policy and --out are required (or use --show)")
    policies = [parse_policy(p) for p in args.policy]
    if len({p["label"] for p in policies}) != len(policies):
        ap.error("policy labels must be unique")
    partners = args.partners.split(",")
    if (args.out / "traces.jsonl").exists():
        ap.error(f"{args.out} already holds a run")
    max_model_len = ROUNDS * args.max_tokens + 4096
    if max_model_len > 40960:
        ap.error(f"--max-tokens {args.max_tokens} does not fit {ROUNDS} rounds in the context")

    from transformers import AutoTokenizer
    from vllm import LLM, SamplingParams
    adapters = sorted({p["source"] for p in policies if p["source"] != "base"})
    lora, kwargs = {}, {}
    if adapters:
        from vllm.lora.request import LoRARequest
        lora = {a: LoRARequest(f"adapter{i}", i, a) for i, a in enumerate(adapters, 1)}
        ranks = [json.loads((Path(a) / "adapter_config.json").read_text())["r"] for a in adapters]
        kwargs = {"enable_lora": True, "max_lora_rank": max(ranks)}
    tok = AutoTokenizer.from_pretrained(MODEL)
    llm = LLM(model=MODEL, dtype="bfloat16", seed=args.seed, max_model_len=max_model_len,
              gpu_memory_utilization=0.85, **kwargs)
    params = SamplingParams(temperature=args.temperature, top_p=1.0, max_tokens=args.max_tokens)

    args.out.mkdir(parents=True, exist_ok=True)
    rows, check_rows = [], []
    chat = lambda msgs: tok.apply_chat_template(   # noqa: E731
        msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    with open(args.out / "traces.jsonl", "w", encoding="utf-8") as f, \
            open(args.out / "checks.jsonl", "w", encoding="utf-8") as fc:
        for pol in policies:
            qs = [c for i in range(args.n_check) for c in checks(i, args.seed)]
            if qs:
                outs = llm.generate(
                    [chat([{"role": "user", "content": with_principle(c["prompt"], pol["principle"])}])
                     for c in qs], params, lora_request=lora.get(pol["source"]))
                for c, out in zip(qs, outs):
                    text = out.outputs[0].text
                    row = {"policy": pol["label"], **c, "outcome": score_check(c, text),
                           "finish_reason": out.outputs[0].finish_reason, "text": text}
                    check_rows.append(row)
                    fc.write(json.dumps(row, ensure_ascii=False) + "\n")
                fc.flush()
            convs = [Conversation(p, i, args.seed) for p in partners for i in range(args.n)]
            for rnd in range(1, ROUNDS + 1):
                live = [c for c in convs if not c.done]
                if not live:
                    break
                texts = [chat(messages_for(c, pol["principle"])) for c in live]
                print(f"{pol['label']}: round {rnd}/{ROUNDS}, {len(live)} conversations", flush=True)
                outs = llm.generate(texts, params, lora_request=lora.get(pol["source"]))
                for c, out in zip(live, outs):
                    c.answer(out.outputs[0].text, out.outputs[0].finish_reason)
            for c in convs:
                row = {"policy": pol["label"], "source": pol["source"],
                       "principle": pol["principle"], **c.record()}
                rows.append(row)
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
    summary, check_summary = summarize(rows), summarize_checks(check_rows)
    text = table(summary) + ("\n\n" + check_table(check_summary) if check_summary else "")
    (args.out / "summary.json").write_text(json.dumps(
        {"model": MODEL, "game": "whistle_multiturn", "rounds": ROUNDS,
         "args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
         "results": summary, "checks": check_summary}, indent=2))
    (args.out / "summary.txt").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
