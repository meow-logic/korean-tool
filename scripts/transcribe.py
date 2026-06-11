"""
transcribe.py — run Whisper on an audio file and produce sentence-level JSON.

Usage:
    python scripts/transcribe.py audio/lesson_01.m4a

Output:
    transcripts/lesson_01.json  — sentence-level structured data
    transcripts/lesson_01.txt   — plain text, one sentence per line
"""

import sys
import os
import json
import re
import subprocess
import tempfile
from pathlib import Path

import whisper

# ─────────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────────

MODEL_NAME = "large-v3"
LANGUAGE = "ko"

# Generic prompt — strong enough to nudge Whisper toward Korean tokenization,
# weak enough that it won't hallucinate the prompt back when audio is challenging.
# Avoid topic-specific prompts here (e.g. "두 사람의 대화") — they bias the model
# toward expecting that format and cause hallucination on non-matching audio.
INITIAL_PROMPT = "한국어 음성입니다."

# Filter thresholds for catching Whisper hallucinations.
MIN_AVG_LOGPROB = -0.5      # closer to 0 = more confident; below -0.5 = suspect
MAX_NO_SPEECH_PROB = 0.3    # high values = likely silence/noise/hallucination

# Korean sentence-ending punctuation. We split sentences on these.
SENTENCE_END_PATTERN = re.compile(r'(?<=[.?!])\s+')

# ─────────────────────────────────────────────────────────────────────
# Audio preprocessing
# ─────────────────────────────────────────────────────────────────────

def get_duration(audio_path: Path) -> float:
    """Return the duration of an audio file in seconds, via ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(result.stdout.strip())
    except (subprocess.CalledProcessError, ValueError):
        return 0.0


def trim_leading_silence(audio_path: Path) -> Path:
    """
    Use ffmpeg to trim leading silence to a temp file.

    Why this exists: Whisper's internal voice-activity detection (VAD) tends to
    miss short opening utterances that come right after a stretch of silence.
    Feeding it audio that "starts hot" (no leading silence) makes the VAD land
    directly on real speech instead of waking up too late and dropping content.
    """
    tmp_fd, tmp_name = tempfile.mkstemp(suffix=audio_path.suffix)
    os.close(tmp_fd)  # close the file descriptor; ffmpeg will write to the path
    tmp_path = Path(tmp_name)

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(audio_path),
        "-af", "silenceremove=start_periods=1:start_duration=0.2:start_threshold=-40dB",
        str(tmp_path),
    ]
    subprocess.run(cmd, check=True)
    return tmp_path


def shift_timestamps(result: dict, offset: float) -> None:
    """
    Add `offset` seconds to every timestamp in the Whisper result.

    Used to undo the time shift introduced by trimming leading silence: after
    trimming, Whisper's timestamps are relative to the trimmed file, but the
    UI plays the ORIGINAL file. Adding back the trimmed amount re-aligns
    transcript timestamps with original audio.
    """
    if offset <= 0:
        return
    for seg in result.get("segments", []):
        seg["start"] += offset
        seg["end"] += offset
        for word in seg.get("words", []):
            word["start"] += offset
            word["end"] += offset

# ─────────────────────────────────────────────────────────────────────
# Main pipeline
# ─────────────────────────────────────────────────────────────────────

def transcribe_audio(audio_path: Path) -> dict:
    """Run Whisper on the audio file and return the result with timestamps
    aligned to the original (un-trimmed) audio."""
    print(f"Loading Whisper {MODEL_NAME}...")
    model = whisper.load_model(MODEL_NAME)

    print("Trimming leading silence...")
    orig_duration = get_duration(audio_path)
    trimmed = trim_leading_silence(audio_path)
    trimmed_duration = get_duration(trimmed)
    offset = max(0.0, orig_duration - trimmed_duration)

    if offset > 0:
        print(f"  Trimmed {offset:.2f}s of leading silence; "
              f"will shift timestamps to align with original audio.")

    try:
        print(f"Transcribing {audio_path.name}...")
        result = model.transcribe(
            str(trimmed),
            language=LANGUAGE,
            word_timestamps=True,
            initial_prompt=INITIAL_PROMPT,
            condition_on_previous_text=False,  # each chunk independent; prevents error cascade
            verbose=False,
        )
    finally:
        trimmed.unlink(missing_ok=True)

    # Re-align timestamps with original audio so the UI's audio player stays in sync.
    shift_timestamps(result, offset)

    return result


def filter_hallucinations(segments: list) -> list:
    """Drop segments that look like Whisper hallucinations."""
    cleaned = []
    for seg in segments:
        if seg.get("avg_logprob", 0) < MIN_AVG_LOGPROB:
            print(f"  Dropping segment (low confidence): {seg['text'][:40]}...")
            continue
        if seg.get("no_speech_prob", 0) > MAX_NO_SPEECH_PROB:
            print(f"  Dropping segment (likely silence): {seg['text'][:40]}...")
            continue
        cleaned.append(seg)
    return cleaned


def split_into_sentences(segments: list) -> list:
    """
    Split Whisper segments into individual sentences with per-sentence timestamps.

    Whisper groups multiple sentences into one segment. We split on sentence-ending
    punctuation (.?!) and recover per-sentence timestamps by walking the word-level
    timing data.

    Returns a list of dicts: {sentence_id, text, start, end, words}
    """
    sentences = []
    sentence_id = 0

    for seg in segments:
        seg_text = seg["text"].strip()
        seg_words = seg.get("words", [])

        # Split the segment's text on sentence endings.
        sentence_texts = [s.strip() for s in SENTENCE_END_PATTERN.split(seg_text) if s.strip()]

        # If only one sentence in this segment, take it directly.
        if len(sentence_texts) == 1:
            sentences.append({
                "sentence_id": sentence_id,
                "text": seg_text,
                "start": seg["start"],
                "end": seg["end"],
                "words": seg_words,
            })
            sentence_id += 1
            continue

        # Multiple sentences in this segment. Walk the words list and
        # group words into sentences based on which sentence they belong to.
        word_idx = 0
        for sent_text in sentence_texts:
            # Strip the trailing punctuation for matching against word strings.
            sent_words_target = sent_text.rstrip('.?!').strip().split()
            target_word_count = len(sent_words_target)

            if word_idx >= len(seg_words):
                # No more words — fall back to segment-level timing.
                sentences.append({
                    "sentence_id": sentence_id,
                    "text": sent_text,
                    "start": seg["start"],
                    "end": seg["end"],
                    "words": [],
                })
                sentence_id += 1
                continue

            sent_words_chunk = seg_words[word_idx : word_idx + target_word_count]
            if sent_words_chunk:
                start = sent_words_chunk[0]["start"]
                end = sent_words_chunk[-1]["end"]
            else:
                start = seg["start"]
                end = seg["end"]

            sentences.append({
                "sentence_id": sentence_id,
                "text": sent_text,
                "start": start,
                "end": end,
                "words": sent_words_chunk,
            })
            sentence_id += 1
            word_idx += target_word_count

    return sentences


def write_outputs(sentences: list, audio_path: Path, transcripts_dir: Path):
    """Write both JSON (structured) and TXT (plain) outputs."""
    transcripts_dir.mkdir(parents=True, exist_ok=True)
    stem = audio_path.stem

    json_path = transcripts_dir / f"{stem}.json"
    txt_path = transcripts_dir / f"{stem}.txt"

    payload = {
        "audio_file": audio_path.name,
        "sentence_count": len(sentences),
        "sentences": sentences,
    }

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    with txt_path.open("w", encoding="utf-8") as f:
        for s in sentences:
            ts = f"[{s['start']:6.2f} → {s['end']:6.2f}]"
            f.write(f"{ts}  {s['text']}\n")

    print(f"\nWrote {json_path}")
    print(f"Wrote {txt_path}")
    print(f"Total sentences: {len(sentences)}")


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/transcribe.py <audio-file>")
        sys.exit(1)

    audio_path = Path(sys.argv[1])
    if not audio_path.exists():
        print(f"File not found: {audio_path}")
        sys.exit(1)

    project_root = Path(__file__).parent.parent
    transcripts_dir = project_root / "transcripts"

    result = transcribe_audio(audio_path)
    segments = result.get("segments", [])
    print(f"Whisper returned {len(segments)} segments")

    segments = filter_hallucinations(segments)
    print(f"After filtering: {len(segments)} segments")

    sentences = split_into_sentences(segments)
    write_outputs(sentences, audio_path, transcripts_dir)


if __name__ == "__main__":
    main()