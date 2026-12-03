"""Registered December campaign; install once with python -m collector.schedule."""

import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

PILOT = "pilot-20261202T08Z"
FIRST = datetime.fromisoformat("2026-12-02T08:46:04.199473+00:00")
CUTOFF = datetime(2026, 12, 13, 12, tzinfo=UTC)
SLOTS = [
    datetime(2026, 12, d, h, tzinfo=UTC)
    for d, h in ((3, 0), (4, 16), (6, 8), (7, 0), (9, 16), (10, 8), (11, 0))
]


def cohort_id(slot):
    return "hour-" + slot.strftime("%Y%m%dT%HZ")


def calendar():
    moments = {CUTOFF}
    for hours in (6, 24):
        for minutes in (0, 5, 10):
            moments.add(
                FIRST.replace(second=20, microsecond=0)
                + timedelta(hours=hours, minutes=minutes)
            )
    for slot in SLOTS:
        for h in (0, 1, 6, 24):
            for minute in range(5 if h == 0 else 17):
                moments.add(slot + timedelta(hours=h, minutes=minute, seconds=10))
    return sorted(moments)


def install():
    root = Path(__file__).resolve().parents[1]
    units = Path.home() / ".config/systemd/user"
    units.mkdir(parents=True, exist_ok=True)
    name = "after-the-launch-phase2"
    (units / (name + ".service")).write_text(
        f"[Unit]\nDescription=Registered Solana observation\n[Service]\nType=oneshot\nWorkingDirectory={root}\nExecStart=/usr/bin/make tick publish\n"
    )
    lines = [
        "[Unit]",
        "Description=Registered December 2026 cohort windows",
        "[Timer]",
        "Persistent=true",
        "AccuracySec=1s",
    ]
    lines.extend(t.strftime("OnCalendar=%Y-%m-%d %H:%M:%S UTC") for t in calendar())
    # Pilot 1h collection is already owned by a different timer. Only inspect RPC after close.
    (units / (name + "-rpc.service")).write_text(
        f"[Service]\nType=oneshot\nWorkingDirectory={root}\nExecStart=/usr/bin/make rpc publish\n"
    )
    rpc_times = [
        FIRST.replace(second=10, microsecond=0) + timedelta(hours=h, minutes=11)
        for h in (1, 6, 24)
    ]
    rpc_times += [
        t + timedelta(hours=h, minutes=17, seconds=10)
        for t in SLOTS
        for h in (1, 6, 24)
    ]
    rpc_calendar = [
        t.strftime("OnCalendar=%Y-%m-%d %H:%M:%S UTC") for t in sorted(rpc_times)
    ]
    (units / (name + "-rpc.timer")).write_text(
        "\n".join(
            [
                "[Timer]",
                "AccuracySec=1s",
                "Persistent=true",
                *rpc_calendar,
                "[Install]",
                "WantedBy=timers.target",
                "",
            ]
        )
    )
    (units / (name + ".timer")).write_text(
        "\n".join(lines + ["[Install]", "WantedBy=timers.target", ""])
    )
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(
        [
            "systemctl",
            "--user",
            "enable",
            "--now",
            name + ".timer",
            name + "-rpc.timer",
        ],
        check=True,
    )


if __name__ == "__main__":
    install()
