#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
PROJECT_DIR="${PROJECT_DIR:-$PROJECT_ROOT}"
# Match runOrcUi: honor an active project venv, then existing .venv,
# then the legacy venv path. Explicit VENV_DIR always takes precedence.
if [[ -z "${VENV_DIR:-}" ]]; then
  if [[ -n "${VIRTUAL_ENV:-}" && "$VIRTUAL_ENV" == "$PROJECT_DIR/"* ]]; then
    VENV_DIR="$VIRTUAL_ENV"
  elif [[ -x "$PROJECT_DIR/.venv/bin/python" ]]; then
    VENV_DIR="$PROJECT_DIR/.venv"
  else
    VENV_DIR="$PROJECT_DIR/venv"
  fi
fi
FEATURES_FILE="$SCRIPT_DIR/installer_features.sh"

if [[ ! -f "$FEATURES_FILE" ]]; then
  echo "[!] Feature definitions not found: $FEATURES_FILE" >&2
  exit 1
fi
# shellcheck disable=SC1090
source "$FEATURES_FILE"

detect_raspberry_pi_model() {
  local model_file="${OPENROAD_RPI_MODEL_FILE:-/proc/device-tree/model}"

  if [[ -r "$model_file" ]]; then
    tr -d '\0' < "$model_file"
  fi

  # Not finding Raspberry Pi model information is normal on generic Linux
  # development hosts and CI runners. Treat that as "no model detected"
  # rather than a hardware-probe failure so callers remain safe under set -e.
  return 0
}

select_raspberry_pi_gpio_backend() {
  local target="$1"
  local model="$2"

  if [[ -n "${OPENROAD_RPI_GPIO_BACKEND:-}" ]]; then
    echo "$OPENROAD_RPI_GPIO_BACKEND"
    return
  fi

  case "$target" in
    rpi5)
      echo "rpi-lgpio"
      ;;
    rpi4)
      echo "RPi.GPIO"
      ;;
    *)
      case "$model" in
        *"Raspberry Pi 500"*|*"Raspberry Pi 5"*|*"Compute Module 5"*)
          echo "rpi-lgpio"
          ;;
        *)
          echo "RPi.GPIO"
          ;;
      esac
      ;;
  esac
}

if (( $# > 0 )); then
  FEATURES=("$@")
else
  FEATURES=(base)
fi

for feature in "${FEATURES[@]}"; do
  if ! is_known_feature "$feature"; then
    echo "[!] Unknown feature: $feature" >&2
    exit 1
  fi
done

echo "[*] Creating Python virtual environment..."
python3 -m venv --system-site-packages "$VENV_DIR"

echo "[*] Installing Python packages..."
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

pip_install() {
  python -m pip install --disable-pip-version-check --retries 8 --timeout 60 "$@"
}

pip_install --upgrade pip wheel setuptools

if [[ " ${FEATURES[*]} " == *" gps "* ]]; then
  gps_location=""
  if gps_metadata="$(python -m pip show gps 2>/dev/null)"; then
    gps_location="$(
      printf '%s\n' "$gps_metadata" \
        | awk -F': ' '$1 == "Location" { print $2; exit }'
    )"
  fi

  if [[ -n "$gps_location" && "$gps_location" == "$VIRTUAL_ENV"/* ]]; then
    echo "[*] Removing incompatible PyPI gps package; using python3-gps instead..."
    python -m pip uninstall -y gps
  fi
fi

python_packages=()
rpi_model="$(detect_raspberry_pi_model)"
rpi_gpio_backend="$(
  select_raspberry_pi_gpio_backend \
    "${OPENROAD_INSTALL_TARGET:-}" \
    "$rpi_model"
)"

if [[ " ${FEATURES[*]} " == *" raspberry-pi "* ]]; then
  echo "[*] Raspberry Pi install target: ${OPENROAD_INSTALL_TARGET:-auto-detected}"
  if [[ -n "$rpi_model" ]]; then
    echo "[*] Detected Raspberry Pi model: $rpi_model"
  fi
  echo "[*] Selected GPIO backend: $rpi_gpio_backend"
fi

# Desktop UI imports core network modules during startup even when the
# requested feature list omits base. Keep its runtime dependencies complete.
if [[ " ${FEATURES[*]} " == *" desktop-ui "* && " ${FEATURES[*]} " != *" base "* ]]; then
  FEATURES=(base "${FEATURES[@]}")
fi

for feature in "${FEATURES[@]}"; do
  while read -r pkg; do
    [[ -z "$pkg" ]] && continue

    if [[ "$pkg" == "raspberry-pi-gpio-backend" ]]; then
      pkg="$rpi_gpio_backend"
    fi

    python_packages+=("$pkg")
  done < <(get_feature_python_packages "$feature")
done

unique_packages=()
for pkg in "${python_packages[@]}"; do
  if [[ " ${unique_packages[*]} " != *" $pkg "* ]]; then
    unique_packages+=("$pkg")
  fi
done

if [[ " ${unique_packages[*]} " == *" $rpi_gpio_backend "* ]]; then
  if [[ "$rpi_gpio_backend" == "rpi-lgpio" ]]; then
    conflicting_gpio_backend="RPi.GPIO"
  else
    conflicting_gpio_backend="rpi-lgpio"
  fi

  if python -m pip show "$conflicting_gpio_backend" >/dev/null 2>&1; then
    echo "[*] Removing conflicting GPIO backend: $conflicting_gpio_backend"
    python -m pip uninstall -y "$conflicting_gpio_backend"
  fi
fi

missing_python_packages=()
for pkg in "${unique_packages[@]}"; do
  package_name="${pkg%%==*}"
  package_metadata="$(python -m pip show "$package_name" 2>/dev/null || true)"
  installed_version="$(printf '%s\n' "$package_metadata" | awk -F': ' '$1 == "Version" { print $2; exit }')"
  if [[ -n "$package_metadata" ]] && \
     { [[ "$pkg" != *==* ]] || [[ "$installed_version" == "${pkg#*==}" ]]; }; then
    echo "[*] Already installed in venv: $pkg"
  else
    missing_python_packages+=("$pkg")
  fi
done

if (( ${#missing_python_packages[@]} > 0 )); then
  echo "[*] Installing missing Python packages: ${missing_python_packages[*]}"
  if ! pip_install "${missing_python_packages[@]}"; then
    echo "[!] Batch installation failed; retrying missing packages individually." >&2
    failed_packages=()
    for pkg in "${missing_python_packages[@]}"; do
      package_name="${pkg%%==*}"
      package_metadata="$(python -m pip show "$package_name" 2>/dev/null || true)"
      installed_version="$(printf '%s\\n' "$package_metadata" | awk -F': ' '$1 == "Version" { print $2; exit }')"
      if [[ -n "$package_metadata" ]] && { [[ "$pkg" != *==* ]] || [[ "$installed_version" == "${pkg#*==}" ]]; }; then
        continue
      fi
      if ! pip_install "$pkg"; then
        failed_packages+=("$pkg")
      fi
    done
    if (( ${#failed_packages[@]} > 0 )); then
      echo "[!] Python packages still missing: ${failed_packages[*]}" >&2
      echo "[!] Re-run the installer to resume with the existing environment." >&2
      exit 1
    fi
  fi
else
  echo "[*] All requested Python packages are already installed in the virtual environment."
fi

echo "[*] Installing shared navigation engine..."
pip_install -r "$PROJECT_ROOT/requirements-navigation.txt"

echo "[*] Installing shared camera and perception backend..."
if [[ " ${FEATURES[*]} " == *" video "* || " ${FEATURES[*]} " == *" video-v4l2 "* ||
      " ${FEATURES[*]} " == *" video-perception "* ]]; then
  # A previous non-video install may have cached a portable wheel at this revision.
  pip_install --no-cache-dir --force-reinstall --no-deps -r "$PROJECT_ROOT/requirements-vision.txt"
else
  SKBUILD_WHEEL_CMAKE=false SKBUILD_WHEEL_PLATLIB=false pip_install -r "$PROJECT_ROOT/requirements-vision.txt"
fi

echo "[*] Installing shared music-analysis engine..."
bash "$SCRIPT_DIR/install_libmusicforge.sh"

if [[ " ${FEATURES[*]} " == *" sdrforge "* ]]; then
  bash "$SCRIPT_DIR/install_libsdrforge.sh"
fi

if [[ " ${FEATURES[*]} " == *" video-perception "* ]]; then
  if ! (cd "$PROJECT_ROOT" && python -m scripts.installers.install_vision_model); then
    echo "[!] Vision AI setup is incomplete. Camera preview remains available." >&2
    echo "[!] Re-run the installer with --feature video-perception to retry." >&2
  fi
fi

deactivate
