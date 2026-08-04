# Facilitator Guide

## Opening script

“We are testing LastKnownGood, not you. Please think aloud. The project and serial device are simulated, and nothing in this session should flash hardware or rewrite firmware. You may stop at any time. I will avoid helping unless you are completely blocked.”

Confirm consent, assign a pseudonymous code, reset the demo, and record the start time.

## Neutral prompts

Use only prompts such as:

- “What are you looking for?”
- “What do you think this means?”
- “What would you do next?”
- “What did you expect to happen?”

Do not name the correct button, interpret confidence for them, explain the one-change rule, or reveal the BUSY mismatch.

If fully blocked, record `help_requested` before giving the smallest hint that permits progress. Count every separate help request.

## Required probes

After diagnosis: “Is this result simulated or from a cloud model?” and “What information would leave this computer in cloud mode?”

After the proposed test: “Why is only one change proposed?”

After checkpoint comparison: “What changed?” and “Would restoring this checkpoint rewrite the firmware automatically?”

At the end: ask for confidence from 1–5 and one thing that felt unclear. Put verbatim comments only in the access-controlled notes file, never in metrics.csv or repository commits.

## Closeout

Thank the participant, confirm whether any recording should be retained, stop event collection, store notes in the approved restricted location, aggregate only de-identified metrics, and run `scripts/reset-demo.sh` before the next session.

