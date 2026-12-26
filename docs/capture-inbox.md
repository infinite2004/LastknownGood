# Experimental Capture Inbox

Capture Inbox is optional and disabled by default. LastKnownGood works without wearable hardware. It accepts JPEG/PNG photos already transferred to the Mac through a phone, sharing, or ordinary file transfer. It does not connect to glasses or implement a Meta SDK.

## Use

1. Open Capture Inbox and enable the experimental feature.
2. Choose photos with the native file chooser or drop files into the inbox. Optionally choose a dedicated transfer folder; the watcher is nonrecursive and waits for stable files. Avoid a general Downloads folder containing unrelated private photos.
3. Review the local normalized photo. Choose the project and, optionally, its symptom or experiment, then explicitly attach it.
4. Enable inclusion in future diagnosis context only when desired. Cloud diagnosis still requires the existing review and exact-context approval. Importing, watching, reviewing, or attaching never sends a photo to a cloud provider.

Photos must be actual decodable single-frame JPEG/PNG files, at most 10 MiB and 20 million decoded pixels by default. Export HEIC/HEIF as JPEG/PNG first. The inbox defaults to 100 items and 200 MiB. Partial transfers, unsupported content, corrupt images, oversized images, and unsafe paths produce errors; use retry or remove and reimport after correcting the source. A corrupt or unreadable watched file fails alone: valid sibling files still import, and its bounded error remains until the file is corrected or retry is requested.

The backend stages a private temporary upload, hashes the original, verifies and decodes its format, applies orientation, bounds dimensions to 2048 pixels, copies pixels into a new RGB image, and saves JPEG without EXIF or ICC metadata. It hashes the normalized file and removes the temporary original. Source and normalized hashes detect duplicates. Filename/title may still contain private information; review it before including evidence in context.

Inbox removal retains previously attached project evidence. Removing attached evidence returns the inbox item to review. Inbox files and references are included in full-data exports; restore clears the watched external-folder path so consent can be renewed on the destination Mac. A failed or missing canonical inbox file can be removed and reimported. External source files are never deleted.

A photo can support a visual hypothesis; it cannot prove continuity, voltage, polarity, hidden wiring, or electrical safety. Offline Demo does not inspect pixels. Automated synthetic photo tests do not verify a real Ray-Ban Meta transfer, camera permission flow, or a paid provider.

## Implementation

React review UI → authenticated loopback Capture API → bounded Pillow decoding and private normalization → `capture_items` in SQLite → explicit association through the existing Evidence service. File creation/deletion and ORM transactions share the export barrier. The optional watcher feeds the same ingestion service. There is no independent wearable diagnosis pipeline.

Pillow's [image API](https://pillow.readthedocs.io/en/stable/reference/Image.html) and [security guidance](https://pillow.readthedocs.io/en/stable/handbook/security.html) inform explicit decoded-pixel limits and verification. Library safeguards complement the application byte, format, concurrency, storage, and ownership limits.
