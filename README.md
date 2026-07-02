# NetWatch — Mini Network Supervision Tool

A lightweight, terminal-based network monitoring tool for Linux. Pings hosts, checks TCP ports, logs results to SQLite, and displays a live Rich dashboard — all with minimal dependencies.

---

## Features

- **ICMP ping** — measures round-trip latency via `subprocess`
- **TCP port check** — socket-level reachability (no root required)
- **Live TUI dashboard** — auto-refreshing table powered by [Rich](https://github.com/Textualize/rich)
- **Alert panel** — highlights UP/DOWN/OPEN/CLOSED state changes in real time
- **SQLite storage** — every check result is persisted locally
- **YAML host config** — add or remove hosts without touching code

---

## Project Structure

```
Mini_Network_Supervision_Tool/
└── netwatch/
    ├── main.py          # All-in-one: probes, dashboard, DB, alert logic
    ├── hosts.yaml       # Host list (edit this to add your targets)
    ├── requirements.txt # rich, pyyaml
    └── netwatch.db      # Auto-created SQLite database
```

---

## Requirements

- Python 3.11+
- Linux (uses the system `ping` binary)

Install dependencies:

```bash
pip install -r netwatch/requirements.txt
```

---

## Usage

```bash
cd netwatch
python3 main.py
```

Press **Ctrl+C** to stop.

---

## Host Configuration

Edit [netwatch/hosts.yaml](netwatch/hosts.yaml) to define what to monitor:

```yaml
hosts:
  - name: Google DNS
    host: 8.8.8.8
    ping: true
    ports: []

  - name: My Server
    host: 192.168.1.10
    ping: true
    ports: [22, 80, 443]
```

| Field   | Type        | Description                                |
|---------|-------------|--------------------------------------------|
| `name`  | string      | Display label in the dashboard             |
| `host`  | string      | IP address or hostname                     |
| `ping`  | bool        | Enable/disable ICMP ping probe             |
| `ports` | list of int | TCP ports to check (empty list = skip)     |

---

## Dashboard

```
╭─ NetWatch  ·  2026-05-05 14:32:01 ──────────────────────────────────────╮
│ Name          Host            Ping   Latency (ms)  Port  Port Status     │
│ Google DNS    8.8.8.8          UP         12.3       —        —           │
│ Cloudflare    1.1.1.1          UP          9.7       —        —           │
│ Google        google.com       UP         18.4      80      OPEN          │
│ Local         127.0.0.1        UP          0.1      80      OPEN          │
│               127.0.0.1        UP          0.1     443    CLOSED          │
╰──────────────────────────────────────────────────────────────────────────╯
╭─ ● Alerts ───────────────────────────────────────────────────────────────╮
│ ● Local (127.0.0.1:443)  port → CLOSED                                   │
╰──────────────────────────────────────────────────────────────────────────╯
```

---

## Database Schema

Results are stored in `netwatch/netwatch.db`:

```sql
CREATE TABLE results (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    ts       TEXT     -- timestamp (YYYY-MM-DD HH:MM:SS)
    name     TEXT,    -- host label
    host     TEXT,    -- IP or hostname
    ping_ok  INTEGER, -- 1 = UP, 0 = DOWN
    latency  REAL,    -- RTT in ms (NULL if ping failed)
    port     INTEGER, -- checked port (NULL if none)
    port_ok  INTEGER  -- 1 = OPEN, 0 = CLOSED (NULL if no port)
);
```

Query example:

```bash
sqlite3 netwatch/netwatch.db \
  "SELECT ts, name, ping_ok, latency FROM results ORDER BY id DESC LIMIT 20;"
```

---

## Configuration

Two constants at the top of [netwatch/main.py](netwatch/main.py) control runtime behaviour:

| Constant   | Default        | Description                         |
|------------|----------------|-------------------------------------|
| `INTERVAL` | `10`           | Seconds between check cycles        |
| `DB_PATH`  | `netwatch.db`  | SQLite database path                |

---

## License

MIT
