# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Compose tooltip policy against injected UI presentation contracts."""

from controllers.input.tooltip_controller import TooltipController
from ui.tooltip_if import TooltipFactoryIf, TooltipRequestHandlerIf, TooltipUiIf
from ui.ui_dispatcher_if import UiDispatcherIf


class TooltipFactory(TooltipFactoryIf):
    """! @brief Create controller sessions using the application's dispatcher."""

    def __init__(self, dispatcher: UiDispatcherIf) -> None:
        """! @brief Retain the UI dispatcher used to deliver tooltip changes.
        @param self Instance of TooltipFactory.
        @param dispatcher UI dispatcher for delivering work to the Tk thread.
        """
        self._dispatcher = dispatcher

    def create(self, view: TooltipUiIf) -> TooltipRequestHandlerIf:
        """! @brief Create the tooltip controller for the supplied view.
        @param self Instance of TooltipFactory.
        @param view Presentation contract receiving snapshots.
        @return Request handler owned by the view lifecycle.
        """
        return TooltipController(view, self._dispatcher)
