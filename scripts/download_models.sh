#!/usr/bin/env bash
# Open-source speech models (about 1.5 GB to download) from the sherpa-onnx GitHub releases.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models && cd models
B=https://github.com/k2-fsa/sherpa-onnx/releases/download
for f in asr-models/sherpa-onnx-whisper-small tts-models/vits-piper-en_US-amy-medium \
         tts-models/vits-piper-en_US-ryan-medium tts-models/vits-piper-hi_IN-pratham-medium \
         tts-models/vits-piper-hi_IN-priyamvada-medium \
         asr-models/sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-int8-2025-11-12; do
  curl -L -f "$B/$f.tar.bz2" | tar -xj
done
