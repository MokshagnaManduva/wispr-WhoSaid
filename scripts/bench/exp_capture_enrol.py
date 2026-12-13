"""Registered-voice naming with a capture front-end, using enrol_eval.py's own measure unchanged.

enrol_eval.run() loads the enrolment audio first and the recording second (two common.load_audio calls per
recording); here those two loads are swapped for front-end-processed audio, so enrolment and recording can be
processed the same way or differently.

  python exp_capture_enrol.py --fe ns3,agc --cond clean,noise5,babble5,hall [--set dev]

Enrolment is always taken from the same condition as the recording ("registered in the same room"), with the
app-equivalent settings cluster=0.35, split2=0.6, snr_cut=14.
"""
from __future__ import annotations

import argparse
import os

os.environ.setdefault("VOICE_THREADS", "1")

import common
import enrol_eval
import exp_capture

PARAMS = {"cluster": 0.35, "split2": 0.6, "snr_cut": 14.0}


def run(cond: str, fe_enrol: str, fe_rec: str, ids: list[str]) -> dict:
    orig = common.load_audio
    calls = {"n": 0}

    def patched(sid: str, condition: str = "clean"):
        fe = fe_enrol if calls["n"] % 2 == 0 else fe_rec
        calls["n"] += 1
        return exp_capture.fe_audio(sid, condition, fe)[0]

    common.load_audio = patched
    try:
        return enrol_eval.run(cond, dict(PARAMS), ids, enrol_same=True)
    finally:
        common.load_audio = orig


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    ap.add_argument("--fe", default="ns3")
    ap.add_argument("--cond", default="clean,hall")
    a = ap.parse_args()
    ids = common.sets()[a.set]
    pairs = [("none", "none")]
    for fe in a.fe.split(","):
        pairs += [(fe, fe), ("none", fe), (fe, "none")]
    for cond in a.cond.split(","):
        for fe_e, fe_r in pairs:
            t = run(cond, fe_e, fe_r, ids)
            n = max(t["enrolled"], 1)
            print(f"| {a.set} | {cond} | {fe_e} | {fe_r} | {t['enrolled']} | {100*t['auto_ok']/n:.0f}% | "
                  f"{100*t['maybe_ok']/n:.0f}% | {t['auto_wrong']} | {t['maybe_wrong']} |", flush=True)


if __name__ == "__main__":
    main()
