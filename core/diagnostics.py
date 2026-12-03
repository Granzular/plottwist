"""Structured server logs for a translation and its execution workflow."""

from collections import deque
import json
from time import perf_counter
from traceback import walk_tb


def log_event(logger, level, event, correlation_id, **fields):
    if logger.isEnabledFor(level):
        logger.log(level, '%s', json.dumps({
            'event': event, 'correlation_id': correlation_id.hex, **fields,
        }))


def elapsed_ms(started):
    return round((perf_counter() - started) * 1000)


def exception_details(exc):
    """Keep stack locations without formatting exception text or source lines."""
    return {
        'exception_class': type(exc).__name__[:80],
        'stack': [
            {
                'module': frame.f_globals.get('__name__', '')[:128],
                'function': frame.f_code.co_name[:128],
                'line': line,
            }
            for frame, line in deque(walk_tb(exc.__traceback__), maxlen=12)
        ],
    }
