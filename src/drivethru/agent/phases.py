"""Order phases and the transition table that moves between them.

Only code moves the order between phases (PLAN rule 6). The model can
suggest an action, but `next_phase` decides whether it is allowed, so the
order can never reach DONE without passing the read-back check.
"""

from enum import Enum


class OrderPhase(Enum):
    TAKING_ITEMS = "taking_items"
    CONFIRMING_END = "confirming_end"  # "anything else?" is pending
    READ_BACK = "read_back"  # full order and total read out, awaiting yes
    DONE = "done"


class PhaseEvent(Enum):
    END_ITEMS = "end_items"  # customer is finished (agent sent read-back)
    NO_MORE_ITEMS = "no_more_items"  # "no" to "anything else?"
    MORE_ITEMS = "more_items"  # "yes" to "anything else?"
    ITEM_CHANGED = "item_changed"  # an item was added or changed; ask "anything else?"
    CONFIRM = "confirm"  # "yes" to the read-back
    CORRECT = "correct"  # anything but yes to the read-back


class PhaseError(Exception):
    """A phase event that is not allowed from the current phase."""


_T = OrderPhase
_E = PhaseEvent

TRANSITIONS: dict[tuple[OrderPhase, PhaseEvent], OrderPhase] = {
    (_T.TAKING_ITEMS, _E.ITEM_CHANGED): _T.CONFIRMING_END,
    (_T.TAKING_ITEMS, _E.END_ITEMS): _T.READ_BACK,
    (_T.CONFIRMING_END, _E.MORE_ITEMS): _T.TAKING_ITEMS,
    (_T.CONFIRMING_END, _E.NO_MORE_ITEMS): _T.READ_BACK,
    (_T.READ_BACK, _E.CONFIRM): _T.DONE,
    # A correction reopens the order, so it goes back through the closing check.
    (_T.READ_BACK, _E.CORRECT): _T.TAKING_ITEMS,
}


def next_phase(phase: OrderPhase, event: PhaseEvent) -> OrderPhase:
    """Return the phase after `event`, or raise `PhaseError` if it is not allowed."""
    try:
        return TRANSITIONS[(phase, event)]
    except KeyError:
        raise PhaseError(
            f"cannot {event.value} while {phase.value}"
        ) from None
