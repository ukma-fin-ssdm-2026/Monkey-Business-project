"""Measure API availability for REL-1 (uptime >= 99%) by probing GET /health.

Method (docs/api/quality-attributes.md, section "Надійність"): one probe per
minute; a probe is "up" only if it returns 200 within 2 seconds.
Usage: docs/validation/uptime.md.

AI assistance: Claude Code (implementation and tests). Python 3.11+,
standard library only.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

UTC = timezone.utc
TARGET_PERCENT = 99.0


def fetch_status(url: str, timeout: float) -> int:
    request = Request(url, headers={"User-Agent": "uptime-probe"})
    try:
        with urlopen(request, timeout=timeout) as response:  # nosec B310 - scheme checked in main
            response.read()
            return response.status
    except HTTPError as error:
        return error.code


def probe_once(url, timeout, fetch=fetch_status, clock=time.monotonic, now=None):
    """Return one sample. A slow 200 is down: urlopen's timeout bounds each
    socket operation, not the whole request, so total time is checked here."""
    started_at = (now or (lambda: datetime.now(UTC)))()
    started = clock()
    status, error = None, None
    try:
        status = fetch(url, timeout)
    except Exception as exc:  # any transport failure is a failed probe
        error = f"{type(exc).__name__}: {exc}"[:200]
    elapsed = clock() - started
    if error is None and elapsed > timeout:
        error = f"slower than {timeout:g} s"
    return {
        "ts": started_at.astimezone(UTC).isoformat(timespec="seconds"),
        "ok": status == 200 and error is None,
        "status": status,
        "ms": round(elapsed * 1000, 1),
        "error": error,
    }


def run_probe(url, out, interval, timeout, duration, sleep=time.sleep,
              clock=time.monotonic, **probe_kwargs):
    """Probe on a fixed schedule (start + k * interval) so that slow probes do
    not stretch the spacing. Each sample is flushed, so a cancelled job still
    leaves usable data."""
    out.parent.mkdir(parents=True, exist_ok=True)
    start = clock()
    count = 0
    with out.open("a", encoding="utf-8") as handle:
        while True:
            sample = probe_once(url, timeout, clock=clock, **probe_kwargs)
            handle.write(json.dumps(sample) + "\n")
            handle.flush()
            count += 1
            next_at = start + count * interval
            if next_at - start >= duration:
                return count
            delay = next_at - clock()
            if delay > 0:
                sleep(delay)


def load_samples(paths):
    """Read samples from files and directories; duplicates by timestamp are dropped."""
    files = []
    for path in map(Path, paths):
        files.extend(sorted(path.rglob("*.jsonl")) if path.is_dir() else [path])
    by_time = {}
    for file in files:
        for line in file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            sample = json.loads(line)
            sample["at"] = datetime.fromisoformat(sample["ts"]).astimezone(UTC)
            by_time.setdefault(sample["at"], sample)
    return [by_time[key] for key in sorted(by_time)]


def summarize(samples, interval=60.0, window_days=7.0, target=TARGET_PERCENT, until=None):
    """Availability over the last `window_days` ending at `until` (default: last sample).

    Minutes without a sample are reported as no data and are not counted as
    up. The verdict is "pass" only when the samples span the whole window.
    """
    if not samples:
        raise ValueError("no samples")
    end = until or samples[-1]["at"]
    window = timedelta(days=window_days)
    chosen = [s for s in samples if end - window < s["at"] <= end]
    if not chosen:
        raise ValueError("no samples inside the window")

    failed = [s for s in chosen if not s["ok"]]
    availability = 100.0 * (len(chosen) - len(failed)) / len(chosen)

    missing = 0
    longest_gap = None
    for previous, current in zip(chosen, chosen[1:]):
        skipped = round((current["at"] - previous["at"]).total_seconds() / interval) - 1
        if skipped > 0:
            missing += skipped
            if longest_gap is None or skipped > longest_gap["probes"]:
                longest_gap = {"from": previous["ts"], "to": current["ts"], "probes": skipped}

    longest_outage, run = None, []
    for sample in chosen + [None]:
        if sample is not None and not sample["ok"]:
            run.append(sample)
            continue
        if run and (longest_outage is None or len(run) > longest_outage["probes"]):
            longest_outage = {"from": run[0]["ts"], "to": run[-1]["ts"], "probes": len(run)}
        run = []

    span = chosen[-1]["at"] - chosen[0]["at"]
    # The first probe of a window has no predecessor, hence one interval of slack.
    complete = span + timedelta(seconds=interval) >= window
    expected = len(chosen) + missing
    if availability < target:
        verdict = "fail"
    elif complete:
        verdict = "pass"
    else:
        verdict = "incomplete"
    latencies = sorted(s["ms"] for s in chosen if s["ok"])
    return {
        "target_percent": target,
        "window_days": window_days,
        "interval_seconds": interval,
        "first_sample": chosen[0]["ts"],
        "last_sample": chosen[-1]["ts"],
        "observed_hours": round(span.total_seconds() / 3600, 2),
        "window_complete": complete,
        "probes": len(chosen),
        "failed_probes": len(failed),
        "availability_percent": round(availability, 3),
        "downtime_minutes": round(len(failed) * interval / 60, 1),
        "no_data_probes": missing,
        "coverage_percent": round(100.0 * len(chosen) / expected, 2),
        "longest_outage": longest_outage,
        "longest_gap": longest_gap,
        "median_latency_ms": latencies[len(latencies) // 2] if latencies else None,
        "failures": [
            {"ts": s["ts"], "status": s["status"], "error": s["error"]} for s in failed[:50]
        ],
        "verdict": verdict,
    }


def to_markdown(summary):
    def period(item):
        if not item:
            return "—"
        return f"{item['probes']} ({item['from']} – {item['to']})"

    verdicts = {
        "pass": "виконано",
        "fail": "не виконано",
        "incomplete": "вікно ще не повне",
    }
    rows = [
        ("Період", f"{summary['first_sample']} – {summary['last_sample']} (UTC)"),
        ("Спостережено", f"{summary['observed_hours']} год із {summary['window_days'] * 24:g}"),
        ("Запитів `/health`", summary["probes"]),
        ("Невдалих запитів", summary["failed_probes"]),
        ("Доступність", f"{summary['availability_percent']} %"),
        ("Простій", f"{summary['downtime_minutes']} хв"),
        ("Найдовший простій, запитів", period(summary["longest_outage"])),
        ("Запитів без даних", summary["no_data_probes"]),
        ("Покриття вікна вимірюваннями", f"{summary['coverage_percent']} %"),
        ("Найдовший проміжок без даних, запитів", period(summary["longest_gap"])),
        ("Медіана часу відповіді", f"{summary['median_latency_ms']} мс"),
        (f"REL-1 (>= {summary['target_percent']:g} %)", verdicts[summary["verdict"]]),
    ]
    lines = ["| Показник | Значення |", "|---|---|"]
    lines += [f"| {name} | {value} |" for name, value in rows]
    return "\n".join(lines) + "\n"


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    probe = commands.add_parser("probe", help="probe the URL and append samples to a JSONL file")
    probe.add_argument("--url", required=True)
    probe.add_argument("--out", type=Path, required=True)
    probe.add_argument("--interval", type=float, default=60.0, help="seconds between probes")
    probe.add_argument("--timeout", type=float, default=2.0, help="seconds; slower is down")
    probe.add_argument("--duration-min", type=float, default=345.0)

    report = commands.add_parser("report", help="summarize sample files")
    report.add_argument("--samples", nargs="+", required=True, help="JSONL files or directories")
    report.add_argument("--interval", type=float, default=60.0)
    report.add_argument("--window-days", type=float, default=7.0)
    report.add_argument("--target", type=float, default=TARGET_PERCENT)
    report.add_argument("--out-json", type=Path)
    report.add_argument("--out-md", type=Path)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.command == "probe":
        if urlsplit(args.url).scheme not in ("http", "https"):
            print("--url must be http(s)", file=sys.stderr)
            return 2
        count = run_probe(
            args.url, args.out, args.interval, args.timeout, args.duration_min * 60
        )
        print(f"{count} probes written to {args.out}")
        return 0

    try:
        summary = summarize(
            load_samples(args.samples), args.interval, args.window_days, args.target
        )
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    markdown = to_markdown(summary)
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if args.out_md:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(markdown, encoding="utf-8")
    print(markdown, end="")
    return 1 if summary["verdict"] == "fail" else 0


if __name__ == "__main__":
    sys.exit(main())
