#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail

if (( $# != 5 )); then
  echo "Usage: $0 RELEASE_TAG RELEASE_COMMIT DISTRO ARCH DESTINATION" >&2
  exit 2
fi
tag="$1"
revision="$2"
distro="$3"
arch="$4"
destination="$5"
[[ "$tag" =~ ^valhalla-[A-Za-z0-9._-]+$ && "$revision" =~ ^[0-9a-f]{40}$ ]]
[[ "$distro" == debian13 || "$distro" == ubuntu24.04 ]]
[[ "$arch" == amd64 || "$arch" == arm64 ]]
case "$distro" in
  debian13) image=debian:trixie ;;
  ubuntu24.04) image=ubuntu:24.04 ;;
esac

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/map_builder/toolchain.lock"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
base="https://github.com/markisrt4/libNavigationForge/releases/download/$tag"
name="valhalla-$distro-$arch"
for file in SHA256SUMS "$name.tar.gz" "$name.manifest"; do
  curl --fail --silent --show-error --location --retry 3 --connect-timeout 20 \
    --output "$work/$file" "$base/$file"
done
(
  cd "$work"
  for file in "$name.tar.gz" "$name.manifest"; do
    awk -v name="$file" '$2 == name {print}' SHA256SUMS > expected
    [[ "$(wc -l < expected)" == 1 ]]
    sha256sum --strict -c expected
  done
  for field in "revision=$revision" "distribution=$distro" "architecture=$arch" \
    "build_image=$image" "valhalla_version=$VALHALLA_VERSION" \
    "valhalla=$VALHALLA_COMMIT" "prime_server=$PRIME_SERVER_COMMIT"; do
    grep -Fx -- "$field" "$name.manifest"
  done
  mkdir stage
  tar -xzf "$name.tar.gz" -C stage --no-same-owner --no-same-permissions
  for command in valhalla_service valhalla_build_config valhalla_build_timezones \
    valhalla_build_admins valhalla_build_tiles valhalla_build_extract; do
    test -x "stage/valhalla/bin/$command"
  done
)
test ! -e "$destination/valhalla"
sudo install -d "$destination/valhalla"
sudo rsync -a "$work/stage/valhalla/" "$destination/valhalla/"
