"""Microphone recording and local Whisper transcription."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class RecordingResult:
    """Metadata for a captured audio file."""

    path: Path
    duration_seconds: int
    sample_rate: int


class AudioTranscriber:
    """Record microphone audio and transcribe WAV files with Whisper."""

    def record_microphone(
        self,
        output_path: str | Path,
        duration_seconds: int = 30,
        sample_rate: int = 16000,
    ) -> RecordingResult:
        """Record microphone audio to WAV."""

        try:
            import sounddevice as sd  # type: ignore
            import soundfile as sf  # type: ignore
        except ImportError as exc:
            raise RuntimeError("sounddevice and soundfile are required for recording.") from exc

        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        duration_seconds = max(1, int(duration_seconds))
        audio = sd.rec(int(duration_seconds * sample_rate), samplerate=sample_rate, channels=1, dtype="float32")
        sd.wait()
        sf.write(str(target), audio, sample_rate)
        return RecordingResult(path=target, duration_seconds=duration_seconds, sample_rate=sample_rate)

    def transcribe(self, audio_path: str | Path, model_name: str = "base") -> str:
        """Transcribe an audio file with a local Whisper model."""

        path = Path(audio_path)
        if not path.exists():
            raise FileNotFoundError(f"Audio file not found: {path}")
        try:
            import whisper  # type: ignore
        except ImportError as exc:
            raise RuntimeError("openai-whisper is required for transcription.") from exc

        try:
            model = whisper.load_model(model_name)
            result = model.transcribe(str(path))
            return str(result.get("text", "")).strip()
        except Exception as exc:
            raise RuntimeError(f"Whisper transcription failed: {exc}") from exc
