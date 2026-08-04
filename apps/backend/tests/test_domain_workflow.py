"""State machine tests — the spec's workflow diagram and rules."""

from app.domain.workflow import WorkflowError, can, transition
from app.domain.workflow import WorkflowEvent as E
from app.domain.workflow import WorkflowState as S


def test_happy_path_through_full_loop():
    state = S.NO_PROJECT
    for event, expected in [
        (E.PROJECT_CREATED, S.PROJECT_READY),
        (E.SYMPTOM_RECORDED, S.OBSERVING),
        (E.DIAGNOSIS_REQUESTED, S.DIAGNOSING),
        (E.TEST_PROPOSED, S.TEST_PROPOSED),
        (E.TEST_STARTED, S.TEST_RUNNING),
        (E.RESULT_RECORDED, S.RESULT_REQUIRED),
        (E.TEST_COMPLETED, S.DIAGNOSING),
        (E.MARKED_WORKING, S.WORKING),
        (E.CHECKPOINT_SAVED, S.CHECKPOINT_SAVED),
    ]:
        state = transition(state, event)
        assert state == expected


def test_cannot_start_second_test_while_running():
    assert not can(S.TEST_RUNNING, E.TEST_STARTED)
    assert not can(S.TEST_RUNNING, E.TEST_PROPOSED)
    assert not can(S.TEST_RUNNING, E.DIAGNOSIS_REQUESTED)


def test_result_required_before_new_test():
    assert not can(S.RESULT_REQUIRED, E.TEST_STARTED)
    assert can(S.RESULT_REQUIRED, E.TEST_COMPLETED)
    assert can(S.RESULT_REQUIRED, E.TEST_CANCELLED)


def test_checkpoint_requires_working():
    for state in (S.OBSERVING, S.DIAGNOSING, S.TEST_RUNNING, S.PROJECT_READY, S.RESULT_REQUIRED):
        assert not can(state, E.CHECKPOINT_SAVED)
    assert can(S.WORKING, E.CHECKPOINT_SAVED)


def test_diagnosis_requires_symptom_first():
    assert not can(S.PROJECT_READY, E.DIAGNOSIS_REQUESTED)
    assert can(S.OBSERVING, E.DIAGNOSIS_REQUESTED)


def test_cancel_returns_to_diagnosing():
    assert transition(S.TEST_RUNNING, E.TEST_CANCELLED) == S.DIAGNOSING
    assert transition(S.TEST_PROPOSED, E.TEST_CANCELLED) == S.DIAGNOSING


def test_illegal_transition_raises_with_explanation():
    try:
        transition(S.TEST_RUNNING, E.CHECKPOINT_SAVED)
    except WorkflowError as error:
        assert "not allowed" in str(error) and "test_running" in str(error)
    else:
        raise AssertionError("expected WorkflowError")


def test_new_symptom_reopens_from_checkpoint():
    assert transition(S.CHECKPOINT_SAVED, E.MARKED_BROKEN) == S.OBSERVING
