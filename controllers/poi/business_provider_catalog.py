# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Platform integration metadata loaded from OpenRoadCode catalog data."""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from controllers.poi.business_icons import icon_bytes
from ui.navigation.android_app_catalog_if import AndroidAppChoice, AndroidAppGroup
from ui.navigation.poi_models import PoiIcon

_INTEGRATION_DIR = Path(__file__).with_name("catalog") / "integrations"


@dataclass(frozen=True, slots=True)
class BusinessProvider:
    """Execution metadata kept separate from the platform-neutral POI model."""

    provider_id: str
    order_url: str | None = None
    android_package: str | None = None
    name: str | None = None
    install_group: str | None = None


def _load_integrations(directory: Path = _INTEGRATION_DIR) -> dict[str, BusinessProvider]:
    merged: dict[str, dict[str, str]] = {}

    for path in sorted(directory.glob("*.toml")):
        with path.open("rb") as stream:
            document = tomllib.load(stream)

        for provider_id, raw in document.get("integration", {}).items():
            target = merged.setdefault(provider_id, {})
            for key, value in raw.items():
                if key in target and target[key] != value:
                    raise ValueError(
                        f"Conflicting integration value for {provider_id!r}.{key} in {path}"
                    )
                target[key] = str(value)

    apps = directory.parent / "android_apps.json"
    if apps.exists():
        document = json.loads(apps.read_text())
        if document.get("schema_version") != 1:
            raise ValueError("Unsupported Android app registry schema")
        for provider_id, raw in document["apps"].items():
            package = raw["package"]
            if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*)+", package):
                raise ValueError("Invalid Android package in business registry")
            target = merged.setdefault(provider_id, {})
            if target.get("package", package) != package:
                raise ValueError("Conflicting Android app mapping")
            target["package"] = package
            for field in ("name", "install_group"):
                if field in raw:
                    target[field] = raw[field]

    return {
        provider_id: BusinessProvider(
            provider_id=provider_id,
            order_url=values.get("order"),
            android_package=values.get("package"),
            name=values.get("name"),
            install_group=values.get("install_group"),
        )
        for provider_id, values in merged.items()
    }


_PROVIDERS = _load_integrations()


def get_business_provider(provider_id: str | None) -> BusinessProvider | None:
    """Return execution metadata for a canonical provider identifier."""
    if not provider_id:
        return None
    return _PROVIDERS.get(provider_id)


def android_install_choices(group: AndroidAppGroup) -> tuple[AndroidAppChoice, ...]:
    """Return the cataloged Play Store choices in alphabetical order."""
    return tuple(
        sorted(
            (
                AndroidAppChoice(
                    provider.provider_id,
                    provider.name,
                    PoiIcon(icon) if (icon := icon_bytes(provider.provider_id)) else None,
                )
                for provider in _PROVIDERS.values()
                if provider.install_group == group.value and provider.name
            ),
            key=lambda choice: choice.name.casefold(),
        )
    )
