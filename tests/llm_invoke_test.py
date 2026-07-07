import asyncio
import time
from statistics import mean
import sys
import pathlib

# Add project root and src to Python search path
project_root = str(pathlib.Path(__file__).resolve().parent.parent)
src_dir = str(pathlib.Path(project_root) / "src")
for path in (src_dir, project_root):
    if path not in sys.path:
        sys.path.insert(0, path)

from src import LLMService

CONCURRENT_USERS = 20
PROMPT = "Explain RAG in 2 lines."

async def run_single_request(
    llm: LLMService,
    request_id: int
):

    start = time.perf_counter()

    try:
        result = await llm.abedrock_invoke(PROMPT)

        latency = time.perf_counter() - start

        print(
            f"[{request_id}] SUCCESS "
            f"Latency={latency:.2f}s"
        )

        return {
            "success": True,
            "latency": latency
        }

    except Exception as e:

        latency = time.perf_counter() - start

        print(
            f"[{request_id}] FAILED "
            f"Latency={latency:.2f}s "
            f"Error={e}"
        )

        return {
            "success": False,
            "latency": latency
        }


async def smoke_test():

    llm = LLMService()

    print(
        f"\nRunning Smoke Test "
        f"with {CONCURRENT_USERS} concurrent requests\n"
    )

    overall_start = time.perf_counter()

    tasks = [
        run_single_request(llm, i)
        for i in range(CONCURRENT_USERS)
    ]

    results = await asyncio.gather(
        *tasks,
        return_exceptions=True
    )

    total_time = time.perf_counter() - overall_start

    success_count = sum(
        1 for r in results
        if isinstance(r, dict) and r["success"]
    )

    failure_count = len(results) - success_count

    latencies = [
        r["latency"]
        for r in results
        if isinstance(r, dict)
    ]

    print("\n" + "=" * 80)
    print("SMOKE TEST SUMMARY")
    print("=" * 80)

    print(f"Concurrent Users : {CONCURRENT_USERS}")
    print(f"Success Count    : {success_count}")
    print(f"Failure Count    : {failure_count}")
    print(f"Total Duration   : {total_time:.2f}s")

    if latencies:
        print(f"Min Latency      : {min(latencies):.2f}s")
        print(f"Avg Latency      : {mean(latencies):.2f}s")
        print(f"Max Latency      : {max(latencies):.2f}s")

    print(
        f"Throughput        : "
        f"{success_count / total_time:.2f} req/sec"
    )


if __name__ == "__main__":
    asyncio.run(smoke_test())