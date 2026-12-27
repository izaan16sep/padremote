from __future__ import annotations

import sys
import time
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QImage
from PySide6.QtWidgets import (
    QApplication, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QVBoxLayout, QWidget,
)

from ..core.settings import SettingsStore
from ..core.slots import SlotModel
from ..core.theme.colors import contrast_ratio
from ..core.theme.library import LookLibrary
from ..core.tool_rules import (
    SLOT_GROUPS, primary_action_for_state, supports_start,
)
from ..core.wallpapers import WallpaperLibrary
from ..ui.focus import set_visual_tab_order
from ..ui.island.placement import Rect, Screen
from ..ui.kit.banner import Banner
from ..ui.kit.button import Button
from ..ui.kit.card import Card
from ..ui.kit.collapsible import Collapsible
from ..ui.kit.empty_state import EmptyState
from ..ui.kit.icon_chip import IconChip
from ..ui.kit.nav_item import NavItem
from ..ui.kit.page_header import PageHeader
from ..ui.kit.pill import Pill
from ..ui.kit.search_field import SearchField
from ..ui.kit.segmented import SegmentedControl
from ..ui.kit.settings_row import SettingsRow
from ..ui.kit.slider import Slider
from ..ui.kit.status_chip import StatusChip
from ..ui.kit.swatch_row import SwatchRow
from ..ui.kit.thumb_grid import ThumbGrid
from ..ui.kit.toast import Toast
from ..ui.kit.toggle import Toggle
from ..ui.kit.tool_card import ToolCard
from ..ui.pages.tools import ToolsPage
from ..ui.pages.wallpapers import WallpapersPage
from ..ui.strings import text
from ..ui.theme_manager import ThemeManager
from ..ui.metrics import PAGE_GAP, SPACING, TOOL_STATUS_POLL_MS

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_ICONS = (
    "music", "house", "sliders-horizontal", "smartphone", "cpu",
    "clipboard", "folder-down", "timer", "clapperboard", "app-window",
    "settings", "play", "pause", "skip-back", "skip-forward", "volume-2",
    "volume-x", "sun", "mic", "camera", "wifi", "battery-medium",
    "layout-grid",
)
CARD_STATE_CASES = (
    ("rainmeter", "Rainmeter", "not_installed", False, True),
    ("powertoys", "PowerToys", "installed", False, True),
    ("lively", "Lively Wallpaper", "running", True, True),
    ("yasb", "YASB", "running", False, False),
    ("glazewm", "GlazeWM", "error", False, False),
    ("padremote_island", "PadRemote Island", "running", False, False),
)
TOOL_REVIEW_STATES = {
    "padremote_island": {"installed": True, "running": True, "error": ""},
    "rainmeter": {"installed": True, "running": True, "error": ""},
    "glazewm": {"installed": True, "running": True, "error": ""},
    "powertoys": {
        "installed": False, "running": False,
        "error": "Could not read the PowerToys install folder.",
    },
    "yasb": {"installed": True, "running": False, "error": ""},
    "lively": {"installed": True, "running": False, "error": ""},
    "windhawk": {"installed": True, "running": False, "error": ""},
    "translucenttb": {"installed": True, "running": False, "error": ""},
    "seelen": {"installed": False, "running": False, "error": ""},
    "zebar": {"installed": False, "running": False, "error": ""},
    "wallpaper_engine": {"installed": False, "running": False, "error": ""},
    "komorebi": {"installed": False, "running": False, "error": ""},
    "flow_launcher": {"installed": False, "running": False, "error": ""},
}


class _ReviewToolManager:
    def detect(self, _tool_id):
        return None

    def is_running(self, _tool_id):
        return False


class _ReviewNative:
    def __init__(self) -> None:
        self.applied: list[tuple[str, object]] = []

    def apply(self, key, value):
        self.applied.append((key, value))
        return True

    def restore_all(self):
        return None


class _ReviewAdapter:
    def control(self, action):
        from ..adapters.base import AdapterResult
        return AdapterResult(True, action)


def _generate_images(directory: Path, count: int = 3) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    palettes = (
        ((36, 48, 92), (240, 194, 100)),
        ((120, 44, 72), (244, 160, 190)),
        ((24, 92, 88), (120, 224, 190)),
    )
    for index in range(count):
        start, end = palettes[index % len(palettes)]
        image = Image.new("RGB", (640, 360), start)
        draw = Image.new("RGB", (640, 360), end)
        mask = Image.linear_gradient("L").resize((640, 360))
        image.paste(draw, (0, 0), mask)
        image.save(directory / f"review-wallpaper-{index + 1}.png")


def _pixmap_has_color(pixmap, color: str) -> bool:
    image = pixmap.toImage()
    expected = QColor(color)
    for y in range(image.height()):
        for x in range(image.width()):
            pixel = image.pixelColor(x, y)
            if pixel.alpha() > 200 and (
                pixel.red(), pixel.green(), pixel.blue()
            ) == (expected.red(), expected.green(), expected.blue()):
                return True
    return False


def _shape_signature(chip: StatusChip) -> bytes:
    image = chip.shape_widget.grab().toImage().convertToFormat(
        QImage.Format.Format_RGBA8888,
    )
    return bytes(image.constBits())


def _save_png(image, path: Path, max_width: int | None = None) -> None:
    rgb = image.convert("RGB")
    if max_width is not None and rgb.width > max_width:
        height = max(1, round(rgb.height * max_width / rgb.width))
        rgb = rgb.resize((max_width, height), Image.Resampling.LANCZOS)
    rgb.quantize(colors=96).save(path, optimize=True)


def _apply_look(theme_manager, app, look_id: str, report: dict) -> QColor:
    result = theme_manager.apply(look_id)
    report["looks"][look_id] = {
        "rejected": result.rejected,
        "issues": [
            {"role": i.role, "rule": i.rule, "before": i.before, "after": i.after}
            for i in result.issues
        ],
    }
    if result.rejected:
        raise RuntimeError(f"Review look {look_id} was rejected: {result.message}")
    app.processEvents()
    return QColor(theme_manager.theme.colors["accent"])


def _finish_window_height(window: QWidget, width: int, minimum: int = 640) -> None:
    window.setFixedWidth(width)
    window.show()
    QApplication.processEvents()
    layout = window.layout()
    layout.activate()
    height = (
        layout.totalHeightForWidth(width) if layout.hasHeightForWidth()
        else window.sizeHint().height()
    )
    window.resize(width, max(minimum, height))
    QApplication.processEvents()
    layout.activate()
    QApplication.processEvents()
    set_visual_tab_order(window)


def _build_kit_window(theme_manager, images_dir: Path) -> QWidget:
    window = QWidget()
    window.setWindowTitle("PadRemote kit v2 gallery")
    window.setProperty("role", "background")
    layout = QVBoxLayout(window)
    layout.setContentsMargins(SPACING[3], SPACING[3], SPACING[3], SPACING[3])
    layout.setSpacing(SPACING[2])
    layout.addWidget(PageHeader("Kit v2", "M38 components across every state"))

    connection_pill = Pill("Phone connected")
    connection_pill.set_status("connected")
    layout.addWidget(connection_pill, 0, Qt.AlignmentFlag.AlignLeft)

    row = SettingsRow("Segmented", "Normal, hover and disabled states")
    row.layout().addWidget(SegmentedControl(["Solid", "Glass", "Acrylic"]))
    layout.addWidget(row)

    tab_row = SettingsRow("Island tabs", "Inactive icons and the active label")
    tabs = QWidget(tab_row)
    tabs_layout = QHBoxLayout(tabs)
    tabs_layout.setContentsMargins(0, 0, 0, 0)
    chips = (
        IconChip("smartphone", "Phone", theme_manager, parent=tabs),
        IconChip("music", "Now", theme_manager, parent=tabs),
        IconChip("cpu", "System", theme_manager, parent=tabs),
    )
    for chip in chips:
        tabs_layout.addWidget(chip)
    for chip in chips:
        chip.set_group_buttons(chips)
    chips[1].setChecked(True)
    tab_row.layout().addWidget(tabs)
    layout.addWidget(tab_row)

    kit_row = QHBoxLayout()
    kit_row.setSpacing(SPACING[2])
    kit_row.addWidget(SwatchRow(["#f0c264", "#7fb8f5", "#6fd6a8", "#f19ab5"]))
    kit_row.addWidget(Toggle("Reduced motion"))
    kit_row.addWidget(Button("Primary", "primary"))
    kit_row.addWidget(NavItem("Home", "house"))
    kit_row.addWidget(Card())
    kit_row.addWidget(EmptyState("Nothing here", "Demo empty state"))
    kit_row.addWidget(Toast("Look changed"))
    kit_row.addStretch(1)
    layout.addLayout(kit_row)
    layout.addWidget(Slider())

    chip_title = QLabel("Status chips", window)
    chip_title.setAccessibleName("Status chips")
    layout.addWidget(chip_title)
    chip_row = QHBoxLayout()
    chip_row.setSpacing(SPACING[2])
    status_chips = []
    for state in ("not_installed", "installed", "running", "error"):
        chip = StatusChip(state, theme_manager, window)
        chip_row.addWidget(chip)
        status_chips.append(chip)
    chip_row.addStretch(1)
    layout.addLayout(chip_row)

    cards_title = QLabel("Tool cards", window)
    cards_title.setAccessibleName("Tool cards")
    layout.addWidget(cards_title)
    grid = QGridLayout()
    grid.setSpacing(PAGE_GAP)
    for column in range(2):
        grid.setColumnStretch(column, 1)
    tool_cards = []
    for index, (tool_id, name, state, can_stop, can_start) in enumerate(CARD_STATE_CASES):
        card = ToolCard(
            tool_id, name, f"{name} one-line description.", theme_manager,
            status=state, can_stop=can_stop, supports_start=can_start,
            icon_name="wrench", parent=window,
        )
        card.set_status(
            state,
            note=(
                "Could not start: executable missing." if state == "error" else ""
            ),
        )
        row_index, column = divmod(index, 2)
        grid.addWidget(card, row_index, column)
        tool_cards.append((card, state, can_stop, can_start))
    layout.addLayout(grid)

    search = SearchField("Search tools", window)
    layout.addWidget(search)
    collapsible = Collapsible("Available to install", window, expanded=True, theme_manager=theme_manager)
    collapsible.add_widget(QLabel("Not-installed tools live in this group.", window))
    layout.addWidget(collapsible)
    collapsed = Collapsible("Collapsed group", window, expanded=False, theme_manager=theme_manager)
    layout.addWidget(collapsed)

    banners = []
    for variant in ("info", "warning", "error"):
        actions = (("Review", lambda: None),) if variant == "warning" else ()
        banner = Banner(
            f"{variant.capitalize()} banner message", theme_manager, actions,
            window, variant=variant,
        )
        layout.addWidget(banner)
        banners.append(banner)

    library = WallpaperLibrary(images_dir)
    thumb_grid = ThumbGrid(theme_manager, window, columns=3, start_worker=False)
    thumb_grid.set_items(library.list())
    items = library.list()
    if items:
        thumb_grid.set_current(items[0].id)
        thumb_grid.set_selected(items[1].id if len(items) > 1 else items[0].id)
    layout.addWidget(thumb_grid)

    window.status_chips = status_chips
    window.tool_cards = tool_cards
    window.banners = banners
    window.search_field = search
    window.collapsible = collapsible
    window.collapsed_collapsible = collapsed
    window.thumb_grid = thumb_grid
    window.icon_chips = chips
    window.segmented = row
    return window


def _check_kit_contract(window, theme_manager, library_root: Path) -> dict[str, bool]:
    checks: dict[str, bool] = {}
    chips = window.status_chips
    expected_texts = [
        text("status_not_installed"), text("status_installed"),
        text("status_running"), text("status_error"),
    ]
    shape_kinds = [chip.shape_kind for chip in chips]
    color_roles = [chip.color_role for chip in chips]
    signatures = [_shape_signature(chip) for chip in chips]
    checks["C22_not_colour_alone"] = bool(
        len(chips) == 4
        and len(set(shape_kinds)) == 4
        and len(set(color_roles)) == 4
        and len(set(signatures)) == 4
        and all(chip.text() for chip in chips)
        and [chip.text() for chip in chips] == expected_texts
        and all(chip.accessibleName() == chip.text() for chip in chips)
    )
    checks["M38_kit_components_present"] = bool(
        window.findChildren(StatusChip)
        and window.findChildren(ToolCard)
        and window.findChildren(ThumbGrid)
        and window.findChildren(SearchField)
        and window.findChildren(Collapsible)
        and window.findChildren(Banner)
        and window.findChildren(Pill)
        and window.findChildren(SegmentedControl)
        and window.findChildren(SwatchRow)
        and window.findChildren(Slider)
        and window.findChildren(Toggle)
        and window.findChildren(Button)
        and window.findChildren(NavItem)
        and window.findChildren(Card)
        and window.findChildren(EmptyState)
        and window.findChildren(Toast)
    )
    cards_ok = True
    for card, state, can_stop, can_start in window.tool_cards:
        action, label_key, enabled = primary_action_for_state(
            state, can_stop=can_stop, supports_start=can_start, tool_id=card.tool_id,
        )
        label = text(label_key)
        buttons = card.findChildren(QPushButton)
        note_expected = (
            text("tool_running_no_stop")
            if state == "running" and not can_stop and card.tool_id != "padremote_island"
            else None
        )
        cards_ok = cards_ok and (
            card.action_id == action
            and card.action_button.text() == label
            and card.action_button.isEnabled() == enabled
            and len(buttons) == 1
            and buttons[0] is card.action_button
            and card.status_chip.status == state
            and bool(card.status_chip.text())
            and (
                note_expected is None
                or (
                    card.note_label.text() == note_expected
                    and card.note_label.isVisible()
                )
            )
            and not (state == "not_installed" and card.action_id == "start")
        )
    checks["M38_toolcard_actions"] = bool(cards_ok)
    banner_variants = {banner.variant for banner in window.banners}
    checks["M38_banner_variants"] = bool(
        banner_variants == {"info", "warning", "error"}
        and all(banner.message.text() for banner in window.banners)
    )
    grid = window.thumb_grid
    items = list(library_root.list())
    current_cells = [
        item_id for item_id, (_, tile, _, label) in grid._cells.items()
        if label.isVisible()
    ]
    selected_ok = any(
        tile.selected for _, tile, _, _ in grid._cells.values()
    )
    checks["M38_thumbgrid_states"] = bool(
        len(grid._cells) == len(items) == 3
        and current_cells == [items[0].id]
        and selected_ok
        and all(tile.pixmap is not None for _, tile, _, _ in grid._cells.values())
        and all(
            tile.height() == round(tile.width() * 9 / 16)
            for _, tile, _, _ in grid._cells.values()
        )
    )
    checks["M38_collapsible_states"] = bool(
        window.collapsible.is_expanded()
        and not window.collapsed_collapsible.is_expanded()
        and window.search_field.isVisible()
    )

    colors = theme_manager.theme.colors
    icon_root = PACKAGE_ROOT / "data" / "icons"
    pixels_match = all(
        _pixmap_has_color(
            chip.icon().pixmap(QSize(16, 16), QIcon.Mode.Normal, QIcon.State.Off),
            colors["muted"],
        )
        and _pixmap_has_color(
            chip.icon().pixmap(QSize(16, 16), QIcon.Mode.Normal, QIcon.State.On),
            colors["on_accent"],
        )
        for chip in window.icon_chips
    )
    active_chip = next(chip for chip in window.icon_chips if chip.isChecked())
    icon_only = [chip for chip in window.icon_chips if not chip.text()]
    checks["C29_island_icons"] = bool(
        all((icon_root / f"{name}.svg").is_file() for name in REQUIRED_ICONS)
        and pixels_match
        and contrast_ratio(colors["muted"], colors["raised"]) >= 3.0
        and contrast_ratio(colors["on_accent"], colors["accent"]) >= 3.0
        and active_chip.text() == active_chip.label
        and all(
            chip.toolTip() == chip.label and chip.accessibleName() == chip.label
            for chip in icon_only
        )
    )
    return checks


def render_kit_review(app, root: Path, scales: list[float], output: Path) -> dict:
    from .render import _check_window, _rendered_images

    started = time.perf_counter()
    output.mkdir(parents=True, exist_ok=True)
    library = LookLibrary(PACKAGE_ROOT / "data" / "looks", root / "kit-looks")
    theme_manager = ThemeManager(library)
    theme_manager.attach(app)
    look_ids = sorted(
        path.stem for path in library.builtin_dir.glob("*.json")
    )
    images_dir = root / "kit-wallpapers"
    _generate_images(images_dir)
    report: dict = {
        "checks": {}, "scales": scales, "widths": [1040], "images": [],
        "looks": {look_id: {"rejected": False, "issues": []} for look_id in look_ids},
    }
    scale = scales[0]
    window = _build_kit_window(theme_manager, images_dir)
    try:
        _finish_window_height(window, 1040, minimum=700)
        for look_id in look_ids:
            accent = _apply_look(theme_manager, app, look_id, report)
            app.processEvents()
            set_visual_tab_order(window)
            started_paint = time.perf_counter()
            window.repaint()
            app.processEvents()
            elapsed_ms = (time.perf_counter() - started_paint) * 1000
            image, qt_image = _rendered_images(window)
            check = _check_window(
                window, qt_image, elapsed_ms, 28,
                include_shape=False, accent=accent,
            )
            check["checks"].update(
                _check_kit_contract(window, theme_manager, WallpaperLibrary(images_dir))
            )
            check["passed"] = all(check["checks"].values())
            key = f"kit-{scale:g}-{look_id}"
            report["checks"][key] = check
            path = output / f"kit_{look_id}.png"
            _save_png(image, path)
            report["images"].append(str(path))
            print(f"UI review: kit {scale:g}x {look_id}", file=sys.stderr, flush=True)
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
    report["timings_seconds"] = {
        "kit_total": round(time.perf_counter() - started, 3),
    }
    return report


def _build_card_states_window(theme_manager) -> tuple[QWidget, list]:
    window = QWidget()
    window.setWindowTitle("PadRemote tool card states")
    window.setProperty("role", "background")
    layout = QVBoxLayout(window)
    layout.setContentsMargins(SPACING[3], SPACING[3], SPACING[3], SPACING[3])
    layout.setSpacing(PAGE_GAP)
    header = QLabel("Tool card states", window)
    header.setAccessibleName("Tool card states")
    layout.addWidget(header)
    grid = QGridLayout()
    grid.setSpacing(PAGE_GAP)
    for column in range(2):
        grid.setColumnStretch(column, 1)
    cards = []
    for index, (tool_id, name, state, can_stop, can_start) in enumerate(CARD_STATE_CASES):
        card = ToolCard(
            tool_id, name, f"{name} one-line description.", theme_manager,
            status=state, can_stop=can_stop, supports_start=can_start,
            icon_name="wrench", parent=window,
        )
        card.set_status(
            state,
            note="Could not start: executable missing." if state == "error" else "",
        )
        row, column = divmod(index, 2)
        grid.addWidget(card, row, column)
        cards.append((card, state, can_stop, can_start))
    layout.addLayout(grid)
    window.tool_cards = cards
    return window, cards


def _build_tools_window(theme_manager, root: Path):
    images_dir = root / "tools-wallpapers"
    _generate_images(images_dir)
    settings_path = root / "tools-settings.json"
    settings = SettingsStore(settings_path)
    library = WallpaperLibrary(images_dir)
    items = library.list()
    if items:
        settings.set("wallpaper_current_id", items[0].id)
    screens = [
        Screen(
            "Primary", "REVIEW-PRIMARY", "Review Panel",
            Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1040), 1.0, True,
        ),
        Screen(
            "Secondary", "REVIEW-SECONDARY", "Review Panel",
            Rect(1920, 0, 1280, 720), Rect(1920, 0, 1280, 680), 1.0, False,
        ),
    ]
    settings.set("wallpaper_monitor", screens[1].serial)
    settings.save()
    tools_page = ToolsPage(
        settings, theme_manager,
        tool_manager=_ReviewToolManager(), slot_model=SlotModel(),
        status_probe=lambda tool_ids: {
            tool_id: dict(TOOL_REVIEW_STATES.get(
                tool_id, {"installed": False, "running": False, "error": ""},
            ))
            for tool_id in tool_ids
        },
    )
    tools_page.refresh_timer.setInterval(TOOL_STATUS_POLL_MS)
    wallpapers_page = WallpapersPage(
        settings, theme_manager,
        native_settings=_ReviewNative(),
        wallpaper_library=library,
        wallpaper_adapter=_ReviewAdapter(),
        tool_manager=_ReviewToolManager(),
        native_ready=True,
        engine_probe=lambda: {"installed": True, "running": True, "error": ""},
        screens_provider=lambda: list(screens),
        transparency_reader=lambda: True,
        start_worker=False,
    )
    if items:
        wallpapers_page.thumb_grid.set_current(items[0].id)
        wallpapers_page.thumb_grid.set_selected(
            items[1].id if len(items) > 1 else items[0].id,
        )
    window = QWidget()
    window.setWindowTitle("PadRemote M38 pages")
    window.setProperty("role", "background")
    layout = QVBoxLayout(window)
    layout.setContentsMargins(SPACING[3], SPACING[3], SPACING[3], SPACING[3])
    layout.setSpacing(0)
    layout.addWidget(tools_page)
    layout.addWidget(wallpapers_page)
    window.tools_page = tools_page
    window.wallpapers_page = wallpapers_page
    window.library = library
    window.screens = screens
    return window, tools_page, wallpapers_page


def _resize_for_page(window: QWidget, page, width: int) -> None:
    window.setFixedWidth(width)
    page.setVisible(True)
    window.show()
    QApplication.processEvents()
    content = page.content
    content.layout().activate()
    if content.layout().hasHeightForWidth():
        height = content.layout().totalHeightForWidth(content.width())
    else:
        height = content.sizeHint().height()
    window.resize(width, max(640, height + SPACING[3] * 2))
    QApplication.processEvents()
    content.layout().activate()
    QApplication.processEvents()


def _check_tools_page_contract(page: ToolsPage, catalogue: list[dict]) -> dict[str, bool]:
    checks: dict[str, bool] = {}
    checks["M38_every_catalogue_tool_card"] = bool(
        set(page._cards) == {item["id"] for item in catalogue}
        and len(page._cards) == len(catalogue)
    )
    checks["M38_search_field_above_ten"] = bool(page.search_field.isVisible())
    checks["M38_refresh_cadence"] = bool(
        page.refresh_timer.interval() == TOOL_STATUS_POLL_MS
        and page.refresh_timer.isActive()
    )
    cards_ok = True
    for tool_id, card in page._cards.items():
        state = page._states[tool_id]
        action, label_key, enabled = primary_action_for_state(
            state, can_stop=card.can_stop,
            supports_start=supports_start(tool_id), tool_id=tool_id,
        )
        buttons = card.findChildren(QPushButton)
        cards_ok = cards_ok and (
            card.status_chip.status == state
            and bool(card.status_chip.text())
            and card.action_id == action
            and card.action_button.text() == text(label_key)
            and card.action_button.isEnabled() == enabled
            and len(buttons) == 1
            and buttons[0] is card.action_button
            and not (state == "not_installed" and card.action_id == "start")
        )
    checks["M38_every_card_state_matches_button"] = bool(cards_ok)
    rainmeter = page._cards["rainmeter"]
    checks["M38_running_without_stop_explained"] = bool(
        page._states["rainmeter"] == "running"
        and not rainmeter.can_stop
        and rainmeter.note_label.isVisible()
        and rainmeter.note_label.text() == text("tool_running_no_stop")
    )
    powertoys = page._cards["powertoys"]
    checks["M38_error_names_tool"] = bool(
        page._states["powertoys"] == "error"
        and powertoys.name_label.text() in powertoys.note_label.text()
        and "PowerToys install folder" in powertoys.note_label.text()
    )
    group_labels = {
        label.text()
        for label in page.findChildren(QLabel)
        if label.text() in {text(key) for _, key in SLOT_GROUPS}
    }
    expected_groups = {text(key) for _, key in SLOT_GROUPS}
    available_labels = {
        label.text()
        for label in page.available_collapsible.content.findChildren(QLabel)
        if label.text() in expected_groups
    }
    checks["M38_all_slot_groups_rendered"] = bool(
        (group_labels | available_labels) == expected_groups
    )
    checks["C22_not_colour_alone"] = all(
        chip.shape_kind and chip.color_role and chip.text()
        for card in page._cards.values()
        for chip in [card.status_chip]
    )
    return checks


def _check_wallpapers_page_contract(page: WallpapersPage) -> dict[str, bool]:
    checks: dict[str, bool] = {}
    grid = page.thumb_grid
    items = list(page.wallpaper_library.list())
    current_cells = [
        item_id for item_id, (_, _, _, label) in grid._cells.items()
        if label.isVisible()
    ]
    checks["M38_thumbgrid_current_marked"] = bool(
        len(grid._cells) == len(items) == 3
        and current_cells == [items[0].id]
        and any(tile.selected for _, tile, _, _ in grid._cells.values())
    )
    canvas = page.screen_map.canvas
    checks["M38_monitor_picker_reuses_screen_map"] = bool(
        page.screen_map.monitor_picker
        and canvas.monitor_picker
        and len(canvas.screens) == 2
        and len(canvas._edge_buttons) == 0
        and canvas.selected_monitor == page.screens[1].serial
    )
    modes = {
        page.fit_mode_combo.itemData(i) for i in range(page.fit_mode_combo.count())
    }
    checks["M38_fit_mode_choices"] = bool(
        modes == {"fill", "fit", "stretch", "tile", "center", "span"}
    )
    checks["M38_slideshow_and_disabled_shuffle"] = bool(
        page.slideshow_interval.minimum() == 30
        and page.slideshow_interval.maximum() == 3600
        and not page.slideshow_shuffle.isEnabled()
        and bool(text("wallpapers_slideshow_shuffle_unsupported"))
    )
    checks["M38_live_card_states"] = bool(
        page.engine_chip.status == "running"
        and page.engine_chip.text() == text("status_running")
        and page.engine_chip.shape_kind == "triangle"
        and page.wallpaper_pause_button.isEnabled()
        and page.wallpaper_play_button.isEnabled()
        and page.fullscreen_pause_toggle.isEnabled()
        and not page.battery_pause_toggle.isEnabled()
        and bool(text("wallpapers_live_pause_battery_unsupported"))
    )
    legacy_labels = {
        text("wallpapers_dark_mode"), text("wallpapers_light_mode"),
        text("wallpapers_show_icons"), text("wallpapers_hide_icons"),
        text("wallpapers_show_taskbar"), text("wallpapers_hide_taskbar"),
    }
    button_labels = {button.text() for button in page.appearance_buttons.values()}
    display_labels = {button.text() for button in page.display_buttons.values()}
    checks["M38_legacy_desktop_controls_present"] = bool(
        button_labels == legacy_labels
        and page.choose_wallpaper_button.text() == text("wallpapers_choose_button")
        and page.accent_button.text() == text("wallpapers_choose_accent")
        and page.restore_button.text() == text("wallpapers_restore")
        and display_labels == {
            text("wallpapers_internal"), text("wallpapers_clone"),
            text("wallpapers_extend"), text("wallpapers_external"),
        }
        and all(control.isEnabled() for control in page.native_setting_controls)
        and not page.transparency_toggle.isEnabled()
        and bool(text("wallpapers_transparency_unsupported"))
    )
    checks["C22_not_colour_alone"] = bool(
        page.engine_chip.shape_kind and page.engine_chip.color_role
        and page.engine_chip.text()
    )
    return checks


def render_tools_review(app, root: Path, scales: list[float], output: Path) -> dict:
    from .render import _check_window, _rendered_images

    started = time.perf_counter()
    output.mkdir(parents=True, exist_ok=True)
    library = LookLibrary(PACKAGE_ROOT / "data" / "looks", root / "tools-looks")
    theme_manager = ThemeManager(library)
    theme_manager.attach(app)
    look_ids = sorted(
        path.stem for path in library.builtin_dir.glob("*.json")
    )
    scale = scales[0]
    width = 1100
    report: dict = {
        "checks": {}, "scales": scales, "widths": [width], "images": [],
        "looks": {look_id: {"rejected": False, "issues": []} for look_id in look_ids},
    }
    states_window, states_cards = _build_card_states_window(theme_manager)
    pages_window, tools_page, wallpapers_page = _build_tools_window(theme_manager, root)
    catalogue = list(tools_page.catalog_items)
    try:
        _finish_window_height(states_window, width, minimum=640)
        tools_page.on_show()
        wallpapers_page.setVisible(False)
        _resize_for_page(pages_window, tools_page, width)
        tools_page.wait_for_refresh(app)
        wallpapers_page.refresh_engine_status()
        wallpapers_page.wait_for_idle(app)
        app.processEvents()

        def capture(widget, prefix, look_id, extra_checks=None):
            set_visual_tab_order(widget)
            started_paint = time.perf_counter()
            widget.repaint()
            app.processEvents()
            elapsed_ms = (time.perf_counter() - started_paint) * 1000
            image, qt_image = _rendered_images(widget)
            check = _check_window(
                widget, qt_image, elapsed_ms, 28,
                include_shape=False, accent=QColor(theme_manager.theme.colors["accent"]),
            )
            if extra_checks:
                check["checks"].update(extra_checks)
            check["passed"] = all(check["checks"].values())
            report["checks"][f"{prefix}-{scale:g}-{look_id}"] = check
            path = output / f"{prefix}_{look_id}.png"
            _save_png(image, path)
            report["images"].append(str(path))

        for look_id in look_ids:
            _apply_look(theme_manager, app, look_id, report)
            states_window.setPalette(app.palette())
            pages_window.setPalette(app.palette())
            for child in states_window.findChildren(QWidget):
                child.setPalette(app.palette())
            for child in pages_window.findChildren(QWidget):
                child.setPalette(app.palette())
            app.processEvents()
            states_ok = all(
                card.action_button.text() == text(
                    primary_action_for_state(
                        state, can_stop=can_stop,
                        supports_start=can_start, tool_id=card.tool_id,
                    )[1]
                )
                and not (state == "not_installed" and card.action_id == "start")
                for card, state, can_stop, can_start in states_cards
            )
            capture(states_window, "tools-states", look_id, {
                "M38_card_states": states_ok,
                "C22_not_colour_alone": all(
                    card.status_chip.shape_kind and card.status_chip.text()
                    for card, *_ in states_cards
                ),
            })
            tools_page.setVisible(True)
            wallpapers_page.setVisible(False)
            _resize_for_page(pages_window, tools_page, width)
            tools_page.wait_for_refresh(app)
            tools_page._sync_tab_order()
            app.processEvents()
            capture(pages_window, "tools-page", look_id, {
                "M38_tools_page_contract": all(
                    _check_tools_page_contract(tools_page, catalogue).values()
                ),
            })
            tools_page.available_collapsible.set_expanded(True)
            app.processEvents()
            _resize_for_page(pages_window, tools_page, width)
            tools_page._sync_tab_order()
            app.processEvents()
            capture(pages_window, "tools-available", look_id, {
                "M38_tools_available_expanded": bool(
                    tools_page.available_collapsible.is_expanded()
                    and tools_page.available_collapsible.content.isVisible()
                    and all(
                        page_state == "not_installed"
                        for tool_id, page_state in tools_page._states.items()
                        if page_state == "not_installed"
                    )
                    and any(
                        tools_page._states[tid] == "not_installed"
                        for tid in tools_page._cards
                    )
                ),
            })
            tools_page.available_collapsible.set_expanded(False)
            tools_page.on_hide()
            hidden_timer_ok = not tools_page.refresh_timer.isActive()
            tools_page.on_show()
            shown_timer_ok = tools_page.refresh_timer.isActive()
            tools_page.setVisible(False)
            wallpapers_page.setVisible(True)
            _resize_for_page(pages_window, wallpapers_page, width)
            wallpapers_page.wait_for_idle(app)
            wallpapers_page._sync_tab_order()
            app.processEvents()
            capture(pages_window, "wallpapers-page", look_id, {
                "M38_refresh_stops_on_hide": bool(hidden_timer_ok and shown_timer_ok),
                "M38_wallpapers_page_contract": all(
                    _check_wallpapers_page_contract(wallpapers_page).values()
                ),
            })
            print(f"UI review: tools {scale:g}x {look_id}", file=sys.stderr, flush=True)
    finally:
        tools_page.on_hide()
        wallpapers_page.shutdown()
        for widget in (states_window, pages_window):
            widget.close()
            widget.deleteLater()
        app.processEvents()
    report["timings_seconds"] = {
        "tools_total": round(time.perf_counter() - started, 3),
    }
    return report
