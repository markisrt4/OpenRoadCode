# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""Compose diagnostics against the service that owns the automotive connection."""
from config.service_runtime_config import ServiceRuntimeConfigParser
from controllers.automotive.diagnostics_scan_controller import DiagnosticsScanController
from services.automotive.automotive_command_client import AutomotiveCommandClient
from services.automotive.automotive_service_cli import DEFAULT_RUNTIME_CONFIG
from ui.ui_dispatcher_if import UiDispatcherIf


def configure_diagnostics(dispatcher: UiDispatcherIf) -> DiagnosticsScanController:
    config = ServiceRuntimeConfigParser(DEFAULT_RUNTIME_CONFIG).load().automotive
    client = AutomotiveCommandClient(config.command_endpoint)
    return DiagnosticsScanController(
        client.scan_diagnostics, dispatcher, availability=client.diagnostics_available,
    )
