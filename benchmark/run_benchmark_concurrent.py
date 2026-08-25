#!/usr/bin/env python3
"""
Concurrency benchmark for the HPC helpdesk.

Submits N requests simultaneously at increasing concurrency levels and measures
how per-request latency and throughput change. The worker processes requests
serially (FIFO, one at a time), so this characterises how the single-worker
service behaves under simultaneous load.

Requires HELPDESK_ROOT to be set (source install/config.sh first).
"""

import json
import time
import uuid
import os
import statistics
import threading
from pathlib import Path

# --- Configuration ----------------------------------------------------------
HELPDESK_ROOT = os.environ["HELPDESK_ROOT"]   # fail loudly if not set
helpdesk_root = Path(HELPDESK_ROOT)
requests_dir  = helpdesk_root / "queue" / "requests"
responses_dir = helpdesk_root / "queue" / "responses"

requests_dir.mkdir(parents=True, exist_ok=True)
responses_dir.mkdir(parents=True, exist_ok=True)

# Single representative query, repeated, to isolate the pure queuing effect.
TEST_QUERY = "How do I submit a basic batch job using SLURM?"

CONCURRENCY_LEVELS = [1, 2, 5, 10]
POLL_INTERVAL = 0.1      # finer than the sequential benchmark (was 1.0)
TIMEOUT_S     = 120      # headroom: N=10 serial ~ 30s, but be safe


def submit_and_wait(result_list, index):
    """Submit one request, poll for its response, record latency."""
    req_id = str(uuid.uuid4())
    payload = {
        "id": req_id,
        "query": TEST_QUERY,
        "category": "Job Scheduling",
        "user": "benchmark-concurrent",
        "node": "ga008",
    }
    req_file = requests_dir / f"{req_id}.json"
    res_file = responses_dir / f"{req_id}.json"

    start = time.time()
    with open(req_file, "w") as f:
        json.dump(payload, f)

    elapsed = 0.0
    success = False
    while elapsed < TIMEOUT_S:
        if res_file.exists():
            success = True
            break
        time.sleep(POLL_INTERVAL)
        elapsed = time.time() - start

    duration = time.time() - start
    result_list[index] = {"duration": duration, "success": success}


def run_level(n):
    """Fire n requests as simultaneously as possible; return their results."""
    results = [None] * n
    threads = [threading.Thread(target=submit_and_wait, args=(results, i))
               for i in range(n)]

    batch_start = time.time()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    batch_wall = time.time() - batch_start

    durations = [r["duration"] for r in results if r and r["success"]]
    failures  = sum(1 for r in results if not r or not r["success"])

    return {
        "concurrency": n,
        "batch_wall_s": batch_wall,
        "successes": len(durations),
        "failures": failures,
        "latency_min_s": min(durations) if durations else None,
        "latency_median_s": statistics.median(durations) if durations else None,
        "latency_max_s": max(durations) if durations else None,
        "throughput_req_per_min": (len(durations) / batch_wall * 60) if batch_wall > 0 else None,
    }


def main():
    print("=" * 60)
    print("Concurrency Benchmark: HPC Helpdesk")
    print(f"Query (repeated): {TEST_QUERY!r}")
    print(f"Concurrency levels: {CONCURRENCY_LEVELS}")
    print("=" * 60)

    # Warm-up: one throwaway request so cold-start doesn't skew level 1.
    print("Warm-up query (not recorded)...")
    warm = [None]
    submit_and_wait(warm, 0)
    print(f"  warm-up done in {warm[0]['duration']:.2f}s "
          f"(success={warm[0]['success']})\n")

    all_results = []
    for n in CONCURRENCY_LEVELS:
        print(f"[Concurrency = {n}] submitting {n} simultaneous requests...")
        res = run_level(n)
        all_results.append(res)
        med = res["latency_median_s"]
        tput = res["throughput_req_per_min"]
        print(f"  batch wall: {res['batch_wall_s']:.2f}s | "
              f"median latency: {med:.2f}s | "
              f"throughput: {tput:.1f} req/min | "
              f"failures: {res['failures']}\n")

    # Summary table
    print("=" * 60)
    print("SUMMARY")
    print(f"{'N':>3} | {'wall(s)':>8} | {'min':>6} | {'median':>7} | "
          f"{'max':>6} | {'req/min':>8} | {'fail':>4}")
    print("-" * 60)
    for r in all_results:
        print(f"{r['concurrency']:>3} | {r['batch_wall_s']:>8.2f} | "
              f"{r['latency_min_s']:>6.2f} | {r['latency_median_s']:>7.2f} | "
              f"{r['latency_max_s']:>6.2f} | "
              f"{r['throughput_req_per_min']:>8.1f} | {r['failures']:>4}")
    print("=" * 60)

    # Save structured results
    out = Path(__file__).parent / "benchmark_concurrent_report.json"
    with open(out, "w") as f:
        json.dump({
            "test_query": TEST_QUERY,
            "concurrency_levels": CONCURRENCY_LEVELS,
            "poll_interval_s": POLL_INTERVAL,
            "timeout_s": TIMEOUT_S,
            "results": all_results,
        }, f, indent=2)
    print(f"Report saved to {out}")


if __name__ == "__main__":
    main()
