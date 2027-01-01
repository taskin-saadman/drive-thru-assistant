"""Yes/no reading for the two gates: "anything else?" and the read-back.

Exact keyword phrases are the primary classifier. Anything else returns
`None`, and the agent then asks the LLM for a single label (PLAN decision:
keywords first, LLM only when unsure). Code still decides every transition.
"""

import re
from enum import Enum


class Answer(Enum):
    YES = "yes"
    NO = "no"
    UNSURE = "unsure"


#read-only sets of phrases, so we can use `in` for fast matching
_YES_PHRASES = frozenset({
    "yes", "yeah", "yep", "yup", "sure", "ok", "okay", "alright", "correct",
    "right", "that's right", "thats right", "that is right", "that's correct",
    "thats correct", "perfect", "confirmed", "sounds good",
})
_NO_PHRASES = frozenset({
    "no", "nope", "nah", "no thanks", "that's all", "thats all", "that is all",
    "that's it", "thats it", "nothing else", "nothing more", "that's everything",
    "thats everything", "all", "none",
})
_TRAILING_POLITENESS = re.compile(r"\s+(thanks|thank you|please)$") #e.g. "no thanks please" -> "no"


def _normalise(text: str) -> str:
    """Lowercase, remove punctuation, and strip polite tails.

    Digits stay: "yeah, 20" asks for a quantity and is not a plain yes.
    """
    text = text.lower().replace("\u2019", "'")
    text = re.sub(r"[^a-z0-9' ]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    previous = None
    while previous != text:  # strip "no thanks please" style tails
        previous, text = text, _TRAILING_POLITENESS.sub("", text)
    return text


_NUMBER = re.compile(
    r"\d|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"(thir|four|fif|six|seven|eigh|nine)teen|(twen|thir|for|fif|six|seven|eigh|nine)ty|"
    r"dozen|double)\b"
)


def has_number(text: str) -> bool:
    """True if the text holds a number, as digits or a word, so it may be a quantity."""
    return _NUMBER.search(text.lower()) is not None


def keyword_answer(text: str) -> Answer | None:
    """Return YES or NO when the whole utterance is a known phrase, else None.

    Mixed utterances ("no, change the fries") are not matched here, because
    the words after the yes or no carry the customer's real answer.
    """
    phrase = _normalise(text)
    if phrase in _YES_PHRASES:
        return Answer.YES
    if phrase in _NO_PHRASES:
        return Answer.NO
    return None


_YES_LABELS = frozenset({"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "correct", "right"})
_NO_LABELS = frozenset({"no", "nope", "nah"})


def parse_label(reply: str) -> Answer:
    """Turn the model's reply to a classify call into YES, NO or UNSURE.

    The model is asked for one word, but the reply is read leniently:
    - Only the first word counts, lowercased and stripped of leading space,
      so "Yes." and "no, they want changes" are read as YES and NO.
    - The first word must be one of the single-word yes or no answers that the
      keyword matcher also accepts (for example "nope" is NO, "yeah" is YES).
      Multi-word phrases such as "that's all" are not labels. Any other word,
      including "unsure", returns UNSURE.
    - An empty or non-text reply returns UNSURE.

    UNSURE makes the agent re-ask, so a bad label cannot move the phase.
    """
    match = re.match(r"\s*([a-z]+)", reply.lower())
    if not match:
        return Answer.UNSURE
    word = match.group(1)
    if word in _YES_LABELS:
        return Answer.YES
    if word in _NO_LABELS:
        return Answer.NO
    return Answer.UNSURE
