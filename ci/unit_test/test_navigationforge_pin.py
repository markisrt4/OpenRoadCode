# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""Keep the supported navigation library installation paths reproducible."""

import re
from pathlib import Path

from scripts.dependency_revisions import declarations

ROOT = Path(__file__).resolve().parents[2]


def test_navigationforge_is_pinned_consistently() -> None:
    dependency = declarations(ROOT)["libnavigationforge"]
    assert re.fullmatch(r"[0-9a-f]{40}", dependency.revision)
    assert not dependency.optional
    for path in (
        "ci/setup_quality_env.sh",
        "scripts/installers/install_python_env.sh",
        "scripts/termux/install.sh",
    ):
        installer = (ROOT / path).read_text()
        assert re.search(r"dependency_revisions\.py.* sync libnavigationforge", installer), path
        assert not re.search(r"libNavigationForge\.git@", installer), path
