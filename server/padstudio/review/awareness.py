from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication, QWidget

from padstudio.core.theme.library import LookLibrary
from padstudio.ui.island.modules import NowModule, PhoneModule, SystemModule
from padstudio.ui.island.geometry import island_size
from padstudio.ui.island.state import IslandState
from padstudio.ui.island.view import IslandView
from padstudio.ui.kit.banner import Banner
from padstudio.ui.services.models import (
    MediaSnapshot,
    PhoneSnapshot,
    PrivacySnapshot,
    Snapshot,
    SystemSnapshot,
)
from padstudio.ui.theme_manager import ThemeManager


def _policy_matrix_checks() -> dict[str, bool]:
    from padstudio.ui.island.visibility import (
        VisibilityInputs,
        VisibilityPolicy,
    )

    cases = 0
    all_match = True
    for mode in ("always", "auto_hide", "edge_reveal", "when_active"):
        for fullscreen in (False, True):
            for app_rule in (False, True):
                for user_hidden in (False, True):
                    for idle in (False, True):
                        for hotzone in (False, True):
                            for peek in (False, True):
                                for priority in (0, 11):
                                    for pairing in (False, True):
                                        for enabled in (False, True):
                                            cases += 1
                                            inputs = VisibilityInputs(
                                                mode=mode,
                                                enabled=enabled,
                                                fullscreen=fullscreen,
                                                app_rule=app_rule,
                                                user_hidden=user_hidden,
                                                idle_expired=idle,
                                                pointer_in_hotzone=hotzone,
                                                peek_active=peek,
                                                module_priority=priority,
                                                pairing_open=pairing,
                                            )
                                            result = VisibilityPolicy.evaluate(inputs)
                                            mode_visible = (
                                                True if mode == "always"
                                                else not idle or peek or hotzone
                                                if mode == "auto_hide"
                                                else hotzone
                                                if mode == "edge_reveal"
                                                else priority > 10 or peek or pairing
                                            )
                                            expected = (
                                                enabled
                                                and mode_visible
                                                and not fullscreen
                                                and not app_rule
                                                and not user_hidden
                                            )
                                            all_match = (
                                                all_match
                                                and result.visible == expected
                                            )
    return {
        "all_2048_cases_match": all_match and cases == 2048,
        "case_count_2048": cases == 2048,
    }


def render_awareness_review(
    app: QApplication,
    output: Path,
    package_root: Path,
) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    review_root = output / "awareness"
    review_root.mkdir(parents=True, exist_ok=True)
    builtin_looks = package_root / "data" / "looks"
    manager = ThemeManager(LookLibrary(
        builtin_looks,
        review_root / "custom-looks",
    ))
    manager.attach(app)
    look_ids = sorted(
        item.stem
        for item in builtin_looks.glob("*.json")
    )
    snapshot = Snapshot(
        phone=PhoneSnapshot(connected=True, available=True),
        media=MediaSnapshot(title="Review track", artist="PadRemote"),
        system=SystemSnapshot(cpu=27, ram=48, gpu=12),
        privacy=PrivacySnapshot(True, True, True),
    )
    images = []
    policy_checks = _policy_matrix_checks()
    state_count = 0
    image_save_ok = True
    dots_ok = True
    shapes_ok = True
    banner_ok = True
    for look_id in look_ids:
        applied = manager.apply(look_id)
        if applied.rejected:
            dots_ok = False
            continue
        for state in (
            IslandState.MINIMAL,
            IslandState.COMPACT,
            IslandState.PEEK,
            IslandState.EXPANDED,
        ):
            state_count += 1
            view = IslandView(
                manager,
                PhoneModule(),
                NowModule(),
                SystemModule(),
            )
            view.update_snapshot(snapshot)
            view.set_privacy_dots_enabled(True)
            view.set_glance("now", "Review track", "N")
            view.set_state(
                state,
                active_module="now",
                peek_module="now",
                enabled_modules=("phone", "now", "system"),
                style_id="float",
            )
            size = island_size(state, scale=100, style_id="float")
            view.resize(size.width, size.height)
            view.setFixedSize(size.width, size.height)
            view.stack.setFixedSize(size.width, size.height)
            view.show()
            app.processEvents()
            kinds = view.privacy_dot_kinds()
            dots_ok = dots_ok and kinds == ("camera", "microphone")
            shapes_ok = shapes_ok and view.privacy_dot_shapes() == (
                ("camera", "circle"),
                ("microphone", "rounded-square"),
            )
            image_path = review_root / f"{look_id}_{state.value}.png"
            image_save_ok = (
                view.grab().save(str(image_path), "PNG")
                and image_save_ok
            )
            images.append(str(image_path))
            view.set_privacy_dots_enabled(False)
            dots_ok = dots_ok and view.privacy_dot_kinds() == ()
            view.close()
        banner = Banner(
            "Another island-style app (other.exe) overlaps this spot.",
            manager,
            (
                ("Move to top left", lambda: None),
                ("Move to top right", lambda: None),
                ("Hide PadRemote Island", lambda: None),
                ("Ignore", lambda: None),
            ),
            variant="warning",
        )
        banner.setFixedWidth(720)
        banner.show()
        app.processEvents()
        banner_ok = (
            banner_ok
            and len(banner.buttons) == 4
            and banner.icon.pixmap() is not None
            and not banner.icon.pixmap().isNull()
        )
        image_path = review_root / f"{look_id}_conflict_banner.png"
        image_save_ok = (
            banner.grab().save(str(image_path), "PNG")
            and image_save_ok
        )
        images.append(str(image_path))
        banner.close()
    return {
        "checks": {
            "C19_visibility_table": {
                "passed": all(policy_checks.values()) and len(look_ids) == 8,
                "checks": dict(
                    policy_checks,
                    eight_looks_present=len(look_ids) == 8,
                ),
                "look_count": len(look_ids),
            },
            "C21_privacy_dots": {
                "passed": (
                    dots_ok
                    and len(look_ids) == 8
                    and state_count == 32
                    and image_save_ok
                ),
                "checks": {
                    "both_indicators_in_every_state": dots_ok,
                    "hidden_when_disabled": dots_ok,
                    "eight_looks_and_four_states_each": (
                        len(look_ids) == 8 and state_count == 32
                    ),
                    "review_images_saved": image_save_ok,
                },
                "look_count": len(look_ids),
            },
            "C22_not_colour_alone": {
                "passed": shapes_ok and banner_ok,
                "checks": {
                    "distinct_privacy_shapes": shapes_ok,
                    "conflict_banner_has_icon_and_four_actions": banner_ok,
                },
            },
        },
        "images": images,
        "looks": look_ids,
    }
