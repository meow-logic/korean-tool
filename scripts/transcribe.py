"""
transcribe.py — run Whisper on an audio file and produce sentence-level JSON.

Usage:
    python scripts/transcribe.py audio/lesson_01.m4a

Output:
    transcripts/lesson_01.json  — sentence-level structured data
    transcripts/lesson_01.txt   — plain text, one sentence per line
"""

import sys
import json
import re
from pathlib import Path

import whisper

# ─────────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────────

MODEL_NAME = "large-v3"
LANGUAGE = "ko"
INITIAL_PROMPT = "한국어 듣기 연습입니다. 두 사람의 대화입니다."

# Filter thresholds for catching Whisper hallucinations.
# Segments worse than these are dropped.
MIN_AVG_LOGPROB = -0.5      # closer to 0 = more confident; below -0.5 = suspect
MAX_NO_SPEECH_PROB = 0.3    # high values = likely silence/noise/hallucination

# Korean sentence-ending punctuation. We split sentences on these.
SENTENCE_END_PATTERN = re.compile(r'(?<=[.?!])\s+')

# ─────────────────────────────────────────────────────────────────────
# Main pipeline
# ─────────────────────────────────────────────────────────────────────

def transcribe_audio(audio_path: Path) -> dict:
    """Run Whisper on the audio file and return the raw result."""
    print(f"Loading Whisper {MODEL_NAME}...")
    model = whisper.load_model(MODEL_NAME)
    print(f"Transcribing {audio_path.name}...")
    result = model.transcribe(
        str(audio_path),
        language=LANGUAGE,
        word_timestamps=True,
        initial_prompt=INITIAL_PROMPT,
        verbose=False,
    )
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
