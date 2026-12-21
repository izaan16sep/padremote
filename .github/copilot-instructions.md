# PadRemote: instructions for GitHub Copilot

Project: Android app (Kotlin, app/) and Windows companion (Python 3.11, server/). Plans: PLAN.md, PLAN-DESKTOP.md, PLAN-REDESIGN.md, PLAN-REDESIGN-PART2.md. Do only the milestone you are asked for.

Hard rules
- Never change the pointer path (server/padserver/udp_receiver.py, inject.py) or the pairing protocol or QR format.
- Never touch release.yml, signing secrets or the Android app unless the milestone says so.
- No new packages, no web views, no QML, no font files.
- No Android Studio, Gradle on the owner's PC, emulator or adb.
- Stop and ask when something is unclear; never guess.

UI rules (server/padstudio/ui, island, taskbar, widgets, launcher)
- Colours come from theme roles and numbers from ui/metrics.py; no colour literals.
- Icons: Lucide SVGs only, through ui/kit/icon.py (R54). Island styles are data in ui/island/styles.py (K14).
- Never block the UI thread; all IPC goes through ui/services.
- Every window paints its own background; the Island and widgets never take focus.
- Windows-only calls live in padstudio/winapi with fakes.
- The taskbar must never leave Windows without a usable taskbar: restore Windows' taskbar state on every exit path (R51).
- Run `python tools/ui_review.py` and fix failing checks before opening a pull request.

Test: cd server, set QT_QPA_PLATFORM=offscreen, python -m unittest discover -s tests -v
