"""Per-row metrics. Each returns a float in [0, 1], or None when the row lacks the fields it needs."""
from __future__ import annotations

import os
import re
from collections import Counter
from typing import Callable

from .normalize import normalize, tokens


def _answers(row: dict) -> list[str]:
    exp = row.get("expected")
    if exp is None:
        return []
    return [str(e) for e in (exp if isinstance(exp, list) else [exp])]


def exact(row: dict, mode: str) -> float | None:
    answers = _answers(row)
    if not answers or "predicted" not in row:
        return None
    pred = normalize(str(row["predicted"]), mode)
    return float(any(normalize(a, mode) == pred for a in answers))


def f1(row: dict, mode: str) -> float | None:
    answers = _answers(row)
    if not answers or "predicted" not in row:
        return None
    p = tokens(str(row["predicted"]), mode)
    best = 0.0
    for a in answers:
        g = tokens(a, mode)
        if not p and not g:
            return 1.0
        common = sum((Counter(p) & Counter(g)).values())
        if common:
            prec, rec = common / len(p), common / len(g)
            best = max(best, 2 * prec * rec / (prec + rec))
    return best


def _match(gold: str, got: str) -> bool:
    """A doc-level gold id (no '#') matches any chunk of that doc."""
    return got == gold or ("#" not in gold and got.split("#")[0] == gold)


def first_rank(row: dict) -> int | None | bool:
    """1-based rank of the first relevant retrieved id; None if not found; False if row is not a retrieval row."""
    gold, got = row.get("gold_ids"), row.get("retrieved")
    if not gold or got is None:
        return False
    for rank, g in enumerate(got, 1):
        if any(_match(x, g) for x in gold):
            return rank
    return None


def recall_at(k: int) -> Callable[[dict, str], float | None]:
    def fn(row: dict, mode: str) -> float | None:
        r = first_rank(row)
        return None if r is False else float(r is not None and r <= k)
    return fn


def mrr(row: dict, mode: str) -> float | None:
    r = first_rank(row)
    return None if r is False else (1.0 / r if r else 0.0)


def citation(row: dict, mode: str) -> float | None:
    """1 if the answer cites at least one source and every cited id is relevant."""
    gold, cited = row.get("gold_ids"), row.get("citations")
    if not gold or cited is None:
        return None
    return float(bool(cited) and all(any(_match(g, c) for g in gold) for c in cited))


def http_encoder(base_url: str, model: str, api_key: str = ""):
    """Any OpenAI-compatible /embeddings endpoint (hosted provider, Ollama, vLLM...). Stdlib only."""
    import json
    import urllib.request

    def encode(texts: list[str]) -> list[list[float]]:
        req = urllib.request.Request(base_url.rstrip("/") + "/embeddings", method="POST",
                                     data=json.dumps({"model": model, "input": texts}).encode(),
                                     headers={"Content-Type": "application/json",
                                              **({"Authorization": f"Bearer {api_key}"} if api_key else {})})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read())["data"]
        return [d["embedding"] for d in sorted(data, key=lambda d: d["index"])]
    return encode


class Semantic:
    """Cosine similarity >= threshold with a sentence-transformers model (optional dependency)."""

    def __init__(self, model: str, threshold: float, encoder=None):
        self.threshold = threshold
        if encoder is None and os.environ.get("EVALGATE_EMBED_URL"):
            encoder = http_encoder(os.environ["EVALGATE_EMBED_URL"], model,
                                   os.environ.get("EVALGATE_EMBED_API_KEY", ""))
        if encoder is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as e:  # pragma: no cover - depends on environment
                raise SystemExit("metric 'semantic' needs: pip install sentence-transformers") from e
            encoder = SentenceTransformer(model).encode
        self.encode = encoder

    def __call__(self, row: dict, mode: str) -> float | None:
        answers = _answers(row)
        if not answers or "predicted" not in row:
            return None
        vecs = self.encode([normalize(str(row["predicted"]), mode)] + [normalize(a, mode) for a in answers])
        p = vecs[0]

        def cos(a, b):
            num = sum(x * y for x, y in zip(a, b))
            den = (sum(x * x for x in a) ** 0.5) * (sum(y * y for y in b) ** 0.5)
            return num / den if den else 0.0
        return float(max(cos(p, v) for v in vecs[1:]) >= self.threshold)


def resolve(names: list[str], semantic_model: str = "", semantic_threshold: float = 0.8, encoder=None) -> dict:
    out = {}
    for name in names:
        if name == "exact":
            out[name] = exact
        elif name == "f1":
            out[name] = f1
        elif name == "mrr":
            out[name] = mrr
        elif name == "citation":
            out[name] = citation
        elif m := re.fullmatch(r"recall@(\d+)", name):
            out[name] = recall_at(int(m.group(1)))
        elif name == "semantic":
            out[name] = Semantic(semantic_model or "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
                                 semantic_threshold, encoder)
        else:
            raise SystemExit(f"unknown metric {name!r}: use exact, f1, recall@K, mrr, citation, semantic")
    return out
