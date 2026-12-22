from __future__ import annotations

import unittest

from padstudio.ui.island.geometry import IslandSize, island_size
from padstudio.ui.island.state import (
    IslandState,
    IslandStateMachine,
    peek_duration_ms,
    winning_glance,
)


class IslandStateTests(unittest.TestCase):
    def test_idle_state_and_module_order_are_respected(self):
        machine = IslandStateMachine("minimal", ["system", "now"])
        self.assertEqual(machine.state, IslandState.MINIMAL)
        self.assertEqual(machine.active_module, "system")
        self.assertEqual(
            winning_glance(machine.modules, {"system": 10, "now": 60}),
            "now",
        )
        self.assertEqual(
            winning_glance(("phone", "now"), {"phone": 5, "now": 5}),
            "phone",
        )
        self.assertIsNone(winning_glance(machine.modules, {}))

    def test_peek_interrupt_priority_expiry_and_pairing_lifetime(self):
        machine = IslandStateMachine()
        self.assertTrue(machine.request_peek("now", 60, 1, 4000))
        self.assertFalse(machine.request_peek("phone", 20, 2, 3000))
        self.assertTrue(machine.request_peek("phone", 80, 2, 3000))
        self.assertEqual(machine.advance(4.99), IslandState.PEEK)
        self.assertEqual(machine.advance(5), IslandState.COMPACT)
        self.assertTrue(machine.request_peek("phone", 20, 6, None))
        self.assertEqual(peek_duration_ms("phone", pairing=True), None)
        self.assertFalse(machine.end_peek("now"))
        self.assertTrue(machine.end_peek("phone"))
        self.assertEqual(machine.state, IslandState.COMPACT)

    def test_peek_suppression_and_fullscreen_visibility_restore(self):
        machine = IslandStateMachine()
        machine.set_conditions(pad_active=True, fullscreen=False, now=1)
        self.assertFalse(machine.request_peek("now", 60, 1, 4000))
        machine.set_conditions(pad_active=False, fullscreen=False, now=2)
        self.assertTrue(machine.request_peek("now", 60, 2, 4000))
        machine.set_conditions(pad_active=False, fullscreen=True, now=3)
        self.assertFalse(machine.visible)
        machine.set_conditions(pad_active=False, fullscreen=False, now=4)
        self.assertTrue(machine.visible)
        self.assertEqual(machine.state, IslandState.PEEK)
        machine.set_conditions(pad_active=True, fullscreen=False, now=4.1)
        self.assertEqual(machine.state, IslandState.COMPACT)

    def test_edge_reveal_suppresses_module_and_bar_peeks(self):
        machine = IslandStateMachine()
        machine.set_conditions(
            pad_active=False,
            fullscreen=False,
            now=0,
            suppress_peeks=True,
        )
        self.assertFalse(machine.request_peek("now", 60, 1, 4000))
        self.assertFalse(machine.request_bar_peek("volume", 50, now=1))
        machine.set_conditions(
            pad_active=False,
            fullscreen=False,
            now=2,
            suppress_peeks=False,
        )
        self.assertTrue(machine.request_peek("now", 60, 2, 4000))

    def test_click_tabs_escape_hover_and_close_delay(self):
        machine = IslandStateMachine(modules=["phone", "now"])
        self.assertTrue(machine.click())
        self.assertEqual(machine.state, IslandState.EXPANDED)
        self.assertTrue(machine.select_tab("now"))
        self.assertFalse(machine.select_tab("system"))
        machine.pointer_leave(0)
        self.assertEqual(machine.advance(0.599), IslandState.EXPANDED)
        self.assertEqual(machine.advance(0.6), IslandState.COMPACT)
        machine.click()
        self.assertEqual(machine.active_module, "phone")
        hovering = IslandStateMachine(open_on="hover", hover_delay_ms=150)
        hovering.pointer_enter(0)
        self.assertEqual(hovering.advance(0.149), IslandState.COMPACT)
        self.assertEqual(hovering.advance(0.15), IslandState.EXPANDED)
        self.assertTrue(hovering.escape())
        self.assertEqual(hovering.state, IslandState.COMPACT)

    def test_reconfiguration_preserves_enabled_state_and_resets_removed_module(self):
        machine = IslandStateMachine(modules=["phone", "now"])
        machine.open()
        machine.select_tab("now")
        machine.configure(
            idle_style="minimal",
            modules=["system"],
            open_on="click",
            hover_delay_ms=200,
            close_delay_ms=600,
        )
        self.assertEqual(machine.state, IslandState.EXPANDED)
        self.assertEqual(machine.active_module, "system")
        self.assertEqual(machine.modules, ("system",))
        machine.close()
        self.assertEqual(machine.state, IslandState.MINIMAL)


class IslandGeometryTests(unittest.TestCase):
    def test_state_size_table_and_scaling(self):
        self.assertEqual(
            island_size(IslandState.MINIMAL),
            IslandSize(28, 28),
        )
        self.assertEqual(
            island_size(IslandState.COMPACT, compact_width=100),
            IslandSize(160, 36),
        )
        self.assertEqual(
            island_size(IslandState.COMPACT, compact_width=400),
            IslandSize(320, 36),
        )
        self.assertEqual(
            island_size(IslandState.PEEK),
            IslandSize(380, 96),
        )
        self.assertEqual(
            island_size(IslandState.EXPANDED, module="phone"),
            IslandSize(440, 208),
        )
        self.assertEqual(
            island_size(
                IslandState.EXPANDED, module="phone",
                size_preset="small",
            ),
            IslandSize(400, 208),
        )
        self.assertEqual(
            island_size(
                IslandState.EXPANDED, module="phone",
                size_preset="large",
            ),
            IslandSize(480, 208),
        )
        self.assertEqual(
            island_size(IslandState.EXPANDED, module="now", scale=150),
            IslandSize(660, 288),
        )
        for scale in (75, 100, 150):
            self.assertEqual(
                island_size(IslandState.COMPACT, scale=scale),
                IslandSize(round(232 * scale / 100), round(36 * scale / 100)),
            )
        with self.assertRaises(ValueError):
            island_size(IslandState.PEEK, scale=151)


if __name__ == "__main__":
    unittest.main()
