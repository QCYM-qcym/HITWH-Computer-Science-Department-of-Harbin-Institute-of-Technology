"""Single binding and no-input CLI for static, reviewed audit projections."""
from __future__ import annotations

import json
import sys

from . import gate_profile


def checked(build, expected, error):
    """Use the registered projection digest, never a digest supplied in the body."""
    try:
        report = build()
        if ('report_sha256' in report or report['gate'] != 'BLOCKED'
                or report['execution_permitted'] is not False
                or report['model_common_valid_minutes'] is not None
                or report['model_execution'] != 'NOT_RUN' or report['formal_experiments'] != 'NOT_RUN'
                or report['source_authentication'] != 'NOT_AUTHENTICATED'
                or gate_profile._profile_digest(report) != expected):
            raise ValueError(error)
        return dict(report, report_sha256=expected)
    except (OSError, KeyError, TypeError, ValueError, IndexError, AttributeError, ArithmeticError, RecursionError):
        raise ValueError(error) from None


def emit(load, argv, prefix):
    args = sys.argv[1:] if argv is None else argv
    if args:
        print(prefix + '_NO_ARGUMENTS_EXPECTED', file=sys.stderr)
        return 2
    try:
        print(json.dumps(load(), sort_keys=True, indent=2, allow_nan=False))
    except (OSError, ValueError):
        print(prefix + '_UNAVAILABLE', file=sys.stderr)
        return 2
    return 0
