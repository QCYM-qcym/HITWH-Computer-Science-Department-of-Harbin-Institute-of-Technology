"""Check the four HTML members without opening any data or network input."""
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import re
from zipfile import ZipFile

import pytest

from tests.data_audit.fixed_cases import fixed_case
from tools.data_audit import demo_pages, fixed_view, gate_view, if_breakdown_view


def _build(case):
    return demo_pages.build(case.raw, case.prepared, case.package, case.current, case.h30)


def test_bundle_replays_the_same_artificial_case_and_shows_origins():
    case = fixed_case()
    data = _build(case)
    assert _build(case) == data
    with ZipFile(BytesIO(data)) as archive:
        assert archive.namelist() == ['index.html', '01-source.html', '02-days.html', '03-compare.html']
        assert archive.testzip() is None
        assert all(member.date_time == (1980, 1, 1, 0, 0, 0) for member in archive.infolist())
        index = archive.read('index.html').decode()
        assert re.findall(r'href="([^"]+)"', index) == archive.namelist()[1:]
        for s in ['BLOCKED', '1,831', '14:24', '78', '16', '人工', '137', '143', '未训练']:
            assert s in index
        for s in ['<script', 'file:', 'http:', 'https:', '@import', 'url(', case.raw.identity.manifest_sha256]:
            assert s not in index
        css = index.split('<style>')[1].split('</style>')[0]
        digest = b64encode(sha256(css.encode()).digest()).decode()
        assert "default-src 'none'" in index and f"style-src 'sha256-{digest}'" in index
        slots = dict(if_current=case.package, ae_current=case.current, ae_h30=case.h30)
        expected = [gate_view.render(), if_breakdown_view.render(case.package, case.pair),
                    fixed_view.render(case.raw, case.prepared, slots)]
        for name, html in zip(archive.namelist()[1:], expected, strict=True):
            assert archive.read(name) == html.encode()
            assert sha256(html.encode()).hexdigest() in index
        assert 'id="walkthrough"' in expected[-1]


def test_invalid_history_fails_in_the_underlying_review():
    with pytest.raises(ValueError, match='FIXED_REVIEW_MISMATCH'):
        _build(fixed_case(history_failure=True))


def test_another_valid_demo_cannot_use_the_same_explanation():
    from tests.core.release_if_evaluation_cases import sealed_evaluation_case

    other = sealed_evaluation_case()
    with pytest.raises(ValueError, match='DEMO_CASE_REQUIRED'):
        demo_pages.build(other.raw, other.prepared, other.package, 'NOT_RUN', 'NOT_RUN')


def test_missing_result_stays_available_as_summary_only():
    c = fixed_case()
    with pytest.raises(ValueError, match='DEMO_CASE_REQUIRED'):
        demo_pages.build(c.raw, c.prepared, c.package, 'TIMEOUT', c.h30)
