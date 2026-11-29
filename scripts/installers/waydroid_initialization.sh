#!/usr/bin/env bash
# SPDX-License-Identifier: MIT

# Only a missing/empty directory or a regular empty package log is safe to initialize.
waydroid_can_initialize() {
  local directory="$1" unexpected
  if sudo test -L "$directory"; then
    return 1
  fi
  if ! sudo test -e "$directory"; then
    return 0
  fi
  sudo test -d "$directory" || return 1
  unexpected="$(sudo find "$directory" -mindepth 1 -maxdepth 1 \
    ! \( -name waydroid.log -type f -size 0c \) -print -quit)" || return 1
  [[ -z "$unexpected" ]]
}
