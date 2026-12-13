# Diarization benchmark (overlap + noise)

Tests WhoSaid's speaker separation on real Hindi/Telugu recordings from Indic DiarBench, clean and with added
noise, and compares it with other open models. Results: `docs/benchmark.md`. Nothing here is in the Docker image.

Data and caches live outside the repo in `$BENCH_DATA` (default `~/projects/wisperflow-bench-data`).

```bash
# 1. main venv (Python 3.12)
uv venv -p 3.12 $BENCH_DATA/.venv && uv pip install -p $BENCH_DATA/.venv/bin/python -r requirements.txt
P=$BENCH_DATA/.venv/bin/python

# 2. data: download Hindi + Telugu parquet files (see prepare.py), DEMAND noise (see noise.py), then
$P prepare.py          # fixed dev/test sets -> sets.json, 16 kHz WAVs + reference turns
$P noise.py            # noisy copies: noise10, noise5, noise0, babble5, hall

# 3. models for candidate systems: sherpa-onnx speech-enhancement-models (gtcrn_simple, dpdfnet*) and
#    speaker-segmentation-models (sherpa-onnx-pyannote-segmentation-3-0) into $BENCH_DATA/models/

# 4. run systems
$P run.py --seg APP --cond clean,noise5,babble5,hall          # exactly what the app ships
$P run.py --seg B0 --grid cluster=0.35,0.4 --grid split2=0.6  # tune settings (cartesian grid)
$P run.py --set test --seg APP --cond clean,hall              # confirm on the held-out set
$P enrol_eval.py --cond clean,hall --grid cluster=0.35,split2=0.6,snr_cut=14   # registered-voice naming
```

Systems (`systems.py`): front-ends `A0` none, `A1` GTCRN, `A2*` DPDFNet, `A3` DeepFilterNet3, `A4` RNNoise,
`A5*` ClearerVoice; segmenters `B0` WhoSaid clustering (options: cluster, split2, splitk, snr_cut, ...),
`B1` + overlap detector, `B2` sherpa-onnx pyannote pipeline, `B3` pyannote community-1, `B4` DiariZen,
`B5` NVIDIA Sortformer, `APP` the app's own `voice.diarize`.

Systems that need PyTorch run in their own venvs and write hypotheses that `run.py` scores:
`df_frontend.py` (DeepFilterNet3, torch 2.3), `cv_frontend.py` (ClearerVoice), `run_sortformer.py` (NeMo),
`run_diarizen.py` (DiariZen + its pyannote fork, torch 2.1), `run_community1.py` (needs `HF_TOKEN`).
On a Mac, pass `--device mps` to use the GPU for accuracy runs; speed numbers for anything shippable are
measured on CPU because the app's server has no GPU.
