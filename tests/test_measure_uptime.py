"""REL-1 uptime measurement: probe classification and the availability report.

No network: the fetch function and the clock are substituted; expected
figures are worked out by hand. AI assistance: Claude Code.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json

import pytest

from scripts.measure_uptime import (
    load_samples,
    main,
    probe_once,
    run_probe,
    summarize,
    to_markdown,
)

START = datetime(2026, 12, 1, tzinfo=timezone.utc)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def samples(flags, start=START, step=60):
    result = []
    for index, ok in enumerate(flags):
        at = start + timedelta(seconds=index * step)
        result.append({"at": at, "ts": at.isoformat(timespec="seconds"), "ok": ok,
                       "status": 200 if ok else 503, "ms": 100.0, "error": None})
    return result


def test_probe_200_within_timeout_is_up():
    sample = probe_once("http://x/health", 2.0, fetch=lambda url, timeout: 200,
                        now=lambda: START)
    assert sample["ok"] is True
    assert sample["status"] == 200
    assert sample["ts"] == "2026-12-01T00:00:00+00:00"


def test_probe_503_is_down():
    sample = probe_once("http://x/health", 2.0, fetch=lambda url, timeout: 503)
    assert sample["ok"] is False
    assert sample["status"] == 503


def test_probe_transport_error_is_down():
    def fetch(url, timeout):
        raise TimeoutError("timed out")

    sample = probe_once("http://x/health", 2.0, fetch=fetch)
    assert sample["ok"] is False
    assert sample["status"] is None
    assert sample["error"] == "TimeoutError: timed out"


def test_probe_slow_200_is_down():
    clock = FakeClock()

    def fetch(url, timeout):
        clock.now += 2.5
        return 200

    sample = probe_once("http://x/health", 2.0, fetch=fetch, clock=clock)
    assert sample["ok"] is False
    assert sample["ms"] == 2500.0
    assert sample["error"] == "slower than 2 s"


def test_run_probe_keeps_fixed_schedule_and_appends(tmp_path):
    clock = FakeClock()
    started = []

    def fetch(url, timeout):
        started.append(clock.now)
        clock.now += 1.5
        return 200

    out = tmp_path / "nested" / "samples.jsonl"
    count = run_probe("http://x/health", out, interval=60, timeout=2, duration=180,
                      sleep=clock.sleep, clock=clock, fetch=fetch)
    assert count == 3
    assert started == [0.0, 60.0, 120.0]
    assert len(out.read_text().splitlines()) == 3

    run_probe("http://x/health", out, interval=60, timeout=2, duration=60,
              sleep=clock.sleep, clock=clock, fetch=fetch)
    assert len(out.read_text().splitlines()) == 4


def test_load_samples_reads_directories_sorts_and_deduplicates(tmp_path):
    later, earlier = samples([True, False])[::-1]
    for name, rows in (("b/run2.jsonl", [later]), ("a/run1.jsonl", [earlier, later])):
        path = tmp_path / name
        path.parent.mkdir()
        path.write_text("".join(
            json.dumps({k: v for k, v in row.items() if k != "at"}) + "\n" for row in rows
        ) + "\n")
    loaded = load_samples([tmp_path])
    assert [s["ok"] for s in loaded] == [True, False]
    assert loaded[0]["at"] == START


def test_all_ok_short_run_is_incomplete_not_pass():
    summary = summarize(samples([True] * 10))
    assert summary["availability_percent"] == 100.0
    assert summary["window_complete"] is False
    assert summary["verdict"] == "incomplete"
    assert summary["no_data_probes"] == 0
    assert summary["coverage_percent"] == 100.0


def test_full_week_at_exactly_99_percent_passes():
    week = 7 * 24 * 60
    flags = [True] * week
    for index in range(100, 100 + week // 100):  # 100 failed probes of 10080 = 99.008 %
        flags[index] = False
    summary = summarize(samples(flags))
    assert summary["probes"] == week
    assert summary["failed_probes"] == 100
    assert summary["availability_percent"] == 99.008
    assert summary["downtime_minutes"] == 100.0
    assert summary["longest_outage"]["probes"] == 100
    assert summary["window_complete"] is True
    assert summary["verdict"] == "pass"


def test_full_week_below_target_fails():
    week = 7 * 24 * 60
    flags = [True] * week
    for index in range(0, 1020, 10):  # 102 separate failed probes = 98.988 %
        flags[index] = False
    summary = summarize(samples(flags))
    assert summary["availability_percent"] == 98.988
    assert summary["longest_outage"]["probes"] == 1
    assert summary["verdict"] == "fail"
    assert len(summary["failures"]) == 50


def test_gap_is_reported_as_no_data_and_not_counted_as_up():
    first = samples([True] * 5)
    second = samples([True] * 5, start=START + timedelta(minutes=15))
    summary = summarize(first + second)
    assert summary["probes"] == 10
    assert summary["availability_percent"] == 100.0
    assert summary["no_data_probes"] == 10
    assert summary["coverage_percent"] == 50.0
    assert summary["longest_gap"]["probes"] == 10


def test_samples_older_than_window_are_ignored():
    old = samples([False] * 5, start=START - timedelta(days=8))
    summary = summarize(old + samples([True] * 5))
    assert summary["probes"] == 5
    assert summary["failed_probes"] == 0


def test_summarize_without_samples_raises():
    with pytest.raises(ValueError):
        summarize([])


def test_markdown_states_verdict():
    text = to_markdown(summarize(samples([True, False, True])))
    assert "| Невдалих запитів | 1 |" in text
    assert "не виконано" in text


def test_report_command_writes_files_and_returns_1_on_fail(tmp_path, capsys):
    source = tmp_path / "s.jsonl"
    source.write_text("".join(
        json.dumps({k: v for k, v in row.items() if k != "at"}) + "\n"
        for row in samples([True, False])
    ))
    code = main(["report", "--samples", str(source),
                 "--out-json", str(tmp_path / "o" / "r.json"),
                 "--out-md", str(tmp_path / "o" / "r.md")])
    assert code == 1
    assert json.loads((tmp_path / "o" / "r.json").read_text())["availability_percent"] == 50.0
    assert "50.0 %" in (tmp_path / "o" / "r.md").read_text()
    assert "50.0 %" in capsys.readouterr().out


def test_report_command_without_samples_returns_2(tmp_path):
    assert main(["report", "--samples", str(tmp_path)]) == 2


def test_probe_command_rejects_non_http_url(tmp_path):
    assert main(["probe", "--url", "file:///etc/passwd", "--out", str(tmp_path / "x")]) == 2
    assert not (tmp_path / "x").exists()
