"""Offline JSON/CSV/iCalendar interface and opt-in loopback server."""

import argparse
import csv
import datetime as dt
import io
import json
import os
from pathlib import Path
import sys

from . import DATASETS, SCHEMA_VERSION, query, read_snapshot, read_stream
from .calendar import render_agenda
from .http_local import create_server


def _safe_cell(value):
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(prog="TongxunNotes-Export")
    parser.add_argument("--version", action="version", version=SCHEMA_VERSION)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="list schemas and privacy flags as JSON")
    export = sub.add_parser("export", help="export a user-supplied saved snapshot")
    export.add_argument("dataset", choices=DATASETS)
    export.add_argument("--input", required=True, help="saved data.json, snapshot, or - for stdin")
    export.add_argument("--start", default=dt.date.today().isoformat())
    export.add_argument("--end")
    export.add_argument("--format", choices=("json", "csv", "ics"), default="json")
    export.add_argument("--output", type=Path, help="create a new UTF-8 file (never overwrite)")
    export.add_argument("--allow-private-text", action="store_true")
    serve = sub.add_parser("serve", help="start an opt-in local aggregate HTTP endpoint")
    serve.add_argument("--input", required=True, type=Path)
    serve.add_argument("--port", type=int, default=8765)
    opt = parser.parse_args(argv)
    try:
        if opt.command == "serve":
            if not 1 <= opt.port <= 65535:
                raise ValueError("Port must be in 1–65535")
            read_snapshot(opt.input)
            with create_server(opt.input, os.environ.get("TONGXUN_EXPORT_TOKEN"), opt.port) as server:
                print(f"Listening on http://127.0.0.1:{server.server_port}", file=sys.stderr, flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
            return 0
        if opt.command == "list":
            payload = {"schema_version": SCHEMA_VERSION, "datasets": [
                {"name": name, "columns": list(columns), "private_text": name in ("reviews", "agenda")}
                for name, columns in DATASETS.items()
            ]}
            output = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        else:
            if opt.format == "ics" and opt.dataset != "agenda":
                raise ValueError("ICS output requires agenda")
            snapshot = read_stream(sys.stdin.buffer) if opt.input == "-" else read_snapshot(opt.input)
            payload = query(snapshot, opt.dataset, opt.start, opt.end,
                            allow_private_text=opt.allow_private_text)
            if opt.format == "json":
                output = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
            elif opt.format == "ics":
                output = render_agenda(payload["rows"])
            else:
                buf = io.StringIO(newline="")
                writer = csv.writer(buf)
                fields = DATASETS[opt.dataset]
                writer.writerow(fields)
                for row in payload["rows"]:
                    writer.writerow([_safe_cell(row[k]) for k in fields])
                output = buf.getvalue()
            if opt.output is not None:
                with opt.output.open("x", encoding="utf-8", newline="") as stream:
                    stream.write(output)
                return 0
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(output.encode("utf-8"))
        else:
            sys.stdout.write(output)
        return 0
    except (OSError, ValueError) as err:
        parser.exit(2, f"Export failed: {err}\n")


if __name__ == "__main__":
    raise SystemExit(main())
