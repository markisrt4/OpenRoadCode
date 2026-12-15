# SPDX-License-Identifier: MIT
"""Keep Tk interpreter finalizers on the pytest owner thread across suites."""

import gc
import threading
import tkinter

import pytest


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item, nextitem):
    """Collect widget cycles only after tests that actually create Tk roots."""
    try:
        return (yield)
    finally:
        if getattr(item, "_orc_created_tk", False):
            assert threading.current_thread() is threading.main_thread()
            gc.collect()


@pytest.fixture(autouse=True)
def _track_tk_roots(request, monkeypatch):
    original = tkinter.Tk.__init__

    def tracked_init(self, *args, **kwargs):
        request.node._orc_created_tk = True
        original(self, *args, **kwargs)

    monkeypatch.setattr(tkinter.Tk, "__init__", tracked_init)
