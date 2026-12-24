"""Command-line interface."""
import argparse
import json
from pathlib import Path
from .analysis import analyze
from .io import load_rgb
from .recommendations import recommend


def main() -> None:
    parser = argparse.ArgumentParser(prog="chroma", description="Measure image color properties without modifying the input.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("analyze", help="analyze one still image")
    p.add_argument("image", type=Path)
    p.add_argument("--color-space", default="srgb")
    p.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = analyze(load_rgb(str(args.image)), args.color_space)
    report["recommendations"] = recommend(report)
    rendered = json.dumps(report, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
