from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class HiddenReason(str, Enum):
    DISABLED = "disabled"
    FULLSCREEN = "fullscreen"
    APP_RULE = "app_rule"
    MODE = "mode"
    USER = "user"
    MAXIMIZED = "maximized"


@dataclass(frozen=True)
class VisibilityInputs:
    mode: str = "always"
    enabled: bool = True
    fullscreen: bool = False
    app_rule: bool = False
    user_hidden: bool = False
    idle_expired: bool = False
    pointer_in_hotzone: bool = False
    peek_active: bool = False
    module_priority: int = 0
    pairing_open: bool = False


@dataclass(frozen=True)
class Decision:
    visible: bool
    reasons: tuple[HiddenReason, ...]
    slim: bool = False


class VisibilityPolicy:
    @staticmethod
    def evaluate(inputs: VisibilityInputs) -> Decision:
        reasons = []
        if not inputs.enabled:
            reasons.append(HiddenReason.DISABLED)
        if inputs.fullscreen:
            reasons.append(HiddenReason.FULLSCREEN)
        if inputs.app_rule:
            reasons.append(HiddenReason.APP_RULE)
        if inputs.user_hidden:
            reasons.append(HiddenReason.USER)

        mode = inputs.mode if inputs.mode in {
            "always", "auto_hide", "edge_reveal", "when_active",
        } else "always"
        if mode == "auto_hide":
            mode_visible = (
                not inputs.idle_expired
                or inputs.peek_active
                or inputs.pointer_in_hotzone
            )
        elif mode == "edge_reveal":
            mode_visible = inputs.pointer_in_hotzone
        elif mode == "when_active":
            mode_visible = (
                inputs.module_priority > 10
                or inputs.peek_active
                or inputs.pairing_open
            )
        else:
            mode_visible = True
        if not mode_visible:
            reasons.append(HiddenReason.MODE)
        return Decision(not reasons, tuple(reasons))
