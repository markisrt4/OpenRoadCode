# SPDX-License-Identifier: MIT
"""Keep Tk interpreter finalizers on the pytest owner thread across suites."""

import gc
import threading

import pytest


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item, nextitem):
    """Collect widget reference cycles after fixture teardown on the main thread."""
    try:
        return (yield)
    finally:
        assert threading.current_thread() is threading.main_thread()
        gc.collect()
