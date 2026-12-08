# Single-photo wearable feasibility — setup only

Blocked on genuine Capture Inbox validation, confirmed supported physical glasses/phone, current firmware and developer registration. No mobile application or SDK dependency is added to LastKnownGood.

After those gates, start an isolated checkout of the official [iOS repository](https://github.com/meta/meta-wearables-dat-ios) or [Android CameraAccess sample](https://github.com/meta/meta-wearables-dat-android/tree/main/samples/CameraAccess). Pin and record an official release/commit; follow that exact sample's platform setup, registration and permissions. Do not copy an API name from an older blog. Keep developer tokens in the platform's secure local configuration, outside this repository.

The single objective is one explicitly requested photograph from confirmed physical glasses saved locally. Record SDK/sample commit, device generation, firmware, phone/OS, Meta AI version, registration status, permission state, image format/dimensions/checksum and a repeatable capture/cancel/error result. Remove private metadata before sharing any evidence. No desktop gateway, network upload, stream, voice or agent is part of this spike.

Use the SDK's documented mock-device tooling for setup-only validation, with results explicitly marked simulated. Passing a mock cannot demonstrate native physical photo capture. Stop before bridge work until a physical image has been independently demonstrated and reviewed. Current acceptance: Pending; no physical capture or supported SDK classes are claimed.
