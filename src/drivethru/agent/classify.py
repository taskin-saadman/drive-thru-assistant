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
_TRAILING_POLITENESS = re.compile(r"\s+(thanks|thank you|please)$")


def _normalise(text: str) -> str:
    text = text.lower().replace("\u2019", "'")
    text = re.sub(r"[^a-z' ]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    previous = None
    while previous != text:  # strip "no thanks please" style tails
        previous, text = text, _TRAILING_POLITENESS.sub("", text)
    return text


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


def parse_label(reply: str) -> Answer:
    """Read the LLM's one-word label. Anything unclear counts as UNSURE."""
    match = re.match(r"\s*([a-z]+)", reply.lower())
    if match and match.group(1) in ("yes", "no"):
        return Answer(match.group(1))
    return Answer.UNSURE
