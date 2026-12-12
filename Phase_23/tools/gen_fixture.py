#!/usr/bin/env python3
"""Validate the Phase 23-A fixture set and freeze the firmware copy.

The PSBT/SeedQR pair is the official SeedSigner test vector
(`testqrs.com/?tx=ss_native_segwit-change-3in`), transcribed once and committed.
This tool does not invent a transaction. It checks that `psbt.txt`,
`seedqr.txt`, and `expected.json` agree with each other, then regenerates
`fixtures/_headless_fixtures.py` from the first two:

    python3 Phase_23/tools/gen_fixture.py --check   # verify, write nothing
    python3 Phase_23/tools/gen_fixture.py           # refresh the frozen module

`embit` is the same library the firmware signs with, taken from the builder's
pinned submodule, so the host checks agree bit-for-bit with the device.
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FIXTURES = os.path.normpath(os.path.join(HERE, "..", "fixtures"))
DEFAULT_EMBIT = os.path.expanduser(
    "~/Desktop/seedsigner-micropython-builder/deps/embit/src")

FROZEN_NAME = "_headless_fixtures.py"


def render_frozen(psbt_b64, seedqr):
    return (
        '"""Frozen fixtures for the Phase 23-A harness build (GENERATED).\n\n'
        'Source: testqrs.com scenario ss_native_segwit-change-3in.\n'
        'Regenerate with Phase_23/tools/gen_fixture.py -- do not edit by hand.\n'
        '"""\n\n'
        "FILES = {\n"
        '    "psbt.txt": %r,\n'
        '    "seedqr.txt": %r,\n'
        "}\n"
    ) % (psbt_b64, seedqr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", default=DEFAULT_FIXTURES)
    ap.add_argument("--embit", default=DEFAULT_EMBIT)
    ap.add_argument("--check", action="store_true",
                    help="verify the committed frozen module instead of writing it")
    args = ap.parse_args()

    fixtures = os.path.abspath(args.fixtures)
    paths = {name: os.path.join(fixtures, name)
             for name in ("psbt.txt", "seedqr.txt", "expected.json")}
    for name, path in paths.items():
        if not os.path.isfile(path):
            raise SystemExit("missing fixture: %s" % path)

    sys.path.insert(0, os.path.abspath(args.embit))
    from embit import bip32, bip39, networks
    from embit.psbt import PSBT
    from embit.wordlists.bip39 import WORDLIST

    with open(paths["expected.json"]) as f:
        expected = json.load(f)
    psbt_b64 = open(paths["psbt.txt"]).read().strip()
    seedqr = open(paths["seedqr.txt"]).read().strip()

    failures = []

    def check(label, condition, detail=""):
        if condition:
            print("ok  %s" % label)
        else:
            print("BAD %s%s" % (label, (": " + detail) if detail else ""))
            failures.append(label)

    expected_words = expected["mnemonic"].split()
    check("SeedQR length", len(seedqr) == 4 * len(expected_words),
          "%d digits for %d words" % (len(seedqr), len(expected_words)))
    check("SeedQR is numeric", seedqr.isdigit())
    if not seedqr.isdigit():
        print("\nFAIL: SeedQR must contain only decimal digits")
        return 1

    words = []
    for i in range(0, len(seedqr) - 3, 4):
        index = int(seedqr[i:i + 4])
        if index >= len(WORDLIST):
            failures.append("SeedQR word %d index out of range: %d" % (i // 4, index))
            words.append("?")
        else:
            words.append(WORDLIST[index])
    mnemonic = " ".join(words)
    check("SeedQR decodes to expected mnemonic", mnemonic == expected["mnemonic"])

    root = bip32.HDKey.from_seed(bip39.mnemonic_to_seed(mnemonic))
    check("master fingerprint", root.my_fingerprint.hex() == expected["master_fingerprint"],
          root.my_fingerprint.hex())

    psbt = PSBT.from_base64(psbt_b64)
    check("unsigned txid", psbt.tx.txid().hex() == expected["unsigned_txid"],
          psbt.tx.txid().hex())
    check("unsigned transaction bytes", psbt.tx.serialize().hex() == expected["unsigned_tx"])
    check("input count", len(psbt.inputs) == expected["num_inputs"],
          str(len(psbt.inputs)))

    try:
        fee = psbt.fee()
    except Exception as exc:  # missing UTXO data would be a fixture bug
        failures.append("cannot compute fee: %s" % exc)
        fee = -1
    check("fee", fee == expected["fee"], "%d sats" % fee)

    utxos = [inp.witness_utxo for inp in psbt.inputs]
    check("all inputs carry witness UTXOs", all(utxo is not None for utxo in utxos))
    if all(utxo is not None for utxo in utxos):
        check("input amount", sum(utxo.value for utxo in utxos) == expected["input_amount"])

    net = networks.NETWORKS["main"]
    outputs = [(out.value, out.script_pubkey.address(net)) for out in psbt.tx.vout]
    recipient = [addr for value, addr in outputs if value == expected["recipient_amount"]]
    change = [addr for value, addr in outputs if value == expected["change_amount"]]
    check("recipient output", recipient == [expected["recipient_address"]], str(recipient))
    check("change output", change == [expected["change_address"]], str(change))

    verify_inputs = expected.get("verify_inputs", [])
    check("verify_inputs covers every input", len(verify_inputs) == len(psbt.inputs))
    for i, expected_input in enumerate(verify_inputs):
        if i >= len(psbt.inputs):
            break
        check("input %d sighash" % i,
              psbt.sighash(i).hex() == expected_input["sighash"],
              psbt.sighash(i).hex())
        derivations = {pub.sec().hex(): path
                       for pub, path in psbt.inputs[i].bip32_derivations.items()}
        for key in expected_input.get("keys", []):
            pubkey = key["pubkey"].lower()
            check("input %d pubkey %s" % (i, pubkey[:12]), pubkey in derivations)
            if pubkey in derivations:
                check("input %d fingerprint %s" % (i, key["fingerprint"]),
                      derivations[pubkey].fingerprint.hex() == key["fingerprint"],
                      derivations[pubkey].fingerprint.hex())

    expected_keys = sum(len(inp.get("keys", [])) for inp in verify_inputs)
    if "expected_signatures" in expected:
        check("expected signature count",
              expected["expected_signatures"] == expected_keys,
              "keys=%d signatures=%d" % (expected_keys, expected["expected_signatures"]))

    if failures:
        print("\nFAIL: fixture set is inconsistent (%d problem(s))" % len(failures))
        return 1

    frozen = render_frozen(psbt_b64, seedqr)
    target = os.path.join(fixtures, FROZEN_NAME)
    if args.check:
        actual = open(target).read() if os.path.isfile(target) else ""
        if actual != frozen:
            print("BAD frozen module is stale: %s" % target)
            print("    run: python3 %s" % os.path.abspath(__file__))
            return 1
        print("ok  frozen module is up to date: %s" % FROZEN_NAME)
    else:
        with open(target, "w") as f:
            f.write(frozen)
        print("wrote %s" % target)

    print("\nPASS: fixture set is consistent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
