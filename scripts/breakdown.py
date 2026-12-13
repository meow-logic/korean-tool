"""
breakdown.py — generate Japanese-mediated grammar breakdowns for each sentence.

Reads transcripts/<lesson>.json, calls Claude API per sentence using the
v3 system prompt, writes one markdown file per sentence plus a combined file.

Usage:
    python scripts/breakdown.py transcripts/lesson_01.json
"""

import sys
import json
import os
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

# ─────────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────────

MODEL = "claude-sonnet-5-5"   # mid-tier, good enough for breakdown task
MAX_TOKENS = 2000              # breakdowns are typically 800-1500 tokens

# ─────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────

def load_prompt(prompt_path: Path) -> str:
    """Load the v3 system prompt from disk."""
    return prompt_path.read_text(encoding="utf-8")


def load_transcript(transcript_path: Path) -> dict:
    """Load the sentence-level transcript JSON."""
    with transcript_path.open(encoding="utf-8") as f:
        return json.load(f)


def format_timestamp(seconds: float) -> str:
    """Convert seconds to MM:SS.s format."""
    minutes = int(seconds // 60)
    remaining = seconds - minutes * 60
    return f"{minutes:02d}:{remaining:05.2f}"


def build_sentence_header(sentence: dict, audio_file: str) -> str:
    """Build a markdown header with audio timestamp metadata."""
    start = format_timestamp(sentence["start"])
    end = format_timestamp(sentence["end"])
    return (
        f"<!-- audio: {audio_file} [{start} → {end}] -->\n"
        f"**Audio:** `{audio_file}` `[{start} → {end}]`  \n"
        f"**Sentence #{sentence['sentence_id'] + 1}**\n\n"
        f"---\n\n"
    )


def call_claude(client: Anthropic, system_prompt: str, sentence_text: str) -> str:
    """Send one sentence to Claude and return the markdown breakdown."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        thinking={"type": "between_tools"},  # structured task doesn't need reasoning tokens
        messages=[
            {"role": "user", "content": sentence_text}
        ],
    )
    # Response content is a list of blocks. Grab text from any text blocks;
    # defensive against future block types (thinking, tool use, etc).
    text_parts = [block.text for block in response.content if hasattr(block, "text")]
    return "".join(text_parts)


# ─────────────────────────────────────────────────────────────────────
# Main pipeline
# ─────────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/breakdown.py <transcript-json>")
        sys.exit(1)

    transcript_path = Path(sys.argv[1])
    if not transcript_path.exists():
        print(f"File not found: {transcript_path}")
        sys.exit(1)

    # Load API key from .env file (which lives in project root).
    project_root = Path(__file__).parent.parent
    load_dotenv(project_root / ".env")

    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY not found in .env file.")
        sys.exit(1)

    # Set up paths.
    prompt_path = project_root / "scripts" / "prompt.txt"
    breakdowns_dir = project_root / "breakdowns"
    breakdowns_dir.mkdir(parents=True, exist_ok=True)

    # Load prompt + transcript.
    system_prompt = load_prompt(prompt_path)
    transcript = load_transcript(transcript_path)
    sentences = transcript["sentences"]
    audio_file = transcript["audio_file"]
    lesson_stem = transcript_path.stem  # e.g. "lesson_01"

    print(f"Generating breakdowns for {len(sentences)} sentences...")

    client = Anthropic()  # picks up ANTHROPIC_API_KEY from env

    combined_chunks = [f"# Breakdown: {lesson_stem}\n\n*Source: {audio_file}*\n\n"]

    for i, sentence in enumerate(sentences, start=1):
        sentence_text = sentence["text"]
        print(f"[{i}/{len(sentences)}] {sentence_text[:50]}...")

        try:
            breakdown = call_claude(client, system_prompt, sentence_text)
        except Exception as e:
            print(f"  Error: {e}")
            continue

        # Write individual file.
        header = build_sentence_header(sentence, audio_file)
        sentence_md = header + breakdown + "\n"

        individual_path = breakdowns_dir / f"{lesson_stem}_sentence_{i:02d}.md"
        individual_path.write_text(sentence_md, encoding="utf-8")

        # Append to combined chunks.
        combined_chunks.append(f"\n\n## Sentence #{i}\n\n")
        combined_chunks.append(sentence_md)

    # Write combined file.
    combined_path = breakdowns_dir / f"{lesson_stem}_full.md"
    combined_path.write_text("".join(combined_chunks), encoding="utf-8")

    print(f"\nWrote {len(sentences)} individual breakdowns to {breakdowns_dir}")
    print(f"Combined file: {combined_path}")


if __name__ == "__main__":
    main()