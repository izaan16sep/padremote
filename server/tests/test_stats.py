"""M6 stats: psutil and NVML are faked; missing packages give null and a plain-words note."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from padserver.stats import StatsProvider


def fake_psutil(cpu=12.4, ram=43.6):
    return SimpleNamespace(
        cpu_percent=mock.Mock(return_value=cpu),
        virtual_memory=mock.Mock(return_value=SimpleNamespace(percent=ram)),
    )


def fake_nvml(gpu=57):
    return SimpleNamespace(
        nvmlInit=mock.Mock(),
        nvmlShutdown=mock.Mock(),
        nvmlDeviceGetHandleByIndex=mock.Mock(return_value="handle"),
        nvmlDeviceGetUtilizationRates=mock.Mock(return_value=SimpleNamespace(gpu=gpu)),
    )


class StatsTests(unittest.TestCase):
    def test_sample_has_the_wire_shape_and_whole_percents(self):
        provider = StatsProvider(fake_psutil(), fake_nvml())
        self.assertEqual(provider.sample(), {"t": "stats", "cpu": 12, "gpu": 57, "ram": 44})

    def test_first_cpu_reading_is_thrown_away(self):
        psutil = fake_psutil()
        provider = StatsProvider(psutil, None)
        provider.sample()
        self.assertEqual(psutil.cpu_percent.call_count, 2)   # prime + real
        provider.sample()
        self.assertEqual(psutil.cpu_percent.call_count, 3)   # no second prime

    def test_values_are_clamped_to_0_100(self):
        provider = StatsProvider(fake_psutil(cpu=250.0, ram=-3.0), None)
        sample = provider.sample()
        self.assertEqual((sample["cpu"], sample["ram"]), (100, 0))

    def test_without_psutil_cpu_and_ram_are_null_and_the_note_says_so(self):
        provider = StatsProvider(None, fake_nvml())
        sample = provider.sample()
        self.assertIsNone(sample["cpu"])
        self.assertIsNone(sample["ram"])
        self.assertEqual(sample["gpu"], 57)
        notes = provider.describe_support()
        self.assertEqual(len(notes), 1)
        self.assertIn("psutil", notes[0])

    def test_without_nvml_the_gpu_is_null_and_the_note_says_so(self):
        provider = StatsProvider(fake_psutil(), None)
        self.assertIsNone(provider.sample()["gpu"])
        self.assertIn("GPU", provider.describe_support()[0])

    def test_nothing_missing_means_no_notes(self):
        self.assertEqual(StatsProvider(fake_psutil(), fake_nvml()).describe_support(), [])

    def test_a_machine_without_an_nvidia_card_gives_null_and_asks_only_once(self):
        nvml = fake_nvml()
        nvml.nvmlInit.side_effect = RuntimeError("no driver")
        provider = StatsProvider(fake_psutil(), nvml)
        self.assertIsNone(provider.sample()["gpu"])
        self.assertIsNone(provider.sample()["gpu"])
        self.assertEqual(nvml.nvmlInit.call_count, 1)

    def test_a_failing_psutil_call_gives_null_not_a_crash(self):
        psutil = fake_psutil()
        psutil.virtual_memory.side_effect = OSError("boom")
        sample = StatsProvider(psutil, None).sample()
        self.assertIsNone(sample["ram"])
        self.assertEqual(sample["cpu"], 12)

    def test_nvml_is_opened_once_and_closed(self):
        nvml = fake_nvml()
        provider = StatsProvider(fake_psutil(), nvml)
        provider.sample()
        provider.sample()
        provider.close()
        self.assertEqual(nvml.nvmlInit.call_count, 1)
        nvml.nvmlShutdown.assert_called_once_with()

    def test_real_imports_never_raise_when_packages_are_missing(self):
        with mock.patch.dict("sys.modules", {"psutil": None, "pynvml": None}):
            provider = StatsProvider()
            self.assertEqual(provider.sample(), {"t": "stats", "cpu": None, "gpu": None, "ram": None})
            self.assertEqual(len(provider.describe_support()), 2)


if __name__ == "__main__":
    unittest.main()
