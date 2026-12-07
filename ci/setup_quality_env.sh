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
    "${packages[@]}" PyYAML scipy python-dateutil \
    'libmusicforge[analysis] @ git+https://github.com/markisrt4/libMusicForge.git@9edc8a51bca70bbd98fbb866272a44a212e351af' \
    'libsdrforge[zmq,audio] @ git+https://github.com/markisrt4/libSDRForge.git@7871e0d392fa8af6ca7af8f7648ad17ee0ada9b3' \
    'libNavigationForge @ git+https://github.com/markisrt4/libNavigationForge.git@7f4954045289cbcda04aa7219ead424b2f0f20e0'
