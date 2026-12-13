import json
import pytest
from evalgate import gate, metrics
from evalgate.cli import main

ROWS = [{"id": str(i), "slices": {"d": "a" if i < 6 else "b"}, "expected": "x", "predicted": "x" if i % 4 else "y"}
        for i in range(8)]

def sc(rows):
    return gate.score(rows, metrics.resolve(["exact"]), "arabic")

def test_score_slices():
    s = sc(ROWS)
    assert s["overall"] == {"n": 8, "exact": 0.75}
    assert s["slices"]["d=a"]["n"] == 6 and s["slices"]["d=b"]["n"] == 2

def test_no_baseline_passes():
    assert gate.compare(sc(ROWS), None, 0.02, 0.05, 5, {})["passed"]

def test_threshold_floor():
    v = gate.compare(sc(ROWS), None, 0.02, 0.05, 5, gate.parse_thresholds("exact>=0.8"))
    assert not v["passed"] and "below the floor" in v["failures"][0]

def test_overall_drop_beyond_tolerance_fails():
    base = sc(ROWS)
    worse = [dict(r, predicted="y") if r["id"] == "1" else r for r in ROWS]
    v = gate.compare(sc(worse), base, 0.02, 0.5, 5, {})
    assert not v["passed"] and "dropped" in v["failures"][0]
    assert gate.compare(sc(worse), base, 0.2, 0.5, 5, {})["passed"]

def test_slice_drop_gated_only_when_big_enough():
    base = sc(ROWS)
    worse = [dict(r, predicted="y") if r["id"] == "7" else r for r in ROWS]  # slice b (n=2)
    v = gate.compare(sc(worse), base, 1.0, 0.05, 5, {})
    assert v["passed"] and any("not gated" in n for n in v["notes"])
    v = gate.compare(sc(worse), base, 1.0, 0.05, 2, {})
    assert not v["passed"] and "slice `d=b`" in v["failures"][0]

def test_improvement_and_new_slice_reported():
    base = sc(ROWS[:6])
    better = [dict(r, predicted="x") for r in ROWS]
    v = gate.compare(sc(better), base, 0.02, 0.05, 5, {})
    assert v["passed"] and v["improvements"] and any("new slice" in n for n in v["notes"])

def test_render_has_marker_and_delta():
    base = sc(ROWS)
    cur = sc([dict(r, predicted="x") for r in ROWS])
    md = gate.render(cur, base, gate.compare(cur, base, 0.02, 0.05, 5, {}))
    assert md.startswith(gate.MARKER) and "+0.250" in md and "✅" in md

def test_bad_inputs(tmp_path):
    p = tmp_path / "p.jsonl"
    p.write_text('{"id": 1}\n{"id": 1}\n', encoding="utf-8")
    with pytest.raises(SystemExit):
        gate.load_jsonl(p)
    with pytest.raises(SystemExit):
        gate.parse_thresholds("exact>0.5")
    with pytest.raises(SystemExit):
        gate.score([{"id": 1}], metrics.resolve(["exact"]), "arabic")

def test_cli_end_to_end(tmp_path, monkeypatch):
    p = tmp_path / "p.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in ROWS), encoding="utf-8")
    out = tmp_path / "gh_out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    base = tmp_path / "base.json"
    assert main(["--predictions", str(p), "--write-baseline", str(base), "--out-dir", str(tmp_path / "o")]) == 0
    assert "passed=true" in out.read_text()
    worse = [dict(r, predicted="y") for r in ROWS]
    p.write_text("\n".join(json.dumps(r) for r in worse), encoding="utf-8")
    assert main(["--predictions", str(p), "--baseline", str(base), "--out-dir", str(tmp_path / "o")]) == 1
    assert "Why it failed" in (tmp_path / "summary").read_text(encoding="utf-8")
