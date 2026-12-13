# arabic-eval-gate: plan

A GitHub Action that scores an LLM/RAG system's predictions against a golden set, compares the scores to a committed baseline, posts a table on the PR, and fails the check when quality drops. It normalises Arabic text before comparing and breaks every metric down by slice (dialect, category…).

## 1. What exists today (Waha + Raddad)

| | Waha (arabic-merchant-rag) | Raddad (whatsapp-ai-agent-ar) |
|---|---|---|
| Golden set | `evals/golden/v0.jsonl` (id, dialect, question, gold chunk ids) + held-out CSV | `eval/questions.jsonl` + `dev_extra.jsonl` (q, expected label), hidden, MASSIVE OOS |
| Metric | recall@5, MRR@10, per dialect | label accuracy per category, confident-wrong count |
| Gate | `thresholds.json` → `min_recall@5` hard floor | `--min-dev 0.78` CLI flag |
| PR feedback | none (JSON artifact only) | none (stdout only) |
| Baseline diff | none: only an absolute floor | none |

The two repos each wrote their own scorer, and each has an absolute floor that someone must remember to raise. Neither tells the PR author *which slice* got worse.

## 2. Survey: what the gap is

| Tool | What it does in CI | Why it does not cover this |
|---|---|---|
| promptfoo-action | before/after prompt eval on PRs | needs a promptfoo config + LLM providers; asserts per test case; no Arabic normalisation |
| DeepEval / Ragas | pytest wrapper / `evaluate()` | LLM-judge metrics (API key, cost, nondeterminism); baseline diff + PR comment is DIY |
| Braintrust / Langfuse actions | experiment comparison comment | hosted platform account required |
| Small projects (Evalgate, raggate) | baseline vs PR with tolerance | young; no per-slice gating; no Arabic text handling |

**Gap:** a **zero-key, deterministic, dependency-free** gate that works on a predictions file any system can write, with **Arabic-aware matching** and **per-slice regression gating** (e.g. "Egyptian recall dropped 7 points even though overall held"). No account, no LLM judge, runs in ~1 s.

## 3. Design

**Contract:** the repo runs its own system and writes `predictions.jsonl`, one row per golden item:

```json
{"id": "s01-egy", "slices": {"dialect": "egy"}, "expected": "15 يومًا", "predicted": "15 يوم",
 "gold_ids": ["store/returns#1"], "retrieved": ["store/returns#1", "..."], "citations": ["store/returns#1"]}
```

All fields except `id` are optional; a metric is computed only over rows that have its fields.

### action.yml inputs
| Input | Default | Meaning |
|---|---|---|
| `predictions` | required | path to JSONL |
| `metrics` | `exact` | comma list: `exact`, `f1`, `recall@k`, `mrr`, `citation`, `semantic` |
| `baseline` | `''` | committed baseline JSON; missing = report only |
| `tolerance` | `0.02` | max allowed absolute drop vs baseline, overall |
| `slice-tolerance` | `0.05` | max drop per slice (slices are smaller, so noisier) |
| `min-slice-size` | `5` | slices smaller than this are reported, not gated |
| `thresholds` | `''` | absolute floors, `exact>=0.78,recall@5>=0.75` |
| `normalize` | `arabic` | `arabic` / `basic` / `none` |
| `semantic-model` / `semantic-threshold` | `''` / `0.8` | optional sentence-transformers model |
| `comment` | `true` | upsert one PR comment (skipped on forks / no token) |
| `github-token` | `${{ github.token }}` | |
| `write-baseline` | `''` | path: write current scores as the new baseline (for `main` pushes) |

### Outputs
`passed` (true/false), `report` (markdown path), `scores` (JSON path). It also writes the step summary.

### Metrics
- **exact:** normalised equality against any accepted answer (`expected` may be a list).
- **f1:** token-level F1 after normalisation (SQuAD style), max over accepted answers.
- **recall@k / mrr:** first gold id within the top-k `retrieved`. A doc-level gold id (no `#`) matches any chunk of that doc, which is the Waha rule.
- **citation:** the share of rows whose cited ids are non-empty and all inside `gold_ids`.
- **semantic:** cosine ≥ threshold with an optional embedding model. It is the only metric with a dependency, so it is lazily imported.

### Arabic normalisation
Strips tashkeel and tatweel, unifies alef forms `إأآٱ→ا`, `ى→ي`, `ة→ه`, `ؤ→و`, `ئ→ي`, maps Arabic-Indic and Persian digits to ASCII, removes Arabic and Latin punctuation, casefolds, and collapses whitespace. Every rule is unit-tested and documented, so users know what is counted as equal.

### Baseline comparison
A baseline is a scores JSON (`overall` and `slices`) committed to the repo and refreshed on `main` with `write-baseline`. The check fails if:
- an overall metric drops by more than `tolerance`; or
- a gated slice drops by more than `slice-tolerance`; or
- any floor in `thresholds` is broken.

It reports regressions, improvements, and new or missing slices.

### PR comment
One comment, found by a hidden marker and edited in place. It has a ✅/❌ headline, a table of metric | baseline | PR | Δ, then a per-slice table with only the changed cells bolded, and a "why it failed" list.

## 4. Phases and done-criteria

| # | Phase | Done when |
|---|---|---|
| P1 | Core: normalise, metrics, scoring, compare, report (stdlib Python) | `pytest` green locally; it covers every normalisation rule, every metric, and the pass/fail edges of compare |
| P2 | Action wrapper: `action.yml` composite, CLI, step summary, PR comment upsert | self-test workflow runs the action on `examples/` in its own CI: one job expected to pass, one expected to fail (checked with `continue-on-error` + an assertion) |
| P3 | Repo hygiene: MIT, CI badge, gitleaks with fetch-depth 0, `.env.example` (none needed: noted), topics, tag `v1.0.0` + moving `v1` | CI green on GitHub |
| P4 | Adoption: Waha (retrieval: recall@5, mrr, by dialect) and Raddad (labels: exact, by category) emit `predictions.jsonl`, commit a baseline, call `Cavendish02/arabic-eval-gate@v1` | both repos' CI is green with the action; the numbers match each repo's existing `results.md` (verified by rerunning) |
| P5 | Docs: README as a case study (one-liner, badge, screenshot of a real PR comment, results, how it works, engineering highlights, what didn't work, run it, my role, author) | every number in the README comes from a CI run |
| P6 | Marketplace listing: `branding` in action.yml, unique name, release notes | ready. Publishing needs a public repo plus a click in the release UI, so **ask Mohammed first** |
| P7 | Two LinkedIn post drafts | in `docs/linkedin-drafts.md`, not published |

## 5. Rules
- Raddad's **hidden** set never goes through the action: its per-row output would show its errors. Only dev and MASSIVE are fed in.
- The repo stays private until gitleaks, CI, licence and release are all in place. Then ask before making it public.
- $0: no API keys and no hosted services.
