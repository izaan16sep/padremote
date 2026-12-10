"""M7 firewall: the exact netsh builder, and no changes without administrator rights."""

from __future__ import annotations

import unittest
from unittest import mock

from padserver import config, firewall


class CommandBuilderTests(unittest.TestCase):
    def test_both_commands_carry_every_required_flag(self):
        commands = firewall.add_commands(48650, 48651)
        self.assertEqual(len(commands), 2)
        tcp, udp = commands
        for command in commands:
            self.assertIn("netsh advfirewall firewall add rule", command)
            self.assertIn("dir=in", command)
            self.assertIn("action=allow", command)
            self.assertIn(f"profile={config.FIREWALL_PROFILES}", command)
            self.assertIn(f"remoteip={config.FIREWALL_REMOTE_IP}", command)
        self.assertIn("protocol=TCP", tcp)
        self.assertIn("localport=48650", tcp)
        self.assertIn(config.FIREWALL_TCP_RULE, tcp)
        self.assertIn("protocol=UDP", udp)
        self.assertIn("localport=48651", udp)
        self.assertIn(config.FIREWALL_UDP_RULE, udp)

    def test_the_run_arguments_match_the_printed_command(self):
        args = firewall._add_args(config.FIREWALL_TCP_RULE, "TCP", 48650)
        rendered = " ".join(args)
        for part in ("dir=in", "action=allow", "protocol=TCP", "localport=48650"):
            self.assertIn(part, rendered)
        self.assertIn(f"name={config.FIREWALL_TCP_RULE}", args)


class EnsureRulesTests(unittest.TestCase):
    def test_non_admin_returns_the_commands_and_changes_nothing(self):
        with mock.patch.object(firewall, "is_admin", return_value=False), \
                mock.patch.object(firewall, "_run") as run:
            lines = firewall.ensure_rules(48650, 48651)

        run.assert_not_called()
        text = "\n".join(lines)
        self.assertIn("not administrator", text)
        self.assertIn("netsh advfirewall firewall add rule", text)
        self.assertIn("remoteip=LocalSubnet", text)

    def test_admin_adds_only_missing_rules(self):
        with mock.patch.object(firewall, "is_admin", return_value=True), \
                mock.patch.object(firewall, "_rule_exists", side_effect=[True, False]), \
                mock.patch.object(firewall, "_run", return_value=(0, "")) as run:
            lines = firewall.ensure_rules(48650, 48651)

        self.assertEqual(run.call_count, 1)
        self.assertIn("already allowed", "\n".join(lines))
        self.assertIn("allowed on private and public", "\n".join(lines))

    def test_admin_adds_both_when_missing(self):
        with mock.patch.object(firewall, "is_admin", return_value=True), \
                mock.patch.object(firewall, "_rule_exists", return_value=False), \
                mock.patch.object(firewall, "_run", return_value=(0, "")) as run:
            firewall.ensure_rules(48650, 48651)

        self.assertEqual(run.call_count, 2)
        first = run.call_args_list[0].args[0]
        second = run.call_args_list[1].args[0]
        self.assertIn("protocol=TCP", " ".join(first))
        self.assertIn("protocol=UDP", " ".join(second))

    def test_a_refused_add_shows_the_command_to_run_by_hand(self):
        with mock.patch.object(firewall, "is_admin", return_value=True), \
                mock.patch.object(firewall, "_rule_exists", return_value=False), \
                mock.patch.object(firewall, "_run", return_value=(1, "Access is denied.")):
            lines = firewall.ensure_rules(48650, 48651)

        text = "\n".join(lines)
        self.assertIn("Access is denied", text)
        self.assertIn("netsh advfirewall firewall add rule", text)

    def test_dry_run_never_runs_netsh(self):
        with mock.patch.object(firewall, "_run") as run, \
                mock.patch.object(firewall, "is_admin", return_value=True):
            lines = firewall.ensure_rules(48650, 48651, dry_run=True)

        run.assert_not_called()
        self.assertIn("not changed (--dry-run)", "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
