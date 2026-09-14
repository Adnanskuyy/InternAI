import pytest

from scripts.evaluate_retrieval import _select_scored, aggregate_by_language, main, mean


def test_mean_empty_is_zero():
    assert mean([]) == 0.0
    assert mean([0.5, 1.0]) == 0.75


def _row(qid, lang, retrieved, grades):
    return {
        "id": qid, "language": lang, "retrieved": retrieved,
        "expected": ["quran:2:183"], "grades": grades,
    }


def test_aggregate_by_language_metrics():
    rows = [
        _row("Q01", "id", ["quran:2:183", "bukhari:book-4:row-6"], {"quran:2:183": 3}),
        _row("Q03", "en", ["bukhari:book-4:row-6"], {"quran:2:183": 3}),
    ]
    agg = aggregate_by_language(rows, top_k=10)
    assert set(agg) == {"id", "en"}
    id_row = agg["id"]
    assert id_row["recall@10"] == 1.0 and id_row["mrr@10"] == 1.0
    assert id_row["hit_rate@10"] == 1.0 and id_row["precision@5"] == 0.2
    assert 0.0 < id_row["ndcg@10"] <= 1.0
    assert agg["en"]["recall@10"] == 0.0


def test_aggregate_by_language_dynamic_labels():
    rows = [_row("Q01", "id", ["quran:2:183", "x1", "x2", "x3", "x4", "x5"], {"quran:2:183": 3})]
    agg = aggregate_by_language(rows, top_k=5)
    id_row = agg["id"]
    assert id_row["recall@5"] == 1.0
    assert id_row["mrr@5"] == 1.0 and id_row["hit_rate@5"] == 1.0
    assert id_row["precision@5"] == 0.2
    assert "recall@10" not in id_row and "mrr@10" not in id_row


def test_select_scored_mixed_keeps_nonempty_and_counts_skipped():
    questions = [
        {"id": "Q01", "expected": ["quran:2:183"]},
        {"id": "Q02", "expected": []},
        {"id": "Q03", "expected": ["bukhari:book-1:row-1"]},
    ]
    scored, skipped = _select_scored(questions)
    assert [q["id"] for q in scored] == ["Q01", "Q03"]
    assert skipped == 1


def test_select_scored_all_empty_returns_none_and_len():
    questions = [{"id": "Q01", "expected": []}, {"id": "Q02", "expected": []}]
    assert _select_scored(questions) == ([], 2)


def test_select_scored_all_scored_returns_all_and_zero():
    questions = [{"id": "Q01", "expected": ["quran:2:183"]}, {"id": "Q02", "expected": ["a"]}]
    scored, skipped = _select_scored(questions)
    assert scored == questions
    assert skipped == 0


def test_main_rejects_unknown_mode():
    with pytest.raises(SystemExit) as exc:
        main(["--mode", "fused"])
    assert exc.value.code == 2  # argparse error exit code


def test_main_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    assert "mode" in capsys.readouterr().out


def test_build_detector_once_convention():
    # regression guard: probe eval and retrieval share one detector instance
    import inspect
    from scripts import evaluate_retrieval as cli
    src = inspect.getsource(cli.main) + inspect.getsource(cli.run_retrieval_eval)
    assert "build_detector(" in src
    assert src.count("build_surah_aliases(") == 0  # aliases built only inside build_detector


def test_compose_slug_combinations():
    from scripts.evaluate_retrieval import compose_slug
    assert compose_slug("dense", "golden", "none", "none") == "dense"
    assert compose_slug("dense", "detected", "none", "none") == "dense-detected"
    assert compose_slug("dense+sparse", "golden", "sparse", "none") == "dense-sparse-expanded"
    assert compose_slug("sparse", "golden", "sparse", "none") == "sparse-expanded"
    assert compose_slug("dense", "golden", "none", "id") == "dense-ar-id"
    assert compose_slug("dense", "detected", "sparse", "en") == "dense-detected-expanded-ar-en"


def test_compose_slug_norm_suffix():
    from scripts.evaluate_retrieval import compose_slug
    assert compose_slug("dense", "golden", "none", "none", "off") == "dense"
    assert compose_slug("dense", "golden", "none", "none", "light") == "dense-normlight"
    assert compose_slug("sparse", "golden", "none", "none", "full") == "sparse-normfull"
    assert compose_slug("dense+sparse", "detected", "sparse", "en", "light") == \
        "dense-sparse-detected-expanded-ar-en-normlight"


def test_routing_lang_modes():
    from scripts.evaluate_retrieval import routing_lang
    assert routing_lang("What are the five pillars of Islam?", "en", "golden") == "en"
    assert routing_lang("What are the five pillars of Islam?", "id", "detected") == "en"
    assert routing_lang("ما هي فرائض الوضوء؟", "ar", "detected") == "ar"


def test_detection_by_language():
    from scripts.evaluate_retrieval import detection_by_language
    rows = [
        {"language": "id", "detected_lang": "id"},
        {"language": "id", "detected_lang": "id"},
        {"language": "en", "detected_lang": "id"},
    ]
    assert detection_by_language(rows) == {"en": 0.0, "id": 1.0}


def test_main_rejects_expansion_without_sparse_mode():
    with pytest.raises(SystemExit) as exc:
        main(["--expansion", "sparse", "--mode", "dense"])
    assert exc.value.code == 2


def test_collect_ar_texts_by_lang_source():
    from scripts.evaluate_retrieval import collect_ar_texts
    questions = [
        {"question": "ما هي فرائض الوضوء؟", "language": "ar"},
        {"question": "Bagaimana cara wudhu?", "language": "id"},
        {"question": "What are the five pillars of Islam?", "language": "en"},
    ]
    golden = collect_ar_texts(questions, "golden")
    assert golden == ["ما هي فرائض الوضوء؟"]
    detected = collect_ar_texts(questions, "detected")
    assert "What are the five pillars of Islam?" not in detected
    assert golden[0] in detected  # ar detected by script regardless of mode


def test_main_rejects_bad_ar_translate(monkeypatch):
    with pytest.raises(SystemExit) as exc:
        main(["--ar-translate", "fr"])
    assert exc.value.code == 2


def test_compose_slug_fusion_and_rerank():
    from scripts.evaluate_retrieval import compose_slug

    assert compose_slug("dense+sparse", "golden", "none", "none", fusion="rrf") == \
        "dense-sparse-rrf"
    assert compose_slug("dense+sparse", "golden", "none", "none",
                        fusion="rrf", rerank=True) == "dense-sparse-rrf-rerank"
    assert compose_slug("dense+sparse", "golden", "none", "none",
                        fusion="interleave") == "dense-sparse-interleave"
    # no fusion/rerank -> unchanged legacy slugs
    assert compose_slug("dense", "golden", "none", "none") == "dense"
    assert compose_slug("dense+sparse", "golden", "none", "none") == "dense-sparse"


def test_main_rejects_fusion_without_sparse_mode():
    with pytest.raises(SystemExit) as exc:
        main(["--fusion", "rrf", "--mode", "dense"])
    assert exc.value.code == 2


def test_main_rejects_rerank_without_sparse_mode():
    with pytest.raises(SystemExit) as exc:
        main(["--rerank", "--mode", "dense"])
    assert exc.value.code == 2


def test_main_rejects_unknown_fusion():
    with pytest.raises(SystemExit) as exc:
        main(["--fusion", "bogus"])
    assert exc.value.code == 2


def test_main_rejects_rerank_with_sparse_only_mode():
    with pytest.raises(SystemExit) as exc:
        main(["--rerank", "--mode", "sparse"])
    assert exc.value.code == 2


def test_main_rejects_interleave_fusion_with_rerank():
    with pytest.raises(SystemExit) as exc:
        main(["--fusion", "interleave", "--rerank", "--mode", "dense+sparse"])
    assert exc.value.code == 2
