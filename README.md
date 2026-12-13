# arabic-eval-gate

**A GitHub Action that fails the pull request when your LLM or RAG system gets worse, overall or for one dialect, and posts a table on the PR that shows where.**

[![ci](https://github.com/Cavendish02/arabic-eval-gate/actions/workflows/ci.yml/badge.svg)](https://github.com/Cavendish02/arabic-eval-gate/actions/workflows/ci.yml)
[![Marketplace](https://img.shields.io/badge/Marketplace-arabic--eval--gate-blue?logo=github)](https://github.com/marketplace/actions/arabic-aware-llm-eval-gate)

![The comment the action posted on Wāha's pull request (real run)](docs/pr-comment.png)

No API key, no LLM judge, no hosted account, and no dependencies (plain Python stdlib). The check takes about a second.

## Results: used in two real projects

| Project | What it gates | Golden set | Metrics | Baseline today |
| --- | --- | --- | --- | --- |
| [Wāha](https://github.com/Cavendish02/arabic-merchant-rag): Arabic e-commerce RAG | retrieval | 42 verified questions, 14 per dialect (MSA, Gulf, Egyptian) | recall@5, MRR | recall@5 0.786 (MSA 0.929 · Gulf 0.786 · Egyptian 0.643) |
| [Raddad](https://github.com/Cavendish02/whatsapp-ai-agent-ar): WhatsApp assistant | intent routing | 300 rows: dev 200 + 100 out-of-scope from Amazon MASSIVE (the hidden set is never sent) | exact label match, by category and set | 0.860 overall (dev 0.800 · MASSIVE 0.980 · FAQ 0.739 · booking 0.933) |

Wāha already had a recall@5 ≥ 0.75 floor. Losing **one** Egyptian question (recall 0.643 → 0.571) leaves overall recall at 0.762, so the floor still passes. The gate fails it, naming `dialect=egy`. This was checked by editing one row of Wāha's real predictions and rerunning.

Both baselines are copied from real CI runs. They match each project's own `results.md` (Wāha 0.786 / 0.662; Raddad dev 160/200, MASSIVE 98/100). The weakest slices are visible at a glance: Egyptian retrieval in Wāha, and FAQ routing in Raddad.

## How it works

1. Your CI runs your own system on your golden set and writes `predictions.jsonl`, one row per question:

   ```json
   {"id": "s01-egy", "slices": {"dialect": "egy"},
    "expected": "15 يومًا", "predicted": "١٥ يوما",
    "gold_ids": ["store/returns#1"], "retrieved": ["store/returns#1", "store/shipping#2"],
    "citations": ["store/returns#1"]}
   ```

   Every field except `id` is optional. A metric uses only the rows that have its fields.

2. The action scores the rows, compares them with a baseline you commit, and fails if:
   - any metric drops by more than `tolerance`;
   - any slice with at least `min-slice-size` rows drops by more than `slice-tolerance`;
   - any floor in `thresholds` is broken.
3. It writes the step summary and upserts **one** PR comment (edited in place on every push). On a fork PR it skips the comment, because the token is read-only there.

```yaml
permissions: { contents: read, pull-requests: write }
steps:
  - run: python -m my_eval --predictions predictions.jsonl
  - uses: Cavendish02/arabic-eval-gate@v1
    with:
      predictions: predictions.jsonl
      metrics: exact,f1,recall@5,mrr,citation
      baseline: eval/gate-baseline.json
      thresholds: recall@5>=0.75
      # on main, refresh the baseline: write-baseline: eval/gate-baseline.json
```

### Metrics
| Metric | Per row |
| --- | --- |
| `exact` | normalised prediction equals any accepted answer (`expected` may be a list) |
| `f1` | token F1 after normalisation (SQuAD style), best over accepted answers |
| `recall@K` / `mrr` | rank of the first `retrieved` id that is in `gold_ids`; a doc-level gold id (no `#`) matches any chunk of that doc |
| `citation` | the answer cites at least one source **and** every cited id is relevant |
| `semantic` | cosine ≥ `semantic-threshold`, using any OpenAI-compatible `/embeddings` endpoint set in `EVALGATE_EMBED_URL` (see `.env.example`); optional |

### Arabic normalisation (`normalize: arabic`, the default)
| Rule | Example |
| --- | --- |
| remove diacritics (tashkeel, tanween) and tatweel | `مُحَمَّد`, `جمـــيل` → `محمد`, `جميل` |
| unify alef forms | `إ أ آ ٱ` → `ا` |
| ى→ي, ة→ه, ؤ→و, ئ→ي | `مستشفى` = `مستشفي` |
| Arabic-Indic and Persian digits → ASCII | `١٥` = `15` |
| remove Arabic and Latin punctuation, casefold, collapse spaces | `نعم، شكراً؟!` = `نعم شكرا` |

`basic` keeps only the last row, and `none` compares raw strings. Each rule has a test in `tests/test_normalize.py`.

### Inputs and outputs
See [`action.yml`](action.yml). Outputs: `passed`, `report` (markdown path), `scores` (JSON path).

## Engineering highlights
- **Decoupled by a file contract.** The action never runs your model, so it works with any stack (LangChain, plain HTTP, a fine-tuned classifier) and costs nothing to run.
- **Gates slices, not just the average.** Small slices are reported but not gated (`min-slice-size`), so 3-row slices do not make CI flaky.
- **The action tests itself in CI.** One job must pass, and another feeds in a deliberate regression and asserts that the gate fails (`self-test-regression`).
- **Commenting can never break the gate.** API errors become a warning, and fork PRs are detected and skipped.
- **Hidden sets stay hidden.** Raddad sends only its dev and out-of-scope sets through the action, because per-row output would expose its hidden-set errors.

## What didn't work / limits
- `semantic` needs an embeddings endpoint. Groq, the free provider these projects use, has none, so neither adopting repo uses `semantic` today. They gate with deterministic metrics only.
- There is no LLM-judge metric (faithfulness, helpfulness) on purpose: it would need a key and adds run-to-run noise. Wāha runs its LLM-judge faithfulness review outside this gate.
- The baseline is a committed file, so somebody has to refresh it after a real improvement. Otherwise small regressions can pile up under the tolerance.

## Run it locally
```bash
python -m evalgate.cli --predictions examples/predictions.jsonl --metrics exact,f1,recall@5,mrr,citation \
  --baseline examples/baseline.json --min-slice-size 1
pip install pytest && pytest -q
```

## My role
Designed and built it end to end: the file contract, metrics, Arabic normalisation rules, baseline and slice gating, the PR comment, the self-testing CI, and adoption in two of my projects.

## Author
Mohammed Abdullah: Full-Stack & AI Engineer · [GitHub](https://github.com/Cavendish02) · MIT licence
