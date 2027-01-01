"""Playwright checks for the shipped UI, with its script policy intact."""
from functools import partial
import time


def wait_for_probe(page, predicate, *, arg=None, timeout=30000):
    """Evaluate the predicate from the driver, without in-page string eval."""
    deadline = time.monotonic() + timeout / 1000
    while not page.evaluate(predicate, arg):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AssertionError(f"UI predicate still false after {timeout} ms: {predicate}")
        page.wait_for_timeout(min(50, remaining * 1000))


def configure_waits(page, timeout):
    """Give DOM waits and driver-side predicates the same timeout in ms."""
    page.set_default_timeout(timeout)
    return partial(wait_for_probe, page, timeout=timeout)
