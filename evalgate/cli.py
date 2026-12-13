"""Command line entry point; the GitHub Action calls this with its inputs."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import gate, metrics
from .comment import upsert_comment


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="arabic-eval-gate")
    ap.add_argument("--predictions", required=True)
    ap.add_argument("--metrics", default="exact")
    ap.add_argument("--baseline", default="")
    ap.add_argument("--tolerance", type=float, default=0.02)
    ap.add_argument("--slice-tolerance", type=float, default=0.05)
    ap.add_argument("--min-slice-size", type=int, default=5)
    ap.add_argument("--thresholds", default="")
    ap.add_argument("--normalize", default="arabic")
    ap.add_argument("--semantic-model", default="")
    ap.add_argument("--semantic-threshold", type=float, default=0.8)
    ap.add_argument("--title", default="Eval gate")
    ap.add_argument("--out-dir", default="eval-gate-out")
    ap.add_argument("--write-baseline", default="")
    ap.add_argument("--comment", default="false")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Arabic + arrows on any console (e.g. Windows cp1252)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    names = [m.strip() for m in a.metrics.split(",") if m.strip()]
    fns = metrics.resolve(names, a.semantic_model, a.semantic_threshold)
    current = gate.score(gate.load_jsonl(a.predictions), fns, a.normalize)
    baseline = None
    if a.baseline and Path(a.baseline).exists():
        baseline = json.loads(Path(a.baseline).read_text(encoding="utf-8"))
    elif a.baseline:
        print(f"::warning::baseline {a.baseline} not found: reporting without comparison")
    verdict = gate.compare(current, baseline, a.tolerance, a.slice_tolerance, a.min_slice_size,
                           gate.parse_thresholds(a.thresholds))
    report = gate.render(current, baseline, verdict, a.title)

    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(report, encoding="utf-8")
    (out / "scores.json").write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.write_baseline:
        Path(a.write_baseline).write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sys.stdout.write(report)
    sys.stdout.flush()

    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as f:
            f.write(report)
    if gh_out := os.environ.get("GITHUB_OUTPUT"):
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"passed={str(verdict['passed']).lower()}\nreport={out / 'report.md'}\nscores={out / 'scores.json'}\n")
    if a.comment.lower() == "true":
        upsert_comment(report)
    for msg in verdict["failures"]:
        print(f"::error::{msg}")
    return 0 if verdict["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
