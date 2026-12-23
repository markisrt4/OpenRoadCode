# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""Safe lifecycle events for operations that may contain sensitive arguments."""

import logging
from collections.abc import Callable, Mapping
from functools import wraps
from typing import ParamSpec, TypeVar

from common.logging.structured import current_operation, event, operation

_P = ParamSpec("_P")
_Result = TypeVar("_Result")


def failure_fields(error: Exception) -> dict[str, object]:
    fields: dict[str, object] = {"exception_type": type(error).__name__}
    for attribute in ("returncode", "errno"):
        value = getattr(error, attribute, None)
        if type(value) is int:
            fields[attribute] = value
    return fields


def logged_action(
    component: str,
    prefix: str,
    action: str,
    *,
    context: Callable[..., Mapping[str, object]] | None = None,
    success_level: int = success_level,
) -> Callable[[Callable[_P, _Result]], Callable[_P, _Result]]:
    """Log a local operation without serializing its arguments or return value."""
    logger = logging.getLogger(component)

    def decorate(function: Callable[_P, _Result]) -> Callable[_P, _Result]:
        @wraps(function)
        def wrapped(*args: _P.args, **kwargs: _P.kwargs) -> _Result:
            fields = context(*args, **kwargs) if context else {}
            with operation(current_operation()):
                event(
                    logger,
                    success_level,
                    f"{prefix}.requested",
                    "Lifecycle action requested",
                    action=action,
                    **fields,
                )
                try:
                    result = function(*args, **kwargs)
                except Exception as error:
                    event(
                        logger,
                        logging.ERROR,
                        f"{prefix}.failed",
                        "Lifecycle action failed",
                        action=action,
                        **fields,
                        **failure_fields(error),
                    )
                    raise
                if type(result) is bool:
                    fields = dict(fields, result=result)
                event(
                    logger,
                    success_level,
                    f"{prefix}.completed",
                    "Lifecycle action completed",
                    action=action,
                    **fields,
                )
                return result

        return wrapped

    return decorate
