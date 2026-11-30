# SPDX-License-Identifier: MIT
"""Host compatibility policy for the supported Waydroid Android images."""

import os
import platform
import sys


def validate_kernel(architecture: str, page_size: int) -> None:
    """Reject unsupported host page sizes without changing boot configuration."""
    if architecture not in {"aarch64", "x86_64"}:
        raise RuntimeError(f"Unsupported Waydroid host architecture: {architecture}")
    if page_size != 4096:
        raise RuntimeError(
            f"Waydroid host page size is {page_size} bytes; supported images require "
            "4096-byte pages. Boot a compatible 4 KiB kernel before continuing. "
            "On Raspberry Pi 5, check whether the installed kernel8.img supports 4 KiB pages."
        )


def check_host_kernel() -> None:
    """Read the running kernel's page size and validate it."""
    try:
        page_size = os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError) as error:
        raise RuntimeError("Unable to determine the host kernel page size.") from error
    if page_size <= 0:
        raise RuntimeError("Unable to determine the host kernel page size.")
    validate_kernel(platform.machine(), page_size)


if __name__ == "__main__":
    try:
        check_host_kernel()
    except RuntimeError as error:
        sys.exit(str(error))
