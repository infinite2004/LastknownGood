# LastKnownGood Bench for Arduino IDE 2

The extension uses the Arduino IDE 2.x bundled `dankeboy36.vscode-arduino-api` API.
It observes sketch path, selected board/port and the latest reported compile
summary in memory only. The summary API is alpha: it is not a reliable
notification of all failures, source identity or physical success. No compiler,
port, upload action, clipboard reader, source reader, or network call is invoked.

The LastKnownGood activity view and command **LastKnownGood: Open Bench** expose
context inside Arduino instead of floating over the editor. The status bar
offers the same command. **LastKnownGood: Save Bench Context** opens an explicit
save dialog for a local JSON file. Attach that file to the matching project in
the desktop Evidence view, then inspect the IDE context under Toolchain.
The exact sketch folder must match the project's linked source path; the
desktop flags mismatches; it does not interpret them as a build result.
No AI consent, credentials or application database is transferred.

## Local build and installation

From this directory, `node --test test/*.test.js` then
`python3 package-vsix.py /absolute/path/to/lastknowngood-arduino-0.1.0.vsix`.
Arduino's documented user plugin folder is `~/.arduinoIDE/plugins` on macOS.
Save open sketches and quit Arduino IDE before installing the VSIX there;
relaunch and select a sketch. To uninstall, quit IDE and remove only this VSIX.
No changes to the signed Arduino IDE application are required. Third-party
extension compatibility and real IDE behavior must be verified before claiming
successful deployment.

References: https://github.com/arduino/arduino-ide/blob/main/docs/advanced-usage.md
and https://github.com/dankeboy36/vscode-arduino-api (IDE2 provider lane).
