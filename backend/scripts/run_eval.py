"""Run the golden questions several times and report pass rate, latency and corrections.

Real Qwen calls, so it costs tokens. Run from backend/:
    uv run python scripts/run_eval.py                  # every case, 3 runs
    uv run python scripts/run_eval.py --runs 1 --only sprite_q3 pepsi_why

The cases and checks are the ones in tests/test_golden.py, reused as they are.
"""

import argparse
import json
import math
import statistics
import sys
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app import agent, tracing
from app.verify import Evidence
from tests import test_golden

DEFAULT_OUTPUT = BACKEND_DIR / "scripts" / "eval_results.json"


@dataclass
class RunRecord:
    case_id: str
    run: int
    passed: bool
    latency_seconds: float
    figures_removed: int
    corrections: int
    failure: str | None = None
    failure_detail: str | None = None  # full assertion message, includes the answer
    rejected_attempts: list[dict] | None = None  # each draft the verifier rejected, with its figures
    evidence_rows: list[dict] | None = None  # what the queries returned, for replaying the verifier offline


class RunCapture:
    """Records what one ask() call returned and how many correction rounds it needed."""

    def __init__(self) -> None:
        self.result: agent.AgentResult | None = None
        self.corrections = 0
        self.latency_seconds = 0.0
        self.rejected_attempts: list[dict] = []
        self.evidence: Evidence = Evidence()


def install_capture(capture: RunCapture) -> None:
    """Wrap ask() and the trace score hook so the unchanged golden check can be measured."""
    real_ask = agent.ask
    real_score = tracing.QuestionTrace.score
    real_check = tracing.QuestionTrace.check_figures
    real_collect = agent.collect_evidence

    def recording_collect(messages):
        capture.evidence = real_collect(messages)
        return capture.evidence

    def timed_ask(*args, **kwargs):
        started = time.monotonic()
        try:
            capture.result = real_ask(*args, **kwargs)
        finally:
            capture.latency_seconds = time.monotonic() - started
        return capture.result

    def recording_score(self, name: str, value: float) -> None:
        if name == "corrections":
            capture.corrections = int(value)
        real_score(self, name, value)

    def recording_check(self, answer: str, unverified: list[str]) -> None:
        if unverified:
            capture.rejected_attempts.append({"unverified_figures": list(unverified), "draft_answer": answer})
        real_check(self, answer, unverified)

    agent.collect_evidence = recording_collect
    test_golden.ask = timed_ask
    tracing.QuestionTrace.check_figures = recording_check
    tracing.QuestionTrace.score = recording_score
    tracing._client = lambda: None  # eval runs are not sent to Langfuse, same as the tests


def run_case(case: test_golden.Case, run: int, capture: RunCapture) -> RunRecord:
    capture.result, capture.corrections, capture.latency_seconds = None, 0, 0.0
    capture.rejected_attempts, capture.evidence = [], Evidence()
    failure = detail = None
    try:
        test_golden.test_golden_question(case)
    except AssertionError as error:
        detail = str(error) or "assertion failed"
        failure = detail.splitlines()[0]
    except Exception as error:  # noqa: BLE001 - a crashed run is a failed run, not a crashed eval
        failure = detail = f"{type(error).__name__}: {error}"

    return RunRecord(
        case_id=case.id,
        run=run,
        passed=failure is None,
        latency_seconds=round(capture.latency_seconds, 2),
        figures_removed=capture.result.figures_removed if capture.result else 0,
        corrections=capture.corrections,
        failure=failure,
        failure_detail=detail,
        rejected_attempts=capture.rejected_attempts or None,
        evidence_rows=(
            [{"values": list(row.values)} for row in capture.evidence.rows]
            if capture.rejected_attempts
            else None
        ),
    )


def percentile(values: list[float], fraction: float) -> float:
    """Nearest-rank percentile: the smallest value with at least `fraction` of runs at or below it."""
    ordered = sorted(values)
    return ordered[max(math.ceil(fraction * len(ordered)) - 1, 0)]


def summarise(records: list[RunRecord]) -> dict:
    latencies = [record.latency_seconds for record in records]
    failed_cases = sorted({record.case_id for record in records if not record.passed})
    return {
        "total_runs": len(records),
        "passed_runs": sum(record.passed for record in records),
        "pass_rate": round(sum(record.passed for record in records) / len(records), 4),
        "questions_failed_at_least_once": failed_cases,
        "latency_p50_seconds": round(statistics.median(latencies), 2),
        "latency_p95_seconds": round(percentile(latencies, 0.95), 2),
        "average_corrections_per_answer": round(statistics.mean(r.corrections for r in records), 3),
        "total_figures_removed": sum(record.figures_removed for record in records),
    }


def print_report(records: list[RunRecord], summary: dict) -> None:
    width = max(len(record.case_id) for record in records)
    print(f"\n{'case':<{width}}  run  result  latency_s  figures_removed  corrections")
    for record in records:
        result = "PASS" if record.passed else "FAIL"
        print(
            f"{record.case_id:<{width}}  {record.run:>3}  {result:<6}  {record.latency_seconds:>9.2f}"
            f"  {record.figures_removed:>15}  {record.corrections:>11}"
        )

    print(f"\nOverall pass rate: {summary['pass_rate']:.1%} ({summary['passed_runs']}/{summary['total_runs']} runs)")
    failed = summary["questions_failed_at_least_once"]
    print(f"Failed at least once: {', '.join(failed) if failed else 'none'}")
    print(f"Latency p50: {summary['latency_p50_seconds']:.2f}s   p95: {summary['latency_p95_seconds']:.2f}s")
    print(f"Average corrections per answer: {summary['average_corrections_per_answer']:.2f}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=3, help="times to run each question (default 3)")
    parser.add_argument("--only", nargs="+", metavar="CASE_ID", help="run just these case ids")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="where to save the JSON results")
    args = parser.parse_args()

    cases = test_golden.CASES
    if args.only:
        unknown = set(args.only) - {case.id for case in cases}
        if unknown:
            parser.error(f"unknown case id(s): {', '.join(sorted(unknown))}")
        cases = [case for case in cases if case.id in args.only]

    capture = RunCapture()
    install_capture(capture)

    records: list[RunRecord] = []
    for run in range(1, args.runs + 1):
        for case in cases:
            record = run_case(case, run, capture)
            records.append(record)
            status = "PASS" if record.passed else f"FAIL ({record.failure})"
            print(f"[run {run}/{args.runs}] {case.id}: {status} in {record.latency_seconds:.1f}s", flush=True)

    summary = summarise(records)
    print_report(records, summary)

    payload = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "runs_per_question": args.runs,
        "questions": len(cases),
        "summary": summary,
        "records": [asdict(record) for record in records],
    }
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved results to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
