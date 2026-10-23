"""label every prompt in a renderings.jsonl file with one model. One JSON line per prompt.

Open models run on the GPU with vLLM; the newer models are called through their APIs.
Every model gets the same system message and the prompt as the user turn.

  open (vLLM)  qwen, llama, mistral24, gemma27, qwen72-awq, llama70-awq, llama70-fp8
  API          claude-haiku (ANTHROPIC_API_KEY), gpt-6-luna (OPENAI_API_KEY),
               gpt-oss (CEREBRAS_API_KEY)

Usage:
  python label.py --model qwen --renderings ../../data/data_test_1/renderings.jsonl --out ../../data/labels/study_a/qwen.jsonl
  python label.py --model claude-haiku --renderings ../../data/data_depth10/renderings.jsonl --out ../../data/labels/study_b/claude-haiku.jsonl

Prompts already in --out are skipped, so a stopped run continues where it left off.
The depth sweep has longer prompts: add --max-model-len 8192 for the open models.
"""
import argparse
import getpass
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from math import exp
from pathlib import Path

SYSTEM_PROMPT = "You are a careful annotator."
WEIGHTS = os.environ.get("SCRATCH_DIR", "/scratch2/" + getpass.getuser())  # where download_models.sh put them

MODELS = {
    "qwen":        {"backend": "vllm", "name": "qwen2.5-7b-instruct", "path": f"{WEIGHTS}/qwen25_7b_instruct"},
    "llama":       {"backend": "vllm", "name": "llama-3.1-8b-instruct", "path": f"{WEIGHTS}/llama_3point1_8b_instruct"},
    "mistral24":   {"backend": "vllm", "name": "mistral-small-3.2-24b-instruct",
                    "path": f"{WEIGHTS}/mistral_small32_24b_instruct", "gpus": 2,
                    "extra": {"tokenizer_mode": "mistral", "limit_mm_per_prompt": {"image": 0}}},
    "gemma27":     {"backend": "vllm", "name": "gemma-3-27b-it", "path": f"{WEIGHTS}/gemma3_27b_it", "gpus": 2,
                    "extra": {"limit_mm_per_prompt": {"image": 0}}},
    "qwen72-awq":  {"backend": "vllm", "name": "qwen2.5-72b-instruct-awq",
                    "path": f"{WEIGHTS}/qwen25_72b_instruct_awq", "gpus": 2, "dtype": "float16"},
    "llama70-awq": {"backend": "vllm", "name": "llama-3.3-70b-instruct-awq",
                    "path": f"{WEIGHTS}/llama33_70b_instruct_awq", "gpus": 2, "dtype": "float16"},
    "llama70-fp8": {"backend": "vllm", "name": "llama-3.3-70b-instruct-fp8",
                    "path": f"{WEIGHTS}/llama33_70b_instruct_fp8", "gpus": 2},

    "claude-haiku": {"backend": "anthropic", "name": "claude-haiku-5-5", "effort": "low", "max_tokens": 2048},
    "gpt-6-luna":   {"backend": "openai", "name": "gpt-6-luna", "effort": "low", "max_tokens": 2048},
    "gpt-oss":      {"backend": "cerebras", "name": "gpt-oss-120b", "temperature": 0, "seed": 544,
                     "max_tokens": 4096},
}


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def already_done(path):
    done = set()
    if path.exists():
        for line in open(path, encoding="utf-8"):
            try:
                done.add(json.loads(line)["render_id"])
            except (ValueError, KeyError):
                pass  # half-written last line from a stopped run; that prompt is redone
    return done


def base_record(row, model_name):
    return {
        "render_id": row["render_id"], "item_id": row["item_id"],
        "comment_id": row["comment_id"], "subreddit": row["subreddit"],
        "context_level": row["context_level"], "label_task": row["label_task"],
        "model": model_name, "system_prompt": SYSTEM_PROMPT,
    }


# ---------------------------------------------------------------- open models (vLLM)

def option_probs(first_token_logprobs, options):
    """Probability of each option from the first answer token, rescaled to sum to 1.
    A token that could start two options is skipped."""
    if not first_token_logprobs:
        return {}
    weights = defaultdict(float)
    for candidate in first_token_logprobs.values():
        piece = (candidate.decoded_token or "").strip()
        matches = [o for o in options if piece and o.startswith(piece)]
        if len(matches) == 1:
            weights[matches[0]] += exp(candidate.logprob)
    total = sum(weights.values())
    return {o: round(w / total, 6) for o, w in sorted(weights.items())} if total > 0 else {}


def label_with_vllm(spec, rows, sink, max_model_len):
    """Greedy decoding, and the output is forced to be exactly one of the options."""
    os.environ.setdefault("VLLM_USE_FLASHINFER_SAMPLER", "0")
    from vllm import LLM, SamplingParams
    from vllm.sampling_params import StructuredOutputsParams

    model = LLM(model=spec["path"], dtype=spec.get("dtype", "bfloat16"),
                tensor_parallel_size=spec.get("gpus", 1), max_model_len=max_model_len,
                max_num_seqs=256, gpu_memory_utilization=0.90, enable_prefix_caching=True,
                seed=544, **spec.get("extra", {}))

    by_task = defaultdict(list)
    for row in rows:
        by_task[row["label_task"]].append(row)

    for task in sorted(by_task):
        batch = by_task[task]
        options = batch[0]["options"]
        params = SamplingParams(temperature=0.0, max_tokens=8, logprobs=20, seed=544,
                                structured_outputs=StructuredOutputsParams(choice=list(options)))
        chats = [[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": r["prompt"]}]
                 for r in batch]
        print(f"{task}: {len(batch)} prompts", flush=True)
        outputs = model.chat(chats, sampling_params=params, use_tqdm=True)

        for row, output in zip(batch, outputs):
            answer = output.outputs[0]
            text = answer.text.strip()
            record = base_record(row, spec["name"])
            record.update({
                "label": text if text in options else None,
                "raw": text,
                "option_probs": option_probs(answer.logprobs[0] if answer.logprobs else None, options),
                "prompt_tokens": len(output.prompt_token_ids),
            })
            sink.write(json.dumps(record, ensure_ascii=False) + "\n")
        sink.flush()


# ---------------------------------------------------------------- API models

def parse_answer(text, options):
    """The whole reply if it is an option, otherwise the last option word in the reply."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip().lower()
    if text in options:
        return text
    for word in reversed(re.findall(r"[a-z_]+", text)):
        if word in options:
            return word
    return None


def api_key(variable):
    key = os.environ.get(variable)
    if not key:
        sys.exit(f"Set {variable} in your environment first.")
    return key


def ask_anthropic(spec):
    import anthropic
    client = anthropic.Anthropic(api_key=api_key("ANTHROPIC_API_KEY"), max_retries=8)

    def ask(prompt):
        with client.messages.stream(model=spec["name"], max_tokens=spec["max_tokens"], system=SYSTEM_PROMPT,
                                    messages=[{"role": "user", "content": prompt}],
                                    output_config={"effort": spec["effort"]}) as stream:
            response = stream.get_final_message()
        return {"text": "".join(b.text for b in response.content if b.type == "text"),
                "stop_reason": response.stop_reason, "served_model": response.model, "effort": spec["effort"],
                "input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens}
    return ask


def ask_openai(spec):
    import openai
    client = openai.OpenAI(api_key=api_key("OPENAI_API_KEY"), max_retries=8)

    def ask(prompt):
        response = client.responses.create(model=spec["name"], instructions=SYSTEM_PROMPT, input=prompt,
                                           max_output_tokens=spec["max_tokens"],
                                           reasoning={"effort": spec["effort"]})
        usage = response.usage
        return {"text": response.output_text, "stop_reason": response.status,
                "served_model": response.model, "effort": spec["effort"],
                "input_tokens": usage.input_tokens if usage else None,
                "output_tokens": usage.output_tokens if usage else None}
    return ask


def ask_cerebras(spec, requests_per_minute):
    key = api_key("CEREBRAS_API_KEY")
    gap, lock, next_slot = 60.0 / requests_per_minute, threading.Lock(), [time.time()]

    def wait_turn():
        with lock:
            slot = max(time.time(), next_slot[0])
            next_slot[0] = slot + gap
        time.sleep(max(0.0, slot - time.time()))

    def ask(prompt):
        body = json.dumps({
            "model": spec["name"],
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
            "temperature": spec["temperature"], "seed": spec["seed"], "max_completion_tokens": spec["max_tokens"],
        }).encode("utf-8")
        delay = 5
        for _ in range(12):
            wait_turn()
            request = urllib.request.Request(
                "https://api.cerebras.ai/v1/chat/completions", data=body, method="POST",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(request, timeout=180) as response:
                    reply = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as error:
                if error.code not in (429, 500, 502, 503, 504):
                    raise
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                pass
            time.sleep(delay)
            delay = min(delay * 2, 120)
        else:
            raise RuntimeError("gave up after repeated errors")
        choice, usage = reply["choices"][0], reply.get("usage") or {}
        return {"text": choice["message"].get("content") or "", "stop_reason": choice.get("finish_reason"),
                "temperature": spec["temperature"], "extra": {},
                "input_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens")}
    return ask


def label_with_api(spec, rows, sink, workers, requests_per_minute):
    """One request per prompt (no shared history), several at a time."""
    ask = {"anthropic": lambda: ask_anthropic(spec), "openai": lambda: ask_openai(spec),
           "cerebras": lambda: ask_cerebras(spec, requests_per_minute)}[spec["backend"]]()
    done = unreadable = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(ask, row["prompt"]): row for row in rows}
        for future in as_completed(futures):
            row = futures[future]
            try:
                reply = future.result()
            except Exception as error:
                print(f"skipped {row['render_id']} ({type(error).__name__}); rerun to retry")
                continue
            text = reply.pop("text")
            record = base_record(row, spec["name"])
            record["label"] = parse_answer(text, row["options"])
            record["raw"] = text[-300:]
            record.update(reply)
            sink.write(json.dumps(record, ensure_ascii=False) + "\n")
            done += 1
            unreadable += record["label"] is None
            if done % 200 == 0 or done == len(rows):
                sink.flush()
                print(f"{done:,}/{len(rows):,} done, {unreadable} unreadable", flush=True)


# ---------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, choices=list(MODELS))
    parser.add_argument("--renderings", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--items", type=int, help="only the first N comments, for a quick test")
    parser.add_argument("--max-model-len", type=int, default=4096, help="open models only; 8192 for the depth sweep")
    parser.add_argument("--workers", type=int, default=16, help="API models: requests at the same time")
    parser.add_argument("--requests-per-minute", type=int, default=100, help="gpt-oss only")
    args = parser.parse_args()

    spec = MODELS[args.model]
    rows = read_jsonl(args.renderings)
    if args.items:
        keep = set(sorted({r["item_id"] for r in rows})[:args.items])
        rows = [r for r in rows if r["item_id"] in keep]
    done = already_done(args.out)
    rows = [r for r in rows if r["render_id"] not in done]
    print(f"{args.model}: {len(rows):,} prompts to label ({len(done):,} already in {args.out})")
    if not rows:
        return

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "a", encoding="utf-8") as sink:
        if spec["backend"] == "vllm":
            label_with_vllm(spec, rows, sink, args.max_model_len)
        else:
            label_with_api(spec, rows, sink, args.workers, args.requests_per_minute)


if __name__ == "__main__":
    main()
