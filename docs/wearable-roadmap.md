# Future wearable architecture — design only

The implemented feature is local photo import through Capture Inbox. No iOS companion, glasses SDK, remote gateway, voice routing, or Hermes integration is implemented. No wearable is required for the desktop application.

Before any direct integration, verify official SDK availability, supported glasses models and generations, firmware, supported phone/OS combinations, developer registration, permissions, data policy, distribution restrictions, and camera/audio session capabilities against current official documentation. This verification is deferred; this document promises no particular API or device support. Do not assume “Hey Meta” can route commands into this application.

A future phone companion would obtain explicit camera/session consent, present captured material for review, and transfer approved evidence to a separately deployed authenticated gateway. Pairing, short-lived scoped credentials, encryption, revocation, replay protection, rate limits, bounded uploads, and per-project authorization must precede remote access. The desktop FastAPI sidecar remains bound to loopback; it must never be exposed directly to a LAN or the internet.

The gateway would deliver staged evidence into the existing import/review/association flow. The user still chooses a project, reviews outbound AI context, approves cloud transmission, and authorizes a backend-compiled supported test. Voice could propose navigation or draft notes only after its own privacy and confirmation design; it cannot bypass safety, ownership, revisions, or cloud approval. Hermes, if later selected, would be an optional adapter behind those same boundaries.

Next smallest step: validate a real phone-to-Mac JPEG/PNG transfer and complete the existing camera/provider matrices before committing to any direct-device integration.

## Official documentation review, December 7, 2026

The [official FAQ](https://developers.meta.com/wearables/faq/) describes an iOS/Android Device Access Toolkit and lists Ray-Ban Meta Gen 1/2 among supported devices, with capability differences. It points to Developer Mode, mobile pairing, developer documentation and mock-device tooling. That general support statement does not verify the owner's generation, firmware, phone OS, region or registration. Recheck exact version dependencies before installation.

Official sources inspected: [iOS SDK/sample repository](https://github.com/meta/meta-wearables-dat-ios), [Android CameraAccess sample](https://github.com/meta/meta-wearables-dat-android/tree/main/samples/CameraAccess), and the [Wearables Developer Center](https://wearables.developer.meta.com/docs/develop/). The official iOS repository describes local mock tooling; no mock or hardware SDK run was performed here. [Isolated single-photo setup](../experiments/wearable-feasibility/README.md) is documentation only until genuine Capture Inbox and physical access are verified. No direct macOS glasses camera API is assumed.

After independently demonstrated capture, a separate optional bridge must require explicit activation, verified desktop identity, encrypted transport, expiring pairing with desktop confirmation, revocable scoped credentials, project authorization, byte/rate limits, request IDs/deduplication, acknowledgments and bounded retry. It can deliver images/observations and approved read-only feedback only. It cannot access unrestricted filesystem/credentials, delete data, restore backups, mutate Git, execute firmware, control hardware or bypass cloud consent/experiment safety. FastAPI stays on 127.0.0.1.

Voice/transcription/spoken feedback and optional Hermes integration remain later designs. No always-on recording; consequential state changes require confirmation. LastKnownGood owns project state and experiment history. No assumption is made that Hey Meta invokes this app.
