# M36 backdrop spike: software Acrylic

## Decision

Use the K9 software backdrop provider with Pillow blur, theme tint, deterministic noise and smart-glass contrast adjustment. Keep `island_blur` off by default. Capture is permitted only after capture exclusion succeeds, on Windows build 19041 or newer, and while the Island is visible, the pad is inactive and no full-screen application is detected. Refresh at most every two seconds, with a settling refresh after movement or resize.

When blur is off or capture is unavailable, Acrylic uses the existing translucent Glass surface. If Windows transparency effects are disabled, use Solid. Do not capture when hidden, while the pad is active, in full-screen mode or with blur off.

## Rejected alternatives

- Native DWM system backdrops were not selected. They do not provide the requested deterministic sample-level blur, tint/noise and opacity adjustment across the supported Windows range, and would make the Island's rounded clipping and smart-glass contrast dependent on operating-system composition.
- The private `SetWindowCompositionAttribute`/`ACCENT_POLICY` Acrylic route is undocumented and is not used.
- No new dependency is required; the existing Pillow installation performs the blur and tint.

The documented `SetWindowDisplayAffinity` capture-exclusion API is used only as a prerequisite to screen capture, not as a backdrop effect. If it is unsupported or fails, the provider does not capture and the surface falls back.

## Risk and evidence

R50: capture exclusion may not be honored consistently by every screenshot, recording, remote-desktop or graphics-capture path. A successful API call is not proof that the Island is absent from all captures. The feature remains off by default until the owner verifies it on a real Windows PC.

Automated evidence uses fake build values, fake capture surfaces and deterministic generated image fixtures. It does not verify real Windows capture behavior, Qt screen-grab behavior, the registry preference, refresh timing, CPU cost or perceived contrast. All real-PC evidence remains unverified.
