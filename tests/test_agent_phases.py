import pytest

from drivethru.agent.phases import TRANSITIONS, OrderPhase, PhaseError, PhaseEvent, next_phase

T = OrderPhase.TAKING_ITEMS
C = OrderPhase.CONFIRMING_END
R = OrderPhase.READ_BACK
D = OrderPhase.DONE


@pytest.mark.parametrize(
    ("phase", "event", "expected"),
    [
        (T, PhaseEvent.ITEM_CHANGED, C),
        (T, PhaseEvent.END_ITEMS, R),
        (C, PhaseEvent.MORE_ITEMS, T),
        (C, PhaseEvent.NO_MORE_ITEMS, R),
        (R, PhaseEvent.CONFIRM, D),
        (R, PhaseEvent.CORRECT, T),
    ],
)
def test_allowed_transitions(phase, event, expected):
    """Each allowed (phase, event) pair moves to the expected phase."""
    assert next_phase(phase, event) is expected


def test_order_cannot_reach_done_without_read_back():
    """DONE is reachable only from READ_BACK, so the read-back check always runs.

    Must hold: every transition into DONE starts in READ_BACK.
    """
    sources = [phase for (phase, _event), target in TRANSITIONS.items() if target is D]
    assert sources == [R]


@pytest.mark.parametrize(
    ("phase", "event"),
    [
        (T, PhaseEvent.CONFIRM),  # "yes" to the read-back before any read-back
        (T, PhaseEvent.NO_MORE_ITEMS),  # "no" to "anything else?" that was never asked
        (C, PhaseEvent.CONFIRM),  # skipping the read-back
        (C, PhaseEvent.END_ITEMS),
        (R, PhaseEvent.ITEM_CHANGED),
        (R, PhaseEvent.NO_MORE_ITEMS),
        (D, PhaseEvent.CORRECT),  # a closed order cannot be reopened by an event
        (D, PhaseEvent.CONFIRM),
    ],
)
def test_disallowed_transitions_raise(phase, event):
    """Any pair not in the table raises `PhaseError` and names the event."""
    with pytest.raises(PhaseError, match=event.value):
        next_phase(phase, event)
