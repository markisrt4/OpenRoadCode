# SPDX-License-Identifier: MIT
"""Host compatibility policy for the supported Waydroid Android images."""

import sys

from forge_platform.android.provisioning import check_host_kernel, validate_kernel

__all__ = ["check_host_kernel", "validate_kernel"]


if __name__ == "__main__":
    try:
        check_host_kernel()
    except RuntimeError as error:
        sys.exit(str(error))
