"""Italian Natural Text-to-Speech & Word-Level Sync Engine (Modulo 5).

Primary Engine:
- Microsoft `edge-tts` free neural voices (`it-IT-ElsaNeural`, `it-IT-DiegoNeural`)
  capturing exact word/sentence timing events.

Automatic Offline / Sandbox Resilient Fallback:
- macOS native Italian voice (`/usr/bin/say -v Alice`) converted via bundled `imageio-ffmpeg`
  into standard 44.1kHz `.mp3`/`.wav` with exact audio-duration word timing alignment.
- Pure-Python WAV synthesizer last-resort fallback so tests never break on headless Linux CI.
"""

import logging
import math
import re
import struct
import subprocess
import wave
from pathlib import Path
from typing import List, Optional, Tuple
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class WordTiming(BaseModel):
    word: str
    start_sec: float
    end_sec: float


class SynthesizedAudioTrack(BaseModel):
    audio_path: str
    srt_path: str
    duration_sec: float
    engine_used: str
    word_timings: List[WordTiming]


def get_ffmpeg_binary() -> str:
    """Resolve bundled static ffmpeg binary from imageio-ffmpeg."""
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def probe_audio_duration(audio_path: Path) -> Optional[float]:
    """Measure exact audio file duration in seconds using bundled ffmpeg (None if invalid/empty)."""
    if not audio_path.exists() or audio_path.stat().st_size < 1200:
        return None
    ffmpeg_exe = get_ffmpeg_binary()
    proc = subprocess.run(
        [ffmpeg_exe, "-i", str(audio_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+[\.,]\d+)", proc.stderr)
    if match:
        hrs = int(match.group(1))
        mins = int(match.group(2))
        secs = float(match.group(3).replace(",", "."))
        dur = round(hrs * 3600 + mins * 60 + secs, 3)
        return dur if dur >= 0.4 else None
    return None


def format_srt_timestamp(seconds: float) -> str:
    """Convert float seconds into SRT timestamp `HH:MM:SS,mmm`."""
    ms_total = max(0, int(round(seconds * 1000)))
    hrs = ms_total // 3_600_000
    ms_total %= 3_600_000
    mins = ms_total // 60_000
    ms_total %= 60_000
    secs = ms_total // 1000
    ms = ms_total % 1000
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


class ItalianTTSEngine:
    """Generates natural Italian voiceover audio + word-synced timestamps and SRT.

    Zero-cost priority chain:
    1. Native Gemini Neural TTS (`gemini-3.8-flash-tts`, Free Tier 10 RPD)
    2. Microsoft `edge-tts` free neural Italian voices (`it-IT-ElsaNeural` / `it-IT-DiegoNeural`)
    3. macOS native Italian voice (`say -v Alice`)
    4. Pure-Python WAV fallback (sandbox/CI only)
    """

    VOICE_MAP = {
        "FEMALE": "it-IT-ElsaNeural",
        "MALE": "it-IT-DiegoNeural",
    }
    GEMINI_VOICE_MAP = {
        "FEMALE": "Aoede",
        "MALE": "Charon",
    }

    async def synthesize_scene_voiceover(
        self,
        text: str,
        output_audio_path: Path,
        voice_gender: str = "FEMALE",
        rate: str = "+6%",
        prefer_gemini_tts: bool = True,
    ) -> SynthesizedAudioTrack:
        """Synthesize a single scene's spoken line and return exact duration & word timings."""
        output_audio_path = Path(output_audio_path)
        output_audio_path.parent.mkdir(parents=True, exist_ok=True)
        srt_path = output_audio_path.with_suffix(".srt")

        clean_text = (text or "").strip()
        if not clean_text:
            clean_text = "Scopri questo prodotto."

        # 1. Try Native Gemini Neural TTS (Free Tier `gemini-3.8-flash-tts`)
        if prefer_gemini_tts:
            gemini_result = self._try_gemini_tts(
                text=clean_text,
                output_path=output_audio_path,
                voice_name=self.GEMINI_VOICE_MAP.get(voice_gender.upper(), "Aoede"),
            )
            if gemini_result is not None:
                audio_file, duration, timings = gemini_result
                self._write_srt_from_words(timings, srt_path)
                return SynthesizedAudioTrack(
                    audio_path=str(audio_file),
                    srt_path=str(srt_path),
                    duration_sec=duration,
                    engine_used="gemini-3.8-flash-tts",
                    word_timings=timings,
                )

        # 2. Try Microsoft Edge Neural TTS (it-IT-ElsaNeural / it-IT-DiegoNeural, 0€ unlimited)
        edge_result = await self._try_edge_tts(
            text=clean_text,
            output_path=output_audio_path,
            voice=self.VOICE_MAP.get(voice_gender.upper(), "it-IT-ElsaNeural"),
            rate=rate,
        )
        if edge_result is not None:
            audio_file, duration, timings = edge_result
            self._write_srt_from_words(timings, srt_path)
            return SynthesizedAudioTrack(
                audio_path=str(audio_file),
                srt_path=str(srt_path),
                duration_sec=duration,
                engine_used="edge-tts",
                word_timings=timings,
            )

        # 3. Fallback to macOS native Italian voice (`say -v Alice`) + ffmpeg AAC encoding
        mac_result = self._try_macos_say_italian(clean_text, output_audio_path)
        if mac_result is not None:
            audio_file, duration, timings = mac_result
            self._write_srt_from_words(timings, srt_path)
            return SynthesizedAudioTrack(
                audio_path=str(audio_file),
                srt_path=str(srt_path),
                duration_sec=duration,
                engine_used="macos-say-it-Alice",
                word_timings=timings,
            )

        # 4. Universal pure-Python WAV fallback
        wav_path = output_audio_path.with_suffix(".wav")
        est_dur = max(2.6, round(len(clean_text.split()) * 0.36, 2))
        self._generate_soft_ambient_wav(wav_path, est_dur)
        timings = self.align_words_to_duration(clean_text, est_dur)
        self._write_srt_from_words(timings, srt_path)
        return SynthesizedAudioTrack(
            audio_path=str(wav_path),
            srt_path=str(srt_path),
            duration_sec=est_dur,
            engine_used="synthetic-fallback",
            word_timings=timings,
        )

    def _try_gemini_tts(
        self,
        text: str,
        output_path: Path,
        voice_name: str,
    ) -> Optional[Tuple[Path, float, List[WordTiming]]]:
        """Try free-tier native `gemini-3.8-flash-tts` and convert 24kHz PCM to 44.1kHz AAC."""
        try:
            from backend.config import settings
            from backend.core.gemini_client import gemini_client

            if not settings.GEMINI_API_KEY:
                return None

            pcm_bytes = gemini_client.generate_speech_pcm(
                text=text,
                voice_name=voice_name,
                model=settings.MODEL_TTS,
            )
            if not pcm_bytes or len(pcm_bytes) < 2400:
                return None

            tmp_wav = output_path.with_suffix(".gemini_raw.wav")
            if pcm_bytes[:4] == b"RIFF":
                tmp_wav.write_bytes(pcm_bytes)
            else:
                with wave.open(str(tmp_wav), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(24000)
                    wf.writeframes(pcm_bytes)

            m4a_path = output_path.with_suffix(".m4a")
            ffmpeg_exe = get_ffmpeg_binary()
            conv = subprocess.run(
                [
                    ffmpeg_exe, "-y",
                    "-i", str(tmp_wav),
                    "-ar", "44100",
                    "-ac", "2",
                    "-c:a", "aac",
                    "-b:a", "160k",
                    str(m4a_path),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=20,
            )
            tmp_wav.unlink(missing_ok=True)
            if conv.returncode != 0 or not m4a_path.exists():
                m4a_path.unlink(missing_ok=True)
                return None

            duration = probe_audio_duration(m4a_path)
            if duration is None:
                m4a_path.unlink(missing_ok=True)
                return None
            timings = self.align_words_to_duration(text, duration)
            return m4a_path, duration, timings
        except Exception as e:
            logger.info(f"Gemini TTS skip (quota/rete), passo a edge-tts ({e})")
            return None

    async def _try_edge_tts(
        self,
        text: str,
        output_path: Path,
        voice: str,
        rate: str
    ) -> Optional[Tuple[Path, float, List[WordTiming]]]:
        try:
            import edge_tts

            communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
            word_events: List[WordTiming] = []
            audio_chunks = bytearray()

            async for chunk in communicate.stream():
                ctype = chunk.get("type")
                if ctype == "audio":
                    audio_chunks.extend(chunk["data"])
                elif ctype == "WordBoundary":
                    offset_s = chunk["offset"] / 10_000_000.0
                    dur_s = max(chunk["duration"] / 10_000_000.0, 0.08)
                    word_events.append(
                        WordTiming(
                            word=chunk["text"],
                            start_sec=round(offset_s, 3),
                            end_sec=round(offset_s + dur_s, 3),
                        )
                    )

            if len(audio_chunks) < 256:
                return None

            mp3_path = output_path.with_suffix(".mp3")
            mp3_path.write_bytes(bytes(audio_chunks))
            duration = probe_audio_duration(mp3_path)
            if duration is None:
                mp3_path.unlink(missing_ok=True)
                return None
            if not word_events:
                word_events = self.align_words_to_duration(text, duration)
            return mp3_path, duration, word_events
        except Exception as e:
            logger.info(f"edge-tts non raggiungibile, uso voce italiana locale ({e})")
            return None

    def _try_macos_say_italian(
        self,
        text: str,
        output_path: Path
    ) -> Optional[Tuple[Path, float, List[WordTiming]]]:
        """Generate real spoken Italian voiceover offline via macOS `say -v Alice`."""
        say_bin = Path("/usr/bin/say")
        if not say_bin.exists():
            return None

        tmp_aiff = output_path.with_suffix(".aiff")
        mp3_path = output_path.with_suffix(".mp3")
        try:
            res = subprocess.run(
                [str(say_bin), "-v", "Alice", "-r", "192", "-o", str(tmp_aiff), text],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=20,
            )
            # In sandboxed environments without Mach audio server access, `say` writes a tiny 0-sec header
            if res.returncode != 0 or not tmp_aiff.exists() or tmp_aiff.stat().st_size < 4096:
                tmp_aiff.unlink(missing_ok=True)
                return None

            ffmpeg_exe = get_ffmpeg_binary()
            conv = subprocess.run(
                [
                    ffmpeg_exe, "-y",
                    "-i", str(tmp_aiff),
                    "-ar", "44100",
                    "-ac", "2",
                    "-c:a", "aac",
                    "-b:a", "160k",
                    str(output_path.with_suffix(".m4a")),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=20,
            )
            tmp_aiff.unlink(missing_ok=True)
            m4a_path = output_path.with_suffix(".m4a")
            if conv.returncode != 0 or not m4a_path.exists():
                m4a_path.unlink(missing_ok=True)
                return None

            duration = probe_audio_duration(m4a_path)
            if duration is None:
                m4a_path.unlink(missing_ok=True)
                return None
            timings = self.align_words_to_duration(text, duration)
            return m4a_path, duration, timings
        except Exception as e:
            tmp_aiff.unlink(missing_ok=True)
            mp3_path.unlink(missing_ok=True)
            logger.warning(f"macOS say fallback fallito: {e}")
            return None

    @staticmethod
    def align_words_to_duration(
        text: str,
        total_duration_sec: float,
        start_offset_sec: float = 0.0
    ) -> List[WordTiming]:
        """Distribute words across `total_duration_sec` weighted by syllable/character length & pauses."""
        words = [w for w in text.strip().split() if w]
        if not words:
            return []

        usable_dur = max(total_duration_sec - 0.12, 0.5)
        weights: List[float] = []
        for w in words:
            base = max(len(re.sub(r"[^\w]", "", w)), 2)
            pause_bonus = 2.2 if w.endswith((",", ";", ":")) else (3.2 if w.endswith((".", "!", "?")) else 0.0)
            weights.append(base + pause_bonus)

        total_w = sum(weights) or 1.0
        cursor = start_offset_sec + 0.04
        timings: List[WordTiming] = []
        for w, weight in zip(words, weights):
            span = usable_dur * (weight / total_w)
            timings.append(
                WordTiming(
                    word=w,
                    start_sec=round(cursor, 3),
                    end_sec=round(cursor + span, 3),
                )
            )
            cursor += span
        return timings

    @staticmethod
    def _write_srt_from_words(
        words: List[WordTiming],
        srt_path: Path,
        words_per_cue: int = 4
    ) -> None:
        """Export grouped TikTok-paced SRT subtitle cues (3-4 words per chunk)."""
        lines: List[str] = []
        cue_idx = 1
        for i in range(0, len(words), words_per_cue):
            chunk = words[i : i + words_per_cue]
            if not chunk:
                continue
            start_ts = format_srt_timestamp(chunk[0].start_sec)
            end_ts = format_srt_timestamp(chunk[-1].end_sec)
            text_line = " ".join(w.word for w in chunk)
            lines.append(f"{cue_idx}\n{start_ts} --> {end_ts}\n{text_line}\n")
            cue_idx += 1
        srt_path.write_text("\n".join(lines), encoding="utf-8")

    @staticmethod
    def _generate_soft_ambient_wav(wav_path: Path, duration_sec: float, sample_rate: int = 22050) -> None:
        n_samples = int(duration_sec * sample_rate)
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            buf = bytearray()
            for i in range(n_samples):
                t = i / sample_rate
                val = int(400 * math.sin(2 * math.pi * 220.0 * t) * math.exp(-t * 0.5))
                buf.extend(struct.pack("<h", val))
            wf.writeframes(bytes(buf))


tts_engine = ItalianTTSEngine()
