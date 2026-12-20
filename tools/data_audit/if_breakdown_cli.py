"""Readonly JSON or HTML on stdout from three bound, saved packages.

python -m tools.data_audit.if_breakdown_cli {json|html} --result-package ABS_DIR
    --raw-package ABS_DIR --prepared-package ABS_DIR

Use only admitted local inputs. No model training, output paths or data download.
Replaying saved preprocessing parameters does not authenticate the source.
"""
from __future__ import annotations

import sys

from traffic_anomaly import release_if_evaluation_cli as base
from traffic_anomaly.release_if_breakdown import BREAKDOWN_BYTE_LIMIT, evaluate_release_if_breakdown
from traffic_anomaly.release_inputs import verify_release_input_derivation

from .if_breakdown_view import render

HTML_BYTE_LIMIT = 4 * BREAKDOWN_BYTE_LIMIT


def _run(args):
    if args in (['-h'], ['--help']):
        return __doc__.encode('utf-8')
    base._need(type(args) in (list, tuple) and bool(args) and type(args[0]) is str
               and args[0] in ('json', 'html'), 'INVALID_ARGUMENTS')
    paths = base._paths(base._arguments(['evaluate', *args[1:]]))
    package = base.load_release_if_result_package(paths['--result-package'])
    raw = base.load_release_minute_package(paths['--raw-package'])
    prepared = base.load_release_input_package(paths['--prepared-package'])
    replay = verify_release_input_derivation(raw, prepared)
    base._need(replay.status == 'MATCHED' and replay.upstream_identity == raw.identity
               and replay.input_identity == prepared.identity, 'INVALID_RESULT')
    pair = base.pair_release_model_inputs(raw, prepared)
    if args[0] == 'json':
        payload = evaluate_release_if_breakdown(package, pair)
        limit = BREAKDOWN_BYTE_LIMIT
    else:
        payload = render(package, pair).encode('utf-8')
        limit = HTML_BYTE_LIMIT
    base._need(type(payload) is bytes and bool(payload), 'INVALID_RESULT')
    base._need(len(payload) <= limit, 'RESOURCE_LIMIT')
    return payload


def main(argv=None):
    try:
        base._write(sys.stdout, _run(sys.argv[1:] if argv is None else argv))
    except KeyboardInterrupt:
        return base._error('INTERRUPTED')
    except Exception as exc:
        try:
            code = base._safe_code(exc)
            if type(exc) is base.ReleaseInputPreparationError:
                cause = getattr(exc, 'code', None)
                if type(cause) is str and cause in ('UPSTREAM_IDENTITY_MISMATCH', 'DERIVATION_MISMATCH'):
                    code = 'INPUT_BINDING_MISMATCH'
        except KeyboardInterrupt:
            return base._error('INTERRUPTED')
        except Exception:
            code = 'INTERNAL_ERROR'
        return base._error(code)
    return 0


if __name__ == '__main__':
    raise SystemExit(base._finish_process(main()))
