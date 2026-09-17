#!/usr/bin/env python3
"""
Token-throughput benchmark for the helpdesk's inference backend (Ollama on MI300A).

Measures generation rate (tokens/s), prefill rate, and time-to-first-token by
calling the Ollama /api/generate endpoint directly, isolating inference from the
queue/retrieval layer. This characterises how efficiently the llama3.1:8b
inference (served by Ollama's ROCm backend) runs on the MI300A.

Run on ga008 with Ollama already serving on 127.0.0.1:11436.
"""

import json
import time
import statistics
import urllib.request

OLLAMA_URL = "http://127.0.0.1:11436/api/generate"
MODEL = "llama3.1:8b"

# Representative prompts that produce multi-sentence answers (generation-heavy).
PROMPTS = [
    "Explain how to submit a SLURM batch job, in about four sentences.",
    "Describe how to request a GPU partition on an HPC cluster, in detail.",
    "Explain how to load software modules and set up a Python environment.",
    "Describe common causes of out-of-memory errors on HPC jobs and how to avoid them.",
    "Explain how to transfer large datasets to a cluster using rsync, with examples.",
]

REPEATS = 3   # repeats per prompt for a stable average


def call_ollama(prompt):
    """Non-streaming call; returns the timing fields from the response."""
    payload = json.dumps({
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
    }).encode()
    req = urllib.request.Request(OLLAMA_URL, data=payload,
                                 headers={"Content-Type": "application/json"})
    wall_start = time.time()
    with urllib.request.urlopen(req, timeout=300) as resp:
        obj = json.loads(resp.read())
    wall = time.time() - wall_start

    return {
        "eval_count": obj.get("eval_count", 0),
        "eval_duration_ns": obj.get("eval_duration", 0),
        "prompt_eval_count": obj.get("prompt_eval_count", 0),
        "prompt_eval_duration_ns": obj.get("prompt_eval_duration", 0),
        "load_duration_ns": obj.get("load_duration", 0),
        "total_duration_ns": obj.get("total_duration", 0),
        "wall_s": wall,
    }


def gen_rate(r):
    return r["eval_count"] / (r["eval_duration_ns"] / 1e9) if r["eval_duration_ns"] else None

def prefill_rate(r):
    return r["prompt_eval_count"] / (r["prompt_eval_duration_ns"] / 1e9) if r["prompt_eval_duration_ns"] else None


def main():
    print("=" * 60)
    print("Token-throughput benchmark: llama3.1:8b on MI300A (via Ollama)")
    print("=" * 60)

    # Warm-up so the model is resident and load_duration ~ 0 in measured runs.
    print("Warm-up (loading model, not recorded)...")
    w = call_ollama("Say hello.")
    print(f"  warm-up load_duration: {w['load_duration_ns']/1e9:.1f}s\n")

    gen_rates, prefill_rates, records = [], [], []
    for prompt in PROMPTS:
        for i in range(REPEATS):
            r = call_ollama(prompt)
            g = gen_rate(r)
            p = prefill_rate(r)
            gen_rates.append(g)
            prefill_rates.append(p)
            records.append({
                "prompt": prompt,
                "repeat": i,
                "tokens_generated": r["eval_count"],
                "gen_tokens_per_s": g,
                "prefill_tokens_per_s": p,
                "load_duration_s": r["load_duration_ns"] / 1e9,
                "total_duration_s": r["total_duration_ns"] / 1e9,
            })
            print(f"  {r['eval_count']:>3} tok | gen {g:5.1f} tok/s | "
                  f"prefill {p:6.1f} tok/s | {prompt[:40]}...")

    print("\n" + "=" * 60)
    print("SUMMARY")
    print(f"  Generation rate: median {statistics.median(gen_rates):.1f}, "
          f"mean {statistics.mean(gen_rates):.1f}, "
          f"min {min(gen_rates):.1f}, max {max(gen_rates):.1f} tok/s")
    print(f"  Prefill rate:    median {statistics.median(prefill_rates):.1f} tok/s")
    print("=" * 60)

    out = "benchmark_tokens_report.json"
    with open(out, "w") as f:
        json.dump({
            "model": MODEL,
            "prompts": PROMPTS,
            "repeats": REPEATS,
            "gen_rate_median_tok_s": statistics.median(gen_rates),
            "gen_rate_mean_tok_s": statistics.mean(gen_rates),
            "prefill_rate_median_tok_s": statistics.median(prefill_rates),
            "records": records,
        }, f, indent=2)
    print(f"Report saved to {out}")


if __name__ == "__main__":
    main()
