"""Run inside WSL as a normal user: python3 -m unittest discover -s tests"""
import contextlib
import hashlib
import http.server
import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import vmdesk  # noqa: E402

DATA = os.urandom(200_000)
GOOD = {"root": False, "arch": "x86_64", "wsl": True, "kvm": True, "kvm_exists": True, "ram_mb": 8000,
        "free_gb": 100, "packages": dict(vmdesk.TESTED), "firmware": True}


class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/limited":
            self.server.hits += 1
            self.send_error(429)
            return
        if self.path == "/missing":
            self.send_error(404)
            return
        body = {"/changed": DATA[:-1] + bytes([DATA[-1] ^ 1]), "/big": DATA + b"extra"}.get(self.path, DATA)
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body[:50_000] if self.path == "/cut" else body)

    def log_message(self, *args):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.vm = self.home / "vms/demo"
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.url = f"http://127.0.0.1:{srv.server_port}"
        self.facts = dict(GOOD)
        for p in (mock.patch.dict(os.environ, {"VMDESK_HOME": str(self.home / "vms")}),
                  mock.patch.object(vmdesk, "facts", lambda: self.facts), mock.patch.object(vmdesk, "HERE", self.home)):
            p.start()
            self.addCleanup(p.stop)
        self.guest("/ok")

    def guest(self, path):
        (self.home / "guests.json").write_text(json.dumps({"alpine": {
            "title": "t", "url": self.url + path, "size": len(DATA), "sha256": hashlib.sha256(DATA).hexdigest()}}))

    def run_tool(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = vmdesk.main(list(args))
        return code, out.getvalue() + err.getvalue()

    def approve(self, *extra):
        code, text = self.run_tool("setup", *extra)
        self.assertEqual(code, 0, text)
        return self.run_tool("setup", *extra, "--approve", re.search(r"Plan (\w+)", text).group(1))


class Requirements(Base):
    def refused(self, word, **change):
        self.facts.update(change)
        code, text = self.run_tool("setup")
        self.assertEqual(code, 2, text)
        self.assertIn(f"[FAIL] {word}", text)
        self.assertFalse(self.vm.exists())

    def test_low_memory(self): self.refused("Memory", ram_mb=1000)
    def test_low_disk(self): self.refused("Disk space", free_gb=2)
    def test_no_kvm(self): self.refused("KVM", kvm=False, kvm_exists=False)
    def test_root(self): self.refused("Not root", root=True)
    def test_arm(self): self.refused("CPU type", arch="aarch64")
    def test_no_packages(self): self.refused("Packages", packages=dict.fromkeys(vmdesk.TESTED))
    def test_vm_bigger_than_pc(self): self.refused("VM memory", ram_mb=2500)


class Setup(Base):
    def test_rate_limit_stops(self):
        with http.server.HTTPServer(("127.0.0.1", 0), Server) as srv:
            srv.hits = 0
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            try:
                dest = self.home / "image.iso"
                with self.assertRaisesRegex(vmdesk.Stop, "429"):
                    vmdesk.download(f"http://127.0.0.1:{srv.server_port}/limited", dest, 1, "0" * 64)
                self.assertEqual(srv.hits, 1)
                self.assertFalse(dest.with_suffix(".part").exists())
            finally:
                srv.shutdown()
                thread.join()

    def test_recheck_image(self):
        self.assertEqual(self.approve()[0], 0)
        (self.vm / "install.iso").write_bytes(b"damaged")
        self.assertEqual(self.approve()[0], 2)
        plan = json.loads((self.vm / "state.json").read_text())["plan"]
        with self.assertRaises(vmdesk.Stop):
            vmdesk.qemu_args(self.vm, plan, installer=True)


    def test_dry_run_changes_nothing(self):
        code, text = self.run_tool("setup")
        self.assertEqual(code, 0)
        self.assertIn("nothing was changed", text)
        self.assertFalse((self.home / "vms").exists())

    def test_wrong_approval(self):
        self.assertEqual(self.run_tool("setup", "--approve", "000000000000")[0], 2)
        self.assertFalse(self.vm.exists())

    def test_setup_twice(self):
        self.assertEqual(self.approve()[0], 0)
        before = {p.name: p.stat().st_mtime_ns for p in self.vm.iterdir()}
        code, text = self.approve()
        self.assertEqual((code, text.count("already done")), (0, 3))
        self.assertEqual(before, {p.name: p.stat().st_mtime_ns for p in self.vm.iterdir()})
        self.assertEqual(self.vm.stat().st_mode & 0o777, 0o700)

    def test_other_settings_do_not_overwrite(self):
        self.approve()
        self.assertEqual(self.approve("--cores", "1")[0], 2)

    def test_lost_disk_is_not_recreated(self):
        self.approve()
        (self.vm / "disk.qcow2").unlink()
        code, text = self.approve()
        self.assertEqual(code, 2)
        self.assertIn("restore a backup", text)

    def test_bad_downloads_then_retry(self):
        for path, word in (("/missing", "404"), ("/changed", "checksum mismatch"), ("/cut", "STOPPED"), ("/big", "larger")):
            with self.subTest(path):
                self.guest(path)
                code, text = self.approve("--name", "t" + path[1:])
                self.assertEqual(code, 2, text)
                self.assertIn(word, text)
                left = {p.name for p in (self.home / "vms" / ("t" + path[1:])).iterdir()}
                self.assertEqual(left, {"state.json"})

    def test_interrupted_then_continued(self):
        real = vmdesk.subprocess.run

        def interrupt(cmd, *a, **k):
            if cmd[:2] == ["qemu-img", "create"]:
                Path(cmd[-2]).write_bytes(b"half")
                raise KeyboardInterrupt
            return real(cmd, *a, **k)
        with mock.patch.object(vmdesk.subprocess, "run", interrupt):
            self.assertEqual(self.approve()[0], 130)
        self.assertFalse((self.vm / "disk.qcow2").exists())
        self.assertEqual(self.run_tool("start")[0], 2)
        code, text = self.approve()
        self.assertEqual(code, 0, text)
        self.assertIn("image: already done", text)
        self.assertFalse((self.vm / "disk.part").exists())


class Images(Base):
    def test_unknown_guest(self):
        code, text = self.run_tool("setup", "--guest", "macos")
        self.assertEqual(code, 2)
        self.assertIn("not supported", text)

    def test_apple_image(self):
        f = self.home / "x.dmg"
        f.write_bytes(b"\0" * 1000 + b"koly" + b"\0" * 508)
        code, text = self.run_tool("setup", "--image", str(f), "--sha256", vmdesk.sha256(f), "--licensed")
        self.assertEqual(code, 2)
        self.assertIn("Apple", text)

    def test_own_image_rules(self):
        f = self.home / "x.iso"
        f.write_bytes(DATA)
        self.assertEqual(self.run_tool("setup", "--image", str(f))[0], 2)
        self.assertEqual(self.run_tool("setup", "--image", str(f), "--sha256", vmdesk.sha256(f))[0], 2)
        self.assertEqual(self.approve("--image", str(f), "--sha256", "0" * 64, "--licensed")[0], 2)
        self.assertFalse((self.vm / "install.iso").exists())
        self.assertEqual(self.approve("--name", "own", "--image", str(f), "--sha256", vmdesk.sha256(f), "--licensed")[0], 0)

    def test_bad_name(self):
        self.assertEqual(self.run_tool("rollback", "--name", "../x")[0], 2)


class BackupAndRollback(Base):
    def test_backup_detects_damage(self):
        self.approve()
        out = self.home / "bk"
        code, text = self.run_tool("backup", "--to", str(out))
        self.assertEqual(code, 0, text)
        self.assertEqual(self.run_tool("backup", "--to", str(out))[0], 2)
        with open(out / "disk.qcow2", "ab") as f:
            f.write(b"x")
        self.assertEqual(self.run_tool("verify-backup", str(out))[0], 2)

    def test_manifest_incomplete(self):
        out = self.home / "empty"
        out.mkdir()
        (out / "manifest.json").write_text("{}")
        self.assertEqual(self.run_tool("verify-backup", str(out))[0], 2)

    def test_pause_resume(self):
        self.approve()
        with mock.patch.object(vmdesk, "qmp") as send:
            for verb, action in [("pause", "stop"), ("resume", "cont")]:
                self.assertEqual(self.run_tool(verb)[0], 0)
                send.assert_called_with(self.vm, (action, {}))

    def test_rollback(self):
        self.approve()
        (self.vm / "mine.txt").write_text("keep")
        self.run_tool("rollback", "--delete-disk")
        self.assertTrue((self.vm / "disk.qcow2").exists())
        def approval(*args):
            return re.search(r"--confirm (\w+)", self.run_tool("rollback", *args)[1]).group(1)
        keep = approval()
        self.run_tool("rollback", "--confirm", keep, "--delete-disk")
        self.assertTrue((self.vm / "disk.qcow2").exists())
        self.run_tool("rollback", "--confirm", keep)
        self.assertTrue((self.vm / "disk.qcow2").exists())
        self.assertFalse((self.vm / "install.iso").exists())
        self.run_tool("rollback", "--confirm", approval("--delete-disk"), "--delete-disk")
        self.assertEqual([p.name for p in self.vm.iterdir()], ["mine.txt"])


if __name__ == "__main__":
    unittest.main()
