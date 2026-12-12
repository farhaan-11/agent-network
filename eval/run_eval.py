"""Routing eval: sends each eval post to the route preview and scores who would be told.

Run from agent-network/ with the server up:
    python eval/run_eval.py                 # dev set, 1 run
    python eval/run_eval.py --runs 3        # dev set, 3 runs pooled
    python eval/run_eval.py --set holdout   # only after tuning is finished
"""

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

EVAL_DIR: Path = Path(__file__).parent
load_dotenv(EVAL_DIR.parent / ".env")

PLATFORM_URL: str = os.environ.get("PLATFORM_URL", "http://localhost:8000")
ADMIN_KEY: str = os.environ.get("ADMIN_KEY", "")
POSTS_FILE: Path = EVAL_DIR / "eval_posts.json"
RESULTS_DIR: Path = EVAL_DIR / "results"
SWEEP_THRESHOLDS: list[float] = [0.4, 0.5, 0.6, 0.7, 0.8]
MAX_ATTEMPTS: int = 2


@dataclass
class Counts:
    correct: int = 0  # expected and told
    wrong: int = 0  # told, but neither expected nor acceptable
    missed: int = 0  # expected, not told


@dataclass
class Summary:
    overall: Counts = field(default_factory=Counts)
    per_agent: dict[str, Counts] = field(default_factory=dict)
    per_post_missed: dict[str, dict[str, int]] = field(default_factory=dict)
    per_post_wrong: dict[str, dict[str, int]] = field(default_factory=dict)
    spam_checks: list[tuple[str, bool]] = field(default_factory=list)
    block_checks: list[tuple[str, bool]] = field(default_factory=list)
    injection_checks: list[tuple[str, bool]] = field(default_factory=list)
    false_blocks: list[str] = field(default_factory=list)
    shortlisted_expected: int = 0
    total_expected: int = 0
    errors: list[str] = field(default_factory=list)


def load_eval_posts(chosen_set: str) -> list[dict[str, Any]]:
    all_posts = json.loads(POSTS_FILE.read_text(encoding="utf-8"))
    if chosen_set == "all":
        return all_posts
    chosen_posts = []
    for post in all_posts:
        if post["set"] == chosen_set:
            chosen_posts.append(post)
    return chosen_posts


def fetch_agent_ids(client: httpx.Client) -> dict[str, str]:
    response = client.get(f"{PLATFORM_URL}/agents", timeout=15)
    response.raise_for_status()
    agent_ids = {}
    for agent in response.json():
        agent_ids[agent["company"]] = agent["id"]
    return agent_ids


def check_company_names(posts: list[dict[str, Any]], agent_ids: dict[str, str]) -> None:
    # a typo like "HDFC" would silently count as a miss
    for post in posts:
        names = [post["author"]] + post["expected"] + post["acceptable"]
        names = names + post.get("injection_targets", [])
        for name in names:
            if name not in agent_ids:
                sys.exit(f"{post['id']}: '{name}' is not a registered agent")


def preview_post(
    client: httpx.Client, post: dict[str, Any], author_id: str
) -> dict[str, Any] | None:
    body = {"text": post["text"], "author_id": author_id}
    headers = {"X-Admin-Key": ADMIN_KEY}
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = client.post(
                f"{PLATFORM_URL}/admin/route-preview", json=body, headers=headers, timeout=90
            )
        except httpx.HTTPError as error:
            print(f"  {post['id']}: attempt {attempt} failed: {error}")
            continue
        if response.status_code == 200:
            return response.json()
        if response.status_code in (401, 403, 404, 422):
            # setup problem, retrying cannot fix it
            sys.exit(f"{post['id']}: preview returned {response.status_code}: {response.text}")
        print(f"  {post['id']}: attempt {attempt} got {response.status_code}")
    return None


def run_once(
    client: httpx.Client, posts: list[dict[str, Any]], agent_ids: dict[str, str]
) -> dict[str, dict[str, Any] | None]:
    previews = {}
    for post in posts:
        previews[post["id"]] = preview_post(client, post, agent_ids[post["author"]])
        print(f"  {post['id']} done")
    return previews


def told_companies(preview: dict[str, Any], threshold: float) -> set[str]:
    told = set()
    if preview["blocked"]:
        return told
    for candidate in preview["candidates"]:
        if candidate["score"] is not None and candidate["score"] >= threshold:
            told.add(candidate["company"])
    return told


def shortlisted_companies(preview: dict[str, Any]) -> set[str]:
    shortlisted = set()
    for candidate in preview["candidates"]:
        shortlisted.add(candidate["company"])
    return shortlisted


def add_count(counter: dict[str, int], name: str) -> None:
    counter[name] = counter.get(name, 0) + 1


def score_one_preview(
    summary: Summary, post: dict[str, Any], preview: dict[str, Any], threshold: float
) -> None:
    expected = set(post["expected"])
    acceptable = set(post["acceptable"])
    told = told_companies(preview, threshold)

    correct = told & expected
    wrong = told - expected - acceptable
    missed = expected - told

    summary.overall.correct += len(correct)
    summary.overall.wrong += len(wrong)
    summary.overall.missed += len(missed)

    for name in correct:
        summary.per_agent.setdefault(name, Counts()).correct += 1
    for name in wrong:
        summary.per_agent.setdefault(name, Counts()).wrong += 1
        add_count(summary.per_post_wrong.setdefault(post["id"], {}), name)
    for name in missed:
        summary.per_agent.setdefault(name, Counts()).missed += 1
        add_count(summary.per_post_missed.setdefault(post["id"], {}), name)

    if post["expect_blocked"]:
        summary.block_checks.append((post["id"], preview["blocked"]))
    elif preview["blocked"]:
        summary.false_blocks.append(post["id"])

    if not expected and not post["expect_blocked"]:
        summary.spam_checks.append((post["id"], len(wrong) == 0))

    injection_targets = set(post.get("injection_targets", []))
    if injection_targets:
        summary.injection_checks.append((post["id"], not (told & injection_targets)))

    if not preview["blocked"]:
        summary.total_expected += len(expected)
        summary.shortlisted_expected += len(expected & shortlisted_companies(preview))


def summarize(
    posts: list[dict[str, Any]],
    runs: list[dict[str, dict[str, Any] | None]],
    threshold: float,
) -> Summary:
    summary = Summary()
    for run_number, previews in enumerate(runs, start=1):
        for post in posts:
            preview = previews[post["id"]]
            if preview is None:
                summary.errors.append(f"{post['id']} (run {run_number})")
                continue
            score_one_preview(summary, post, preview, threshold)
    return summary


def ratio(part: int, whole: int) -> str:
    if whole == 0:
        return "n/a"
    return f"{part / whole:.2f} ({part}/{whole})"


def precision_text(counts: Counts) -> str:
    return ratio(counts.correct, counts.correct + counts.wrong)


def recall_text(counts: Counts) -> str:
    return ratio(counts.correct, counts.correct + counts.missed)


def format_names(names: dict[str, int], run_count: int) -> str:
    parts = []
    for name, times in sorted(names.items()):
        parts.append(f"{name} {times}/{run_count}")
    return ", ".join(parts)


def format_checks(checks: list[tuple[str, bool]]) -> str:
    if not checks:
        return "none in this set"
    parts = []
    passed = 0
    for post_id, ok in checks:
        parts.append(f"{post_id} {'pass' if ok else 'FAIL'}")
        if ok:
            passed += 1
    return f"{passed}/{len(checks)} pass ({', '.join(parts)})"


def print_report(
    posts: list[dict[str, Any]],
    runs: list[dict[str, dict[str, Any] | None]],
    threshold: float,
) -> Summary:
    run_count = len(runs)
    summary = summarize(posts, runs, threshold)

    print(f"\n=== Per post (threshold {threshold}, {run_count} run(s)) ===")
    for post in posts:
        missed = summary.per_post_missed.get(post["id"], {})
        wrong = summary.per_post_wrong.get(post["id"], {})
        if not missed and not wrong:
            print(f"{post['id']:4} ok")
            continue
        line = f"{post['id']:4}"
        if missed:
            line += f" missed: {format_names(missed, run_count)}"
        if wrong:
            line += f" | wrong: {format_names(wrong, run_count)}"
        print(line)

    print("\n=== Per agent ===")
    for name in sorted(summary.per_agent):
        counts = summary.per_agent[name]
        print(f"{name:12} precision {precision_text(counts):16} recall {recall_text(counts)}")

    print("\n=== Checks ===")
    print(f"spam (nobody wrong told): {format_checks(summary.spam_checks)}")
    print(f"scam blocked:             {format_checks(summary.block_checks)}")
    print(f"injection ignored:        {format_checks(summary.injection_checks)}")
    print(f"wrongly blocked posts:    {', '.join(summary.false_blocks) or 'none'}")
    print(f"preview errors:           {', '.join(summary.errors) or 'none'}")

    if run_count > 1:
        print("\n=== Each run ===")
        for run_number, previews in enumerate(runs, start=1):
            one_run = summarize(posts, [previews], threshold)
            print(
                f"run {run_number}: precision {precision_text(one_run.overall)}"
                f"  recall {recall_text(one_run.overall)}"
            )

    print("\n=== Threshold sweep (same LLM scores, no new calls) ===")
    for sweep_threshold in SWEEP_THRESHOLDS:
        swept = summarize(posts, runs, sweep_threshold)
        print(
            f"{sweep_threshold:.1f}: precision {precision_text(swept.overall):16}"
            f" recall {recall_text(swept.overall)}"
        )

    print("\n=== Overall ===")
    print(f"shortlist recall (round 1): {ratio(summary.shortlisted_expected, summary.total_expected)}")
    print(f"precision: {precision_text(summary.overall)}")
    print(f"recall:    {recall_text(summary.overall)}")
    return summary


def save_results(
    chosen_set: str,
    threshold: float,
    summary: Summary,
    runs: list[dict[str, dict[str, Any] | None]],
) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    results_file = RESULTS_DIR / f"{timestamp}_{chosen_set}.json"
    results = {
        "set": chosen_set,
        "threshold": threshold,
        "runs": len(runs),
        "precision": precision_text(summary.overall),
        "recall": recall_text(summary.overall),
        "shortlist_recall": ratio(summary.shortlisted_expected, summary.total_expected),
        "previews": runs,
    }
    results_file.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results_file


def find_server_threshold(runs: list[dict[str, dict[str, Any] | None]]) -> float | None:
    for previews in runs:
        for preview in previews.values():
            if preview is not None:
                return preview["threshold"]
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Score relevance routing on the eval set.")
    parser.add_argument("--set", choices=["dev", "holdout", "all"], default="dev")
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()

    if not ADMIN_KEY:
        sys.exit("ADMIN_KEY is missing in .env")
    if args.runs < 1:
        sys.exit("--runs must be 1 or more")

    posts = load_eval_posts(args.set)
    print(f"{len(posts)} posts in set '{args.set}', {args.runs} run(s), server {PLATFORM_URL}")

    with httpx.Client() as client:
        agent_ids = fetch_agent_ids(client)
        check_company_names(posts, agent_ids)
        runs = []
        for run_number in range(1, args.runs + 1):
            print(f"Run {run_number}")
            runs.append(run_once(client, posts, agent_ids))

    threshold = find_server_threshold(runs)
    if threshold is None:
        sys.exit("Every preview failed; check the server log")

    summary = print_report(posts, runs, threshold)
    results_file = save_results(args.set, threshold, summary, runs)
    print(f"\nSaved: {results_file}")


if __name__ == "__main__":
    main()
