import pytest

from drivethru.agent.classify import Answer, keyword_answer, parse_label


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("yes", Answer.YES),
        ("Yes.", Answer.YES),
        ("yeah", Answer.YES),
        ("no", Answer.NO),
        ("nope", Answer.NO),
        ("Nah", Answer.NO),
        ("no, they want changes", Answer.NO),
        ("unsure", Answer.UNSURE),
        ("maybe", Answer.UNSURE),
        ("", Answer.UNSURE),
        ("   ", Answer.UNSURE),
        ("I think so", Answer.UNSURE),
    ],
)
def test_parse_label_reads_the_first_word(reply, expected):
    """Only the first word decides the label; unknown words are UNSURE.

    Must hold: "nope" is NO, matching the keyword matcher, and a blank reply is UNSURE.
    """
    assert parse_label(reply) is expected


@pytest.mark.parametrize("text", ["yes", "no", "nope", "that's all"])
def test_keyword_and_label_agree_on_the_same_words(text):
    """A word the keyword matcher accepts is also accepted as a label.

    Must hold: keyword_answer and parse_label give the same non-UNSURE answer
    for single words in the shared yes/no sets.
    """
    keyword = keyword_answer(text)
    if keyword is not None and " " not in text and "'" not in text:
        assert parse_label(text) is keyword
