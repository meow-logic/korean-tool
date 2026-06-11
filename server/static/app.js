// ─────────────────────────────────────────────────────────────────────
// Korean study tool — frontend logic
// ─────────────────────────────────────────────────────────────────────

const audioEl = document.getElementById('audio');
const listEl = document.getElementById('sentence-list');
const panelEl = document.getElementById('breakdown-panel');
const titleEl = document.getElementById('lesson-title');

// State
let sentences = [];               // [{sentence_id, text, start, end, breakdown}]
let currentPlayingId = null;      // sentence currently highlighted from audio
let currentActiveId = null;       // sentence whose breakdown is shown

// ─── Bootstrap ─────────────────────────────────────────────────────────

function getLessonIdFromUrl() {
  const params = new URLSearchParams(window.location.search);
  return params.get('lesson') || 'test';
}

async function loadLesson(lessonId) {
  titleEl.textContent = lessonId;

  // Load audio
  audioEl.src = `/audio/${lessonId}`;

  // Load transcript + breakdowns
  let data;
  try {
    const res = await fetch(`/api/lesson/${lessonId}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    data = await res.json();
  } catch (err) {
    listEl.innerHTML = `<div class="empty-state">Failed to load lesson "${lessonId}": ${err.message}</div>`;
    return;
  }

  sentences = data.sentences || [];
  renderSentenceList();

  // Auto-load first sentence's breakdown if any
  if (sentences.length > 0) {
    showBreakdown(sentences[0].sentence_id);
  }
}

// ─── Sentence list ─────────────────────────────────────────────────────

function renderSentenceList() {
  if (sentences.length === 0) {
    listEl.innerHTML = '<div class="empty-state">No sentences found.</div>';
    return;
  }

  listEl.innerHTML = '';
  sentences.forEach((s, i) => {
    const item = document.createElement('div');
    item.className = 'sentence-item';
    item.dataset.sentenceId = String(s.sentence_id);

    item.innerHTML = `
      <div class="sentence-num">${String(i + 1).padStart(2, '0')}</div>
      <div class="sentence-body">
        <div class="sentence-text"></div>
        <div class="sentence-timestamp"></div>
      </div>
    `;

    // Use textContent to avoid HTML injection from the transcript
    item.querySelector('.sentence-text').textContent = s.text;
    item.querySelector('.sentence-timestamp').textContent =
      `${formatTime(s.start)} → ${formatTime(s.end)}`;

    item.addEventListener('click', () => {
      audioEl.currentTime = s.start;
      audioEl.play().catch(() => { /* user gesture not granted; ignore */ });
      showBreakdown(s.sentence_id);
    });

    listEl.appendChild(item);
  });
}

function formatTime(seconds) {
  const m = Math.floor(seconds / 60);
  const s = (seconds - m * 60).toFixed(1).padStart(4, '0');
  return `${String(m).padStart(2, '0')}:${s}`;
}

// ─── Breakdown panel ───────────────────────────────────────────────────

function showBreakdown(sentenceId) {
  const sentence = sentences.find(s => s.sentence_id === sentenceId);
  if (!sentence) return;

  currentActiveId = sentenceId;
  updateListClasses();

  const md = sentence.breakdown || '*No breakdown available for this sentence yet.*';
  const html = marked.parse(md, { gfm: true, breaks: false });

  panelEl.innerHTML = `<div class="breakdown-content">${html}</div>`;
  panelEl.scrollTop = 0;
}

function updateListClasses() {
  listEl.querySelectorAll('.sentence-item').forEach(el => {
    const id = parseInt(el.dataset.sentenceId, 10);
    el.classList.toggle('is-playing', id === currentPlayingId);
    el.classList.toggle('is-active', id === currentActiveId);
  });
}

// ─── Audio playback sync ───────────────────────────────────────────────

audioEl.addEventListener('timeupdate', () => {
  const t = audioEl.currentTime;
  const playing = sentences.find(s => t >= s.start && t <= s.end);
  const newId = playing ? playing.sentence_id : null;

  if (newId !== currentPlayingId) {
    currentPlayingId = newId;
    updateListClasses();
    // Auto-scroll the playing sentence into view (in the left panel only)
    if (newId !== null) {
      const el = listEl.querySelector(`[data-sentence-id="${newId}"]`);
      if (el) el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  }
});

audioEl.addEventListener('ended', () => {
  currentPlayingId = null;
  updateListClasses();
});

// ─── Go ────────────────────────────────────────────────────────────────

loadLesson(getLessonIdFromUrl());
