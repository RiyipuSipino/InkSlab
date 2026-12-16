"""Build a family from several static masters with one shared configuration.

Example
-------

    python examples/build_family.py --manifest examples/family.example.json

The manifest contains family-wide naming, output directory and one entry per
source master.  Each member may override `target`, `params`, `weight`,
`version` and `style`.  Paths in the manifest are resolved relative to the
manifest itself.

This script is deliberately a thin wrapper around ``inkslab.build_master``;
it is an example of the Python API, not a separate packaging manager.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from datetime import datetime, timezone

from inkslab import build_master, load_config
from inkslab.naming import STYLE_WEIGHTS
from inkslab.params import EngineParams


def _safe_stem(family: str, style: str) -> str:
    text = f"{family}-{style}"
    return "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in text)


def _apply_member_overrides(config, member: dict) -> None:
    target = member.get("target") or {}
    for key, value in target.items():
        if not hasattr(config.target, key):
            raise ValueError(f"unknown target field in manifest: {key}")
        setattr(config.target, key, value)
    params = member.get("params") or {}
    allowed = {f.name for f in EngineParams.__dataclass_fields__.values()}
    for key, value in params.items():
        if key not in allowed or key in {
                "target_v", "target_h_ratio", "target_d_ratio", "upem"}:
            raise ValueError(f"unknown or non-configurable param: {key}")
        setattr(config.params, key, value)
    config.validate()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True,
                        help="family manifest JSON")
    parser.add_argument("--config", default=None,
                        help="shared config; defaults to built-in defaults")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--limit", type=int, default=None,
                        help="developer aid: process N glyphs per member")
    parser.add_argument("--no-progress", action="store_true")
    args = parser.parse_args(argv)

    with open(args.manifest, encoding="utf-8") as fh:
        manifest = json.load(fh)
    root = os.path.dirname(os.path.abspath(args.manifest))
    family = manifest.get("family")
    if not family:
        raise ValueError("the manifest needs a family name")
    members = manifest.get("members") or []
    if not members:
        raise ValueError("the manifest needs at least one member")
    out_dir = os.path.join(root, manifest.get("out_dir", "build"))
    os.makedirs(out_dir, exist_ok=True)

    base = load_config(args.config)
    results = []
    for member in members:
        for required in ("source", "style"):
            if not member.get(required):
                raise ValueError(f"member is missing {required!r}")
        style = member["style"]
        source = os.path.join(root, member["source"])
        if not os.path.exists(source):
            raise FileNotFoundError(source)
        config = copy.deepcopy(base)
        config.output.family = family
        config.output.style = style
        config.output.weight = member.get(
            "weight", STYLE_WEIGHTS.get(style, config.output.weight))
        config.output.version = member.get("version", config.output.version)
        _apply_member_overrides(config, member)
        out = os.path.join(out_dir, _safe_stem(family, style) + ".ttf")
        report_path = os.path.join(out_dir, _safe_stem(family, style) + ".json")
        print(f"\n=== {family} {style}: {source} -> {out} ===",
              flush=True)
        result = build_master(
            source, out, config,
            jobs=args.jobs,
            limit=args.limit,
            progress=not args.no_progress,
        )
        data = result.as_dict()
        data["config"] = config.to_dict()
        with open(report_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        results.append({
            "style": style,
            "source": source,
            "output": out,
            "report": report_path,
            "stats": data["stats"],
            "target_v_reference": data["target_v_reference"],
        })
        if result.stats.errors:
            print(f"WARNING: {result.stats.errors} glyphs failed in {style}",
                  file=sys.stderr)

    summary = {
        "family": family,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "jobs": args.jobs,
        "members": results,
    }
    summary_path = os.path.join(out_dir, _safe_stem(family, "summary") + ".json")
    with open(summary_path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(f"\nwrote {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
