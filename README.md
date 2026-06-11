# Korean Learning Tool for CJK Speakers

Personal tool for transcribing Korean audio (e.g. Duolingo lessons) and
generating Japanese-mediated grammar breakdowns, plus corresponding Chinese characters (if any), and a local web UI for study.

## Setup (one time)

```bash
cd ~/korean-tool
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Open .env in any editor and paste in your actual ANTHROPIC_API_KEY
```

## Adding a new lesson

Activate the venv once per terminal session, then do all four steps from there:

```bash
cd ~/korean-tool
source venv/bin/activate
```

**1. Drop the audio file into `audio/`.**

The filename (without extension) becomes the lesson ID. Use underscores, not spaces.
Supported extensions: `.m4a`, `.mp3`, `.mov`, `.mp4`, `.wav`.

```
audio/lesson_02.m4a       → lesson ID is "lesson_02"
audio/061126_ending.m4a → lesson ID is "061126_ending"
```

**2. Transcribe** (a few minutes on CPU):

```bash
python scripts/transcribe.py audio/lesson_02.m4a
```

Produces `transcripts/lesson_02.json` and `transcripts/lesson_02.txt`.

**3. Generate breakdowns** (~30 seconds, ~$0.10 per lesson):

```bash
python scripts/breakdown.py transcripts/lesson_02.json
```

Writes one `.md` per sentence plus a combined file into `breakdowns/`.

**4. View in the UI.**

If the server is already running, just open the new URL — no restart needed,
the server picks up new files automatically:

```
http://localhost:8000/?lesson=lesson_02
```

If the server isn't running:

```bash
uvicorn server.app:app --reload
```

## Tips

- **Re-running breakdowns after a prompt edit.** Edit `scripts/prompt.txt`, then
  re-run `breakdown.py` on the existing transcript JSON. No need to re-transcribe.
- **All past lessons stay accessible** at `/?lesson=<name>` as long as their
  audio file and transcript JSON are still on disk.
- **Server keeps running across sessions.** You can leave `uvicorn` running in one
  terminal tab and do transcribe/breakdown commands in another.

## Using the UI

- Click a sentence on the left to load its breakdown and jump audio to that point.
- Press play on the audio, the currently-spoken sentence highlights and scrolls into view in the left list.
- The breakdown panel only changes when you explicitly click a sentence
  (so reading isn't yanked by playback).

## TODO / Ideas for v2

Things to add when actual usage reveals they're worth the effort.

**Quality of life**

- [ ] One-command processing script (`scripts/process.sh lesson_02`) that runs
      transcribe + breakdown in sequence, so you don't type two commands per lesson.
- [ ] Keyboard shortcuts in the UI: Space (play/pause), J/K (prev/next sentence),
      R (replay current sentence).
- [ ] Vendor `marked.min.js` locally so the UI works fully offline.

**Prompt refinements** (edit `scripts/prompt.txt`, no code changes needed)

- [ ] "Do NOT self-correct mid-output. If uncertain, give the most likely
      explanation once and add a brief uncertainty note at the end."
- [ ] Flag idiomatic / fixed phrases (e.g. `오신 것을 환영합니다`) as `【慣用表現】`
      with a chunk meaning, before any decomposition.
- [ ] Compression rule: for very simple sentences (≤5 words, only beginner-staple
      grammar like 저는/는/예요), produce a compressed breakdown — translations only,
      one notable point if any. Skip full word table and politeness register.
- [ ] List helper-verb compounds (알아두다 = 知っておく) as one row, not two.

**Features**

- [ ] Mark sentences as "mastered" — they collapse or fade in the sentence list so you can focus on what you still need to study.
- [ ] Anki / flashcard export of selected vocab and sentences (via `genanki`).
- [ ] Word-level audio replay — click a word in the breakdown, hear just that word
      (the JSON already has word-level timestamps, just needs UI wiring).
- [ ] Tappable Hanja for Sino-Korean vocab — click 始作 to see the Chinese definition
      and other words sharing the character.
- [ ] Library / lesson picker view at `/` so you don't have to remember lesson IDs.
- [ ] Speaker diarization (WhisperX) for two-person dialogues, so the transcript
      shows "A: ... / B: ..." instead of one block.

**Architecture** 

- [ ] **Auto-process pipeline** — watcher (watchdog) or `scripts/process_pending.sh` that runs transcribe+breakdown for any audio file lacking a transcript
- [ ] **Migrate structured data to SQLite** (pet-project learning goal):
  - Schema: `lessons`, `sentences`, later `vocab`, `review_log`
  - Files (audio, breakdown.md) stay on disk; DB stores metadata + paths
  - Enables the mastery tracking, Anki export, and cross-lesson search features below.

**Maybe / open question**

- [ ] Switch ASR from Whisper to Naver CLOVA Speech for Korean-specific accuracy
      improvements. Worth A/B testing on real Duolingo audio.
- [ ] Per-user grammar tracking — model remembers which grammar points have been
      explained already and skips them in future breakdowns. Reduces repetition.

## Layout

```
~/korean-tool/
├── audio/              raw recordings (.m4a, .mp3, .mov, .mp4, .wav)
├── transcripts/        Whisper output (.json + .txt) per lesson
├── breakdowns/         per-sentence grammar markdown + combined .md
├── scripts/
│   ├── transcribe.py   Whisper wrapper, splits to sentences
│   ├── breakdown.py    calls Claude API per sentence
│   └── prompt.txt      grammar breakdown prompt (edit to taste)
└── server/
    ├── app.py          FastAPI backend
    └── static/         frontend (HTML/CSS/JS)
```