#!/usr/bin/env python3
"""NetWatch — lightweight network monitoring tool for Kali Linux."""

import re
import socket
import sqlite3
import subprocess
import sys
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Optional

import yaml
from rich import box
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

INTERVAL = 10       # seconds between checks
DB_PATH   = "netwatch.db"
HOSTS_FILE = "hosts.yaml"
MAX_ALERTS = 6

console = Console()


# ── Config & DB ──────────────────────────────────────────────────────────────

def load_hosts(path: str) -> list[dict]:
    with open(path) as f:
        return yaml.safe_load(f).get("hosts", [])


def init_db(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS results (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            ts       TEXT    NOT NULL,
            name     TEXT    NOT NULL,
            host     TEXT    NOT NULL,
            ping_ok  INTEGER NOT NULL,
            latency  REAL,
            port     INTEGER,
            port_ok  INTEGER
        )
    """)
    conn.commit()
    return conn


# ── Probes ────────────────────────────────────────────────────────────────────

def ping_host(host: str) -> tuple[bool, Optional[float]]:
    try:
        proc = subprocess.run(
            ["ping", "-c", "1", "-W", "2", host],
            capture_output=True, text=True, timeout=5,
        )
        if proc.returncode == 0:
            m = re.search(r"time=([\d.]+)", proc.stdout)
            return True, float(m.group(1)) if m else None
        return False, None
    except subprocess.TimeoutExpired:
        return False, None


def check_port(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=3):
            return True
    except OSError:
        return False


# ── Rendering ─────────────────────────────────────────────────────────────────

def _ok(ok: bool, yes: str, no: str) -> Text:
    return Text(yes if ok else no, style="bold green" if ok else "bold red")


def build_table(rows: list[dict], ts: str) -> Table:
    t = Table(
        title=f"[bold cyan]NetWatch[/bold cyan]  ·  {ts}",
        box=box.ROUNDED,
        show_lines=True,
        highlight=True,
        title_justify="left",
    )
    t.add_column("Name",        style="cyan",  min_width=14)
    t.add_column("Host",        style="white", min_width=16)
    t.add_column("Ping",        justify="center", min_width=6)
    t.add_column("Latency (ms)", justify="right",  min_width=11)
    t.add_column("Port",        justify="center", min_width=6)
    t.add_column("Port Status", justify="center", min_width=11)

    for r in rows:
        t.add_row(
            r["name"],
            r["host"],
            _ok(r["ping_ok"], "UP", "DOWN"),
            f"{r['latency']:.1f}" if r["latency"] is not None else "—",
            str(r["port"]) if r["port"] is not None else "—",
            _ok(r["port_ok"], "OPEN", "CLOSED") if r["port"] is not None
            else Text("—", style="dim"),
        )
    return t


def build_alerts_panel(log: deque) -> Panel:
    body = "\n".join(log) if log else "[dim]No status changes detected yet.[/dim]"
    return Panel(body, title="[bold yellow]● Alerts[/bold yellow]",
                 border_style="yellow", padding=(0, 1))


# ── Check loop ────────────────────────────────────────────────────────────────

def check_all(
    hosts: list[dict],
    conn: sqlite3.Connection,
    prev: dict,
) -> tuple[list[dict], list[str], dict]:
    rows: list[dict] = []
    alerts: list[str] = []
    new_prev: dict = {}
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for h in hosts:
        name  = h["name"]
        host  = h["host"]
        ports = h.get("ports", [])

        ping_ok, latency = ping_host(host) if h.get("ping", True) else (False, None)

        # Detect ping state change
        pk = f"{name}:ping"
        if pk in prev and prev[pk] != ping_ok:
            color = "green" if ping_ok else "red"
            state = "UP" if ping_ok else "DOWN"
            alerts.append(
                f"[bold {color}]● {name} ({host})  ping → {state}[/bold {color}]"
            )
        new_prev[pk] = ping_ok

        conn.execute(
            "INSERT INTO results VALUES (NULL,?,?,?,?,?,NULL,NULL)",
            (ts, name, host, int(ping_ok), latency),
        )

        if not ports:
            rows.append(dict(name=name, host=host, ping_ok=ping_ok,
                             latency=latency, port=None, port_ok=None))
        else:
            for port in ports:
                port_ok = check_port(host, port)

                # Detect port state change
                ppk = f"{name}:{port}"
                if ppk in prev and prev[ppk] != port_ok:
                    color = "green" if port_ok else "red"
                    state = "OPEN" if port_ok else "CLOSED"
                    alerts.append(
                        f"[bold {color}]● {name} ({host}:{port})  port → {state}[/bold {color}]"
                    )
                new_prev[ppk] = port_ok

                conn.execute(
                    "INSERT INTO results VALUES (NULL,?,?,?,?,?,?,?)",
                    (ts, name, host, int(ping_ok), latency, port, int(port_ok)),
                )
                rows.append(dict(name=name, host=host, ping_ok=ping_ok,
                                 latency=latency, port=port, port_ok=port_ok))

    conn.commit()
    return rows, alerts, new_prev


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    if not Path(HOSTS_FILE).exists():
        console.print(f"[red]Error:[/red] {HOSTS_FILE} not found. "
                      "Run from the netwatch/ directory.")
        sys.exit(1)

    hosts = load_hosts(HOSTS_FILE)
    conn  = init_db(DB_PATH)
    prev: dict = {}
    alert_log: deque = deque(maxlen=MAX_ALERTS)

    console.print(Panel(
        f"[bold cyan]NetWatch[/bold cyan] — monitoring [bold]{len(hosts)}[/bold] host(s)\n"
        f"[dim]DB → {DB_PATH}   interval → {INTERVAL}s   Ctrl+C to quit[/dim]",
        border_style="cyan",
    ))

    try:
        with Live(console=console, refresh_per_second=2) as live:
            while True:
                rows, new_alerts, prev = check_all(hosts, conn, prev)
                alert_log.extend(new_alerts)

                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                live.update(Group(build_table(rows, ts),
                                  build_alerts_panel(alert_log)))
                time.sleep(INTERVAL)

    except KeyboardInterrupt:
        console.print("\n[yellow]NetWatch stopped.[/yellow]")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
