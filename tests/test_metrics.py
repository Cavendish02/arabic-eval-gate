import pytest
from evalgate import metrics as M

def test_exact_any_of_list_and_arabic():
    row = {"expected": ["الدفع عند الاستلام", "كاش"], "predicted": "كاش."}
    assert M.exact(row, "arabic") == 1.0
    assert M.exact({"expected": "a", "predicted": "b"}, "arabic") == 0.0
    assert M.exact({"id": 1}, "arabic") is None

def test_f1_partial():
    v = M.f1({"expected": "التوصيل مجاني فوق 200", "predicted": "التوصيل مجاني"}, "arabic")
    assert v == pytest.approx(2 * 1 * 0.5 / 1.5)
    assert M.f1({"expected": "x", "predicted": "y"}, "arabic") == 0.0

def test_recall_mrr_doc_level():
    row = {"gold_ids": ["shipping"], "retrieved": ["a#1", "shipping#3"]}
    assert M.recall_at(1)(row, "") == 0.0
    assert M.recall_at(2)(row, "") == 1.0
    assert M.mrr(row, "") == 0.5
    assert M.mrr({"gold_ids": ["x#1"], "retrieved": ["x#2"]}, "") == 0.0  # chunk-level gold is strict
    assert M.mrr({"predicted": "x"}, "") is None

def test_citation():
    g = {"gold_ids": ["a#1", "b"]}
    assert M.citation({**g, "citations": ["a#1", "b#4"]}, "") == 1.0
    assert M.citation({**g, "citations": ["a#1", "c#1"]}, "") == 0.0
    assert M.citation({**g, "citations": []}, "") == 0.0
    assert M.citation(g, "") is None

def test_semantic_with_fake_encoder():
    enc = lambda texts: [[1.0, 0.0] if "نعم" in t or "اكيد" in t else [0.0, 1.0] for t in texts]
    sem = M.Semantic("fake", 0.8, encoder=enc)
    assert sem({"expected": "نعم", "predicted": "اكيد"}, "arabic") == 1.0
    assert sem({"expected": "نعم", "predicted": "لا"}, "arabic") == 0.0

def test_resolve_unknown():
    with pytest.raises(SystemExit):
        M.resolve(["bleu"])
    assert set(M.resolve(["exact", "recall@10"])) == {"exact", "recall@10"}

def test_http_encoder_used_from_env(monkeypatch):
    import io, json, urllib.request
    monkeypatch.setenv("EVALGATE_EMBED_URL", "http://x/v1")
    seen = {}
    def fake_open(req, timeout):
        seen["url"] = req.full_url
        n = len(json.loads(req.data)["input"])
        return io.BytesIO(json.dumps({"data": [{"index": i, "embedding": [1.0, 0.0]} for i in range(n)]}).encode())
    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    sem = M.Semantic("m", 0.8)
    assert sem({"expected": "a", "predicted": "b"}, "arabic") == 1.0
    assert seen["url"] == "http://x/v1/embeddings"
