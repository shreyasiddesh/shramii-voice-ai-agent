"""Open-source speech: Piper voices for text to speech; Whisper (English) and
Meta Omnilingual ASR (Hindi) for speech to text."""
from functools import lru_cache

import numpy as np
import onnxruntime
import sherpa_onnx
import soundfile as sf

from app import config, telephony

MODELS = config.ROOT / "models"
VOICES = {("agent", "en"): "en_US-amy-medium", ("customer", "en"): "en_US-ryan-medium",
          ("agent", "hi"): "hi_IN-priyamvada-medium", ("customer", "hi"): "hi_IN-pratham-medium"}


def lang_of(text):
    return "hi" if any("\u0900" <= ch <= "\u097F" for ch in text) else "en"


@lru_cache
def _voice(name):
    d = MODELS / f"vits-piper-{name}"
    vits = sherpa_onnx.OfflineTtsVitsModelConfig(
        model=str(d / f"{name}.onnx"), tokens=str(d / "tokens.txt"), data_dir=str(d / "espeak-ng-data"))
    return sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(vits=vits, num_threads=2)))


def synthesize(text, who, path):
    audio = _voice(VOICES[(who, lang_of(text))]).generate(text, speed=1.0)
    sf.write(path, np.array(audio.samples, dtype="float32"), audio.sample_rate)
    return len(audio.samples) / audio.sample_rate


@lru_cache
def _whisper(language):
    d = MODELS / "sherpa-onnx-whisper-small"
    return sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=str(d / "small-encoder.int8.onnx"), decoder=str(d / "small-decoder.int8.onnx"),
        tokens=str(d / "small-tokens.txt"), language=language, task="transcribe", num_threads=2)


@lru_cache
def _hindi():
    """Meta Omnilingual ASR (CTC, one score per character) and the characters we allow."""
    d = MODELS / "sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-int8-2025-11-12"
    vocab = {}
    for line in (d / "tokens.txt").read_text(encoding="utf-8").splitlines():
        token, _, index = line.rpartition(" ")
        vocab[int(index)] = token or " "
    # index 0 is the CTC blank. Keep only Devanagari, digits and space.
    allowed = [0] + [i for i, t in vocab.items()
                     if i and len(t) == 1 and ("\u0900" <= t <= "\u097F" or t in " 0123456789\u2581")]
    session = onnxruntime.InferenceSession(str(d / "model.int8.onnx"), providers=["CPUExecutionProvider"])
    return session, vocab, np.array(sorted(set(allowed)))


def _transcribe_hindi(samples, rate):
    session, vocab, allowed = _hindi()
    pad = np.zeros(int(rate * 0.6), dtype="float32")    # short clips need context
    samples = np.concatenate([pad, samples, pad])
    wave = np.interp(np.arange(0, len(samples), rate / 16000), np.arange(len(samples)), samples)
    wave = ((wave - wave.mean()) / np.sqrt(wave.var() + 1e-7)).astype("float32")
    scores = session.run(None, {session.get_inputs()[0].name: wave[None, :]})[0][0]
    best = allowed[scores[:, allowed].argmax(axis=1)]
    chars = [vocab[i] for prev, i in zip([0, *best[:-1]], best) if i and i != prev]
    return "".join(chars).replace("\u2581", " ").strip()


def transcribe(path, language=""):
    """language: 'en', 'hi' or '' to auto-detect. Clips must be under 30 seconds."""
    samples, rate = sf.read(path, dtype="float32", always_2d=True)
    samples = samples[:, 0]
    if language != "hi":
        recognizer = _whisper(language)
        stream = recognizer.create_stream()
        stream.accept_waveform(rate, samples)
        recognizer.decode_stream(stream)
        detected = getattr(stream.result, "lang", "")
        if language or not any(code in detected for code in ("hi", "ur")):
            return stream.result.text.strip()
    return _transcribe_hindi(samples, rate)


class VoicePhone(telephony.SimulatedPhone):
    """Speaks every line into a WAV file and understands the customer through Whisper.

    Customer audio comes from `recordings` (your own WAV files, in order) or, if none
    are left, is synthesized from the script so the demo runs without a microphone.
    """

    def __init__(self, scripts, out_dir, recordings=(), **kwargs):
        super().__init__(scripts, **kwargs)
        self.out = out_dir
        self.out.mkdir(parents=True, exist_ok=True)
        self.recordings = list(recordings)
        self.clips = []        # (speaker, text shown, wav path, seconds)

    def _clip(self, who, text):
        path = self.out / f"{len(self.clips):03d}_{who}.wav"
        self.clips.append((who, text, path, synthesize(text, who, path)))
        return path

    def say(self, cid, text):
        super().say(cid, text)
        self._clip("agent", text)

    def listen(self, cid):
        if self.recordings:
            path = self.recordings.pop(0)
            heard = transcribe(path)
            self.clips.append(("customer", heard, path, sf.info(path).duration))
        else:
            replies = self.scripts.get(cid, {}).get("replies") or []
            if not replies:
                return super().listen(cid)
            spoken = replies.pop(0)
            path = self._clip("customer", spoken)
            heard = transcribe(path, lang_of(spoken))
            who, _, p, seconds = self.clips[-1]
            self.clips[-1] = (who, heard, p, seconds)
        self._log(cid, "customer", heard or "(silence)")
        return heard
