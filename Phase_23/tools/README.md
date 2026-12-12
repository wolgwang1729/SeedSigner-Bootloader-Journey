# Phase 23 - Verification & Execution Tools

Host-side fixture checks, the emulator run, and Bitcoin consensus verification for Phase 23 Slice A.

## Tools Summary

| Script | Purpose |
|---|---|
| `gen_fixture.py` | Validates `psbt.txt`/`seedqr.txt`/`expected.json` against each other and regenerates the frozen `_headless_fixtures.py`. `--check` writes nothing and fails if the frozen copy is stale. |
| `verify_signed_psbt.py` | Extracts animated `ur:crypto-psbt` frames from a UART log, reassembles the signed PSBT, and verifies the complete unsigned transaction, fee, BIP-143 sighashes, and that each signature came from the expected test-vector pubkey. |
| `host_roundtrip.py` | Host-only gate: decodes the numeric SeedQR, signs the fixture PSBT with that seed, emits the same `[P23] QR` lines the firmware emits, and proves the verifier accepts them. |
| `run_stateless_sign.sh` | Reproduces the emulator run for either target: builds the loader via its CI, signs the prebuilt payload, boots with an emulated SD card, and verifies the UART log. Usage: `run_stateless_sign.sh s3\|p4`. |

## Usage

Run from the repository root:

```sh
python3 Phase_23/tools/gen_fixture.py --check
python3 Phase_23/tools/host_roundtrip.py
python3 Phase_23/tools/verify_signed_psbt.py Phase_23/build/host_roundtrip/frames.log
```

Reproduce an end-to-end emulator run (payload must already be built; see the phase write-up):

```sh
./Phase_23/tools/run_stateless_sign.sh p4
./Phase_23/tools/run_stateless_sign.sh s3
```

The committed `Phase_23/logs/*.txt` files are historical evidence. A rerun writes to `Phase_23/build/` and never overwrites them. The runner needs the same `esp-emu` the loader CI pins (v1.1.0, the first release with `--sd`). The current loader path performs the full anti-phishing flash fill in emulation, so a P4 run takes minutes to tens of minutes of wall time.

## Host self-test

```sh
pytest Phase_23/tests
```
