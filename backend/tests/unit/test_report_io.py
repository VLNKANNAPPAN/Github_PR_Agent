import pytest
from app.core.report_io import read_report_bytes


def test_reader_bounds_actual_bytes_and_accepts_exact_limit(tmp_path):
    path = tmp_path / "report.json"
    path.write_bytes(b"x" * 64)
    assert read_report_bytes(path, max_bytes=64) == b"x" * 64
    path.write_bytes(b"x" * 65)
    with pytest.raises(ValueError, match="size limit"):
        read_report_bytes(path, max_bytes=64)


def test_evidence_reports_can_exceed_the_old_two_megabyte_transport_limit(tmp_path):
    path = tmp_path / "evidence.json"
    path.write_bytes(b"x" * 2_100_000)
    assert len(read_report_bytes(path)) == 2_100_000
