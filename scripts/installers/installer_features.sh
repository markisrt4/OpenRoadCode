#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-FileCopyrightText: 2026 OpenRoadCode contributors
# SPDX-License-Identifier: MIT

set -euo pipefail

# Capabilities are intentionally independent from installation targets.
# Targets describe the host platform; features describe optional software and
# hardware support installed on that platform.

get_known_features() {
  cat <<'EOF'
base
development
native-navigation-development
desktop-ui
web-ui
browser
vnc
input
audio
audio-bluetooth
gps
rtl-sdr
streamlit
adsb
bluetooth
automotive
imu
environmental
spotify
youtube
calendar
sdrforge
video
video-v4l2
video-perception
navigation
raspberry-pi
cesium
android-integration
waydroid
EOF
}

get_all_features_for_target() {
  local target="$1"
  case "$target" in
    rpi4|rpi5) get_known_features | grep -vx waydroid ;;
    linux-dev)
      cat <<'EOF'
base
development
native-navigation-development
desktop-ui
web-ui
browser
vnc
input
audio
audio-bluetooth
gps
rtl-sdr
streamlit
adsb
bluetooth
automotive
imu
environmental
spotify
youtube
calendar
sdrforge
video
video-v4l2
video-perception
EOF
      ;;
    termux)
      cat <<'EOF'
base
desktop-ui
web-ui
browser
streamlit
spotify
youtube
calendar
sdrforge
navigation
EOF
      ;;
    *) return 1 ;;
  esac
}

is_known_feature() {
  local requested="$1" feature
  while read -r feature; do
    [[ "$requested" == "$feature" ]] && return 0
  done < <(get_known_features)
  return 1
}

get_feature_dependencies() {
  local feature="$1"
  local target="${OPENROAD_INSTALL_TARGET:-linux-dev}"
  case "$feature" in
    cesium) echo "browser desktop-ui" ;;
    android-integration) echo "desktop-ui" ;;
    waydroid) echo "android-integration" ;;
    video) echo "desktop-ui" ;;
    video-v4l2) echo "video" ;;
    video-perception) echo "video" ;;
    vnc) echo "desktop-ui" ;;
    audio-bluetooth) echo "audio" ;;
    youtube) echo "browser desktop-ui" ;;
    spotify)
      [[ "$target" == "termux" ]] && echo "" || echo "audio"
      ;;
    sdrforge)
      [[ "$target" == "termux" ]] && echo "desktop-ui" || echo "rtl-sdr desktop-ui audio"
      ;;
    navigation)
      [[ "$target" == "termux" ]] && echo "desktop-ui" || echo "desktop-ui gps"
      ;;
    adsb) echo "sdrforge" ;;
    *) echo "" ;;
  esac
}

get_feature_packages() {
  local feature="$1"
  case "$feature" in
    base)
      echo "git curl wget ca-certificates sudo procps python3 python3-venv python3-pip"
      ;;
    development)
      echo "build-essential cmake ninja-build pkg-config"
      echo "clang-format clang-tidy shellcheck"
      ;;

    native-navigation-development)
      echo "libzmq3-dev"
      echo "libx11-dev libxext-dev"
      echo "libglfw3-dev"
      echo "libegl1-mesa-dev libgles2-mesa-dev libgl-dev libglx-dev"
      echo "libcurl4-openssl-dev"
      echo "libjpeg-dev libpng-dev libwebp-dev zlib1g-dev"
      echo "libuv1-dev"
      echo "libicu-dev"
      ;;

    desktop-ui)
      echo "python3-tk libgl1 libglu1-mesa dbus-x11 xauth xterm x11-apps x11-utils xdotool wmctrl openbox xfce4 xfce4-goodies"
      ;;
    web-ui|browser|input|streamlit)
      echo ""
      ;;
    vnc)
      echo "tigervnc-standalone-server tigervnc-common"
      ;;
    audio)
      case "${OPENROAD_INSTALL_TARGET:-linux-dev}" in
        rpi4|rpi5) echo "wireplumber pipewire-pulse pipewire-bin pipewire-alsa pulseaudio-utils alsa-utils python3-numpy" ;;
        linux-dev) echo "pipewire-bin pipewire-alsa pulseaudio-utils alsa-utils python3-numpy" ;;
        *) echo "" ;;
      esac
      ;;
    audio-bluetooth)
      echo "bluez libspa-0.2-bluetooth wireplumber pipewire-pulse"
      ;;
    gps)
      echo "gpsd gpsd-clients python3-gps"
      ;;
    rtl-sdr)
      echo "rtl-sdr soapysdr-tools soapysdr-module-rtlsdr"
      ;;
    adsb)
      echo ""
      ;;
    bluetooth)
      echo "bluez libbluetooth-dev python3-bluez"
      ;;
    automotive)
      echo "python3-serial libserial-dev can-utils"
      ;;
    imu|environmental|raspberry-pi)
      echo "i2c-tools"
      ;;
    spotify)
      echo ""
      ;;
    android-integration) echo "adb scrcpy" ;;
    waydroid) echo "weston" ;;
    video) echo "python3-opencv build-essential python3-dev cmake ninja-build" ;;
    video-v4l2) echo "v4l-utils" ;;
    sdrforge) echo "libportaudio2" ;;
    navigation)
      echo "rsync curl python3-zmq libzmq3-dev libspdlog-dev libglfw3-dev libgles-dev libcurl4-openssl-dev libjpeg-dev libuv1-dev libwebp-dev libicu-dev libpng-dev libprotobuf-dev liblz4-dev libgeotiff-dev libczmq-dev libxxhash-dev libsqlite3-dev libspatialite-dev libssl-dev libluajit-5.1-dev"
      ;;
    *)
      echo ""
      ;;
  esac
}

get_feature_python_packages() {
  local feature="$1"
  case "$feature" in
    base)
      printf '%s\n' requests tomli pyzmq
      ;;
    development)
      printf '%s\n' pytest 'ruff==0.17.6' 'mypy==1.19.1'
      ;;
    desktop-ui)
      printf '%s\n' Pillow tinycss2 numpy Flask 'PyOpenGL==3.1.10' 'pyopengltk==0.0.4'
      ;;
    web-ui)
      printf '%s\n' Flask numpy
      ;;
    browser|vnc|adsb|audio|spotify|sdrforge|navigation)
      echo ""
      ;;
    calendar)
      printf '%s\n' python-dateutil
      ;;
    video-perception)
      printf '%s\n' ultralytics 'supervision==0.28.0'
      ;;
    input)
      printf '%s\n' evdev
      ;;
    gps)
      printf '%s\n' gpsd-py3 geocoder
      ;;
    rtl-sdr)
      echo ""
      ;;
    streamlit)
      printf '%s\n' streamlit streamlit-autorefresh
      ;;
    bluetooth)
      printf '%s\n' bleak
      ;;
    automotive)
      printf '%s\n' pyserial
      ;;
    imu)
      printf '%s\n' adafruit-blinka adafruit-circuitpython-mpu6050
      ;;
    environmental)
      printf '%s\n' adafruit-blinka adafruit-circuitpython-bmp3xx
      ;;
    raspberry-pi)
      printf '%s\n' \
        raspberry-pi-gpio-backend \
        adafruit-blinka \
        adafruit-circuitpython-seesaw
      ;;
    *)
      echo ""
      ;;
  esac
}

get_feature_help() {
  cat <<'EOF'
Available features:
  base          Portable command-line runtime, ZeroMQ messaging, and Python environment
  desktop-ui    Tk, X11, Openbox, and XFCE desktop support
  web-ui        Flask-based OpenRoadCode browser frontend
  browser       Chromium browser support
  vnc           TigerVNC server support (includes desktop-ui)
  input         Linux input/evdev support
  audio         PipeWire/PulseAudio control, capture, and native music analysis
  audio-bluetooth Bluetooth audio playback via PipeWire (includes audio)
  gps           GPSD and Python GPS/navigation support
  rtl-sdr       RTL-SDR device and SoapySDR support
  streamlit     Streamlit dashboard support
  adsb          Native SDRForge ADS-B support
  bluetooth     Bluetooth system and Python support
  automotive    Serial and CAN-bus support
  imu           MPU-6050 and Adafruit Blinka I2C support
  environmental BMP3XX and Adafruit Blinka I2C support
  calendar      Calendar cache and synchronization dependencies (account setup separate)
  spotify       Spotify integration extras (includes audio)
  youtube       YouTube music video playback (includes browser and desktop-ui)
  sdrforge         SDRForge support (includes RTL-SDR, desktop-ui, and audio)
  navigation    MapLibre renderer + Valhalla navigation stack (includes desktop-ui and gps)
  video         Common camera capture and preview support
  video-v4l2    Linux USB camera support (includes video)
  video-perception YOLO detection and tracking (includes video)
  cesium        Browser-based 3D terrain viewer dependencies
  android-integration Android device integration dependencies
  waydroid      Optional Linux Android container prerequisites
  raspberry-pi  Raspberry Pi GPIO, I2C, Blinka, and Seesaw support
EOF
}
