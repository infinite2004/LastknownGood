# Upgrade and rollback

Before upgrading, use Settings → Export all data and retain the `.zip` plus its SHA-256. Quit LastKnownGood, install the newer DMG over the application in Applications, then launch. Startup validates SQLite, creates a retained pre-migration or app-start backup, applies packaged migrations, and restores watchers. Confirm projects, evidence, serial sessions, experiments, and checkpoints before removing the older application binary.

If startup fails, use the recovery window to inspect logs, export existing data, or restore the latest verified database backup. A full-data import requires the exact `IMPORT` confirmation, validates and stages the package while the backend is stopped, preserves a pre-import export, activates it transactionally, and restarts.

Binary downgrade is unsupported unless that exact downgrade path was tested. Restore data with the documented backup/export path instead of installing an older binary over a newer schema.
