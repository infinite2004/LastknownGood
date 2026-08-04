"""Pure, dependency-free domain logic for LastKnownGood.

Nothing in this package may import third-party libraries. This keeps safety
validation, the workflow state machine, and report generation deterministic
and testable in isolation from FastAPI, SQLAlchemy, hardware, and AI providers.
"""
