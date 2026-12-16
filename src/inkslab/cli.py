"""Command line interface for InkSlab."""

from __future__ import annotations

import argparse
import json
import os
import sys

from fontTools.ttLib import TTFont

from . import __version__, preview
from .analysis import audit_font
from .builder import build_master, resolve_params
from .calibrate import calibrate_font
from .config import AppConfig, coerce_value, load_config, write_default_config
from .font import scale_params_to_upem
from .naming import STYLE_WEIGHTS
from .samples import AUDIT_TEXT, SPECIMEN_CHARS
from .terminals import audit_terminals


def _write_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def _apply_config_args(args, config: AppConfig) -> AppConfig:
    """Apply command-line overrides to a loaded configuration."""
    target = config.target

    if args.target_mode is not None:
        target.mode = args.target_mode
    if args.target_scale is not None:
        target.scale = args.target_scale
    if args.target_v is not None:
        target.mode = "fixed"
        target.value = args.target_v
    if args.target_h_ratio is not None:
        target.h_ratio = args.target_h_ratio
    if args.target_d_ratio is not None:
        target.d_ratio = args.target_d_ratio
    if args.sample_chars is not None:
        target.sample_chars = args.sample_chars

    for item in args.set or []:
        if "=" not in item:
            raise ValueError(f"--set expects KEY=VALUE, got {item!r}")
        key, raw = item.split("=", 1)
        if key in ("target_v", "target_h_ratio", "target_d_ratio"):
            raise ValueError(
                f"{key} is a target field; use --target-v, "
                "--target-h-ratio or --target-d-ratio")
        if not hasattr(config.params, key):
            raise ValueError(f"unknown engine parameter: {key}")
        setattr(config.params, key, coerce_value(raw))

    output = config.output
    if getattr(args, "family", None) is not None:
        output.family = args.family
    if getattr(args, "style", None) is not None:
        output.style = args.style
    if getattr(args, "weight", None) is not None:
        output.weight = args.weight
    if getattr(args, "version", None) is not None:
        output.version = args.version
    if getattr(args, "style", None) is not None and getattr(
            args, "weight", None) is None:
        output.weight = STYLE_WEIGHTS.get(args.style)

    config.validate()
    return config


def _add_target_args(parser):
    parser.add_argument("--config", default=None,
                        help="JSON configuration file")
    parser.add_argument("--target-mode", choices=["auto", "fixed"],
                        default=None,
                        help="'auto' uses the source vertical median")
    parser.add_argument("--target-scale", type=float, default=None,
                        help="in auto mode, multiplier on the measured median")
    parser.add_argument("--target-v", type=float, default=None,
                        help="fixed vertical target in reference units (2048/em)")
    parser.add_argument("--target-h-ratio", type=float, default=None)
    parser.add_argument("--target-d-ratio", type=float, default=None)
    parser.add_argument("--sample-chars", default=None,
                        help="characters used to calibrate an automatic target")
    parser.add_argument("--set", action="append", metavar="KEY=VALUE",
                        help="override an engine parameter")


def _common_build_args(parser):
    _add_target_args(parser)
    parser.add_argument("--family", default=None,
                        help="output family name (default: preserve source)")
    parser.add_argument("--style", default=None,
                        help="output subfamily style")
    parser.add_argument("--weight", type=int, default=None,
                        help="output OS/2 weight class")
    parser.add_argument("--version", default=None,
                        help="output version string")


def cmd_build(args):
    config = load_config(args.config)
    config = _apply_config_args(args, config)
    result = build_master(
        args.font,
        args.out,
        config,
        jobs=args.jobs,
        limit=args.limit,
        progress=not args.no_progress,
    )
    report = result.as_dict()
    report["config"] = config.to_dict()
    if args.report:
        _write_json(args.report, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_calibrate(args):
    cal = calibrate_font(args.font, chars=args.sample_chars,
                         ppem=args.ppem, target_scale=args.target_scale)
    data = cal.as_dict()
    if args.report:
        _write_json(args.report, data)
    print(json.dumps(data, ensure_ascii=False, indent=2))
    if args.write_config:
        config = AppConfig()
        config.target.mode = "fixed"
        config.target.value = round(cal.target_v_reference, 3)
        config.target.h_ratio = args.h_ratio
        config.target.d_ratio = args.d_ratio
        _write_config(path=args.write_config, config=config)
        print(f"wrote config: {args.write_config}", file=sys.stderr)
    return 0


def _write_config(path: str, config: AppConfig) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(config.to_dict(), fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def cmd_audit(args):
    report = audit_font(args.source, args.out, args.chars, ppem=args.ppem)
    if args.report:
        _write_json(args.report, report)
    summary = {k: v for k, v in report.items() if k != "rows"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_audit_terminals(args):
    config = _apply_config_args(args, load_config(args.config))
    params, _cal = resolve_params(config, args.source)
    src = TTFont(args.source, lazy=True)
    em = float(src["head"].unitsPerEm)
    src.close()
    native = scale_params_to_upem(params, em)
    result = audit_terminals(
        args.source, args.out, native, args.chars, ppem=args.ppem)
    data = result.as_dict()
    if args.report:
        _write_json(args.report, data)
    summary = {k: v for k, v in data.items() if k != "rows"}
    summary["worst_caps"] = data["rows"][:5]
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_specimen(args):
    source = TTFont(args.source, lazy=True)
    output = TTFont(args.out, lazy=True)
    chars = "".join(dict.fromkeys(args.chars))
    present = [ch for ch in chars if ord(ch) in source.getBestCmap()
               and ord(ch) in output.getBestCmap()]
    if not present:
        raise ValueError("no requested character is present in both fonts")
    os.makedirs(os.path.dirname(os.path.abspath(args.out_png)), exist_ok=True)
    preview.contact_sheet(
        source, output, present, args.out_png, ppem=args.ppem,
        cols=args.cols,
    )
    print(f"wrote {args.out_png}")
    return 0


def cmd_init_config(args):
    if os.path.exists(args.path) and not args.force:
        raise FileExistsError(f"{args.path} exists; use --force to overwrite")
    write_default_config(args.path)
    print(f"wrote default config: {args.path}")
    return 0


def cmd_params(args):
    print(json.dumps(AppConfig().to_dict(), ensure_ascii=False, indent=2))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="inkslab",
        description="Target-width emboldening for static TrueType Ming/Song fonts",
    )
    ap.add_argument("--version", action="version",
                    version=f"InkSlab {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="build one master")
    _common_build_args(b)
    b.add_argument("font")
    b.add_argument("-o", "--out", required=True)
    b.add_argument("--jobs", type=int, default=1)
    b.add_argument("--limit", type=int, default=None,
                   help="developer aid: process only the first N glyphs")
    b.add_argument("--no-progress", action="store_true")
    b.add_argument("--report", default=None,
                   help="write the JSON build report")
    b.set_defaults(func=cmd_build)

    c = sub.add_parser("calibrate", help="measure a source font target")
    c.add_argument("font")
    c.add_argument("--sample-chars", default=None)
    c.add_argument("--ppem", type=int, default=512)
    c.add_argument("--target-scale", type=float, default=1.0)
    c.add_argument("--report", default=None)
    c.add_argument("--write-config", default=None,
                   help="write a ready-to-use config with a fixed target")
    c.add_argument("--h-ratio", type=float, default=0.95)
    c.add_argument("--d-ratio", type=float, default=0.97)
    c.set_defaults(func=cmd_calibrate)

    a = sub.add_parser("audit", help="compare a source and a generated master")
    a.add_argument("source")
    a.add_argument("out")
    a.add_argument("--chars", default=AUDIT_TEXT)
    a.add_argument("--ppem", type=int, default=512)
    a.add_argument("--report", default=None)
    a.set_defaults(func=cmd_audit)

    t = sub.add_parser("audit-terminals",
                       help="measure fine-terminal cap preservation")
    _add_target_args(t)
    t.add_argument("source")
    t.add_argument("out")
    t.add_argument("--chars", default=AUDIT_TEXT)
    t.add_argument("--ppem", type=int, default=384)
    t.add_argument("--report", default=None)
    t.set_defaults(func=cmd_audit_terminals)

    s = sub.add_parser("specimen", help="render a before/after glyph sheet")
    s.add_argument("source")
    s.add_argument("out")
    s.add_argument("-o", "--out-png", required=True)
    s.add_argument("--chars", default=SPECIMEN_CHARS)
    s.add_argument("--ppem", type=int, default=200)
    s.add_argument("--cols", type=int, default=8)
    s.set_defaults(func=cmd_specimen)

    i = sub.add_parser("init-config", help="write a complete default config")
    i.add_argument("path", nargs="?", default="inkslab.json")
    i.add_argument("--force", action="store_true")
    i.set_defaults(func=cmd_init_config)

    p = sub.add_parser("params", help="print default parameters as JSON")
    p.set_defaults(func=cmd_params)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
