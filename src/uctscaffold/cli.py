"""Command-line interface.

    uctscaffold                       open the GUI
    uctscaffold gui                   open the GUI
    uctscaffold init config.json      write a config file with default values
    uctscaffold run config.json [--set key=value ...]
"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .config import Config


def _parse_override(text: str):
    key, sep, value = text.partition("=")
    if not sep:
        raise argparse.ArgumentTypeError(f"Expected key=value, got '{text}'")
    try:
        return key, json.loads(value)
    except json.JSONDecodeError:
        return key, value  # plain string


def _use_utf8_output() -> None:
    """The log has characters such as µ and χ, which the default encoding of redirected
    output (Windows) or of a packaged app (macOS) may not have: printing would fail."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv=None) -> int:
    _use_utf8_output()
    p = argparse.ArgumentParser(prog="uctscaffold", description="µCT TIFF stack -> surface, roughness and topology metrics")
    p.add_argument("--version", action="version", version=f"uctscaffold {__version__}")
    sub = p.add_subparsers(dest="cmd")

    sub.add_parser("gui", help="open the graphical interface")

    pi = sub.add_parser("init", help="write a config file with default values")
    pi.add_argument("config")
    pi.add_argument("--input", help="TIFF folder or multi-page TIFF to put in the config")

    pr = sub.add_parser("run", help="run the analysis from a config file")
    pr.add_argument("config")
    pr.add_argument(
        "--set", dest="overrides", action="append", default=[], type=_parse_override,
        metavar="KEY=VALUE", help='override a config value, e.g. --set downsample=4 '
        '--set "voxel_spacing=[0.01,0.01,0.01]"',
    )

    args = p.parse_args(argv)

    if args.cmd in (None, "gui"):
        from .gui import main as gui_main

        gui_main()
        return 0

    if args.cmd == "init":
        cfg = Config(input_path=args.input or "")
        cfg.save(args.config)
        print(f"Wrote {args.config}")
        return 0

    try:
        cfg = Config.load(args.config)
        data = cfg.to_dict()
        for key, value in args.overrides:
            if key not in data:
                p.error(f"unknown config key '{key}'")
            data[key] = value
        cfg = Config.from_dict(data)

        from .pipeline import run

        run(cfg)
    except Exception as exc:  # noqa: BLE001 - report cleanly on the console
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
