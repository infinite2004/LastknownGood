"""Small maintenance commands used by repository and packaging scripts."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

from app.core.paths import ensure_data_dirs
from app.db.session import get_session_factory
from app.services.seed import seed_board_profiles


def seed_reference_data() -> None:
    """Seed versioned reference rows after migrations have created the schema."""
    ensure_data_dirs()
    with get_session_factory()() as db:
        seed_board_profiles(db)
        db.commit()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    parser.add_argument("command", choices=("seed-reference", "reset-demo"))
    parser.add_argument(
        "--scenario", default="incorrect-gpio", choices=("incorrect-gpio", "wrong-baud", "missing-ground", "wrong-driver", "servo-power")
    )
    args = parser.parse_args(argv)

    if args.command == "seed-reference":
        seed_reference_data()
    elif args.command == "reset-demo":
        from app.core.config import get_settings
        from app.services.demo import reset_demo_scenario

        project = reset_demo_scenario(get_settings(), args.scenario)
        print(json.dumps({"status": "ok", "project_id": project.id, "name": project.name}))  # noqa: T201 - CLI result
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
