# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""Capability probing excludes metadata and inaccessible video nodes."""

import struct
from pathlib import Path
from unittest.mock import Mock

from hardware_io.camera.v4l2_discovery import capture_devices


def test_discovery_filters_nodes_and_prefers_usb_capture(monkeypatch):
    import fcntl

    nodes = {
        0: (0x04000001, 0, b"platform:camera"),
        1: (0x84000001, 0x04800000, b"usb:metadata"),
        2: (0x80000000, 0x04000001, b"usb:capture"),
        3: (0x04000002, 0, b"usb:output"),
        4: (0x04001000, 0, b"usb:multiplanar"),
    }
    monkeypatch.setattr(
        Path,
        "glob",
        lambda *_: [Path(f"/dev/video{i}") for i in [4, 1, 0, 2, 3, 5]] + [Path("/dev/videotext")],
    )

    def opening(path, flags):
        number = int(path.name[5:])
        if number == 5:
            raise PermissionError("not accessible")
        return number

    def query(fd, request, buffer, mutate):
        assert request == 0x80685600 and mutate
        caps, device_caps, bus = nodes[fd]
        struct.pack_into("=II", buffer, 84, caps, device_caps)
        buffer[48 : 48 + len(bus)] = bus

    closing = Mock()
    monkeypatch.setattr("hardware_io.camera.v4l2_discovery.os.open", opening)
    monkeypatch.setattr("hardware_io.camera.v4l2_discovery.os.close", closing)
    monkeypatch.setattr(fcntl, "ioctl", query)
    assert capture_devices() == ["/dev/video2", "/dev/video4", "/dev/video0"]
    assert closing.call_count == 5


def test_failed_capability_probe_closes_descriptor(monkeypatch):
    import fcntl

    monkeypatch.setattr(Path, "glob", lambda *_: [Path("/dev/video0")])
    monkeypatch.setattr("hardware_io.camera.v4l2_discovery.os.open", lambda *_: 9)
    closing = Mock()
    monkeypatch.setattr("hardware_io.camera.v4l2_discovery.os.close", closing)
    monkeypatch.setattr(fcntl, "ioctl", Mock(side_effect=OSError("not a video device")))
    assert capture_devices() == []
    closing.assert_called_once_with(9)
