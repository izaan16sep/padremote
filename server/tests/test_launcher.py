import unittest
from unittest.mock import patch

from launcher import dispatch
from padserver.tray import studio_command_line
from padstudio.__main__ import main as studio_main, parse_args


class LauncherDispatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calls = []

    def server_main(self):
        self.calls.append(("server",))
        return 17

    def studio_main(self, arguments):
        self.calls.append(("studio", arguments))
        return 23

    def test_studio_flag_is_removed_before_dispatch(self):
        result = dispatch(
            ["--studio", "--page", "looks"],
            self.server_main,
            self.studio_main,
        )
        self.assertEqual(result, 23)
        self.assertEqual(self.calls, [("studio", ["--page", "looks"])])

    def test_island_flag_is_forwarded_and_other_arguments_are_preserved(self):
        result = dispatch(
            ["--island", "--page", "home"],
            self.server_main,
            self.studio_main,
        )
        self.assertEqual(result, 23)
        self.assertEqual(
            self.calls, [("studio", ["--island", "--page", "home"])]
        )

    def test_no_flag_keeps_the_server_path(self):
        result = dispatch([], self.server_main, self.studio_main)
        self.assertEqual(result, 17)
        self.assertEqual(self.calls, [("server",)])

    def test_frozen_tray_command_uses_executable_flags(self):
        self.assertEqual(
            studio_command_line(
                frozen=True, executable="PadRemote.exe"
            ),
            ["PadRemote.exe", "--studio"],
        )
        self.assertEqual(
            studio_command_line(
                island=True, frozen=True, executable="PadRemote.exe"
            ),
            ["PadRemote.exe", "--island"],
        )

    def test_source_tray_command_is_accepted_by_studio_parser(self):
        command = studio_command_line(
            island=True, frozen=False, executable="python"
        )
        self.assertEqual(command, ["python", "-m", "padstudio", "--island"])
        self.assertTrue(parse_args(command[3:]).island)
        studio_command = studio_command_line(
            frozen=True, executable="PadRemote.exe"
        )
        self.assertTrue(parse_args(studio_command[1:]).studio)
        self.assertEqual(studio_main(["--studio", "--headless"]), 0)
        self.assertEqual(studio_main(["--island", "--headless"]), 0)
        self.assertEqual(studio_main(["--page", "looks", "--headless"]), 0)
        self.assertTrue(parse_args(["--island", "--safe"]).safe)
        with self.assertRaises(SystemExit):
            studio_main(["--safe", "--headless"])

    def test_each_studio_page_is_accepted(self):
        for page in (
            "home", "phone", "island", "looks", "widgets",
            "wallpapers", "tools", "scenes", "settings",
        ):
            with self.subTest(page=page):
                self.assertEqual(parse_args(["--page", page]).page, page)

    def test_duplicate_studio_requests_raise_the_existing_window(self):
        class ExistingInstance:
            def __init__(self, path):
                self.path = path

            def acquire(self):
                return False

        with (
            patch("padstudio.core.single_instance.SingleInstance", ExistingInstance),
            patch("padstudio.winapi.windowstyle.raise_existing_studio") as raise_window,
        ):
            self.assertEqual(studio_main(["--studio"]), 0)
        raise_window.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
