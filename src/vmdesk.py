#!/usr/bin/env python3
"""Run a desktop VM inside WSL2 with QEMU/KVM, as a normal user, with Windows drives hidden from it.

check | setup | start | stop | pause | resume | status | backup | verify-backup | rollback
Python standard library only. Nothing here installs packages or uses root.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTED = {"qemu-system-x86": "1:8.2.2+ds-0ubuntu1.20", "qemu-system-gui": "1:8.2.2+ds-0ubuntu1.20",
          "qemu-utils": "1:8.2.2+ds-0ubuntu1.20", "ovmf": "2024.02-2ubuntu0.10"}
CODE = Path("/usr/share/OVMF/OVMF_CODE_4M.fd")
VARS = Path("/usr/share/OVMF/OVMF_VARS_4M.fd")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,30}")
MIN_RAM_MB, SPARE_GB = 2048, 5


class Stop(Exception):
    """A safe, explained stop. Exit code 2."""


def base_dir():
    return Path(os.environ.get("VMDESK_HOME", Path.home() / ".local/share/wsl-vm-desktop"))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    os.replace(tmp, path)


def is_apple_image(path):
    """Apple disk images end with a 512-byte 'koly' trailer."""
    with open(path, "rb") as f:
        f.seek(0, 2)
        if f.tell() < 512:
            return False
        f.seek(-512, 2)
        return f.read(4) == b"koly"


# ---------------------------------------------------------------- environment
def facts():
    mem = int(re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text()).group(1)) // 1024
    probe = base_dir()
    while not probe.exists():
        probe = probe.parent
    pkgs = {}
    for p in TESTED:
        r = subprocess.run(["dpkg-query", "-W", "-f=${Version}", p], capture_output=True, text=True)
        pkgs[p] = r.stdout if r.returncode == 0 else None
    return {"root": os.geteuid() == 0, "arch": os.uname().machine,
            "wsl": "microsoft" in os.uname().release.lower(),
            "kvm": os.access("/dev/kvm", os.R_OK | os.W_OK), "kvm_exists": Path("/dev/kvm").exists(),
            "ram_mb": mem, "free_gb": shutil.disk_usage(probe).free // 2**30, "packages": pkgs,
            "firmware": CODE.exists() and VARS.exists()}


def judge(f, need_gb=SPARE_GB):
    rows = []

    def add(name, ok, detail, warn=False):
        rows.append(("PASS" if ok else "WARN" if warn else "FAIL", name, detail))
    add("Not root", not f["root"], "run as a normal user; root would defeat the isolation")
    add("CPU type", f["arch"] == "x86_64", f["arch"])
    add("WSL2", f["wsl"], "running in WSL2" if f["wsl"] else "not WSL2: untested, no Windows integration", warn=True)
    add("KVM", f["kvm"], "usable" if f["kvm"] else "exists but no access: add yourself to group kvm"
        if f["kvm_exists"] else "missing: enable virtualization; software emulation is refused")
    add("Memory", f["ram_mb"] >= MIN_RAM_MB, f"{f['ram_mb']} MB visible, {MIN_RAM_MB} needed")
    add("Disk space", f["free_gb"] >= need_gb, f"{f['free_gb']} GB free, {need_gb} needed")
    missing = [p for p, v in f["packages"].items() if not v]
    add("Packages", not missing, "installed" if not missing else
        "missing; a human can run: sudo apt-get install " + " ".join(f"{p}={TESTED[p]}" for p in missing))
    other = [f"{p} {v}" for p, v in f["packages"].items() if v and v != TESTED[p]]
    add("Package versions", not other, "as tested" if not other else "untested: " + ", ".join(other), warn=True)
    add("UEFI firmware", f["firmware"], str(CODE))
    return rows


def show(rows):
    for r in rows:
        print(f"[{r[0]}] {r[1]}: {r[2]}")
    return not any(r[0] == "FAIL" for r in rows)


def cmd_check(a):
    f = facts()
    rows = judge(f)
    if a.json:
        print(json.dumps({"facts": f, "results": rows}, indent=2))
        ok = not any(r[0] == "FAIL" for r in rows)
    else:
        ok = show(rows)
    if not ok:
        raise Stop("requirements not met; nothing was changed")


# ---------------------------------------------------------------- setup
def make_plan(a):
    if a.image:
        if not (a.sha256 and re.fullmatch(r"[0-9a-fA-F]{64}", a.sha256)):
            raise Stop("--image needs --sha256 with the publisher's 64-digit checksum")
        if not a.licensed:
            raise Stop("--image needs --licensed: confirm you may run this system in a VM on this hardware")
        src = Path(a.image).resolve()
        if not src.is_file():
            raise Stop(f"image not found: {src}")
        if is_apple_image(src):
            raise Stop("Apple disk image refused: Apple licenses macOS for Apple hardware only")
        image = {"title": src.name, "path": str(src), "sha256": a.sha256.lower(), "size": src.stat().st_size}
    else:
        guests = json.loads((HERE / "guests.json").read_text())
        if a.guest not in guests:
            raise Stop(f"unsupported guest '{a.guest}'. Supported: {', '.join(guests)}. macOS is not supported")
        image = guests[a.guest]
    plan = {"name": a.name, "folder": str(base_dir() / a.name), "image": image,
            "disk_gb": a.disk_gb, "ram_mb": a.ram_mb, "cores": a.cores}
    plan["id"] = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()[:12]
    return plan


def download(url, dest, size, digest):
    part = dest.with_suffix(".part")
    part.unlink(missing_ok=True)          # an interrupted download always starts again
    try:
        with urllib.request.urlopen(url, timeout=30) as r, open(part, "wb") as f:
            got = 0
            while block := r.read(1 << 20):
                got += len(block)
                if got > size:
                    raise Stop("download is larger than published; discarded")
                f.write(block)
    except (urllib.error.URLError, OSError) as e:
        part.unlink(missing_ok=True)
        raise Stop(f"download failed: {e}. Run the same command to retry") from e
    except Stop:
        part.unlink(missing_ok=True)
        raise
    real = sha256(part)
    if real != digest:
        part.unlink()
        raise Stop(f"checksum mismatch: expected {digest}, got {real}. File deleted")
    os.replace(part, dest)


def cmd_setup(a):
    plan = make_plan(a)
    d = Path(plan["folder"])
    img = plan["image"]
    print(f"Plan {plan['id']}")
    print(f"  1. create folder   {d} (private, mode 700)")
    print(f"  2. get image       {img.get('url') or img['path']}")
    print(f"     verify sha256   {img['sha256']}")
    print(f"  3. create disk     {plan['disk_gb']} GB virtual, grows as used")
    print("  4. copy firmware settings file from the ovmf package")
    print(f"  5. save settings   {plan['cores']} cores, {plan['ram_mb']} MB\n")
    f = facts()
    ok = show(judge(f, SPARE_GB + img["size"] // 2**30 + 1))
    if plan["ram_mb"] > f["ram_mb"] * 3 // 4:
        print(f"[FAIL] VM memory: {plan['ram_mb']} MB is over 75% of the {f['ram_mb']} MB available")
        ok = False
    if not ok:
        raise Stop("requirements not met; nothing was changed")
    if not a.approve:
        print(f"\nDry run: nothing was changed. After a human agrees, add: --approve {plan['id']}")
        return
    if a.approve != plan["id"]:
        raise Stop("that approval is for a different plan; show the new plan to the human first")

    state_file = d / "state.json"
    if state_file.exists():
        state = json.loads(state_file.read_text())
        if state["plan"]["id"] != plan["id"]:
            raise Stop(f"'{a.name}' already exists with other settings; use another --name or roll back first")
    else:
        d.mkdir(parents=True, exist_ok=True)
        d.chmod(0o700)
        state = {"plan": plan, "done": [], "files": []}
        write_json(state_file, state)

    iso, disk, nv = d / "install.iso", d / "disk.qcow2", d / "firmware-vars.fd"

    def get_image():
        if iso.exists() and sha256(iso) == img["sha256"]:
            return
        if "url" in img:
            download(img["url"], iso, img["size"], img["sha256"])
            return
        part = iso.with_suffix(".part")
        shutil.copyfile(img["path"], part)
        if sha256(part) != img["sha256"]:
            part.unlink()
            raise Stop("checksum mismatch for the local image; nothing kept")
        os.replace(part, iso)

    def make_disk():
        part = d / "disk.part"
        part.unlink(missing_ok=True)
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", part, f"{plan['disk_gb']}G"], check=True)
        os.replace(part, disk)

    def copy_vars():
        part = d / "vars.part"
        shutil.copyfile(VARS, part)
        os.replace(part, nv)

    for step, path, work in (("image", iso, get_image), ("disk", disk, make_disk), ("firmware", nv, copy_vars)):
        if step in state["done"] and path.exists():
            if step == "image" and sha256(path) != img["sha256"]:
                raise Stop("saved image checksum mismatch")
            print(f"{step}: already done")
            continue
        if step == "disk" and "disk" in state["done"]:
            raise Stop("the VM disk is missing; restore a backup instead of creating an empty one")
        work()
        state["done"] = sorted(set(state["done"]) | {step})
        state["files"] = sorted(set(state["files"]) | {path.name})
        write_json(state_file, state)
        print(f"{step}: done")
    print(f"Ready. Start with: python3 src/vmdesk.py start --name {a.name} --installer")


# ---------------------------------------------------------------- running
def load(name):
    d = base_dir() / name
    try:
        state = json.loads((d / "state.json").read_text())
    except FileNotFoundError:
        raise Stop(f"no VM called '{name}'") from None
    missing = {"image", "disk", "firmware"} - set(state["done"])
    if missing:
        raise Stop(f"setup is unfinished ({', '.join(sorted(missing))}); run the approved setup again")
    return d, state["plan"]


def qmp(d, *commands):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(10)
    try:
        s.connect(str(d / "qmp.sock"))
    except OSError:
        raise Stop("the VM is not running") from None
    with s, s.makefile("rw") as f:
        f.readline()
        out = []
        for c, args in (("qmp_capabilities", {}),) + commands:
            f.write(json.dumps({"execute": c, "arguments": args}) + "\n")
            f.flush()
            while True:
                r = json.loads(f.readline())
                if "error" in r:
                    raise Stop(f"{c}: {r['error']['desc']}")
                if "return" in r:
                    out.append(r["return"])
                    break
        return out[1:]


def running(d):
    try:
        return qmp(d, ("query-status", {}))[0]["status"]
    except Stop:
        return None


def qemu_args(d, plan, installer=False, headless=False):
    args = ["qemu-system-x86_64", "-name", f"guest={plan['name']}", "-enable-kvm", "-machine", "q35",
            "-cpu", "host", "-smp", f"{plan['cores']},cores={plan['cores']},sockets=1", "-m", str(plan["ram_mb"]),
            "-sandbox", "on,obsolete=deny,elevateprivileges=deny,spawn=deny", "-nodefaults",
            "-drive", f"if=pflash,format=raw,readonly=on,file={CODE}",
            "-drive", f"if=pflash,format=raw,file={d / 'firmware-vars.fd'}",
            "-object", "iothread,id=io1",
            "-drive", f"id=disk,if=none,format=qcow2,cache=none,aio=native,discard=unmap,file={d / 'disk.qcow2'}",
            "-device", f"virtio-blk-pci,drive=disk,iothread=io1,bootindex={2 if installer else 1}",
            "-netdev", "user,id=net0", "-device", "virtio-net-pci,netdev=net0",
            "-device", "qemu-xhci", "-device", "usb-kbd", "-device", "usb-tablet",
            "-qmp", f"unix:{d / 'qmp.sock'},server=on,wait=off"]
    if installer:
        if not (d / "install.iso").is_file() or sha256(d / "install.iso") != plan["image"]["sha256"]:
            raise Stop("installer missing or checksum mismatch")
        args += ["-drive", f"id=cd,if=none,media=cdrom,readonly=on,file={d / 'install.iso'}",
                 "-device", "ide-cd,drive=cd,bootindex=1"]
    if headless:
        args += ["-display", "none", "-vga", "std", "-serial", "none"]
    else:
        args += ["-vga", "virtio", "-display", "gtk,zoom-to-fit=on"]
    return args


def isolate(args):
    """Hide Windows drives and the WSL launcher socket from QEMU, then drop every privilege."""
    hide = [p for p in sorted(Path("/mnt").iterdir()) if re.fullmatch(r"[a-z]", p.name)] if Path("/mnt").exists() else []
    hide += [p for p in (Path("/run/WSL"),) if p.exists()]
    script = "".join(f"mount -t tmpfs -o size=4k,mode=0555 none {p} || exit 97; " for p in hide)
    script += 'unset WSL_INTEROP; exec setpriv --no-new-privs --bounding-set=-all --inh-caps=-all --ambient-caps=-all "$@"'
    return ["unshare", "--user", "--map-current-user", "--keep-caps", "--mount", "sh", "-c", script, "vm", *args]


def cmd_start(a):
    d, plan = load(a.name)
    if os.geteuid() == 0:
        raise Stop("refusing to run a VM as root")
    if running(d):
        print("already running")
        return
    if not show(judge(facts(), 1)):
        raise Stop("requirements not met")
    (d / "qmp.sock").unlink(missing_ok=True)
    env = {k: os.environ[k] for k in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "PULSE_SERVER",
                                       "HOME", "LANG", "XAUTHORITY") if k in os.environ}
    env["PATH"] = "/usr/bin:/bin"
    env.setdefault("DISPLAY", ":0")
    env.setdefault("GDK_BACKEND", "x11")
    if Path("/mnt/wslg/PulseServer").exists():
        env.setdefault("PULSE_SERVER", "unix:/mnt/wslg/PulseServer")
    with open(d / "qemu.log", "w") as log:
        p = subprocess.Popen(isolate(qemu_args(d, plan, a.installer, a.headless)), stdout=log, stderr=log,
                             stdin=subprocess.DEVNULL, env=env, start_new_session=True)
    for _ in range(100):
        if running(d):
            print("running")
            return
        if p.poll() is not None:
            break
        time.sleep(.1)
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGTERM)
    raise Stop("QEMU did not start. Review qemu.log privately.")


def cmd_stop(a):
    d, _ = load(a.name)
    if running(d) == "paused":
        qmp(d, ("cont", {}))
    qmp(d, ("quit" if a.force else "system_powerdown", {}))
    print("power cut" if a.force else "asked the VM to shut down")


def cmd_pause(a):
    qmp(load(a.name)[0], ("stop", {}))
    print("paused")


def cmd_resume(a):
    qmp(load(a.name)[0], ("cont", {}))
    print("running")


def cmd_status(a):
    print(running(load(a.name)[0]) or "stopped")


# ---------------------------------------------------------------- backup and rollback
def cmd_backup(a):
    d, _ = load(a.name)
    if running(d):
        raise Stop("shut the VM down first, so the copy is clean")
    out = Path(a.to).resolve()
    if out.exists():
        raise Stop(f"{out} already exists; backups are never overwritten")
    if shutil.disk_usage(out.parent).free < (d / "disk.qcow2").stat().st_size + 2**30:
        raise Stop("not enough space for the backup")
    out.mkdir(mode=0o700)
    names = ["disk.qcow2", "firmware-vars.fd", "state.json"]
    for n in names:
        shutil.copyfile(d / n, out / n)
    write_json(out / "manifest.json", {n: sha256(out / n) for n in names})
    check_backup(out)
    print(f"backup verified: {out}")


def check_backup(folder):
    try:
        manifest = json.loads((folder / "manifest.json").read_text())
    except (OSError, ValueError):
        raise Stop("no manifest: the backup is incomplete") from None
    if not isinstance(manifest, dict) or set(manifest) != {"disk.qcow2", "firmware-vars.fd", "state.json"}:
        raise Stop("unexpected or incomplete backup manifest")
    for n, want in manifest.items():
        if (folder / n).is_symlink() or not (folder / n).is_file():
            raise Stop("invalid backup file")
        if not (folder / n).exists() or sha256(folder / n) != want:
            raise Stop(f"backup file damaged or missing: {n}")
    r = subprocess.run(["qemu-img", "check", folder / "disk.qcow2"], capture_output=True, text=True)
    if r.returncode:
        raise Stop("backup disk has errors: " + r.stdout[-300:])


def cmd_verify(a):
    check_backup(Path(a.folder))
    print("backup is intact")


def cmd_rollback(a):
    d = base_dir() / a.name
    if not (d / "state.json").exists():
        raise Stop(f"no VM called '{a.name}'")
    if running(d):
        raise Stop("shut the VM down first")
    state = json.loads((d / "state.json").read_text())
    if d.is_symlink() or any(n not in ("disk.qcow2", "firmware-vars.fd", "install.iso") for n in state["files"]):
        raise Stop("unexpected rollback target")
    names = state["files"] + ["install.part", "disk.part", "vars.part", "qemu.log", "serial.log", "qmp.sock"]
    if not a.delete_disk:
        names = [n for n in names if n not in ("disk.qcow2", "firmware-vars.fd")]
    present = [n for n in names if (d / n).exists()]
    print(f"Would delete from {d}:", ", ".join(present) or "nothing")
    scope = [str(d), state["plan"]["id"], a.delete_disk, sorted(present)]
    approval = hashlib.sha256(json.dumps(scope).encode()).hexdigest()[:16]
    if a.confirm != approval:
        print(f"Dry run: nothing was deleted. After a human agrees, add: --confirm {approval}"
              + ("" if a.delete_disk else "  (the VM disk is kept unless you add --delete-disk)"))
        return
    for n in present:
        (d / n).unlink()
    if a.delete_disk or not (d / "disk.qcow2").exists():
        (d / "state.json").unlink()
        if not any(d.iterdir()):
            d.rmdir()
    else:
        state["done"] = [s for s in state["done"] if s != "image"]
        state["files"] = [f for f in state["files"] if f != "install.iso"]
        write_json(d / "state.json", state)
    print("deleted")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, named=True):
        s = sub.add_parser(name, help=help_)
        s.set_defaults(fn=fn)
        if named:
            s.add_argument("--name", default="demo")
        return s
    add("check", cmd_check, "read-only check of this Linux side", False).add_argument("--json", action="store_true")
    s = add("setup", cmd_setup, "show the plan; changes things only with --approve")
    s.add_argument("--guest", default="alpine")
    s.add_argument("--image", help="your own install image instead of a listed guest")
    s.add_argument("--sha256")
    s.add_argument("--licensed", action="store_true", help="you may legally run this image here")
    s.add_argument("--disk-gb", type=int, default=20)
    s.add_argument("--ram-mb", type=int, default=2048)
    s.add_argument("--cores", type=int, default=2)
    s.add_argument("--approve", metavar="PLAN_ID")
    s = add("start", cmd_start, "start the VM")
    s.add_argument("--installer", action="store_true", help="attach and boot the install image")
    s.add_argument("--headless", action="store_true")
    add("stop", cmd_stop, "shut down").add_argument("--force", action="store_true", help="cut the power")
    add("pause", cmd_pause, "freeze the VM (0%% CPU)")
    add("resume", cmd_resume, "continue a paused VM")
    add("status", cmd_status, "running, paused or stopped")
    add("backup", cmd_backup, "verified copy of a stopped VM").add_argument("--to", required=True)
    add("verify-backup", cmd_verify, "check a backup", False).add_argument("folder")
    s = add("rollback", cmd_rollback, "remove what setup created; dry run without --confirm")
    s.add_argument("--delete-disk", action="store_true")
    s.add_argument("--confirm", metavar="PLAN_ID")
    a = p.parse_args(argv)
    try:
        if hasattr(a, "name") and not NAME.fullmatch(a.name):
            raise Stop("names may use a-z, 0-9 and dashes only")
        if a.cmd == "setup" and (a.cores < 1 or a.ram_mb < 256 or a.disk_gb < 1):
            raise Stop("cores, memory and disk must be positive")
        a.fn(a)
    except Stop as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("STOPPED: interrupted; run the same command to continue", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
