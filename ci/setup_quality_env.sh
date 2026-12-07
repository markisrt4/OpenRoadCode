#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
unset PYTHONPATH PYTHONHOME
export PYTHONNOUSERSITE=1
bash scripts/install_forge_ci.sh
env_dir="$PWD/.venv-quality"
dev_requirements=(-r requirements-dev.txt)
if [[ -n "${TERMUX_VERSION:-}" || "${PREFIX:-}" == */com.termux/files/usr ]]; then
    dev_requirements=(pytest==9.2.0 mypy==2.4.1)
fi
# Reuse portable feature dependencies without invoking runtime installers,
# hardware provisioning, or SDR region configuration.
source scripts/installers/installer_features.sh
packages=()
for feature in base desktop-ui web-ui gps automotive bluetooth; do
    while IFS= read -r package; do
        [[ -n "$package" ]] && packages+=("$package")
    done < <(get_feature_python_packages "$feature")
done
"$env_dir/bin/python" -I -m forge_ci.provision --constraints constraints-quality-linux.txt \
    --native numpy --native scipy --native pillow --native pyzmq \
    --drop-constraint mypy --drop-constraint ruff --drop-constraint librt \
    --drop-constraint mypy_extensions --drop-constraint pathspec -- "${dev_requirements[@]}" \
    "${packages[@]}" PyYAML scipy python-dateutil "httpx>=0.27,<1"

"$env_dir/bin/python" -I scripts/dependency_revisions.py sync libnavigationforge libmusicforge libsdrforge
if [[ -z "${TERMUX_VERSION:-}" && "${PREFIX:-}" != */com.termux/files/usr ]]; then
    music_requirement="$("$env_dir/bin/python" -I scripts/dependency_revisions.py installed-requirement libmusicforge)"
    sdr_requirement="$("$env_dir/bin/python" -I scripts/dependency_revisions.py installed-requirement libsdrforge)"
    "$env_dir/bin/python" -m pip install -c constraints-quality-linux.txt "$music_requirement" "$sdr_requirement"
fi
"$env_dir/bin/python" -I scripts/dependency_revisions.py check libnavigationforge libmusicforge libsdrforge
"$env_dir/bin/python" -I -m forge_ci.dependencies
