from __future__ import annotations

from padstudio.winapi.privacy import read_privacy_status


def main() -> int:
    status = read_privacy_status()
    if not status.available:
        print("Privacy status unavailable on this Windows build.")
        return 0
    print(
        "available=True "
        f"camera_in_use={status.camera} "
        f"microphone_in_use={status.microphone}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
