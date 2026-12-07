# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

"""Keep the supported navigation library installation paths reproducible."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_navigationforge_is_pinned_consistently() -> None:
    revisions = set()
    for path in (
        "ci/setup_quality_env.sh",
        "scripts/installers/install_python_env.sh",
        "scripts/termux/install.sh",
    ):
        matches = re.findall(
            r"git\+https://github\.com/markisrt4/libNavigationForge\.git@([^'\s]+)",
            (ROOT / path).read_text(),
        )
        assert len(matches) == 1, path
        assert re.fullmatch(r"[0-9a-f]{40}", matches[0]), path
        revisions.add(matches[0])
    assert len(revisions) == 1
