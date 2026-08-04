# Frozen E-Ink Display (demo project)

Seeded automatically on first launch (when `LKG_SEED_DEMO_PROJECT` is enabled,
the default). Reproduces the walkthrough from the product spec:

- Board: ESP32-S3
- Display: Waveshare 7.5" e-ink (BUSY 25 / RST 26 / DC 27 / CS 15 per firmware)
- Symptom: "Display freezes after first refresh"
- Recent change: BUSY pin moved from GPIO 26 to GPIO 25
- Serial log: `serial-log.txt` (also seeded into the project)

Running diagnosis on this project with the built-in mock provider yields
"BUSY pin mismatch between firmware and wiring" at 0.78 confidence and a
low-risk next test: verify which GPIO the BUSY wire is physically on.
