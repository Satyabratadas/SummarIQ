from evaluation.answer_key import load
from evaluation.score import MISSED, RIGHT, UNSURE, WRONG, judge, judge_symbols, read_report
from src.equation_diff import diff
from tests.test_equation_diff import ADAM, ADAMW, paper

QUESTIONS = load()["questions"]


def test_reads_what_a_report_says():
    found = diff(paper(ADAM), paper(ADAMW))
    said = read_report(found, QUESTIONS)
    assert said.pop("weight_decay") == ("no", "yes")
    said.pop("step_size")  # the sample does not define its schedule
    assert set(said.values()) == {"same"}

    for step in found["steps"]:
        if step["status"] == "changed":
            step["status"] = "not sure"
    assert read_report(found, QUESTIONS)["weight_decay"] == UNSURE


def test_reads_steps_that_only_one_paper_has():
    lion = paper(
        r"$g_t = \nabla f(\theta_{t-1})$ $c_t = \beta_1 m_{t-1} + (1-\beta_1) g_t$ "
        r"$\theta_t = \theta_{t-1} - \eta \text{sign}(c_t)$ $m_t = \beta_2 m_{t-1} + (1-\beta_2) g_t$"
    )
    said = read_report(diff(paper(ADAM), lion), QUESTIONS)
    assert {q: v for q, v in said.items() if v != "same"} == {
        "second_average": ("g²", "none"), "m_corrected": ("yes", "no"),
        "second_corrected": ("yes", "no"), "epsilon_update": ("yes", "no"),
        "mixed_gradient": ("no", "yes"), "sign": ("no", "yes"),
    }


def test_judge():
    assert judge(("no", "yes"), ("no", "yes")) == judge("same", None) == RIGHT
    assert judge(("yes", "no"), ("no", "yes")) == judge(("no", "yes"), None) == WRONG
    assert judge("same", ("no", "yes")) == MISSED
    assert judge(UNSURE, None) == judge(UNSURE, ("no", "yes")) == UNSURE


def test_judge_symbols():
    def row(status, x, y):
        return {"status": status, "first": {"symbol": x}, "second": {"symbol": y}}

    rows = [row("same", "a", "b"), row("same", "m", "n"), row("different", "v", "v")]
    truth = {"one": ("a", "b"), "two": ("m", "m"), "three": ("v", "v")}
    assert judge_symbols(rows, truth) == {"one": RIGHT, "two": WRONG, "three": UNSURE}


def test_reads_time_indices():
    later = ADAM.replace(r"\beta_1", r"\beta_{1t}").replace(r"\alpha", r"\alpha_t")
    assert later != ADAM
    said = read_report(diff(paper(ADAM), paper(later)), QUESTIONS)
    assert {q: v for q, v in said.items() if v != "same"} == {
        "step_size": (None, "can change per step"), "beta1_changes": ("no", "yes"),
    }
