"""Explicit diagnostic workflow state machine.

Persisted per project. Every transition is validated here before any service
mutates state; illegal transitions raise ``WorkflowError`` with a
human-readable explanation.
"""

from __future__ import annotations

from enum import StrEnum


class WorkflowState(StrEnum):
    NO_PROJECT = "no_project"
    PROJECT_READY = "project_ready"
    OBSERVING = "observing"
    DIAGNOSING = "diagnosing"
    TEST_PROPOSED = "test_proposed"
    TEST_RUNNING = "test_running"
    RESULT_REQUIRED = "result_required"
    WORKING = "working"
    CHECKPOINT_SAVED = "checkpoint_saved"


class WorkflowEvent(StrEnum):
    PROJECT_CREATED = "project_created"
    SYMPTOM_RECORDED = "symptom_recorded"
    DIAGNOSIS_REQUESTED = "diagnosis_requested"
    TEST_PROPOSED = "test_proposed"
    TEST_STARTED = "test_started"
    RESULT_RECORDED = "result_recorded"
    TEST_COMPLETED = "test_completed"
    TEST_CANCELLED = "test_cancelled"
    MARKED_WORKING = "marked_working"
    MARKED_BROKEN = "marked_broken"
    CHECKPOINT_SAVED = "checkpoint_saved"


class WorkflowError(Exception):
    """Raised when an event is not legal from the current state."""


# state -> event -> next state
_TRANSITIONS: dict[WorkflowState, dict[WorkflowEvent, WorkflowState]] = {
    WorkflowState.NO_PROJECT: {
        WorkflowEvent.PROJECT_CREATED: WorkflowState.PROJECT_READY,
    },
    WorkflowState.PROJECT_READY: {
        WorkflowEvent.SYMPTOM_RECORDED: WorkflowState.OBSERVING,
        WorkflowEvent.MARKED_WORKING: WorkflowState.WORKING,
        WorkflowEvent.MARKED_BROKEN: WorkflowState.OBSERVING,
    },
    WorkflowState.OBSERVING: {
        WorkflowEvent.SYMPTOM_RECORDED: WorkflowState.OBSERVING,
        WorkflowEvent.DIAGNOSIS_REQUESTED: WorkflowState.DIAGNOSING,
        WorkflowEvent.MARKED_WORKING: WorkflowState.WORKING,
    },
    WorkflowState.DIAGNOSING: {
        WorkflowEvent.TEST_PROPOSED: WorkflowState.TEST_PROPOSED,
        WorkflowEvent.SYMPTOM_RECORDED: WorkflowState.OBSERVING,
        WorkflowEvent.DIAGNOSIS_REQUESTED: WorkflowState.DIAGNOSING,
        WorkflowEvent.MARKED_WORKING: WorkflowState.WORKING,
    },
    WorkflowState.TEST_PROPOSED: {
        WorkflowEvent.TEST_STARTED: WorkflowState.TEST_RUNNING,
        WorkflowEvent.TEST_CANCELLED: WorkflowState.DIAGNOSING,
        WorkflowEvent.DIAGNOSIS_REQUESTED: WorkflowState.DIAGNOSING,
        WorkflowEvent.SYMPTOM_RECORDED: WorkflowState.OBSERVING,
        WorkflowEvent.MARKED_WORKING: WorkflowState.WORKING,
    },
    WorkflowState.TEST_RUNNING: {
        WorkflowEvent.RESULT_RECORDED: WorkflowState.RESULT_REQUIRED,
        WorkflowEvent.TEST_CANCELLED: WorkflowState.DIAGNOSING,
    },
    WorkflowState.RESULT_REQUIRED: {
        WorkflowEvent.TEST_COMPLETED: WorkflowState.DIAGNOSING,
        WorkflowEvent.TEST_CANCELLED: WorkflowState.DIAGNOSING,
    },
    WorkflowState.WORKING: {
        WorkflowEvent.CHECKPOINT_SAVED: WorkflowState.CHECKPOINT_SAVED,
        WorkflowEvent.SYMPTOM_RECORDED: WorkflowState.OBSERVING,
        WorkflowEvent.MARKED_BROKEN: WorkflowState.OBSERVING,
    },
    WorkflowState.CHECKPOINT_SAVED: {
        WorkflowEvent.SYMPTOM_RECORDED: WorkflowState.OBSERVING,
        WorkflowEvent.MARKED_BROKEN: WorkflowState.OBSERVING,
        WorkflowEvent.MARKED_WORKING: WorkflowState.WORKING,
        WorkflowEvent.CHECKPOINT_SAVED: WorkflowState.CHECKPOINT_SAVED,
    },
}


def allowed_events(state: WorkflowState) -> list[WorkflowEvent]:
    return sorted(_TRANSITIONS.get(state, {}))


def transition(state: WorkflowState, event: WorkflowEvent) -> WorkflowState:
    """Return the next state, or raise ``WorkflowError``."""
    table = _TRANSITIONS.get(state, {})
    if event not in table:
        raise WorkflowError(
            f"'{event.value}' is not allowed while the project is in '{state.value}'. "
            f"Allowed next steps: {', '.join(item.value for item in allowed_events(state)) or 'none'}."
        )
    return table[event]


def can(state: WorkflowState, event: WorkflowEvent) -> bool:
    return event in _TRANSITIONS.get(state, {})
