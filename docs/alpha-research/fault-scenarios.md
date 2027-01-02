# Resettable fault scenarios

All scenarios use synthetic sample data and one safe, reversible test. Reset scripts copy fixture state only; they never flash hardware or mutate a Git repository.

| Scenario | Introduced fault | Evidence | Expected top hypothesis | Allowed test | Expected result | Reset command | Target checkpoint |
|---|---|---|---|---|---|---|---|
| Incorrect GPIO | BUSY pin 25 → 26 | Firmware hash, pin table, `BUSY = HIGH` | Pin mismatch | Power off; inspect one BUSY wire against pin table | Mismatch identified | `scripts/reset-demo.sh incorrect-gpio` | Correct BUSY pin |
| Wrong baud | 115200 → 9600 | Garbled simulated lines, board default | Baud mismatch | Change only serial baud to 115200 | Readable boot output | `scripts/reset-demo.sh wrong-baud` | Readable boot |
| Missing shared ground | Ground marked disconnected | Power/component state, no response | Missing shared reference | Power off; inspect one ground connection | Missing ground identified | `scripts/reset-demo.sh missing-ground` | Shared ground present |
| Wrong display driver | Driver metadata changed | Init error, dependency config | Driver mismatch | Compare configured driver with component model | Wrong driver identified | `scripts/reset-demo.sh wrong-driver` | Matching driver |
| Insufficient servo power | USB-only supply | Brownout excerpt, power state | Supply limitation | Power off; inspect documented supply rating against component specifications | Supply limitation identified in synthetic records | `scripts/reset-demo.sh servo-power` | External safe supply documented |

The reset script accepts the five scenario identifiers above. Fixtures modify only app-owned synthetic state; Offline Demo returns labelled scripted hypotheses. Automated dry runs do not constitute participant or physical-device results.
