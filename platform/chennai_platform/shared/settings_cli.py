"""``python -m chennai_platform.shared.settings_cli --processes [--group NAME]`` (T1.4, P66).

Prints one line per process — ``name kind host port app_dir target health_path`` — from
``config/services.toml``, for ``scripts/dev_up.sh`` and ``dev_down.sh``, which cannot import Python.
A separate module from ``settings`` because ``chennai_platform.shared`` imports that one, and running
an already-imported module with ``-m`` makes Python warn on every call.
"""

from __future__ import annotations

import argparse
import sys

from .settings import load_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m chennai_platform.shared.settings_cli")
    parser.add_argument("--processes", action="store_true", required=True,
                        help="print: name kind host port app_dir target health_path")
    parser.add_argument("--group", help="only processes in this dev_up.sh start group")
    args = parser.parse_args(argv)
    rows = [p for p in load_settings().processes.values() if args.group in (None, p.group)]
    if not rows:
        print(f"no processes in group {args.group!r}", file=sys.stderr)
        return 1
    for p in rows:
        print(p.name, p.kind, p.host, p.port, p.app_dir, p.target, p.health_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
