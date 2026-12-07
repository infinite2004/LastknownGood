# Future wearable architecture — design only

The implemented feature is local photo import through Capture Inbox. No iOS companion, glasses SDK, remote gateway, voice routing, or Hermes integration is implemented. No wearable is required for the desktop application.

Before any direct integration, verify official SDK availability, supported glasses models and generations, firmware, supported phone/OS combinations, developer registration, permissions, data policy, distribution restrictions, and camera/audio session capabilities against current official documentation. This verification is deferred; this document promises no particular API or device support. Do not assume “Hey Meta” can route commands into this application.

A future phone companion would obtain explicit camera/session consent, present captured material for review, and transfer approved evidence to a separately deployed authenticated gateway. Pairing, short-lived scoped credentials, encryption, revocation, replay protection, rate limits, bounded uploads, and per-project authorization must precede remote access. The desktop FastAPI sidecar remains bound to loopback; it must never be exposed directly to a LAN or the internet.

The gateway would deliver staged evidence into the existing import/review/association flow. The user still chooses a project, reviews outbound AI context, approves cloud transmission, and authorizes a backend-compiled supported test. Voice could propose navigation or draft notes only after its own privacy and confirmation design; it cannot bypass safety, ownership, revisions, or cloud approval. Hermes, if later selected, would be an optional adapter behind those same boundaries.

Next smallest step: validate a real phone-to-Mac JPEG/PNG transfer and complete the existing camera/provider matrices before committing to any direct-device integration.
