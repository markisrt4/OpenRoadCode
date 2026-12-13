#!/data/data/com.termux/files/usr/bin/bash
# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

set -euo pipefail

if [[ "${PREFIX:-}" != /data/data/com.termux/files/usr ]]; then
  echo "[!] Run this script from native Termux, not from a proot Linux distribution." >&2
  exit 1
fi

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
VENV_DIR="${VENV_DIR:-$PROJECT_ROOT/venv-termux}"
FEATURES_FILE="$PROJECT_ROOT/scripts/installers/installer_features.sh"

config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
mkdir -p "$config_home/openroadcode"
printf 'target = "termux"\n' > "$config_home/openroadcode/host.toml"
echo "[*] Persisted OpenRoadCode host target: termux"

if [[ ! -f "$FEATURES_FILE" ]]; then
  echo "[!] Feature definitions not found: $FEATURES_FILE" >&2
  exit 1
fi
# shellcheck disable=SC1090
source "$FEATURES_FILE"

if (( $# > 0 )); then
  FEATURES=("$@")
else
  FEATURES=(base desktop-ui web-ui browser streamlit spotify sdrforge navigation)
fi

if [[ " ${FEATURES[*]} " == *" desktop-ui "* && " ${FEATURES[*]} " != *" sdrforge "* ]]; then
  FEATURES+=(sdrforge)
fi

echo "[*] Termux features: ${FEATURES[*]}"
echo "[*] Updating Termux packages..."
pkg update

echo "[*] Upgrading installed Termux packages..."
pkg upgrade -y

echo "[*] Enabling the Termux X11 repository..."
pkg install -y x11-repo

echo "[*] Installing OpenRoadCode Termux host prerequisites..."
pkg install -y \
  git \
  less \
  python \
  python-tkinter \
  python-numpy \
  termux-api \
  termux-x11-nightly \
  xfce4 \
  dbus \
  xorg-xrandr \
  xdotool \
  xorg-xprop \
  chromium

if [[ " ${FEATURES[*]} " == *" android-integration "* ]]; then
  pkg install -y android-tools
fi

echo "[*] Creating Termux Python virtual environment: $VENV_DIR"
python -m venv --system-site-packages "$VENV_DIR"
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
python -m pip install --upgrade pip wheel setuptools

python_packages=()
for feature in "${FEATURES[@]}"; do
  if ! is_known_feature "$feature"; then
    echo "[!] Unknown Termux feature: $feature" >&2
    exit 1
  fi
  while read -r package; do
    [[ -z "$package" ]] && continue
    # Use the native package to avoid building Ruff from source through pip.
    if [[ "$package" == ruff==* ]]; then
      if [[ $("$PREFIX/bin/ruff" --version 2>/dev/null || true) != "ruff ${package#ruff==}" ]]; then
        pkg install -y ruff
      fi
      if [[ $("$PREFIX/bin/ruff" --version) != "ruff ${package#ruff==}" ]]; then
        echo "[!] Install the native Termux Ruff version ${package#ruff==}." >&2
        exit 1
      fi
      continue
    fi
    if [[ " ${python_packages[*]} " != *" $package "* ]]; then
      python_packages+=("$package")
    fi
  done < <(get_feature_python_packages "$feature")
done

if (( ${#python_packages[@]} > 0 )); then
  echo "[*] Installing feature-selected Python packages..."
  python -m pip install "${python_packages[@]}"
fi

echo "[*] Installing shared navigation engine..."
python -m pip install -r "$PROJECT_ROOT/requirements-navigation.txt"
echo "[*] Installing portable camera and perception backend..."
SKBUILD_WHEEL_CMAKE=false SKBUILD_WHEEL_PLATLIB=false python -m pip install -r "$PROJECT_ROOT/requirements-vision.txt"

echo "[*] Installing shared music-analysis engine..."
bash "$PROJECT_ROOT/scripts/installers/install_libmusicforge.sh"

if [[ " ${FEATURES[*]} " == *" sdrforge "* ]]; then
  pkg install -y python-scipy libusb
  python -m pip install pyzmq
  bash "$PROJECT_ROOT/scripts/installers/install_libsdrforge.sh"
fi

deactivate

echo
bash "$SCRIPT_DIR/check_termux.sh" "$VENV_DIR" "${FEATURES[@]}"
echo
echo "[+] Termux development environment is ready."
echo "    X11 desktop command: termux-x11 :1 -xstartup \"xfce4-session\""
echo "    Activate with:        source \"$VENV_DIR/bin/activate\""
