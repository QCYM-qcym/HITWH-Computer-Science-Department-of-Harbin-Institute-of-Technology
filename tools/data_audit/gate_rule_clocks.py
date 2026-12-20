"""Compare the literal public rule projections, without applying any rules."""

from collections import Counter
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
import re


_SECOND = 1_000_000_000
_EPOCH = datetime(1970, 1, 1)


def _require(condition):
    if not condition:
        raise ValueError('GATE_RULE_CLOCKS_MISMATCH')


def _display_ns(text):
    # Interpret the displayed fields as UTC without consulting local time or rounding.
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?', text):
        return None
    head, _, tail = text.partition('.')
    try:
        delta = datetime.fromisoformat(head) - _EPOCH
    except ValueError:
        return None
    return (delta.days * 86400 + delta.seconds) * _SECOND + int(tail.ljust(9, '0'))


def _unix_ns(text):
    _require(re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]{1,9})?', text))
    return int(Fraction(Decimal(text)) * _SECOND)


def _rows(table, strings):
    _require(type(table) is list and len(table) <= 256)
    for row in table:
        _require(type(row) is list and len(row) == 7)
        _require(all(type(v) is str and 0 < len(v) <= 128 for v in row[:strings]))
        _require(all(type(v) is int and v in (0, 1) for v in row[strings:]))
        yield row


def compare(web, calls):
    """Compare numeric pairs and literal (label, category, pair) multisets.

    Each projection consumes matches in web order. Section issues reference
    1-based web rows, not unique rule IDs. Day and filter flags are out of scope.
    """
    call_pairs, call_rules = Counter(), Counter()
    for _, label, category, start, end, _, _ in _rows(calls, 5):
        _require(all(re.fullmatch('[0-9]{1,19}', t) for t in (start, end)))
        pair = (int(start), int(end))
        call_pairs[pair] += 1
        call_rules[label, category, pair] += 1

    sections, seen = {}, set()
    web_pairs, web_rules = Counter(), Counter()
    clock = dict(endpoints=0, exact=0, malformed=0, disagree=0, inverted_pairs=0)
    for i, row in enumerate(_rows(web, 7), 1):
        section, label, category, start, unix_start, end, unix_end = row
        _require(re.fullmatch(r'[1-9][0-9]?(?:\.[0-9]{1,2})?', section))
        pair = (_unix_ns(unix_start), _unix_ns(unix_end))
        rule = (label, category, pair)
        web_pairs[pair] += 1
        web_rules[rule] += 1
        issues = []
        for text, expected in zip((start, end), pair):
            observed = _display_ns(text)
            clock['endpoints'] += 1
            if observed == expected:
                clock['exact'] += 1
            else:
                issue = 'malformed' if observed is None else 'disagree'
                clock[issue] += 1
                issues.append(issue)
        if pair[0] > pair[1]:
            clock['inverted_pairs'] += 1
            issues.append('inverted_pairs')
        if web_pairs[pair] > call_pairs[pair]:
            issues.append('pair_unmatched')
        if web_rules[rule] > call_rules[rule]:
            issues.append('rule_unmatched')
        if tuple(row) in seen:
            issues.append('duplicate_rows')
        seen.add(tuple(row))
        for issue in dict.fromkeys(issues):
            sections.setdefault(section, {}).setdefault(issue, []).append(i)

    def overlap(a, b):
        common = sum((a & b).values())
        return dict(common=common, web_only=len(web) - common, call_only=len(calls) - common)

    pairs = dict(web=len(web), calls=len(calls), web_distinct=len(web_pairs),
                 call_distinct=len(call_pairs), common_distinct=len(web_pairs & call_pairs),
                 **overlap(web_pairs, call_pairs))
    return dict(clock=clock, pairs=pairs, rules=overlap(web_rules, call_rules), sections=sections)
