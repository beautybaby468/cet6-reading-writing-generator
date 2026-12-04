"""CLI entry point: python -m cet6_skill <command>."""
import argparse
import json
import sys

from . import __version__
from .config import Config, DEFAULT_DB
from .generator import generate
from .pipeline import run
from .renderer import render
from .storage import status, store
from .validator import annotate, clean_to_json, validate


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cet6_skill", description="CET-6 full mock paper generator")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="run the full pipeline")
    g.add_argument("--topic", default="")
    g.add_argument("--topic-source", default="hot_news", choices=["hot_news", "user"])
    g.add_argument("--prediction", default="")
    g.add_argument("--out", default="", help="output directory for exam.json / paper.md")
    g.add_argument("--force", action="store_true")
    g.add_argument("--quiet", action="store_true", help="print JSON summary only (no full exam)")

    v = sub.add_parser("validate", help="validate an ExamDTO file")
    v.add_argument("--in", dest="inp", required=True)
    v.add_argument("--out", dest="out", default="-")

    s = sub.add_parser("store", help="persist a validated ExamDTO")
    s.add_argument("--in", dest="inp", required=True)
    s.add_argument("--force", action="store_true")

    r = sub.add_parser("render", help="render paper.md with answers at the end")
    r.add_argument("--in", dest="inp", required=True)
    r.add_argument("--out", dest="out", required=True)

    sub.add_parser("status", help="show database stats")
    sv = sub.add_parser("serve", help="start HTTP API server")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8080)
    sub.add_parser("config", help="show effective config")

    args = ap.parse_args(argv)
    cfg = Config.from_env()

    if args.cmd == "generate":
        result = run(cfg, topic=args.topic, topic_source=args.topic_source,
                     prediction=args.prediction, force=args.force, out_dir=args.out)
        if args.quiet:
            result.pop("exam", None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 3

    if args.cmd == "validate":
        dto = clean_to_json(open(args.inp, encoding="utf-8").read())
        errors, warnings = validate(dto)
        annotate(dto, errors, warnings)
        payload = json.dumps(dto, ensure_ascii=False, indent=2)
        if args.out == "-":
            print(payload)
        else:
            open(args.out, "w", encoding="utf-8").write(payload)
        return 0 if not errors else 3

    if args.cmd == "store":
        dto = json.loads(open(args.inp, encoding="utf-8").read())
        result = store(dto, cfg.db_path, force=args.force)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("ok") else 4

    if args.cmd == "render":
        dto = json.loads(open(args.inp, encoding="utf-8").read())
        if dto.get("validation", {}).get("status") == "fail":
            print("refusing to render failed validation", file=sys.stderr)
            return 4
        open(args.out, "w", encoding="utf-8").write(render(dto))
        print(json.dumps({"ok": True, "out": args.out}, ensure_ascii=False))
        return 0

    if args.cmd == "status":
        print(json.dumps(status(cfg.db_path), ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "config":
        print(json.dumps(cfg.summary(), ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "serve":
        from .api import serve
        server, _ = serve(cfg, args.host, args.port)
        print(f"CET6 API listening on http://{args.host}:{args.port}", file=sys.stderr)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            server.shutdown()
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
