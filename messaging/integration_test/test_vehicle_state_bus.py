# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Integration coverage for publisher -> ZeroMQ -> dispatcher vehicle state."""

from __future__ import annotations

import socket
import threading
import time

import pytest

from controllers.automotive.obd2.obd2_manager import Obd2Manager
from messaging.contracts.automotive import (
    VEHICLE_STATE_TOPIC,
    VehicleStatePublisher,
    decode_vehicle_state,
)
from messaging.contracts.automotive.vehicle_state_message import VehicleStateMessage
from messaging.message_dispatcher import MessageDispatcher
from messaging.zeromq import ZeroMqPublisher, ZeroMqSubscriber
from messaging.zeromq.broker import ZeroMqBroker
from protocols.obd2.simulated_obd2_adapter import SimulatedObd2Adapter


def _free_tcp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_simulated_obd_vehicle_state_crosses_message_bus() -> None:
    ingress = f"tcp://127.0.0.1:{_free_tcp_port()}"
    egress = f"tcp://127.0.0.1:{_free_tcp_port()}"
    while egress == ingress:
        egress = f"tcp://127.0.0.1:{_free_tcp_port()}"

    broker = ZeroMqBroker(ingress, egress)
    broker_thread = threading.Thread(target=broker.run, daemon=True)
    broker_thread.start()

    broker_deadline = time.monotonic() + 1.0
    while not broker.is_running and time.monotonic() < broker_deadline:
        time.sleep(0.01)
    assert broker.is_running, "ZeroMQ broker did not start"

    received: list[VehicleStateMessage] = []
    delivered = threading.Event()

    def handle_vehicle(message: VehicleStateMessage) -> None:
        received.append(message)
        delivered.set()

    dispatcher = MessageDispatcher(ZeroMqSubscriber(egress))
    dispatcher.register(
        VEHICLE_STATE_TOPIC,
        decode_vehicle_state,
        handle_vehicle,
    )
    dispatcher.start()

    adapter = SimulatedObd2Adapter()
    manager = Obd2Manager(adapter)
    manager.connect()
    publisher = ZeroMqPublisher(ingress)
    vehicle_publisher = VehicleStatePublisher(publisher, source="integration-test-obd2")

    try:
        # PUB/SUB subscription propagation is asynchronous, and the adaptive
        # OBD scheduler warms its cache one physical PID request at a time.
        # Keep publishing until the specific fields exercised by this
        # integration test have all been observed together.
        deadline = time.monotonic() + 3.0
        message = None
        while time.monotonic() < deadline:
            adapter.advance()
            delivered.clear()
            vehicle_publisher.publish(manager.read_state())
            delivered.wait(0.05)
            if not received:
                continue
            candidate = received[-1]
            if (
                candidate.data.engine_speed_rad_s is not None
                and candidate.data.throttle_position is not None
                and candidate.data.intake_manifold_pressure_pa is not None
                and candidate.data.barometric_pressure_pa is not None
                and candidate.data.boost_pressure_pa is not None
            ):
                message = candidate
                break

        assert message is not None, (
            "vehicle state was delivered but required cached OBD fields "
            "did not warm before the deadline"
        )
        assert message.source == "integration-test-obd2"
        assert message.data.vehicle_speed_m_s is None
        assert message.data.intake_manifold_pressure_pa is not None
        assert message.data.barometric_pressure_pa is not None
        assert message.data.boost_pressure_pa == pytest.approx(
            message.data.intake_manifold_pressure_pa - message.data.barometric_pressure_pa
        )
    finally:
        manager.disconnect()
        publisher.close()
        dispatcher.close()
        broker.close()
        broker_thread.join(timeout=1.0)
        assert not broker_thread.is_alive(), "ZeroMQ broker did not stop"
