import json
import time
import uuid
import os
import psutil
from pathlib import Path

# Load configuration and paths (adjust HELPDESK_ROOT as needed)
HELPDESK_ROOT = os.environ.get("HELPDESK_ROOT", "/path/to/shared/helpdesk")
helpdesk_root = Path(HELPDESK_ROOT)
requests_dir = helpdesk_root / "queue" / "requests"
responses_dir = helpdesk_root / "queue" / "responses"

requests_dir.mkdir(parents=True, exist_ok=True)
responses_dir.mkdir(parents=True, exist_ok=True)

# Load queries
queries_file = Path(__file__).parent / "queries.json"
with open(queries_file, "r") as f:
    data = json.load(f)

print(f"==================================================")
print(f"Starting Benchmark Workload: {data['workload_name']}")
print(f"Total Queries to Execute: {len(data['queries'])}")
print(f"==================================================")

# Track metrics
process = psutil.Process(os.getpid())
start_memory = process.memory_info().rss / (1024 * 1024)
start_time = time.time()

results = []

for item in data["queries"]:
    req_id = str(uuid.uuid4())
    payload = {
        "id": req_id,
        "question": item["query"],
        "category": item["category"]
    }
    
    req_file = requests_dir / f"{req_id}.json"
    res_file = responses_dir / f"{req_id}.json"
    
    query_start = time.time()
    
    # Submit request to queue
    with open(req_file, "w") as f:
        json.dump(payload, f)
        
    print(f"[SUBMITTED] ({item['category']}): {item['query']}")
    
    # Wait for response file to appear (polling loop with timeout)
    timeout = 60  # seconds
    elapsed = 0
    success = False
    
    while elapsed < timeout:
        if res_file.exists():
            success = True
            break
        time.sleep(1)
        elapsed += 1
        
    query_duration = time.time() - query_start
    
    if success:
        print(f"  -> Completed in {query_duration:.2f} seconds.")
    else:
        print(f"  -> [TIMEOUT] No response generated within {timeout}s.")
        
    results.append({
        "id": item["id"],
        "category": item["category"],
        "query": item["query"],
        "duration_seconds": query_duration,
        "success": success
    })

total_duration = time.time() - start_time
end_memory = process.memory_info().rss / (1024 * 1024)

# Summary Report
print(f"\n==================================================")
print(f"Benchmark Finished!")
print(f"Total Duration: {total_duration:.2f} seconds ({total_duration/60:.2f} minutes)")
print(f"Memory Usage (RSS): Start: {start_memory:.2f} MB | End: {end_memory:.2f} MB")
print(f"==================================================")

# Save report
report_path = Path(__file__).parent / "benchmark_report.json"
with open(report_path, "w") as f:
    json.dump({
        "workload_name": data["workload_name"],
        "total_duration_seconds": total_duration,
        "start_memory_mb": start_memory,
        "end_memory_mb": end_memory,
        "results": results
    }, f, indent=2)

print(f"Report saved to {report_path}")
