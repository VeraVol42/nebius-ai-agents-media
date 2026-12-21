"""Homework 3: 200 Imugi illustrations on Spot H100 Jobs, with one interruption and recovery.

    COURSE_REPO=<course checkout> BUCKET=<bucket> NEBIUS_API_KEY=<key> python run_hw3.py

The course's Module 3 helpers submit the Jobs, fingerprint the PNGs and review them.
This script adds the queue (8 groups, PARALLEL at once), the limits and summary.json.
Rerunning it reuses the saved Job receipts, so a crash here doesn't submit a Job twice.
"""

import asyncio
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = Path(os.environ["COURSE_REPO"]) / "03-batch-media-generation-at-scale" / "code"
sys.path[:0] = [str(CODE), str(CODE.parents[1] / "01-consistent-media-generation-on-serverless-gpus" / "code")]

from batch_costs import review_picture  # noqa: E402
from batch_inference import load_kids  # noqa: E402
from batch_jobs import TERMINAL, SpotBatch, cli, read_rows  # noqa: E402
from module2 import VISION_MODEL, LLMPrice, check_judge_account, live_judge  # noqa: E402
from pydantic_ai.models.openai import OpenAIChatModel  # noqa: E402
from spot_resume import (  # noqa: E402
    drawn_order_ids, fingerprints, finished_time, first_snapshot, job_info, picture_keys,
    save_json, submit_pausing_worker,
)

RUN_ID = os.getenv("RUN_ID", "hw3-imugi-200")
GROUP_SIZE = 25
PARALLEL = 4  # quota is 8 preemptible VMs; this leaves room for other work
PAUSE_AFTER = 5

# Limits, chosen before launch
BUDGET_USD = 3.50
DEADLINE_MIN = 60
MIN_PASS_RATE = 0.25  # checked after each finished group; the 8-picture pilot passed 3 of 8 (38%)
MAX_RECOVERIES = 2  # per group, if Nebius takes a Spot VM back

SPOT_RATE = float(os.environ["SPOT_RATE"])  # USD per H100-hour, live price at launch
JUDGE_PRICE = LLMPrice(input_per_m=0.10, output_per_m=0.30)


def brief(order: dict[str, str]) -> str:
    return (
        f"Storybook scene: Imugi, a little purple baby dragon, playing with {order['gift']}.\n"
        f"Must show: a purple baby dragon; this gift: {order['gift']}.\n"
        "Must not show: people, readable words, logos."
    )


def imugi_judge():
    """The course judge, with its two system messages merged: Gemma answers HTTP 400 to two."""
    judge = live_judge()
    judge.model = OpenAIChatModel(
        VISION_MODEL,
        provider=judge.model._provider,
        profile={"openai_chat_supports_multiple_system_messages": False},
    )
    return judge


def now() -> datetime:
    return datetime.now(UTC)


def log(message: str) -> None:
    print(f"{now():%H:%M:%S} {message}", flush=True)


class Run:
    def __init__(self) -> None:
        self.batch = SpotBatch(os.environ["BUCKET"], run_id=RUN_ID)
        self.orders = read_rows(HERE / "orders.csv")
        self.judge = imugi_judge()
        self.jobs: dict[str, dict] = {}  # label -> id, rows, created, finished, state
        self.reviews: dict[str, dict] = {}
        self.peak = 0
        self.stop_reason: str | None = None
        self.gate = asyncio.Semaphore(8)

    def gpu_usd(self) -> float:
        seconds = sum(
            ((job["finished"] or now()) - job["created"]).total_seconds() for job in self.jobs.values()
        )
        return seconds / 3600 * SPOT_RATE

    def judge_usd(self) -> float:
        return JUDGE_PRICE.cost(
            sum(r["tokens_in"] for r in self.reviews.values()),
            sum(r["tokens_out"] for r in self.reviews.values()),
        )

    def spend(self) -> float:
        return self.gpu_usd() + self.judge_usd()

    async def submit(self, label: str, rows: list[dict[str, str]]) -> None:
        if label == "g1-first":
            job_id = await asyncio.to_thread(
                submit_pausing_worker, self.batch, label, rows, PAUSE_AFTER
            )
        else:
            job_id = await asyncio.to_thread(self.batch.submit, label, rows)
        info = await asyncio.to_thread(job_info, job_id)
        self.jobs[label] = {
            "id": job_id, "rows": rows, "state": info["status"]["state"], "finished": None,
            "created": datetime.fromisoformat(info["metadata"]["created_at"]),
        }
        log(f"submitted {label}: {job_id}, {len(rows)} orders")

    async def cancel(self, label: str) -> None:
        log(f"cancel {label}")
        try:
            await asyncio.to_thread(cli, "ai", "job", "cancel", self.jobs[label]["id"], "--async")
        except RuntimeError as error:
            log(f"cancel {label}: {error}")

    async def review(self, label: str) -> None:
        async def one(order: dict[str, str]) -> None:
            async with self.gate:
                for attempt in range(4):
                    try:
                        result = await review_picture(
                            self.batch, label, self.jobs[label]["id"], order, self.judge,
                            brief=brief(order),
                        )
                        break
                    except Exception as error:  # a busy judge or a dropped connection
                        if attempt == 3:
                            raise
                        log(f"review {order['id']} again: {type(error).__name__}")
                        await asyncio.sleep(5 * (attempt + 1))
            if result["verdict"] not in {"MISSING", "INVALID"}:
                self.reviews[order["id"]] = result

        await asyncio.gather(*(one(order) for order in self.jobs[label]["rows"]))
        passed = sum(r["verdict"] == "PASS" for r in self.reviews.values())
        rate = passed / len(self.reviews) if self.reviews else 0
        log(f"reviewed {label}: {passed}/{len(self.reviews)} pass so far ({rate:.0%}), ${self.spend():.3f}")
        if len(self.reviews) >= GROUP_SIZE and rate < MIN_PASS_RATE:
            self.stop_reason = self.stop_reason or "acceptance_rate_below_minimum"

    async def refresh(self, label: str) -> bool:
        """Update one Job. True when it has just reached a terminal state."""
        job = self.jobs[label]
        try:
            info = await asyncio.to_thread(job_info, job["id"])
        except RuntimeError as error:  # the CLI lost its connection: ask again next time
            log(f"{label}: {error}")
            return False
        state = info["status"]["state"]
        if state != job["state"]:
            log(f"{label} {job['state']} -> {state}")
            job["state"] = state
        if state not in TERMINAL:
            return False
        try:
            job["finished"] = await asyncio.to_thread(finished_time, self.batch, label, info)
        except ValueError:
            job["finished"] = now()  # no end time reported: first seen stopped, an upper bound
        return True

    async def main(self) -> None:
        self.batch.show_account()
        await check_judge_account()
        checked = load_kids(200, HERE / "orders.csv")
        assert len({kid.id for kid in checked}) == 200
        groups = [self.orders[i : i + GROUP_SIZE] for i in range(0, 200, GROUP_SIZE)]
        queue = [("g1-first" if n == 1 else f"g{n}", rows) for n, rows in enumerate(groups, 1)]
        recoveries: dict[str, int] = {}
        cancelled: set[str] = set()
        reviewing: list[asyncio.Task] = []
        start = time.monotonic()
        log(f"limits: ${BUDGET_USD}, {DEADLINE_MIN} min, pass rate >= {MIN_PASS_RATE:.0%}; ${SPOT_RATE}/h")

        while True:
            active = [label for label, job in self.jobs.items() if job["finished"] is None]
            if time.monotonic() - start > DEADLINE_MIN * 60:
                self.stop_reason = self.stop_reason or "deadline"
            if self.spend() > BUDGET_USD:
                self.stop_reason = self.stop_reason or "budget_limit"
            if self.stop_reason:
                if queue:
                    log(f"stopping: {self.stop_reason}; not submitted: {[q[0] for q in queue]}")
                    queue.clear()
                if self.stop_reason in {"deadline", "budget_limit"}:
                    for label in set(active) - cancelled:
                        cancelled.add(label)
                        await self.cancel(label)
            while queue and len(active) < PARALLEL:
                label, rows = queue.pop(0)
                await self.submit(label, rows)
                active.append(label)
            if not active and not queue:
                if all(task.done() for task in reviewing):
                    break
                await asyncio.sleep(2)
                continue

            ended = await asyncio.gather(*(self.refresh(label) for label in active))
            running = sum(self.jobs[label]["state"] == "RUNNING" for label in active)
            self.peak = max(self.peak, running)

            if "g1-first" in active and "g1-first" not in cancelled:
                count = len(await asyncio.to_thread(lambda: list(picture_keys(self.batch, "g1-first"))))
                if count >= PAUSE_AFTER:
                    log(f"g1-first has {count} pictures in the bucket")
                    cancelled.add("g1-first")
                    await self.cancel("g1-first")

            for label, done in zip(active, ended, strict=True):
                if not done:
                    continue
                job = self.jobs[label]
                if label == "g1-first":
                    saved = await asyncio.to_thread(first_snapshot, self.batch, label)
                    log(f"saved before interruption: {sorted(saved)}")
                else:
                    saved = await asyncio.to_thread(fingerprints, self.batch, label)
                reviewing.append(asyncio.create_task(self.review(label)))
                missing = [row for row in job["rows"] if row["id"] not in saved]
                group = label.split("-")[0]
                if missing and not self.stop_reason:
                    recoveries[group] = recoveries.get(group, 0) + 1
                    if recoveries[group] <= MAX_RECOVERIES:
                        name = "g1-resume" if label == "g1-first" else f"{group}-retry{recoveries[group]}"
                        queue.insert(0, (name, missing))
                        log(f"{label} left {len(missing)} orders -> {name}")
                    else:
                        log(f"{group}: {len(missing)} orders still missing, no recoveries left")
            await asyncio.sleep(4)

        await asyncio.gather(*reviewing)
        self.report(now())

    def report(self, ended: datetime) -> None:
        """Check the pictures again from the bucket and save summary.json with its evidence."""
        pictures = {label: fingerprints(self.batch, label) for label in self.jobs}
        before = first_snapshot(self.batch, "g1-first")
        try:
            drawn = drawn_order_ids(self.batch, "g1-resume")
        except RuntimeError:  # the replacement was interrupted too: no metrics, so count its PNGs
            drawn = set(pictures.get("g1-resume", {}))
        redrawn = sorted(drawn & set(before))
        done = {child for group in pictures.values() for child in group}
        first = min(job["created"] for job in self.jobs.values())
        passed = sum(r["verdict"] == "PASS" for r in self.reviews.values())
        outcome = self.stop_reason or ("completed" if len(done) == 200 else "incomplete")
        summary = {
            "records": 200,
            "completed_records": len(done),
            "outcome": outcome,
            "job_ids": [job["id"] for job in self.jobs.values()],
            "peak_parallel_jobs": self.peak,
            "actual_wall_min": round((ended - first).total_seconds() / 60, 2),
            "total_cost_usd": round(self.spend(), 4),
            "accepted_illustrations": passed,
            "reviewed_illustrations": len(self.reviews),
            "completed_before_interruption": sorted(before),
            "generated_on_resume": sorted(drawn),
            "regenerated_count": len(redrawn),
        }
        evidence = {
            "run_id": RUN_ID,
            "first_submission": first.isoformat(),
            "ended": ended.isoformat(),
            "limits": {"budget_usd": BUDGET_USD, "deadline_min": DEADLINE_MIN, "min_pass_rate": MIN_PASS_RATE},
            "spot_usd_per_hour": SPOT_RATE,
            "gpu_usd": round(self.gpu_usd(), 4),
            "judge_usd": round(self.judge_usd(), 4),
            "originals_unchanged": pictures["g1-first"] == before,
            "redrawn_ids": redrawn,
            "jobs": {
                label: {
                    "id": job["id"], "state": job["state"], "orders": len(job["rows"]),
                    "created": job["created"].isoformat(), "finished": job["finished"].isoformat(),
                    "seconds": round((job["finished"] - job["created"]).total_seconds(), 1),
                    "pictures": len(pictures[label]),
                }
                for label, job in self.jobs.items()
            },
            "pictures": pictures,
            "reviews": self.reviews,
        }
        save_json(self.batch, "evidence.json", evidence)
        save_json(self.batch, "summary.json", summary)
        (HERE / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
        (HERE / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        log(json.dumps(summary, indent=2))
        log(f"originals unchanged: {evidence['originals_unchanged']}")


if __name__ == "__main__":
    asyncio.run(Run().main())
