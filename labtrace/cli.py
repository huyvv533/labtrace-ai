"""LabTrace command-line entry point."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import webbrowser

from .diagnosis import Snapshot, diagnose
from .model import ask_ollama, model_input
from .report import render


def write_report(html, output):
    if output is None:
        stream = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix="labtrace-", suffix=".html",
                                             dir=Path.cwd(), delete=False)
    else:
        if output.suffix.lower() != ".html":
            raise ValueError("Choose an output path ending in .html")
        stream = output.open("x", encoding="utf-8")
    path = Path(stream.name).resolve()
    try:
        with stream:
            stream.write(html)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(prog="labtrace", description="Analyze firmware source and one UART boot log.")
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("analyze", help="generate a line-linked English HTML diagnosis")
    cmd.add_argument("--firmware", metavar="FILE", type=Path, nargs="+", action="extend", required=True,
                     help="one or more UTF-8 firmware source files")
    cmd.add_argument("--log", metavar="FILE", type=Path, required=True, help="UART text from one run")
    cmd.add_argument("--output", type=Path, help="new HTML path (default: a unique file in this directory)")
    cmd.add_argument("--open", action="store_true", help="open the saved report in your browser")
    cmd.add_argument("--model", metavar="NAME", help="send selected snapshots to this model via local Ollama")
    cmd.add_argument("--preview", action="store_true", help="print the exact file evidence for model input, then exit")
    args = parser.parse_args(argv)
    try:
        paths = [*args.firmware, args.log]
        if not all(p.is_file() for p in paths):
            raise ValueError("Expected a regular file: " + str(next(p for p in paths if not p.is_file())))
        if len({p.resolve() for p in paths}) != len(paths):
            raise ValueError("Select each source and log file only once.")
        sources = [Snapshot.read(f"S{i}", path) for i, path in enumerate(args.firmware, 1)]
        log = Snapshot.read("UART", args.log, uart=True)
        snapshots = [*sources, log]
        if args.preview:
            print(json.dumps(model_input(snapshots), indent=2, ensure_ascii=True))
            return 0
        findings = [("Offline evidence check", diagnose(sources, log))]
        warning = None
        if args.model:
            try:
                findings.append((f"Model hypothesis · {args.model}", ask_ollama(args.model, snapshots)))
            except ValueError as exc:
                warning = str(exc)
                print(f"Model analysis unavailable: {exc}", file=sys.stderr)
        path = write_report(render(snapshots, findings, warning), args.output)
        for _, finding in findings:
            print(finding.title)
            if finding.refs:
                print("Evidence: " + ", ".join(finding.refs))
            print("Next check: " + finding.next_check)
        print(f"Report: {path}")
        if args.open and not webbrowser.open(path.as_uri()):
            print("Open the saved HTML file in a browser.", file=sys.stderr)
        return 1 if warning else 0
    except (OSError, ValueError) as exc:
        parser.exit(2, f"labtrace: {exc}\n")
