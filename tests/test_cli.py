import hashlib
from html.parser import HTMLParser
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from labtrace.cli import main
from labtrace.diagnosis import Snapshot, diagnose


ROOT = Path(__file__).resolve().parents[1]
PAIR = "probe 0x76 -> ESP_ERR_NOT_FOUND\nprobe 0x77 -> ESP_OK"


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = set()
        self.links = []
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        a = dict(attrs)
        if "id" in a:
            self.targets.add(a["id"])
        if tag == "a":
            self.links.append(a["href"])


class CLITests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "main.c"
        self.log = self.root / "uart.log"
        self.out = self.root / "incident.html"
        self.source.write_bytes(b"// selected build\r\n\r\n#define BME280_ADDR 0x76\r\n")
        self.log.write_text(PAIR + "\n<script>alert(1)</script>", encoding="utf8")
        self.args = ["analyze", "--firmware", str(self.source), "--log", str(self.log)]

    def check(self, src, log):
        return diagnose([Snapshot("S1", "src", "", src.splitlines())],
                        Snapshot("UART", "uart", "", log.splitlines()))

    def test_disk_snapshot_links_numbering_and_literal_html(self):
        other = self.root / "lib" / "main.c"
        other.parent.mkdir()
        other.write_text("// another translation unit")
        args = self.args + ["--firmware", str(other), "--output", str(self.out), "--open"]
        with patch("labtrace.cli.webbrowser.open", return_value=True) as opener:
            self.assertEqual(main(args), 0)
        opener.assert_called_once_with(self.out.as_uri())
        report = self.out.read_text(encoding="utf8")
        original_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.source.write_text("edited")
        self.assertIn(original_hash, report)
        self.assertIn("Possible I²C address mismatch", report)
        self.assertIn('href="#S1-L3"', report)
        self.assertIn('id="S2-L1"', report)
        self.assertIn("&lt;script&gt;", report)
        anchors = Anchors()
        anchors.feed(report)
        self.assertNotIn("script", anchors.tags)
        self.assertTrue(all(link[1:] in anchors.targets for link in anchors.links))

    def test_offline_diagnoses(self):
        src = "#define BME280_ADDR 0x76"
        self.assertIn("timed out", self.check(src, "probe 0x76 -> ESP_ERR_TIMEOUT").title)
        self.assertIn("More probe", self.check(src, "probe 0x76 -> ESP_ERR_NOT_FOUND").title)
        self.assertIn("Inconsistent", self.check(src, PAIR + "\nprobe 0x76 -> ESP_OK").title)
        self.assertIn("Multiple boots", self.check(src, "LABTRACE BEGIN address=0x76\nprobe 0x76 -> ESP_ERR_NOT_FOUND\nLABTRACE BEGIN address=0x77\nprobe 0x77 -> ESP_OK").title)
        self.assertIn("Conflicting", self.check(src, "LABTRACE BEGIN address=0x77\n" + PAIR).title)
        self.assertIn("configuration needed", self.check("#if DEBUG\n" + src + "\n#endif", PAIR).title)
        self.assertIn("More evidence", self.check("/* " + src + " */", PAIR).title)
        self.assertIn("More evidence", self.check("", "").title)
        self.assertIn("Unexpected chip", self.check(src, "probe 0x76 -> ESP_OK\nread 0x76 reg 0xD0 -> 0x58").title)
        self.assertIn("runtime fault", self.check("", "Guru Meditation Error").detail.lower())
        f = self.check("void f() { use(BME280_ADDR); }",
                       "noise\nLABTRACE BEGIN address=0x76 target=esp32\n\x1b[32m" + PAIR + "\x1b[0m\nLABTRACE END result=ESP_ERR_NOT_FOUND\nprobe 0x76 -> ESP_OK")
        self.assertIn("mismatch", f.title)
        self.assertIn("UART-L4", f.refs)

    def test_files_and_exit_statuses(self):
        def run(args):
            return subprocess.run([sys.executable, "-m", "labtrace", *args], cwd=ROOT,
                                  encoding="utf8", errors="replace", capture_output=True)
        result = run(self.args + ["--preview"])
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        self.assertEqual(data[0]["lines"]["S1-L3"], "#define BME280_ADDR 0x76")
        self.assertFalse(self.out.exists())
        self.out.write_text("keep")
        self.assertEqual(run(self.args + ["--output", str(self.out)]).returncode, 2)
        self.assertEqual(self.out.read_text(), "keep")
        self.source.write_bytes(b"\x00bin")
        self.assertEqual(run(self.args).returncode, 2)
        self.source.unlink()
        self.assertEqual(run(self.args).returncode, 2)

    def test_ollama_wire_contract_and_invalid_citation_fallback(self):
        reply = {"title": "Possible address mismatch", "detail": "The selected address did not acknowledge.",
                 "next_check": "Read the chip ID.", "citations": [{"ref": "UART-L1", "quote": "ESP_ERR_NOT_FOUND"}]}
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                requests.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"done": True, "message": {"content": json.dumps(reply)}}).encode())

            def log_message(self, *args):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def connection(host, port, timeout):
                    self.assertEqual((host, port), ("127.0.0.1", 11434))
                    return HTTPConnection(host, server.server_port, timeout=timeout)

                with patch("labtrace.model.HTTPConnection", connection):
                    args = self.args + ["--model", "fixture", "--output", str(self.out)]
                    self.assertEqual(main(args), 0)
                    self.assertIn("Model hypothesis", self.out.read_text(encoding="utf8"))
                    route, request = requests[0]
                    self.assertEqual(route, "/api/chat")
                    self.assertFalse(request["stream"])
                    self.assertEqual(json.loads(request["messages"][1]["content"])[1]["lines"]["UART-L1"], PAIR.splitlines()[0])
                    self.out.unlink()
                    reply["citations"][0]["quote"] = "fabricated"
                    self.assertEqual(main(args), 1)
                    html = self.out.read_text(encoding="utf8")
                    self.assertIn("Model analysis unavailable", html)
                    self.assertNotIn("Model hypothesis", html)
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
