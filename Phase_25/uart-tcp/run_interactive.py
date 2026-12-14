#!/usr/bin/env python3
"""Interactive P4 session: boot the signing image and control it by hand.

esp-emu forwards plain stdin only line-by-line, which cannot drive a menu one
keystroke at a time. Its --uart-tcp bridge is byte-wise, so this script starts
the emulator with that bridge and attaches the local terminal to it in raw mode.

    python3 Phase_25/uart-tcp/run_interactive.py

Keys: w/a/s/d move, Enter selects, q goes back, Ctrl-C quits.
Set AUTO_START=0 to stop at the MicroPython REPL instead of launching the app.
"""
import os
import select
import shutil
import signal
import socket
import subprocess
import sys
from pathlib import Path
import termios
import time

BUILD = Path(__file__).resolve().parents[1] / "build"
FIRMWARE = os.environ.get("FIRMWARE", BUILD / "emu_loader_merged.bin")
SD_SRC = os.environ.get("SD_SOURCE", BUILD / "emu_sd.img")
SD_IMG = os.environ.get("SD_IMAGE", BUILD / "interactive.img")
EFUSE_SRC = os.environ.get("EFUSE_SOURCE", BUILD / "emu_rev13.efuse")
EFUSE = BUILD / "interactive.efuse"
LOG = BUILD / "interactive_emu.log"
AUTO_START = os.environ.get("AUTO_START", "1") != "0"
ROM = os.environ.get(
    "ROM", Path.home() / ".espressif/tools/esp-rom-elfs/20241011/esp32p4_rev0_rom.elf")
ESP_EMU = os.environ.get("ESP_EMU", "esp-emu")


def say(text):
    os.write(1, (text + "\n").encode())


def spawn_emu(extra_args):
    for path in (FIRMWARE, SD_SRC, EFUSE_SRC, ROM):
        if not Path(path).is_file():
            raise SystemExit(f"Missing emulator input: {path}. See uart-tcp/README.md.")
    BUILD.mkdir(exist_ok=True)
    shutil.copyfile(SD_SRC, SD_IMG)
    shutil.copyfile(EFUSE_SRC, EFUSE)

    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()

    log = open(LOG, "wb")
    cmd = [
        ESP_EMU, "--chip", "esp32p4",
        "--firmware", FIRMWARE,
        "--psram-size", "32M",
        "--rom", ROM,
        "--efuse", EFUSE,
        "--sd", SD_IMG,
        "--uart-tcp", "127.0.0.1:%d" % port,
        "--timeout", "3600s",
    ] + extra_args
    proc = subprocess.Popen(
        cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        start_new_session=True)
    return proc, port, log


def connect(proc, port):
    deadline = time.time() + 30
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit("esp-emu exited during startup; see %s" % LOG)
        try:
            return socket.create_connection(("127.0.0.1", port), timeout=0.5)
        except OSError:
            time.sleep(0.1)
    raise SystemExit("could not connect to esp-emu's UART bridge")


def set_raw(fd):
    old = termios.tcgetattr(fd)
    new = termios.tcgetattr(fd)
    # Single-key input; no ISIG so Ctrl-C is handled here rather than killing
    # only the foreground client and leaving the emulator behind.
    new[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG)
    new[6][termios.VMIN] = 1
    new[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSADRAIN, new)
    return old


def pump_until(sock, needle, timeout):
    """Print UART output until needle appears. Returns True/False."""
    buf = b""
    deadline = time.time() + timeout
    while time.time() < deadline:
        r, _, _ = select.select([sock], [], [], 0.2)
        if sock not in r:
            continue
        data = sock.recv(65536)
        if not data:
            return False
        os.write(1, data)
        buf += data
        if needle in buf:
            return True
    return False


def kill(proc):
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)


def _graceful(signum, frame):
    raise SystemExit(0)


def main():
    fd = sys.stdin.fileno()
    if not os.isatty(fd):
        raise SystemExit("run this from an interactive terminal")

    for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, _graceful)

    proc, port, log = spawn_emu(sys.argv[1:])
    sock = None
    old_tty = None
    try:
        sock = connect(proc, port)
        old_tty = set_raw(fd)
        say("")
        say("P4 interactive session — w/a/s/d move, Enter select, q back, Ctrl-C quits")
        say("Card: %s" % SD_IMG)

        # Wake the REPL (the boot prompt may have been sent before we connected).
        sock.sendall(b"\r")
        if AUTO_START:
            # 600s: a loader first boot spends minutes in the TRNG flash
            # fill + hash before the payload ever reaches the REPL prompt.
            if pump_until(sock, b">>> ", 600):
                sock.sendall(b"import mpy_launcher; mpy_launcher.main()\r")
            else:
                say("\nTimed out waiting for the MicroPython REPL.")
                return

        while True:
            r, _, _ = select.select([fd, sock], [], [])
            if fd in r:
                data = os.read(fd, 1024)
                if not data or b"\x03" in data:
                    break
                sock.sendall(data.replace(b"\n", b"\r"))
            if sock in r:
                data = sock.recv(65536)
                if not data:
                    break
                os.write(1, data)
    except KeyboardInterrupt:
        pass
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        if old_tty is not None:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_tty)
        if sock is not None:
            sock.close()
        kill(proc)
        log.close()
        say("")
        say("Session ended. SD image: %s" % SD_IMG)
        say("Emulator log: %s" % LOG)


if __name__ == "__main__":
    main()
