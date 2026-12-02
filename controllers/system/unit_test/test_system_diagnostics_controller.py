# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Tests for Raspberry Pi performance sampling."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import NamedTuple
from unittest.mock import patch

from controllers.system.system_diagnostics_controller import SystemDiagnosticsController


class SystemDiagnosticsControllerTest(unittest.TestCase):
    def test_snapshot_reads_live_performance_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proc = root / "proc"
            sys_root = root / "sys"
            proc.mkdir()

            thermal = sys_root / "class" / "thermal" / "thermal_zone0"
            thermal.mkdir(parents=True)
            (thermal / "type").write_text("cpu-thermal")
            frequency = (
                sys_root / "devices" / "system" / "cpu" / "cpu0" / "cpufreq" / "scaling_cur_freq"
            )
            frequency.parent.mkdir(parents=True)

            (proc / "stat").write_text(
                "cpu 100 0 100 800 0 0 0 0 0 0\ncpu0 25 0 25 200 0 0 0 0 0 0\n",
                encoding="utf-8",
            )
            (proc / "meminfo").write_text(
                "MemTotal: 1000000 kB\n"
                "MemAvailable: 250000 kB\n"
                "SwapTotal: 100000 kB\n"
                "SwapFree: 90000 kB\n",
                encoding="utf-8",
            )
            (proc / "uptime").write_text("90061.5 0.0\n", encoding="utf-8")
            (thermal / "temp").write_text("70000\n", encoding="utf-8")
            (thermal / "trip_point_0_temp").write_text("85000\n", encoding="utf-8")
            (thermal / "trip_point_0_type").write_text("passive\n", encoding="utf-8")
            frequency.write_text("2400000\n", encoding="utf-8")

            controller = SystemDiagnosticsController(
                proc_root=proc,
                sys_root=sys_root,
                disk_path=root,
            )

            with (
                patch.object(
                    controller,
                    "_read_load_1m",
                    return_value=2.0,
                ),
                patch(
                    "controllers.system.system_diagnostics_controller.os.cpu_count",
                    return_value=4,
                ),
                patch.object(
                    controller,
                    "_read_throttled_flags",
                    return_value="0x0",
                ),
            ):
                first = controller.snapshot()
                self.assertIsNone(first.cpu_percent)

                (proc / "stat").write_text(
                    "cpu 200 0 200 900 0 0 0 0 0 0\ncpu0 50 0 50 225 0 0 0 0 0 0\n",
                    encoding="utf-8",
                )
                second = controller.snapshot()

            self.assertAlmostEqual(second.cpu_percent or 0.0, 66.666, places=2)
            self.assertEqual(len(second.per_core_percent), 1)
            self.assertEqual(second.cpu_count, 4)
            self.assertEqual(second.load_1m, 2.0)
            self.assertEqual(second.cpu_frequency_mhz, 2400.0)

            self.assertAlmostEqual(second.memory_used_percent or 0.0, 75.0)
            self.assertAlmostEqual(second.memory_available_mb or 0.0, 244.14, places=1)
            self.assertAlmostEqual(second.swap_used_mb or 0.0, 9.77, places=1)

            self.assertAlmostEqual(second.temperature_c or 0.0, 70.0)
            self.assertAlmostEqual(second.thermal_headroom_c or 0.0, 15.0)
            self.assertEqual(second.throttled_flags, "0x0")
            self.assertAlmostEqual(second.uptime_seconds or 0.0, 90061.5)

            self.assertIsNotNone(second.disk_used_percent)
            self.assertIsNotNone(second.disk_free_gb)
            self.assertIsNotNone(second.disk_total_gb)

    def test_cpu_guest_time_is_not_double_counted_and_cores_sort_numerically(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            controller = SystemDiagnosticsController(proc_root=root)
            (root / "stat").write_text(
                "cpu 100 0 0 100 0 0 0 0 50 0\ncpu10 100 0 0 100\ncpu2 100 0 0 100\n"
            )
            controller._read_cpu_percentages()
            (root / "stat").write_text(
                "cpu 200 0 0 200 0 0 0 0 100 0\ncpu10 150 0 0 150\ncpu2 200 0 0 100\n"
            )
            total, cores = controller._read_cpu_percentages()
            self.assertEqual(total, 50)
            self.assertEqual(cores, (100, 50))

    def test_io_rates_ignore_counter_resets_and_new_interfaces(self) -> None:
        controller = SystemDiagnosticsController()
        self.assertEqual(controller._rates("network", {"eth0": (100, 200)}, 10), (None, None))
        self.assertEqual(
            controller._rates("network", {"eth0": (300, 600), "wlan0": (9999, 9999)}, 12),
            (100, 200),
        )
        self.assertEqual(controller._rates("network", {"eth0": (0, 0)}, 13), (None, None))
        self.assertEqual(controller._rates("network", None, 14), (None, None))
        self.assertEqual(controller._rates("network", {"eth0": (100, 100)}, 15), (None, None))

    def test_network_loopback_and_disk_partitions_do_not_inflate_activity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "net").mkdir()
            (root / "net/dev").write_text(
                "lo: 999999 0 0 0 0 0 0 0 999999 0 0 0 0 0 0 0\n"
                "eth0: 100 0 0 0 0 0 0 0 200 0 0 0 0 0 0 0\n"
            )
            sys_root = root / "sys"
            for name in ("sda", "sda1", "loop0", "dm-0"):
                (sys_root / "class/block" / name).mkdir(parents=True)
            (sys_root / "class/block/sda1/partition").write_text("1")
            (root / "diskstats").write_text(
                "8 0 sda 1 0 100 0 1 0 200 0 0 0 0\n"
                "8 1 sda1 1 0 100 0 1 0 200 0 0 0 0\n"
                "7 0 loop0 1 0 100 0 1 0 200 0 0 0 0\n"
                "253 0 dm-0 1 0 100 0 1 0 200 0 0 0 0\n"
            )
            controller = SystemDiagnosticsController(proc_root=root, sys_root=sys_root)
            self.assertEqual(controller._read_network(), {"eth0": (100, 200)})
            self.assertEqual(controller._read_disk_counters(), {"sda": (51200, 102400)})

    def test_missing_sources_stay_unavailable_and_non_pi_has_no_assumed_limit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            controller = SystemDiagnosticsController(proc_root=root, sys_root=root)
            self.assertEqual(controller._read_cpu_percentages(), (None, ()))
            self.assertIsNone(controller._read_network())
            self.assertIsNone(controller._read_disk_counters())
            self.assertIsNone(controller._read_thermal_limit_c())

    def test_pi_thermal_limit_fallback_and_firmware_unavailability(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "firmware/devicetree/base/model"
            model.parent.mkdir(parents=True)
            model.write_text("Raspberry Pi 5 Model B")
            controller = SystemDiagnosticsController(sys_root=root)
            self.assertEqual(controller._read_thermal_limit_c(), 85)
            with patch(
                "controllers.system.system_diagnostics_controller.subprocess.run",
                side_effect=FileNotFoundError,
            ):
                self.assertIsNone(controller._read_throttled_flags())

    def test_blocked_host_cpu_is_explained_and_does_not_replace_process_cpu(self) -> None:
        controller = SystemDiagnosticsController(process_time=iter((10.0, 10.5)).__next__)
        with patch.object(Path, "read_text", side_effect=PermissionError):
            self.assertEqual(controller._read_cpu_percentages(), (None, ()))
        self.assertEqual(controller._cpu_unavailable_reason, "blocked by operating system")
        self.assertIsNone(controller._read_process_cpu_percent(1))
        self.assertEqual(controller._read_process_cpu_percent(2), 50)

    def test_process_cpu_accounts_for_multiple_threads_and_invalid_intervals(self) -> None:
        controller = SystemDiagnosticsController(process_time=iter((10, 12, 12, 1)).__next__)
        self.assertIsNone(controller._read_process_cpu_percent(10))
        self.assertEqual(controller._read_process_cpu_percent(11), 200)
        self.assertIsNone(controller._read_process_cpu_percent(11))
        self.assertIsNone(controller._read_process_cpu_percent(12))

    def test_termux_storage_defaults_to_data_filesystem_and_explicit_override_wins(self) -> None:
        with patch.dict(
            "os.environ", {"TERMUX_VERSION": "0.118", "PREFIX": "/data/data/com.termux/files/usr"}
        ):
            controller = SystemDiagnosticsController()
            self.assertEqual(controller._disk_path, Path.home())
            self.assertEqual(
                SystemDiagnosticsController(disk_path="/mnt/data")._disk_path, Path("/mnt/data")
            )
        with patch.dict("os.environ", {"TERMUX_VERSION": "", "PREFIX": "/usr"}):
            self.assertEqual(SystemDiagnosticsController()._disk_path, Path("/"))

    def test_storage_usage_excludes_reserved_free_blocks(self) -> None:
        class Usage(NamedTuple):
            total: int
            used: int
            free: int

        usage = Usage(1000, 700, 250)
        controller = SystemDiagnosticsController()
        with patch(
            "controllers.system.system_diagnostics_controller.shutil.disk_usage", return_value=usage
        ):
            self.assertEqual(controller._read_disk(), (1000, 700, 250))
            sample = controller.snapshot()
        self.assertEqual(sample.disk_used_percent, 70)

    def test_thermal_headroom_uses_hottest_sensors_own_trip_points(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, temperature, limit in (
                ("thermal_zone0", 90000, 110000),
                ("thermal_zone1", 40000, 50000),
            ):
                zone = root / "class/thermal" / name
                zone.mkdir(parents=True)
                (zone / "type").write_text("cpu-thermal")
                (zone / "temp").write_text(str(temperature))
                (zone / "trip_point_0_temp").write_text(str(limit))
                (zone / "trip_point_0_type").write_text("critical")
            controller = SystemDiagnosticsController(sys_root=root)
            reading = controller._read_thermal_state()
            self.assertEqual(reading, (90, 110, "thermal_zone0"))
            self.assertEqual(controller.snapshot().thermal_headroom_c, 20)

    def test_thermal_units_are_always_kernel_millidegrees(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            zone = root / "class/thermal/thermal_zone0"
            zone.mkdir(parents=True)
            (zone / "type").write_text("cpu-thermal")
            (zone / "temp").write_text("500")
            controller = SystemDiagnosticsController(sys_root=root)
            self.assertEqual(controller._read_thermal_state(), (0.5, None, "thermal_zone0"))

    def test_android_ignores_anonymous_and_virtual_hot_zones(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, kind, temperature in (
                ("thermal_zone0", "cpu-thermal", 45000),
                ("thermal_zone57", "virtual-policy", 105000),
            ):
                zone = root / "class/thermal" / name
                zone.mkdir(parents=True)
                (zone / "type").write_text(kind)
                (zone / "temp").write_text(str(temperature))
            controller = SystemDiagnosticsController(sys_root=root)
            controller._android = True
            self.assertEqual(controller._read_thermal_state(), (45, None, "thermal_zone0"))
            self.assertEqual(len(controller._thermal_sources), 2)
            (root / "class/thermal/thermal_zone0/type").unlink()
            self.assertEqual(controller._read_thermal_state(), (None, None, None))
            self.assertIn("No identified", controller._thermal_detail)

    def test_android_battery_zone_is_separate_from_cpu_summary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            zone = root / "class/thermal/thermal_zone0"
            zone.mkdir(parents=True)
            (zone / "type").write_text("battery")
            (zone / "temp").write_text("38000")
            (zone / "trip_point_0_type").write_text("critical")
            (zone / "trip_point_0_temp").write_text("60000")
            controller = SystemDiagnosticsController(sys_root=root)
            controller._android = True
            self.assertEqual(controller._read_thermal_state(), (None, None, None))
            self.assertIsNone(controller._thermal_source_type)
            self.assertEqual(controller.snapshot().thermal_sources[0].temperature_c, 38)


if __name__ == "__main__":
    unittest.main()
