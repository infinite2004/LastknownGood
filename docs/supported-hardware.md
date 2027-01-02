# Supported hardware

Supported release platform: Apple-silicon macOS. The exact minimum macOS version must be recorded per release after clean-machine testing.

The simulated ESP32-S3 is automated and suitable for the tutorial. ESP32, ESP32-S3, Arduino Uno, and Arduino Nano are the physical closed-alpha matrix, but support is provisional until each row in [serial-hardware-matrix.md](serial-hardware-matrix.md) has measured results.

Not supported: Intel Macs, Windows, Linux, automatic flashing, automatic wiring detection, and hardware mutation. USB cables, USB-UART adapters, drivers, and board clones can materially affect serial behavior.

## Proposed owner acceptance machine

Apple M4 Mac mini, 24 GB RAM, owner-reported macOS 26.6.2: matches the arm64 architecture, but startup, Gatekeeper, USB adapter/serial, camera permissions and persistence on this exact configuration remain unverified. Follow the [second-Mac acceptance session](installation.md#owners-m4-mac-mini-acceptance-session). Do not interpret deployment-target metadata or simulated CI as physical compatibility certification.
