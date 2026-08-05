# LastKnownGood v0.1.0-alpha.4

Closed-alpha candidate for Apple-silicon macOS. This update adds guided circuit-photo capture and explicitly approved multimodal diagnosis through Anthropic, OpenAI, and Gemini. A local quality gate checks resolution, lighting, contrast, and focus before symptom submission. Cloud responses must return a structured visual inspection containing the inspected image IDs, board identity and confidence, connected peripherals, visible connections, uncertainties, and retake guidance before the result is accepted. It also includes provider-specific secure key handling, checksum-bound outbound-context approval, retry handling, health checks, and the ESP32 RTS/DTR serial reset fix.

Do not publish this candidate until signing/notarization, physical hardware, live cloud-provider, clean-machine install/upgrade, and closed-alpha thresholds are verified. See `known-limitations.md` in the release assets.
