"""Adds up what the model calls made inside a `with track_cost()` block cost."""

from contextlib import contextmanager
from contextvars import ContextVar

_active = ContextVar("active_cost", default=None)


class Cost:
    def __init__(self):
        self.calls = []

    def total(self) -> float | None:
        return None if None in self.calls else sum(self.calls)


@contextmanager
def track_cost():
    cost = Cost()
    token = _active.set(cost)
    try:
        yield cost
    finally:
        _active.reset(token)


def record_cost(response) -> None:
    """Call after every model call. Does nothing outside a track_cost() block."""
    cost = _active.get()
    if cost is not None:
        # litellm prices each response itself, and leaves None if it doesn't know the model.
        # litellm.completion_cost() is not used: it fails for groq/openai/... models.
        cost.calls.append(response._hidden_params.get("response_cost"))
