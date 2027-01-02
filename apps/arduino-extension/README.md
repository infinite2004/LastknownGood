# LastKnownGood Bench for Arduino IDE 2

The extension uses the Arduino IDE 2.x bundled `dankeboy36.vscode-arduino-api` API.
It observes sketch path, selected board/port and the latest reported compile
summary in memory only. The summary API is alpha: it is not a reliable
notification of all failures, source identity or physical success. No compiler,
port, upload action, source reader, or network call is invoked. Clipboard is read only when the operator explicitly chooses Diagnose Copied Arduino Output.

The LastKnownGood activity view and command **LastKnownGood: Open Bench** expose
context inside Arduino instead of floating over the editor. The status bar
offers the same command. **LastKnownGood: Save Bench Context** opens an explicit
save dialog for a local JSON file. Attach that file to the matching project in
the desktop Evidence view, then inspect the IDE context under Toolchain.
The exact sketch folder must match the project's linked source path; the
desktop flags mismatches; it does not interpret them as a build result.
No AI consent, credentials or application database is transferred.

## Copied error handoff (macOS)

Use Arduino normally. On a failed Verify, use Arduino's Copy Error Messages,
then double-click **Review & save copied error** in the Bench sidebar for a single classification and review dialog. Alternatively **Diagnose copied Arduino output** previews the classification first. A bounded
local heuristic classifies the copied log; it never treats a historical IDE
compile summary as success for this attempt. Double-click **Save to LastKnownGood**,
review all copied text and the current sketch/board in the confirmation dialog,
and confirm. Sensitive text must be removed before saving. This stages a private
digest-named JSON receipt (no credentials or direct database access). In the
matching LastKnownGood project, select **Toolchain → Import latest Arduino
error** or open **Review Arduino inbox** to select an earlier reviewed receipt. The desktop rejects ambiguous sketch links, invalid files, and links
outside the fixed inbox; identical imports return the original record and AI
eligibility is off. No upload, serial claim, cloud send, or automatic hardware
diagnosis. Up to 64 staged files are retained. In Review Arduino inbox, archive an attached staged copy only after the app verifies the identical attached artifact. The copy moves into a private recovery archive (256-entry cap), not deleted; the attached evidence remains. No automatic cleanup or restore is performed. The regular desktop backup covers attached evidence; pending and archived staging copies are not included. The board in the receipt is the selected Arduino board, not a detected
physical device. No automatic capture of the IDE's last Verify is asserted.

## Local build and installation

From this directory, `node --test test/*.test.js` then
`python3 package-vsix.py /absolute/path/to/lastknowngood-arduino-0.3.0.vsix`.
Arduino's documented user plugin folder is `~/.arduinoIDE/plugins` on macOS.
Save open sketches and quit Arduino IDE before installing the VSIX there;
relaunch and select a sketch. To uninstall, quit IDE and remove only this VSIX.
No changes to the signed Arduino IDE application are required. Third-party
extension compatibility and real IDE behavior must be verified before claiming
successful deployment.

References: https://github.com/arduino/arduino-ide/blob/main/docs/advanced-usage.md
and https://github.com/dankeboy36/vscode-arduino-api (IDE2 provider lane).
