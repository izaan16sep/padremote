# Windows API support registry (Part 2)

This file records every Windows API used by the Part 2 milestones (R42): the
feature that uses it, the API, the minimum Windows build, the fallback when it
is unavailable, and how it was verified. Entries are added when the
corresponding milestone starts using the API. The starting table for later
milestones is in the owner-supplied Part 2 plan, Section 6.

| Feature | API | Minimum build | Fallback | How verified |
| --- | --- | --- | --- | --- |
| Island brightness notification bar (M33.3, A-20, read-only) | `WmiMonitorBrightness.CurrentBrightness` in WMI namespace `root\WMI`. Read through the WMI scripting COM interface (`WbemScripting.SWbemLocator` → `ConnectServer(".", "root\\WMI")` → `ExecQuery("SELECT CurrentBrightness FROM WmiMonitorBrightness")`), wrapped in `server/padstudio/winapi/brightness.py`. No writes and no DDC/CI. | Windows Vista or later (documented minimum for the `WmiMonitorBrightness` WMI class); Windows 10 and 11 are the project's supported targets. Laptop panels normally expose the class; most desktop monitors do not. | If COM setup or the query fails, the wrapper retries with PowerShell `Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness` through the existing `Runner`. If there is no instance or both paths return nothing, `read_brightness()` returns `None`: no brightness bar is shown, `brightness_available` is false, and the Island page says "Brightness is not available on this display". The `island_bar_brightness` setting turns the bar off. | Offscreen unit tests cover the property reader with a fake WMI service and the PowerShell fallback with a fake `Runner` (`server/tests/test_m33_3_styles.py`); the harness and smoke suite exercise both available and absent brightness with fakes. The COM query path was probed on this Windows PC (about 11 ms wall / 4.2 ms CPU per call on the hub worker thread; polled every 3 s). Real laptop-panel and desktop-monitor verification by the owner remains pending (R50). |
