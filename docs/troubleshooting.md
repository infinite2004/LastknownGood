# Troubleshooting

If the UI reports that it cannot reach the backend, use Retry startup. If retry fails, open logs and the data folder from the recovery window; the stable startup error and `logs/backend.log` should identify migration, lock, permission, or sidecar failure. Export existing data before reset or restore.

For serial errors, follow the displayed stable code: close competing monitors for `SERIAL_PORT_BUSY`, review macOS access for `SERIAL_PERMISSION_DENIED`, reconnect the cable for `SERIAL_DEVICE_REMOVED`, select a valid baud for `SERIAL_INVALID_BAUD`, or use Reconnect now/select another port. An active experiment remains intact and can continue without serial.

For corrupt imports/checkpoints, keep the original archive unchanged, verify its published checksum, choose a new empty destination, and retry. Never bypass Gatekeeper for an official release and never post API keys or private project content in GitHub issues.
