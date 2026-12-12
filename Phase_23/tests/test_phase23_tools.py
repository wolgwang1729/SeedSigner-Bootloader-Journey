"""Host-side regression tests for the Phase 23 tooling.

These do not need the ESP32 boards or esp-emu. They need the two external
builder checkouts the tools already default to (embit + SeedSigner sources);
the suite skips cleanly when they are absent.

    pytest Phase_23/tests
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PHASE = ROOT / "Phase_23"
TOOLS = PHASE / "tools"
LOGS = PHASE / "logs"

EMBIT = Path.home() / "Desktop/seedsigner-micropython-builder/deps/embit/src"
SEEDSIGNER = Path.home() / "Desktop/seedsigner-micropython-builder/deps/seedsigner/src"

pytestmark = pytest.mark.skipif(
    not (EMBIT.is_dir() and SEEDSIGNER.is_dir()),
    reason="external builder checkouts (embit + SeedSigner) are not present",
)


def run(*args):
    return subprocess.run(
        [sys.executable] + [str(arg) for arg in args],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


def test_fixture_set_is_consistent_and_frozen_copy_is_current():
    result = run(TOOLS / "gen_fixture.py", "--check")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS" in result.stdout


def test_host_roundtrip_passes_consensus_check():
    result = run(TOOLS / "host_roundtrip.py")
    assert result.returncode == 0, result.stdout + result.stderr

    frames = PHASE / "build" / "host_roundtrip" / "frames.log"
    assert frames.is_file()
    result = run(TOOLS / "verify_signed_psbt.py", frames)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS" in result.stdout


@pytest.mark.parametrize("name", [
    "p4_emu_stateless_sign.txt",
    "p4_emu_stateless_sign_v1.1.0.txt",
    "p4_hw_stateless_sign.txt",
    "s3_emu_stateless_sign.txt",
    "s3_emu_stateless_sign_v1.1.0.txt",
])
def test_committed_evidence_logs_verify(name):
    log = LOGS / name
    if not log.is_file():
        pytest.skip("evidence log not present: %s" % name)
    result = run(TOOLS / "verify_signed_psbt.py", log)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "unsigned transaction bytes unchanged" in result.stdout


def test_verifier_rejects_a_tampered_frame(tmp_path):
    source = LOGS / "p4_emu_stateless_sign.txt"
    if not source.is_file():
        pytest.skip("evidence log not present")

    lines = source.read_text(errors="replace").splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"(\[P23\] QR 0 )(ur:.*)$", line)
        if not match:
            continue
        payload = match.group(2)
        pos = len(payload) // 2
        replacement = "q" if payload[pos] != "q" else "p"
        lines[index] = match.group(1) + payload[:pos] + replacement + payload[pos + 1:]
        break
    else:
        pytest.skip("no UR frame found in evidence log")

    bad_log = tmp_path / "tampered.txt"
    bad_log.write_text("\n".join(lines) + "\n")
    result = run(TOOLS / "verify_signed_psbt.py", bad_log)
    assert result.returncode != 0
