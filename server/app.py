"""
app.py — FastAPI backend for the Korean study UI.

Run with:
    cd ~/korean-tool
    source venv/bin/activate
    uvicorn server.app:app --reload

Then open http://localhost:8000/?lesson=test
"""

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

PROJECT_ROOT = Path(__file__).parent.parent
TRANSCRIPTS_DIR = PROJECT_ROOT / "transcripts"
BREAKDOWNS_DIR = PROJECT_ROOT / "breakdowns"
AUDIO_DIR = PROJECT_ROOT / "audio"
STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI()


@app.get("/api/lessons")
def list_lessons():
    """List all lessons that have a transcript file."""
    lessons = []
    if TRANSCRIPTS_DIR.exists():
        for json_file in sorted(TRANSCRIPTS_DIR.glob("*.json")):
            lessons.append(json_file.stem)
    return {"lessons": lessons}


@app.get("/api/lesson/{lesson_id}")
def get_lesson(lesson_id: str):
    """Return the transcript + all sentence breakdowns for one lesson."""
    transcript_path = TRANSCRIPTS_DIR / f"{lesson_id}.json"
    if not transcript_path.exists():
        raise HTTPException(status_code=404, detail=f"No transcript for '{lesson_id}'")

    with transcript_path.open(encoding="utf-8") as f:
        transcript = json.load(f)

    # Attach breakdown markdown for each sentence.
    for i, sentence in enumerate(transcript["sentences"], start=1):
        breakdown_path = BREAKDOWNS_DIR / f"{lesson_id}_sentence_{i:02d}.md"
        if breakdown_path.exists():
            sentence["breakdown"] = breakdown_path.read_text(encoding="utf-8")
        else:
            sentence["breakdown"] = ""

    return JSONResponse(transcript)


@app.get("/audio/{lesson_id}")
def get_audio(lesson_id: str):
    """Serve the audio file for a lesson. Supports range requests for seeking."""
    # Try common audio extensions in order of preference.
    for ext in (".m4a", ".mp3", ".mp4", ".mov", ".wav"):
        audio_path = AUDIO_DIR / f"{lesson_id}{ext}"
        if audio_path.exists():
            return FileResponse(
                audio_path,
                media_type=f"audio/{ext.lstrip('.')}",
                filename=audio_path.name,
            )
    raise HTTPException(status_code=404, detail=f"No audio for '{lesson_id}'")


# Mount static files. The "/" route is served from index.html within static/.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
