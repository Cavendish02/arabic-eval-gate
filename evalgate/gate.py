"""Score predictions, compare to a baseline, render the markdown report, decide pass/fail."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ALL = "__all__"


def load_jsonl(path: str | Path) -> list[dict]:
    rows = []
    for i, line in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        if line.strip():
            row = json.loads(line)
            if "id" not in row:
                raise SystemExit(f"{path}:{i}: every row needs an 'id'")
            rows.append(row)
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise SystemExit(f"{path}: duplicate ids")
    if not rows:
        raise SystemExit(f"{path}: no rows")
    return rows


def score(rows: list[dict], metric_fns: dict, mode: str) -> dict:
    """{'n': N, 'overall': {metric: value}, 'slices': {'dialect=egy': {'n':.., metric: ..}}}"""
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[ALL].append(r)
        for k, v in (r.get("slices") or {}).items():
            groups[f"{k}={v}"].append(r)
    result: dict = {"n": len(rows), "overall": {}, "slices": {}}
    per_row = {name: {r["id"]: fn(r, mode) for r in rows} for name, fn in metric_fns.items()}
    for g, members in sorted(groups.items()):
        cell: dict = {"n": len(members)}
        for name in metric_fns:
            vals = [per_row[name][r["id"]] for r in members if per_row[name][r["id"]] is not None]
            cell[name] = round(sum(vals) / len(vals), 4) if vals else None
        if g == ALL:
            result["overall"] = cell
        else:
            result["slices"][g] = cell
    for name in metric_fns:
        if result["overall"][name] is None:
            raise SystemExit(f"metric {name!r}: no row has the fields it needs")
    return result


def parse_thresholds(spec: str) -> dict[str, float]:
    out = {}
    for part in filter(None, (p.strip() for p in spec.split(","))):
        m = re.fullmatch(r"([\w@]+)\s*>=\s*([0-9.]+)", part)
        if not m:
            raise SystemExit(f"bad threshold {part!r}: write it like exact>=0.78")
        out[m.group(1)] = float(m.group(2))
    return out


def compare(current: dict, baseline: dict | None, tolerance: float, slice_tolerance: float,
            min_slice_size: int, thresholds: dict[str, float]) -> dict:
    failures, improvements, notes = [], [], []
    for name, floor in thresholds.items():
        got = current["overall"].get(name)
        if got is None:
            failures.append(f"threshold on `{name}`, but that metric is not computed")
        elif got < floor:
            failures.append(f"`{name}` is {got:.3f}, below the floor {floor:.3f}")
    if baseline:
        for name, got in current["overall"].items():
            if name == "n" or got is None:
                continue
            base = baseline.get("overall", {}).get(name)
            if base is None:
                notes.append(f"`{name}` has no baseline yet")
            elif got < base - tolerance - 1e-9:
                failures.append(f"`{name}` dropped {base:.3f} → {got:.3f} (tolerance {tolerance})")
            elif got > base + 1e-9:
                improvements.append(f"`{name}` {base:.3f} → {got:.3f}")
        for s, cell in current["slices"].items():
            bcell = baseline.get("slices", {}).get(s)
            if bcell is None:
                notes.append(f"new slice `{s}`")
                continue
            for name, got in cell.items():
                base = bcell.get(name)
                if name == "n" or got is None or base is None:
                    continue
                if got < base - slice_tolerance - 1e-9:
                    msg = f"slice `{s}` `{name}` dropped {base:.3f} → {got:.3f} (tolerance {slice_tolerance})"
                    if cell["n"] >= min_slice_size:
                        failures.append(msg)
                    else:
                        notes.append(msg + f", not gated: only {cell['n']} rows")
        for s in baseline.get("slices", {}):
            if s not in current["slices"]:
                notes.append(f"slice `{s}` is in the baseline but missing now")
    return {"passed": not failures, "failures": failures, "improvements": improvements, "notes": notes}


def _fmt(v) -> str:
    return "–" if v is None else f"{v:.3f}"


def _delta(cur, base) -> str:
    if cur is None or base is None:
        return ""
    d = cur - base
    if abs(d) < 5e-4:
        return "±0"
    return f"{'+' if d > 0 else '−'}{abs(d):.3f}"


MARKER = "<!-- arabic-eval-gate -->"


def render(current: dict, baseline: dict | None, verdict: dict, title: str = "Eval gate") -> str:
    metrics = [k for k in current["overall"] if k != "n"]
    head = "✅ passed" if verdict["passed"] else "❌ failed"
    out = [MARKER, f"### {title}: {head}", "",
           f"{current['n']} rows · baseline: {'committed baseline' if baseline else 'none (report only)'}", ""]
    out += ["| Metric | Baseline | This PR | Δ |", "| --- | ---: | ---: | ---: |"]
    for m in metrics:
        b = (baseline or {}).get("overall", {}).get(m)
        out.append(f"| {m} | {_fmt(b)} | **{_fmt(current['overall'][m])}** | {_delta(current['overall'][m], b)} |")
    if current["slices"]:
        out += ["", "<details open><summary>By slice</summary>", "",
                "| Slice | n | " + " | ".join(metrics) + " |", "| --- | ---: | " + " | ".join("---:" for _ in metrics) + " |"]
        for s, cell in current["slices"].items():
            bcell = (baseline or {}).get("slices", {}).get(s, {})
            cells = []
            for m in metrics:
                d = _delta(cell[m], bcell.get(m))
                cells.append(_fmt(cell[m]) + (f" ({d})" if d and d != "±0" else ""))
            out.append(f"| {s} | {cell['n']} | " + " | ".join(cells) + " |")
        out += ["", "</details>"]
    for label, items in (("Why it failed", verdict["failures"]), ("Improved", verdict["improvements"]),
                         ("Notes", verdict["notes"])):
        if items:
            out += ["", f"**{label}**", *[f"- {i}" for i in items]]
    return "\n".join(out) + "\n"
