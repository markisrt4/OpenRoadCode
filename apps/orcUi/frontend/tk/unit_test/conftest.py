# SPDX-License-Identifier: MIT
"""! @brief Keep Tk interpreter finalization on the frontend test thread."""

import gc
import threading

import pytest


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item, nextitem):
    """! @brief Collect destroyed widget cycles after fixture and unittest cleanup.

    Tk widgets can retain Python reference cycles after root.destroy().
    Collect them before subsequent runtime tests start background workers,
    which must never finalize a Tcl interpreter owned by the test thread.
    @param item Pytest item whose teardown is executing.
    @param nextitem Next scheduled pytest item, or None after the last test.
    """
    try:
        return (yield)
    finally:
        assert threading.current_thread() is threading.main_thread()
        gc.collect()
