from evaluation.answer_key import PAGE, differences, load, page, pairs, symbol_pairs

KEY = load()


def test_every_paper_answers_every_question_with_proof():
    assert len(pairs(KEY)) == 21
    for paper in KEY["papers"].values():
        assert list(paper["answers"]) == list(KEY["questions"])
        assert set(paper["symbols"]) <= set(KEY["symbols"])
        for value, *proof in paper["answers"].values():
            assert value and proof and set(proof) <= set(paper["lines"])


def test_pairs():
    assert differences(KEY, "adam", "adamw") == {
        "weight_decay": ("no", "yes"),
        "step_size": ("constant", "constant times a schedule"),
    }
    assert symbol_pairs(KEY, "adam", "lion")["m_decay"] == ("\\beta_1", "\\beta_2")
    assert "v" not in symbol_pairs(KEY, "adam", "adabelief")
    assert all(differences(KEY, *pair) for pair in pairs(KEY))


def test_the_page_is_up_to_date():
    assert PAGE.read_text(encoding="utf-8") == page(KEY)
