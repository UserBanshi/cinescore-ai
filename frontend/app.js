// CineScore Studio — Interactive Controller (v2)
const state = {
  activeTab: "setup",
  config: null,
  selectedProfileDraft: null,
  videos: [],
  selectedVideo: null,
  startSec: 0,
  endSec: 10,
  draggingHandle: null,
  currentJobId: null,
  currentJob: null,
  selectedTakeNum: null,
  eventSource: null,
  jobsCache: [],
  historyFilter: "all",
  historyQuery: "",
  logLines: [],
  chartMode: "interactive",
  abMode: "scored",
  resizeObs: null,
};

const $ = (id) => document.getElementById(id);
const HTML_ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (ch) => HTML_ENTITIES[ch]);

// ============================================================================
// Russian Domain Dictionaries (no raw snake_case strings exposed to users)
// ============================================================================

const TRAJECTORY_LABELS = {
  warming_relief_opening: "Смягчение и просветление",
  balanced_dramatic_arc: "Сбалансированная дуга",
  escalating_tension: "Нарастание напряжения",
  darkening_climax: "Сгущение к кульминации",
  cooling_tension: "Спад напряжения",
  steady_contemplative: "Ровный созерцательный тон",
  sharp_contrast: "Резкий визуальный контраст",
  release_resolution: "Разрядка к финалу",
};

const SHOT_LABELS = {
  extreme_wide: "Дальний план",
  wide: "Общий план",
  medium_wide: "Средне-общий",
  medium: "Средний план",
  medium_close: "Средне-крупный",
  close_up: "Крупный план",
  extreme_close_up: "Деталь",
  over_shoulder: "Через плечо",
  pov: "От первого лица",
  establishing: "Установочный кадр",
  two_shot: "Двойной кадр",
};

const HIT_LABELS = {
  micro_freeze: "Стоп-кадр",
  sudden_tension: "Резкое напряжение",
  emotional_swell: "Подъём",
  mood_break: "Слом настроения",
  release: "Спад",
  accent: "Акцент",
  swell: "Нарастание",
  cut: "Склейка",
  climax: "Кульминация",
  reveal: "Появление",
};

const RUBRIC_LABELS = {
  planned_sync: "Синхронизация и контраст",
  motif_present: "Мотив в партитуре",
  signal_integrity: "Качество сигнала",
  mood_alignment: "Совпадение настроения",
  narrative_arc_and_sync: "Драматургия и таймкоды",
  micro_freeze_and_kinetics: "Стоп-кадры и кинетика",
  acoustic_and_speech_space: "Воздух и паузы под речь",
  musicality_and_motif: "Музыкальность и мотив",
  production_and_mix: "Сведение FL Studio",
};

const PROFILE_META = {
  openrouter_pro: {
    label: "Сбалансированный Pro",
    description: "Независимые модели: Gemini Vision/Судья, DeepSeek Композитор, Qwen Код и Voxtral Аудио (~$0.02 за трек).",
  },
  openrouter_mistral: {
    label: "Mistral Stack",
    description: "Mistral Medium 3.5, Codestral, Voxtral Small 24B и Pixtral Large через OpenRouter.",
  },
  nvidia_nim: {
    label: "NVIDIA NIM Studio",
    description: "Прямое подключение к NVIDIA NIM (Nemotron 3 Ultra 550B + Super VL 120B + Nano Omni).",
  },
  openrouter_free: {
    label: "Бесплатный ($0.00)",
    description: "Анализ сцены и план партитуры на бесплатных моделях с локальным рендером и проверкой MIDI/WAV.",
  },
};

function pluralRu(n, one, few, many) {
  const abs = Math.abs(Math.trunc(Number(n) || 0)) % 100;
  const rem = abs % 10;
  if (abs >= 11 && abs <= 19) return many;
  if (rem === 1) return one;
  if (rem >= 2 && rem <= 4) return few;
  return many;
}

function humanizeToken(raw, dict) {
  if (!raw) return "—";
  const key = String(raw).trim().toLowerCase();
  if (dict && dict[key]) return dict[key];
  return String(raw).replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

function formatSec(sec) {
  const n = Number(sec);
  if (!Number.isFinite(n)) return "—";
  return `${n.toFixed(n % 1 === 0 ? 0 : 1)} с`;
}

function formatRange(start, end) {
  const s = Number(start ?? 0);
  const e = Number(end ?? 0);
  if (!Number.isFinite(s) || !Number.isFinite(e)) return "—";
  if (e <= s) return "весь ролик";
  if (e >= 900) return `с ${s.toFixed(0)} с до конца`;
  return `${s.toFixed(1).replace(/\.0$/, "")}–${e.toFixed(1).replace(/\.0$/, "")} с`;
}

function formatShortDate(iso) {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    return d.toLocaleString("ru-RU", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

function shortJobId(id) {
  const s = String(id || "");
  if (s.length <= 20) return s;
  return `${s.slice(0, 12)}…${s.slice(-6)}`;
}

function getProviderName(cfg) {
  if (!cfg) return "API";
  if (cfg.model_profile === "nvidia_nim" || String(cfg.base_url || "").includes("nvidia")) {
    return "NVIDIA NIM";
  }
  return "OpenRouter";
}

function parseFriendlyError(rawErr, hasTakes) {
  const raw = String(rawErr || "").trim();
  if (!raw) return null;
  const lower = raw.toLowerCase();

  if (lower.includes("401") || lower.includes("api key expired") || lower.includes("invalid_token")) {
    return {
      title: "Ключ API истёк или отклонён (401)",
      desc: hasTakes
        ? "Не удалось завершить проверку из-за недействительного ключа. Сохранённые дубли доступны во вкладке «Результат»."
        : "Обновите ключ OpenRouter в настройках или выберите профиль NVIDIA NIM.",
      suggestSettings: true,
      raw,
    };
  }
  if (lower.includes("429") || lower.includes("rate limit")) {
    return {
      title: "Исчерпан лимит запросов (429)",
      desc: hasTakes
        ? "Дневной лимит бесплатных моделей закончился до финальной оценки. Готовый дубль уже сохранён — его можно послушать и скачать."
        : "Подождите сброса лимита, пополните баланс OpenRouter или переключитесь на другой профиль.",
      suggestSettings: true,
      raw,
    };
  }
  if (lower.includes("timeout") || lower.includes("timed out")) {
    return {
      title: "Превышено время ожидания",
      desc: "Удалённая модель или рендер не ответили вовремя. Попробуйте повторить запуск или выбрать 1–2 прохода.",
      suggestSettings: false,
      raw,
    };
  }
  return {
    title: "Запуск завершился с ошибкой",
    desc: raw.replace(/^RuntimeError:\s*/i, "").slice(0, 220),
    suggestSettings: lower.includes("api key"),
    raw,
  };
}

function toast(msg, kind = "default") {
  const region = $("toastRegion");
  const el = document.createElement("div");
  el.className = "toast" + (kind === "ok" ? " toast--ok" : kind === "err" ? " toast--err" : "");
  el.textContent = msg;
  region.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity 220ms ease";
    setTimeout(() => el.remove(), 240);
  }, 3200);
}

// ============================================================================
// Initialization
// ============================================================================

document.addEventListener("DOMContentLoaded", async () => {
  document.body.dataset.activeTab = state.activeTab;
  bindEvents();
  setupResizeObserver();
  await Promise.all([loadConfig(), loadSamples(), loadHistory()]);
  updateRailSummary();
});

function setupResizeObserver() {
  if (typeof ResizeObserver === "undefined") return;
  let raf = 0;
  state.resizeObs = new ResizeObserver(() => {
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(() => {
      if (state.activeTab === "analysis" && state.currentJob?.analysis) {
        drawTelemetryCanvas(state.currentJob.analysis);
      }
      if (state.activeTab === "results" && state.currentJob?.takes?.length && state.chartMode === "interactive") {
        const take = getActiveTake();
        if (take) drawSyncChartCanvas(state.currentJob.analysis, take);
      }
    });
  });
  state.resizeObs.observe($("stageMain"));
}

function bindEvents() {
  // Brand resets to Setup
  bindHome();

  // Top mode tabs
  document.querySelectorAll(".mode-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // Empty state navigation
  $("emptyAnalysisToSetup").addEventListener("click", () => switchTab("setup"));
  $("emptyAnalysisOpenHistory").addEventListener("click", openHistorySheet);
  $("emptyResultsToSetup").addEventListener("click", () => switchTab("setup"));
  $("emptyResultsOpenHistory").addEventListener("click", openHistorySheet);
  $("openHistoryFromRecentBtn").addEventListener("click", openHistorySheet);

  // Settings modal
  $("openSettingsBtn").addEventListener("click", openSettingsModal);
  $("closeSettingsBtn").addEventListener("click", closeSettingsModal);
  $("cancelSettingsBtn").addEventListener("click", closeSettingsModal);
  $("saveSettingsBtn").addEventListener("click", saveSettings);
  $("jobErrorSettingsBtn").addEventListener("click", openSettingsModal);
  $("jobErrorViewTakesBtn").addEventListener("click", () => switchTab("results"));
  $("settingsModal").addEventListener("click", (e) => {
    if (e.target === $("settingsModal")) closeSettingsModal();
  });

  // History slide-over sheet
  $("historyBtn").addEventListener("click", openHistorySheet);
  $("closeHistoryBtn").addEventListener("click", closeHistorySheet);
  $("historyModal").addEventListener("click", (e) => {
    if (e.target === $("historyModal")) closeHistorySheet();
  });
  $("historySearchInput").addEventListener("input", (e) => {
    state.historyQuery = e.target.value.trim().toLowerCase();
    renderHistoryList();
  });
  document.querySelectorAll("#historyFilterPills .filter-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.historyFilter = btn.dataset.filter;
      document.querySelectorAll("#historyFilterPills .filter-pill").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
      renderHistoryList();
    });
  });

  // Global keyboard shortcuts
  document.addEventListener("keydown", (e) => {
    if (document.querySelector("dialog[open]")) return;
    if (e.key === "Escape") {
      closeHistorySheet();
      closeSettingsModal();
      return;
    }
    const tag = (e.target?.tagName || "").toLowerCase();
    const typing = tag === "input" || tag === "textarea" || tag === "select" || e.target?.isContentEditable;
    if (!document.body.classList.contains("home") && !e.target.closest("button,summary,a, [role=dialog]") && !typing && e.code === "Space" && state.activeTab === "setup" && state.selectedVideo) {
      e.preventDefault();
      toggleSourcePlayback();
    }
  });

  // Upload button & drag/drop
  $("uploadTriggerBtn").addEventListener("click", () => $("videoUploadInput").click());
  $("videoUploadInput").addEventListener("change", (e) => {
    if (e.target.files?.[0]) {
      uploadVideoFile(e.target.files[0]);
      e.target.value = "";
    }
  });
  const dz = $("dropZone");
  
  [$("panelSetup")].forEach((zone) => {
    zone.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
    zone.addEventListener("dragleave", (e) => {
      if (!$("panelSetup").contains(e.relatedTarget)) dz.classList.remove("dragover");
    });
    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      dz.classList.remove("dragover");
      const file = e.dataTransfer?.files?.[0];
      if (file) uploadVideoFile(file);
    });
  });

  // Density segmented control synced with hidden select
  document.querySelectorAll("#densitySegmented .segmented__btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const val = btn.dataset.value;
      $("densitySelect").value = val;
      document.querySelectorAll("#densitySegmented .segmented__btn").forEach((b) => {
        const active = b === btn;
        b.classList.toggle("active", active);
        b.setAttribute("aria-checked", String(active));
      });
    });
  });

  // Trimmer pointer-capture drag + hover tooltip
  const track = $("timelineTrack");
  ["handleStart", "handleEnd"].forEach((id) => {
    const el = $(id);
    el.addEventListener("pointerdown", (e) => {
      if (!state.selectedVideo) return;
      e.preventDefault();
      state.draggingHandle = id === "handleStart" ? "start" : "end";
      el.setPointerCapture?.(e.pointerId);
    });
    el.addEventListener("pointerup", (e) => {
      el.releasePointerCapture?.(e.pointerId);
      state.draggingHandle = null;
      $("trimmerTooltip").classList.add("hidden");
    });
  });
  window.addEventListener("pointermove", onTimelineDrag);
  window.addEventListener("pointerup", () => {
    state.draggingHandle = null;
  });

  track.addEventListener("pointermove", (e) => {
    if (!state.selectedVideo || state.draggingHandle) return;
    const rect = track.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
    const tip = $("trimmerTooltip");
    tip.textContent = `${(frac * state.selectedVideo.duration_sec).toFixed(2)} с`;
    tip.style.left = `${Math.max(8, Math.min(92, frac * 100))}%`;
    tip.classList.remove("hidden");
  });
  track.addEventListener("pointerleave", () => {
    if (!state.draggingHandle) $("trimmerTooltip").classList.add("hidden");
  });

  // Segment numeric inputs
  $("startSecInput").addEventListener("change", () => {
    if (!state.selectedVideo) return;
    const val = parseFloat($("startSecInput").value) || 0;
    state.startSec = Math.max(0, Math.min(val, state.endSec - 0.5));
    updateTrimmerUI();
    $("sourceVideo").currentTime = state.startSec;
  });
  $("endSecInput").addEventListener("change", () => {
    if (!state.selectedVideo) return;
    const dur = state.selectedVideo.duration_sec;
    const val = parseFloat($("endSecInput").value) || dur;
    state.endSec = Math.min(dur, Math.max(val, state.startSec + 0.5));
    updateTrimmerUI();
  });
  $("maxRoundsSelect").addEventListener("change", updateRailSummary);

  // Source Video playback
  const vid = $("sourceVideo");
  vid.addEventListener("ended",()=>{
    if (state.activeTab==="setup" && !$("library").open && !document.body.classList.contains("home") && $("loopPreviewChk").checked) {
      vid.currentTime=state.startSec;
      vid.play().catch(()=>{});
    }
  });
  $("playSegmentBtn").addEventListener("click", toggleSourcePlayback);
  $("jumpStartBtn").addEventListener("click", () => {
    if (!state.selectedVideo) return;
    vid.currentTime = state.startSec;
  });
  vid.addEventListener("play", () => setPlayButtonUI(true));
  vid.addEventListener("pause", () => setPlayButtonUI(false));
  vid.addEventListener("timeupdate", () => {
    if (!state.selectedVideo) return;
    const cur = vid.currentTime;
    $("playheadReadout").textContent = `${cur.toFixed(2)} с`;
    const pct = Math.max(0, Math.min(100, (cur / Math.max(0.1, state.selectedVideo.duration_sec)) * 100));
    $("playheadLine").style.left = `${pct}%`;
    if (cur >= state.endSec) {
      if ($("loopPreviewChk").checked && !vid.paused) {
        vid.currentTime = state.startSec;
      } else if (!vid.paused) {
        vid.pause();
      }
    }
  });

  // Start generation
  $("startScoringBtn").addEventListener("click", startScoringJob);

  // Copy job ID & score code
  $("copyJobIdBtn").addEventListener("click", () => {
    if (!state.currentJobId) return;
    copyText(state.currentJobId, "ID запуска скопирован");
  });
  $("copyCodeBtn").addEventListener("click", () => {
    const txt = $("composeCodeBlock").textContent || "";
    if (!txt) return;
    copyText(txt, "Код скопирован");
  });

  // Screening Room chart switcher
  document.querySelectorAll("#chartModeTabs .segmented__btn").forEach((btn) => {
    btn.addEventListener("click", () => setChartMode(btn.dataset.chart));
  });

  // A/B Compare Switcher
  document.querySelectorAll("#abSwitcher .ab-btn").forEach((btn) => {
    btn.addEventListener("click", () => setAbMode(btn.dataset.mode));
  });
}

function copyText(text, successMsg) {
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(text).then(() => toast(successMsg, "ok")).catch(() => toast("Не удалось скопировать", "err"));
  } else {
    toast("Буфер обмена недоступен", "err");
  }
}

function switchTab(tab) {
  if (state.activeTab !== tab) {
    document.querySelectorAll("video").forEach(v=>v.pause());
    window.scrollTo(0,0);
  }
  state.activeTab = tab;
  document.body.dataset.activeTab = tab;
  document.querySelectorAll(".mode-tab").forEach((btn) => {
    const active = btn.dataset.tab === tab;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  $("panelSetup").classList.toggle("hidden", tab !== "setup");
  $("panelAnalysis").classList.toggle("hidden", tab !== "analysis");
  $("panelResults").classList.toggle("hidden", tab !== "results");

  if (tab === "analysis" && state.currentJob?.analysis) {
    requestAnimationFrame(() => drawTelemetryCanvas(state.currentJob.analysis));
  }
  if (tab === "results" && state.currentJob?.takes?.length && state.chartMode === "interactive") {
    const take = getActiveTake();
    if (take) requestAnimationFrame(() => drawSyncChartCanvas(state.currentJob.analysis, take));
  }
}

function setPlayButtonUI(isPlaying) {
  $("playSegmentBtn").setAttribute("aria-label",isPlaying ? "Пауза" : "Воспроизвести отрезок");
  $("playBtnText").textContent = isPlaying ? "Пауза" : "Воспроизвести отрезок";
  $("playIcon").innerHTML = isPlaying
    ? '<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>'
    : '<polygon points="6 4 20 12 6 20 6 4"/>';
}

function toggleSourcePlayback() {
  const vid = $("sourceVideo");
  if (!state.selectedVideo) return;
  if (vid.paused) {
    if (vid.currentTime < state.startSec || vid.currentTime >= state.endSec - 0.05) {
      vid.currentTime = state.startSec;
    }
    vid.play().catch(() => {});
  } else {
    vid.pause();
  }
}

function updateRailSummary() {
  const rounds = parseInt($("maxRoundsSelect").value, 10) || 3;
  const word = rounds === 1 ? "проход" : rounds < 5 ? "прохода" : "проходов";
  if (!state.selectedVideo) {
    $("railSummaryText").textContent = "Выберите видеоклип";
    return;
  }
  const len = Math.max(0, state.endSec - state.startSec);
  $("railSummaryText").textContent = `${state.startSec.toFixed(1)}–${state.endSec.toFixed(1)} с (${len.toFixed(1)} с) · ${rounds} ${word}`;
}

// ============================================================================
// API Config & Settings Modal
// ============================================================================

async function loadConfig() {
  try {
    const res = await fetch("/api/config");
    state.config = await res.json();
    renderConfigUI();
  } catch {
    toast("Не удалось загрузить конфигурацию", "err");
  }
}

function renderConfigUI() {
  const cfg = state.config;
  if (!cfg) return;
  const dot = $("apiKeyDot");
  const ready = Boolean(cfg.has_api_key || cfg.local_composer_only);
  dot.className = "status-dot " + (ready ? "status-dot--ok" : "status-dot--err");
  const provider = cfg.has_api_key ? getProviderName(cfg) : (cfg.local_composer_only ? "Локальный режим" : "Нет ключа API");
  $("apiKeyStatusText").textContent = provider;
  $("openSettingsBtn").title = ready
    ? `${provider} · Профиль: ${PROFILE_META[cfg.model_profile]?.label || cfg.model_profile}`
    : "Настроить доступ к моделям";

  const free = cfg.model_profile === "openrouter_free";
  const rounds = $("maxRoundsSelect");
  rounds.options[3].hidden = free;
  rounds.options[3].disabled = free;
  if (free && rounds.value === "4") rounds.value = "3";
  $("maxRoundsLabel").textContent = free ? "Дубли и правки" : "Число проходов";
  $("maxRoundsHint").textContent = free ? "Локальная проверка" : "Проверка и правки";
  updateRailSummary();
}

function openSettingsModal() {
  const cfg = state.config;
  if (!cfg) return;
  state.selectedProfileDraft = cfg.model_profile;
  $("apiKeyInput").value = "";
  const isNvidia = cfg.model_profile === "nvidia_nim";
  $("settingsProviderHint").textContent = `Активный провайдер: ${getProviderName(cfg)}${cfg.has_api_key ? " (подключён)" : " (ключ не задан)"}`;
  const keyInput = $("apiKeyInput");
  if (cfg.keys_managed_by_server) {
    keyInput.disabled = true;
    keyInput.placeholder = "Ключи защищены и хранятся только на сервере";
  } else {
    keyInput.disabled = false;
    keyInput.placeholder = "sk-or-v1-...";
  }
  renderProfileOptions();
  renderProfileRolesPreview(cfg.model_profile);
  $("settingsModal").classList.remove("hidden");
}

function closeSettingsModal() {
  $("settingsModal").classList.add("hidden");
}

function renderProfileOptions() {
  const box = $("profileOptions");
  box.innerHTML = "";
  Object.entries(state.config.profiles || {}).forEach(([id, p]) => {
    const meta = PROFILE_META[id] || { label: p.label, description: p.description };
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "profile-opt" + (state.selectedProfileDraft === id ? " selected" : "");
    btn.innerHTML = `<strong>${esc(meta.label)}</strong><small>${esc(meta.description)}</small>`;
    btn.addEventListener("click", () => {
      state.selectedProfileDraft = id;
      renderProfileOptions();
      renderProfileRolesPreview(id);
    });
    box.appendChild(btn);
  });
}

function renderProfileRolesPreview(profileId) {
  const roleLabels = {
    director_vision: "Режиссёр (Vision)",
    score_plan: "План партитуры",
    composer: "Композитор",
    code_repair: "Починка кода",
    audio_critic: "Аудио-критик",
    judge_critic: "Итоговый судья",
  };
  const roles = state.config?.profiles?.[profileId]?.roles || {};
  $("profileRolesPreview").innerHTML = Object.entries(roles)
    .map(([k, model]) => `<div><span>${esc(roleLabels[k] || k)}</span><code>${esc(model)}</code></div>`)
    .join("");
}

async function saveSettings() {
  const payload = { model_profile: state.selectedProfileDraft };
  const keyInput = $("apiKeyInput");
  if (!state.config?.keys_managed_by_server && keyInput && keyInput.value.trim()) {
    payload.api_key = keyInput.value.trim();
  }
  try {
    const res = await fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error("save failed");
    state.config = await res.json();
    renderConfigUI();
    closeSettingsModal();
    toast("Настройки сохранены", "ok");
  } catch {
    toast("Не удалось сохранить настройки", "err");
  }
}

// ============================================================================
// Video Library & Trimmer
// ============================================================================

async function loadSamples() {
  try {
    const res = await fetch("/api/samples");
    const data = await res.json();
    state.videos = data.videos || [];
    renderSampleList();
    if (state.videos.length > 0 && !state.selectedVideo) {
      selectVideo(state.videos[0]);
    } else if (state.videos.length === 0) {
      $("sourceVideoEmpty").classList.remove("hidden");
    }
  } catch {
    $("sourceVideoEmpty").classList.remove("hidden");
    toast("Не удалось загрузить список видео", "err");
  }
}

function renderSampleList() {
  const list = $("sampleList");
  list.innerHTML = "";
  if (state.videos.length === 0) {
    list.innerHTML = `<div class="muted-inline" style="padding:8px 4px">Файлов пока нет — загрузите видео.</div>`;
    return;
  }
  state.videos.forEach((v) => {
    const active = state.selectedVideo?.video_id === v.video_id;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("role", "option");
    btn.setAttribute("aria-selected", String(active));
    btn.className = "clip-item" + (active ? " active" : "");
    btn.innerHTML = `
      <span class="clip-item__main">
        <span class="clip-item__name" title="${esc(v.filename)}">${esc(v.filename)}</span>
        <span class="clip-item__meta">${v.width}×${v.height} · ${v.has_audio ? "со звуком" : "без звука"}</span>
      </span>
      <span class="clip-item__dur tabular">${v.duration_sec.toFixed(1)} с</span>
    `;
    btn.addEventListener("click", () => {
      $("sourceMismatchNotice").classList.add("hidden");
      selectVideo(v);
      $("library").close();
    });
    const thumb = v.filmstrip_urls?.[1] || v.filmstrip_urls?.[0];
    if (thumb) {
      const image = new Image();
      image.alt = ""; image.src = thumb; image.loading = "lazy";
      btn.prepend(image);
    }
    list.appendChild(btn);
  });
}

function selectVideo(v, opts = {}) {
  $("sourceVideo").pause();
  state.selectedVideo = v;
  const dur = Number(v.duration_sec || 0);
  const start = opts.startSec != null ? Math.max(0, Math.min(Number(opts.startSec), Math.max(0, dur - 0.5))) : 0;
  const end = opts.endSec != null && Number(opts.endSec) > start + 0.5
    ? Math.min(dur, Number(opts.endSec))
    : Number(dur.toFixed(2));
  state.startSec = Number(start.toFixed(2));
  state.endSec = Number(end.toFixed(2));

  renderSampleList();
  $("sourceVideoEmpty").classList.add("hidden");

  const vid = $("sourceVideo");
  const nextSrc = v.stream_url;
  if (!vid.src.endsWith(nextSrc)) {
    vid.src = nextSrc;
  }
  try { vid.currentTime = state.startSec; } catch { /* wait metadata */ }
  vid.onloadedmetadata = () => {
    try { vid.currentTime = state.startSec; } catch {}
  };

  $("setupClipTitle").title = v.filename;
  $("setupClipTitle").textContent = v.filename;
  $("sourceVideoMeta").textContent = `${v.width}×${v.height} · ${v.fps} fps · ${v.has_audio ? "Встроенный звук" : "Без звука"}`;
  $("totalDurReadout").textContent = `${dur.toFixed(2)} с`;
  $("scaleStartLabel").textContent = "0.0 с";
  $("scaleEndLabel").textContent = `${dur.toFixed(1)} с`;

  const strip = $("filmstrip");
  strip.innerHTML = "";
  (v.filmstrip_urls || []).forEach((u) => {
    const img = document.createElement("img");
    img.src = u;
    img.alt = "";
    img.loading = "lazy";
    strip.appendChild(img);
  });

  updateTrimmerUI();
  updateAbAvailability();
}

function onTimelineDrag(e) {
  if (!state.draggingHandle || !state.selectedVideo) return;
  const rect = $("timelineTrack").getBoundingClientRect();
  const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
  const dur = state.selectedVideo.duration_sec;
  const t = Number((frac * dur).toFixed(2));
  if (state.draggingHandle === "start") {
    state.startSec = Math.max(0, Math.min(t, state.endSec - 0.5));
    $("sourceVideo").currentTime = state.startSec;
  } else {
    state.endSec = Math.min(dur, Math.max(t, state.startSec + 0.5));
    $("sourceVideo").currentTime = state.endSec;
  }
  const tip = $("trimmerTooltip");
  tip.textContent = `${(state.draggingHandle === "start" ? state.startSec : state.endSec).toFixed(2)} с`;
  tip.style.left = `${Math.max(8, Math.min(92, frac * 100))}%`;
  tip.classList.remove("hidden");
  updateTrimmerUI();
}

function updateTrimmerUI() {
  if (!state.selectedVideo) return;
  const dur = Math.max(0.1, state.selectedVideo.duration_sec);
  const pStart = (state.startSec / dur) * 100;
  const pEnd = (state.endSec / dur) * 100;

  $("handleStart").style.left = `${pStart}%`;
  $("handleEnd").style.left = `${pEnd}%`;
  $("maskLeft").style.width = `${pStart}%`;
  $("maskRight").style.width = `${100 - pEnd}%`;
  $("rangeSelection").style.left = `${pStart}%`;
  $("rangeSelection").style.width = `${Math.max(0, pEnd - pStart)}%`;

  $("startSecInput").value = state.startSec.toFixed(2);
  $("endSecInput").value = state.endSec.toFixed(2);
  $("segmentLenBadge").textContent = `${(state.endSec - state.startSec).toFixed(1)} с`;
  updateRailSummary();
}

async function uploadVideoFile(file) {
  const fd = new FormData();
  fd.append("file", file);
  if ($("uploadTriggerBtn").disabled) return;
  const uploads=[$("lbUpload"),$("uploadTriggerBtn"),$("libraryUpload")];
  const labels=uploads.map(b=>b.innerHTML);
  uploads.forEach(b=>{b.disabled=true;b.textContent="Загружаем…"});
  toast(`Загрузка «${file.name}»...`);
  try {
    const res = await fetch("/api/upload", { method: "POST", body: fd });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      toast(err.detail || "Ошибка загрузки видео", "err");
      return;
    }
    const uploaded = await res.json();
    await loadSamples();
    const match = state.videos.find((x) => x.video_id === uploaded.video_id) || uploaded;
    $("sourceMismatchNotice").classList.add("hidden");
    enterStudio();
    selectVideo(match);
    switchTab("setup");
    toast("Видео добавлено в библиотеку", "ok");
  } catch {
    toast("Ошибка сети при загрузке", "err");
  } finally {
    uploads.forEach((b,i)=>{b.disabled=false;b.innerHTML=labels[i]});
  }
}

// ============================================================================
// Job Execution & SSE Stream
// ============================================================================

async function startScoringJob() {
  if (!state.selectedVideo) {
    toast("Сначала выберите видеоклип", "err");
    return;
  }
  if (!state.config?.has_api_key && !state.config?.local_composer_only) {
    openSettingsModal();
    return;
  }

  // Clear previous stale state immediately
  resetJobUI();
  $("startScoringBtn").disabled = true;
  $("startScoringLabel").textContent = "Создаём музыку…";
  $("jobIdBadge").textContent="Запуск…";
  $("jobCostBadge").textContent="Ожидаем данные";
  $("analysisEmptyState").classList.add("hidden");
  $("analysisContent").classList.remove("hidden");
  $("liveLogDetails").open = false;
  $("analysisLiveDot").classList.remove("hidden");
  $("analysisTitle").textContent = state.selectedVideo.filename;
  $("analysisSubtitle").textContent = `${formatRange(state.startSec, state.endSec)} · подготовка видео`;
  setStatusBadge($("analysisStatusBadge"), "running");
  setStageRail("analysis", false);
  switchTab("analysis");

  const payload = {
    video_id: state.selectedVideo.video_id,
    start_sec: state.startSec,
    end_sec: state.endSec,
    max_rounds: parseInt($("maxRoundsSelect").value, 10) || 3,
    is_loop: $("seamlessLoopChk").checked,
    director_note: $("directorNoteInput").value.trim(),
    style_preset: $("stylePresetSelect").value || "auto",
    density: $("densitySelect").value || "minimal",
    lead_voice: $("leadVoiceSelect").value || "auto",
    bpm_override: parseFloat($("bpmOverrideInput").value) > 0 ? parseFloat($("bpmOverrideInput").value) : null,
    keep_source_audio: $("keepSourceAudioChk").checked,
    model_profile: state.config.model_profile,
  };

  try {
    const res = await fetch("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      showErrorBanner({ error: err.detail || "Не удалось запустить задачу" }, false);
      $("startScoringBtn").disabled = false;
      $("startScoringLabel").textContent = "Создать саундтрек";
      $("analysisLiveDot").classList.add("hidden");
      setStatusBadge($("analysisStatusBadge"), "failed");
      return;
    }

    const created = await res.json();
    state.currentJobId = created.job_id;
    $("jobIdBadge").textContent = shortJobId(created.job_id);
    $("copyJobIdBtn").title = `ID: ${created.job_id} — нажмите, чтобы скопировать`;
    subscribeJobEvents(created.job_id);
  } catch {
    showErrorBanner({ error: "Сервер недоступен при создании задачи" }, false);
    $("startScoringBtn").disabled = false;
    $("startScoringLabel").textContent = "Создать саундтрек";
    $("analysisLiveDot").classList.add("hidden");
    setStatusBadge($("analysisStatusBadge"),"failed");
  }
}

function resetJobUI() {
  if (state.eventSource) {
    state.eventSource.close();
    state.eventSource = null;
  }
  state.currentJobId = null;
  state.currentJob = null;
  $("compareOriginalVideo").pause();
  setAbMode("scored");
  state.selectedTakeNum = null;
  state.logLines = [];
  $("liveLog").textContent = "";
  $("liveLogCount").textContent = "0 строк";
  $("telemetryDashboard").classList.add("hidden");
  $("jobErrorBanner").classList.add("hidden");
  $("resultsContent").classList.add("hidden");
  $("resultsEmptyState").classList.remove("hidden");
  $("analysisTabBadge").classList.add("hidden");
  $("resultsTabBadge").classList.add("hidden");
  $("analysisLiveDot").classList.add("hidden");
  const sv = $("scoredVideo");
  sv.pause();
  sv.removeAttribute("src");
  sv.load();
}

function subscribeJobEvents(jobId) {
  if (state.eventSource) state.eventSource.close();
  const es = new EventSource(`/api/jobs/${jobId}/events`);
  state.eventSource = es;

  es.addEventListener("stage", (e) => {
    const d = JSON.parse(e.data);
    setStageRail(d.stage, false);
    appendLog(`[Этап] ${d.message}`);
  });
  es.addEventListener("progress", (e) => {
    const d = JSON.parse(e.data);
    if (d.substage === "analyzing_layer4_semantic") setStageRail("semantic", false);
    appendLog(`• ${d.substage}`);
  });
  es.addEventListener("analysis_ready", async (e) => {
    const d = JSON.parse(e.data);
    appendLog(`[Анализ готов] ${d.duration_sec} с · ${humanizeToken(d.trajectory, TRAJECTORY_LABELS)} · стоп-кадров: ${d.micro_freezes}`);
    await refreshJobState(jobId);
  });
  es.addEventListener("take_evaluated", async (e) => {
    const d = JSON.parse(e.data);
    appendLog(`[Дубль ${d.take}] Оценка ${d.overall_score}/10 · ${d.passed ? "прошёл" : "нужна правка"}`);
    await refreshJobState(jobId);
  });
  es.addEventListener("completed", async (e) => {
    const d = JSON.parse(e.data);
    setStageRail("completed", false);
    appendLog(`[Готово] Лучший дубль #${d.best_take} (${d.best_score}/10)`);
    if (d.refinement_error) appendLog("Доработка прервалась — сохранён лучший оценённый дубль.");
    es.close();
    state.eventSource = null;
    $("startScoringBtn").disabled = false;
    $("startScoringLabel").textContent = "Создать саундтрек";
    $("analysisLiveDot").classList.add("hidden");
    $("liveLogDetails").open = false;
    await refreshJobState(jobId);
    await loadHistory();
    toast(`Готово: дубль #${d.best_take} (${d.best_score}/10)`, "ok");
    if (state.currentJob?.takes?.length) switchTab("results");
  });
  es.addEventListener("error", async (e) => {
    try {
      const d = JSON.parse(e.data);
      appendLog(`[Ошибка] ${d.error}`);
      showErrorBanner({ error: d.error }, Boolean(state.currentJob?.takes?.length));
    } catch {
      // ignore SSE disconnect noise
    }
    $("startScoringBtn").disabled = false;
    $("startScoringLabel").textContent = "Создать саундтрек";
    $("analysisLiveDot").classList.add("hidden");
    es.close();
    state.eventSource = null;
    await refreshJobState(jobId);
    await loadHistory();
  });
}

function appendLog(msg) {
  const line = `${new Date().toLocaleTimeString("ru-RU")}  ${msg}`;
  state.logLines.push(line);
  const log = $("liveLog");
  const row = document.createElement("div");
  row.textContent = line;
  log.appendChild(row);
  log.scrollTop = log.scrollHeight;
  $("liveLogCount").textContent = `${state.logLines.length} ${pluralRu(state.logLines.length, "строка", "строки", "строк")}`;
}

function setStatusBadge(el, status) {
  el.className = "status-badge";
  if (status === "completed") {
    el.classList.add("status-badge--ok");
    el.textContent = "Готово";
  } else if (status === "failed") {
    el.classList.add("status-badge--err");
    el.textContent = "Ошибка";
  } else if (status === "running") {
    el.classList.add("status-badge--warn");
    el.textContent = "В работе";
  } else {
    el.textContent = status || "—";
  }
}

function setStageRail(activeStage, isFailed) {
  const order = ["analysis", "semantic", "compose", "fl_render", "critic", "completed"];
  const idx = order.indexOf(activeStage);
  $("stageNote").textContent = isFailed ? "Работа остановлена." : [
    "Проверяем длительность и звуковую дорожку.",
    "Ищем смены планов и важные моменты в кадре.",
    "Пишем партии инструментов для выбранного отрезка.",
    "Записываем партии в FL Studio.",
    "Проверяем звучание и совпадение акцентов с монтажом.",
    "Всё готово. Сравните дубли и скачайте нужные файлы."
  ][idx] || "Подготавливаем сцену…";
  document.querySelectorAll("#stageRail .stepper__item").forEach((el) => {
    const sIdx = order.indexOf(el.dataset.stage);
    el.classList.remove("active", "done", "failed");
    if (isFailed) {
      if (idx >= 0 && sIdx < idx) el.classList.add("done");
      else if (sIdx === Math.max(0, idx)) el.classList.add("failed");
    } else if (activeStage === "completed" || sIdx < idx) {
      el.classList.add("done");
    } else if (sIdx === idx) {
      el.classList.add("active");
    }
  });
}

// ============================================================================
// Load & Render Job State
// ============================================================================

async function refreshJobState(jobId, opts = {}) {
  const res = await fetch(`/api/jobs/${jobId}`);
  if (!res.ok) {
    toast("Не удалось загрузить данные запуска", "err");
    return null;
  }
  const job = await res.json();
  state.currentJobId = job.job_id || jobId;
  state.currentJob = job;

  $("analysisEmptyState").classList.add("hidden");
  $("analysisContent").classList.remove("hidden");

  $("analysisTitle").textContent = job.video_name || "Разбор сцены";
  const created = formatShortDate(job.created_at);
  const profileLabel = PROFILE_META[job.profile]?.label || job.profile || "";
  $("analysisSubtitle").textContent = [
    formatRange(job.start_sec, job.end_sec),
    created,
    profileLabel,
  ].filter(Boolean).join(" · ");

  setStatusBadge($("analysisStatusBadge"), job.status);
  $("analysisLiveDot").classList.toggle("hidden", job.status !== "running");

  $("jobIdBadge").textContent = shortJobId(job.job_id || jobId);
  $("copyJobIdBtn").title = `ID: ${job.job_id || jobId} — нажмите, чтобы скопировать`;
  const cost = Number(job.usage?.total_cost_usd ?? 0);
  const tokens = Number(job.usage?.total_tokens ?? 0);
  $("jobCostBadge").textContent = `$${cost.toFixed(4)} · ${tokens.toLocaleString("ru-RU")} ток.`;

  const hasTakes = Array.isArray(job.takes) && job.takes.length > 0;
  const isFailed = job.status === "failed";
  setStageRail(
    job.status === "completed" ? "completed" : (hasTakes ? "critic" : (job.stage || "analysis")),
    isFailed
  );

  // Sync top tabs badges
  const aBadge = $("analysisTabBadge");
  const rBadge = $("resultsTabBadge");
  if (isFailed && !hasTakes) {
    aBadge.textContent = "!";
    aBadge.className = "tab-badge tab-badge--err";
  } else {
    aBadge.classList.add("hidden");
  }

  // Error banner
  if (job.error) {
    showErrorBanner(job, hasTakes);
  } else {
    $("jobErrorBanner").classList.add("hidden");
  }

  // Render telemetry or clear stale telemetry
  if (job.analysis) {
    renderTelemetry(job);
  } else {
    $("telemetryDashboard").classList.add("hidden");
  }

  // Render results or clear stale results
  if (hasTakes) {
    const takeNum = state.selectedTakeNum || job.best_take || job.takes[job.takes.length - 1].take;
    const best = job.takes.find((t) => t.take === job.best_take) || job.takes[0];
    rBadge.textContent = Number(best.overall_score || 0).toFixed(1);
    rBadge.className = "tab-badge " + (best.passed ? "tab-badge--ok" : "");
    renderResults(job, takeNum);
  } else {
    rBadge.classList.add("hidden");
    $("resultsContent").classList.add("hidden");
    $("resultsEmptyState").classList.remove("hidden");
  }

  // Sync source video in Setup when opening from History
  if (opts.syncSourceVideo) {
    syncSourceVideoForJob(job);
  } else {
    updateAbAvailability();
  }

  return job;
}

function showErrorBanner(job, hasTakes) {
  const info = parseFriendlyError(job.error, hasTakes);
  if (!info) return;
  $("jobErrorBanner").classList.remove("hidden");
  $("jobErrorTitle").textContent = info.title;
  $("jobErrorDesc").textContent = info.desc;
  $("jobErrorSettingsBtn").classList.toggle("hidden", !info.suggestSettings);
  $("jobErrorViewTakesBtn").classList.toggle("hidden", !hasTakes);
  $("jobErrorRaw").textContent = info.raw;
  $("jobErrorDetailsWrap").open = false;
}

function syncSourceVideoForJob(job) {
  const targetName = String(job.video_name || "").toLowerCase();
  const match = state.videos.find((v) => v.filename.toLowerCase() === targetName);
  const notice = $("sourceMismatchNotice");
  if (match) {
    notice.classList.add("hidden");
    selectVideo(match, { startSec: job.start_sec, endSec: job.end_sec });
  } else {
    notice.classList.remove("hidden");
    notice.textContent = `Для запуска «${job.video_name}» исходный файл не найден в библиотеке. Итоговое видео доступно во вкладке «Результат».`;
    updateAbAvailability();
  }
}

function renderTelemetry(job) {
  const a = job.analysis;
  $("telemetryDashboard").classList.remove("hidden");

  const l1 = a.layer1_visual || {};
  const l2 = a.layer2_kinetic || {};
  const l3 = a.layer3_acoustic || {};
  const l4 = a.layer4_semantic || {};
  const dp = l1.visual_pressure_delta || { pressure_delta: 0, trajectory: "" };
  const trajLabel = humanizeToken(dp.trajectory, TRAJECTORY_LABELS);

  $("telemetryKpis").innerHTML = `
    <div class="metric-cell" title="${esc(dp.trajectory || "")}">
      <span class="metric-cell__label">Сдвиг напряжения</span>
      <strong class="metric-cell__value">${dp.pressure_delta >= 0 ? "+" : ""}${dp.pressure_delta}</strong>
      <span class="metric-cell__sub">${esc(trajLabel)}</span>
    </div>
    <div class="metric-cell">
      <span class="metric-cell__label">Тон и контраст</span>
      <strong class="metric-cell__value">T ${l1.averages?.temperature ?? "—"} · C ${l1.averages?.contrast ?? "—"}</strong>
      <span class="metric-cell__sub">Средние по кадрам</span>
    </div>
    <div class="metric-cell">
      <span class="metric-cell__label">Движение и склейки</span>
      <strong class="metric-cell__value">${l2.avg_flow ?? 0} px</strong>
      <span class="metric-cell__sub">${(l2.cut_timestamps || []).length} ${pluralRu((l2.cut_timestamps || []).length, "монтажная склейка", "монтажные склейки", "монтажных склеек")}</span>
    </div>
    <div class="metric-cell">
      <span class="metric-cell__label">Стоп-кадры</span>
      <strong class="metric-cell__value">${(l2.micro_freezes || []).length}</strong>
      <span class="metric-cell__sub">Резкие замирания сцены</span>
    </div>
    <div class="metric-cell">
      <span class="metric-cell__label">Аудиослой</span>
      <strong class="metric-cell__value">${l3.has_audio ? `${(l3.speech_segments || []).length} / ${(l3.emotional_pockets || []).length}` : "Без звука"}</strong>
      <span class="metric-cell__sub">${l3.has_audio ? "Речь / тихие паузы" : "Режим немого кино"}</span>
    </div>
  `;

  // Palette Strip
  const strip = $("colorStrip");
  strip.innerHTML = "";
  (l1.timeline || []).forEach((pt) => {
    const seg = document.createElement("div");
    seg.style.background = pt.mean_hex;
    seg.title = `${Number(pt.t).toFixed(1)} с · ${pt.mean_hex}`;
    strip.appendChild(seg);
  });

  // Director Summary
  const md = l4.musical_direction || {};
  const arcParts = [l4.emotional_arc?.start, l4.emotional_arc?.turning_point, l4.emotional_arc?.climax].filter(Boolean);
  $("directorSummaryCard").innerHTML = `
    <div class="surface-head" style="margin-bottom:8px">
      <h2 class="section-heading">Режиссёрский разбор</h2>
    </div>
    <p class="brief-title">${esc(l4.genre_aesthetic || "Без жанровой пометки")}</p>
    ${l4.scene_summary ? `<p class="brief-summary">${esc(l4.scene_summary)}</p>` : ""}
    <dl class="brief-dl">
      <div><dt>Конфликт</dt><dd>${esc(l4.central_conflict || "—")}</dd></div>
      <div><dt>Арка</dt><dd>${arcParts.length ? arcParts.map(esc).join(" → ") : "—"}</dd></div>
      <div><dt>Музыка</dt><dd class="mono" style="color:var(--accent)">${esc(md.key || "—")} · ${esc(md.bpm || "—")} BPM · ${esc(md.time_sig || "4/4")}</dd></div>
      <div><dt>Инструменты</dt><dd>${esc(md.instrumentation_concept || "—")}</dd></div>
    </dl>
  `;

  // Keyframe Storyboard
  const kfg = $("keyframesGrid");
  kfg.innerHTML = "";
  const kfs = a.keyframes || [];
  $("keyframesCountLabel").textContent = kfs.length ? `${kfs.length} ${pluralRu(kfs.length, "кадр", "кадра", "кадров")}` : "";
  const notesByT = {};
  (l4.keyframe_notes || []).forEach((n) => { notesByT[Number(n.t).toFixed(2)] = n; });
  kfs.forEach((kf) => {
    const note = notesByT[Number(kf.t).toFixed(2)] || (l4.keyframe_notes || []).find((n) => Math.abs(n.t - kf.t) < 0.6) || {};
    const shotLabel = humanizeToken(note.shot_type || kf.reason, SHOT_LABELS);
    const card = document.createElement("button");
    card.type = "button";
    card.className = "kf-card";
    card.innerHTML = `
      <img src="/api/jobs/${encodeURIComponent(job.job_id)}/artifact/keyframes/${encodeURIComponent(kf.clean_file)}" alt="Кадр ${kf.t} с" loading="lazy" />
      <div class="kf-card__body">
        <div class="kf-card__meta"><span>${Number(kf.t).toFixed(1)} с</span><span>${esc(shotLabel)}</span></div>
        <div class="kf-card__note">${esc(note.action_and_conflict || note.expression_and_body_language || humanizeToken(kf.reason, HIT_LABELS))}</div>
      </div>
    `;
    card.addEventListener("click", () => {
      if (state.selectedVideo && state.selectedVideo.filename.toLowerCase() === String(job.video_name || "").toLowerCase()) {
        switchTab("setup");
        $("sourceVideo").currentTime = Math.max(0, Number(job.start_sec || 0) + Number(kf.t || 0));
      }
    });
    kfg.appendChild(card);
  });

  if (state.activeTab === "analysis") {
    requestAnimationFrame(() => drawTelemetryCanvas(a));
  }
}

// ============================================================================
// Crisp HiDPI Canvases (Collision-free labels, responsive resize)
// ============================================================================

function setupCanvasHiDPI(canvas) {
  const rect = canvas.getBoundingClientRect();
  const cssW = Math.max(240, Math.floor(rect.width || canvas.parentElement?.clientWidth || 720));
  const cssH = Math.max(180, Math.floor(rect.height || 240));
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  if (canvas.width !== cssW * dpr || canvas.height !== cssH * dpr) {
    canvas.width = cssW * dpr;
    canvas.height = cssH * dpr;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, cssW, cssH);
  return { ctx, W: cssW, H: cssH };
}

function drawTelemetryCanvas(a) {
  const canvas = $("telemetryCanvas");
  if (!canvas || !a) return;
  const { ctx, W, H } = setupCanvasHiDPI(canvas);

  const padL = 12;
  const padR = 14;
  const padT = 26;
  const padB = 26;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const dur = Math.max(0.5, Number(a.segment?.duration_sec || 10));
  const xOf = (t) => padL + (Math.max(0, Math.min(dur, Number(t) || 0)) / dur) * plotW;

  // Grid & Time Axis
  ctx.strokeStyle = "rgba(255,255,255,0.06)";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 3; i++) {
    const y = padT + (plotH / 3) * i;
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - padR, y); ctx.stroke();
  }
  ctx.fillStyle = "rgba(255,255,255,0.42)";
  ctx.font = "11px 'IBM Plex Mono', monospace";
  const ticks = W < 460 ? 3 : 5;
  for (let i = 0; i <= ticks; i++) {
    const t = (dur / ticks) * i;
    const x = xOf(t);
    ctx.textAlign = i === 0 ? "left" : i === ticks ? "right" : "center";
    ctx.fillText(`${t.toFixed(1)} с`, x, H - 7);
  }

  // Bands: quiet pockets, speech, micro-freezes
  (a.layer3_acoustic?.emotional_pockets || []).forEach((pk) => {
    ctx.fillStyle = "rgba(79,174,127,0.14)";
    ctx.fillRect(xOf(pk.start_sec), padT, Math.max(2, xOf(pk.end_sec) - xOf(pk.start_sec)), plotH);
  });
  (a.layer3_acoustic?.speech_segments || []).forEach((sp) => {
    ctx.fillStyle = "rgba(163,139,218,0.18)";
    ctx.fillRect(xOf(sp.start_sec), padT, Math.max(2, xOf(sp.end_sec) - xOf(sp.start_sec)), plotH);
  });
  (a.layer2_kinetic?.micro_freezes || []).forEach((mf) => {
    ctx.fillStyle = "rgba(220,104,96,0.22)";
    ctx.fillRect(xOf(mf.start_sec), padT, Math.max(3, xOf(mf.end_sec) - xOf(mf.start_sec)), plotH);
  });

  // Optical Flow curve (blue)
  const kin = a.layer2_kinetic?.timeline || [];
  const maxFlow = Math.max(2.0, Number(a.layer2_kinetic?.peak_flow || 2.0));
  if (kin.length > 1) {
    ctx.beginPath();
    kin.forEach((pt, idx) => {
      const x = xOf(pt.t);
      const y = padT + plotH - (Math.max(0, pt.flow) / maxFlow) * plotH;
      idx === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.strokeStyle = "#6ca8dc";
    ctx.lineWidth = 2;
    ctx.stroke();
  }

  // Visual Pressure curve (amber)
  const vis = a.layer1_visual?.timeline || [];
  if (vis.length > 1) {
    ctx.beginPath();
    vis.forEach((pt, idx) => {
      const x = xOf(pt.t);
      const y = padT + plotH - Math.max(0, Math.min(1, pt.visual_pressure)) * plotH;
      idx === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.strokeStyle = "#b6c8ff";
    ctx.lineWidth = 2.4;
    ctx.stroke();
  }

  // Collision-free clamped Hitpoint labels
  const hits = (a.layer4_semantic?.hitpoints || []).slice().sort((x, y) => (x.time_sec || 0) - (y.time_sec || 0));
  let lastLabelRight = -100;
  ctx.font = "10.5px 'IBM Plex Mono', monospace";
  hits.forEach((hp) => {
    const x = xOf(hp.time_sec || 0);
    ctx.strokeStyle = "rgba(182,200,255,0.6)";
    ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(x, padT - 4); ctx.lineTo(x, padT + plotH); ctx.stroke();
    ctx.setLineDash([]);

    const label = humanizeToken(hp.type || "accent", HIT_LABELS);
    const tw = ctx.measureText(label).width;
    let lx = x;
    ctx.textAlign = "left";
    if (lx + tw > W - padR) {
      lx = W - padR - tw;
    }
    if (lx < lastLabelRight + 8) return; // avoid overlap cleanly
    ctx.fillStyle = "#f2f1ed";
    ctx.fillText(label, lx, 15);
    lastLabelRight = lx + tw;
  });
}

function drawSyncChartCanvas(a, take) {
  const canvas = $("syncChartCanvas");
  if (!canvas || !take) return;
  const { ctx, W, H } = setupCanvasHiDPI(canvas);

  const audioTl = take.audio_timeline || [];
  const vis = a?.layer1_visual?.timeline || [];
  const dur = Math.max(0.5, Number(a?.segment?.duration_sec || take.audio_qa?.duration_sec || 10));
  const padL = 52;
  const padR = 14;
  const padT = 18;
  const padB = 26;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const xOf = (t) => padL + (Math.max(0, Math.min(dur, Number(t) || 0)) / dur) * plotW;
  const dbToY = (db) => {
    const clamped = Math.max(-65, Math.min(-4, Number(db ?? -65)));
    return padT + plotH - ((clamped + 65) / 61) * plotH;
  };

  ctx.strokeStyle = "rgba(255,255,255,0.06)";
  ctx.lineWidth = 1;
  [-12, -24, -40, -56].forEach((db) => {
    const y = dbToY(db);
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - padR, y); ctx.stroke();
    ctx.fillStyle = "rgba(255,255,255,0.45)";
    ctx.font = "10.5px 'IBM Plex Mono', monospace";
    ctx.textAlign = "right";
    ctx.fillText(`${db} dB`, padL - 7, y + 3.5);
  });

  // Micro-freeze bands
  (a?.layer2_kinetic?.micro_freezes || []).forEach((mf) => {
    ctx.fillStyle = "rgba(220,104,96,0.2)";
    ctx.fillRect(xOf(mf.start_sec), padT, Math.max(3, xOf(mf.end_sec) - xOf(mf.start_sec)), plotH);
  });

  // Sub-bass curve (blue)
  if (audioTl.length > 1) {
    ctx.beginPath();
    audioTl.forEach((pt, idx) => {
      const x = xOf(pt.t);
      const y = dbToY(pt.sub_db);
      idx === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.strokeStyle = "#6ca8dc";
    ctx.lineWidth = 1.6;
    ctx.stroke();

    // RMS curve (sage green) with soft area fill
    ctx.beginPath();
    audioTl.forEach((pt, idx) => {
      const x = xOf(pt.t);
      const y = dbToY(pt.rms_db);
      idx === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.strokeStyle = "#5cc49c";
    ctx.lineWidth = 2.2;
    ctx.stroke();
  }

  // Visual Pressure overlay (amber dashed)
  if (vis.length > 1) {
    ctx.beginPath();
    vis.forEach((pt, idx) => {
      const x = xOf(pt.t);
      const y = padT + plotH - Math.max(0, Math.min(1, pt.visual_pressure)) * plotH;
      idx === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.strokeStyle = "#b6c8ff";
    ctx.lineWidth = 2;
    ctx.setLineDash([5, 4]);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  // Time axis
  ctx.fillStyle = "rgba(255,255,255,0.42)";
  ctx.font = "11px 'IBM Plex Mono', monospace";
  const ticks = W < 460 ? 3 : 5;
  for (let i = 0; i <= ticks; i++) {
    const t = (dur / ticks) * i;
    const x = xOf(t);
    ctx.textAlign = i === 0 ? "left" : i === ticks ? "right" : "center";
    ctx.fillText(`${t.toFixed(1)} с`, x, H - 7);
  }
}

// ============================================================================
// Results / Screening Room
// ============================================================================

function getActiveTake() {
  if (!state.currentJob?.takes?.length) return null;
  return state.currentJob.takes.find((t) => t.take === state.selectedTakeNum) || state.currentJob.takes[0];
}

function setChartMode(mode) {
  state.chartMode = mode;
  document.querySelectorAll("#chartModeTabs .segmented__btn").forEach((btn) => {
    const active = btn.dataset.chart === mode;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  $("interactiveChartPane").classList.toggle("hidden", mode !== "interactive");
  $("alignmentImgPane").classList.toggle("hidden", mode !== "alignment");
  $("spectrogramImgPane").classList.toggle("hidden", mode !== "spectrogram");
  if (mode === "interactive") {
    const take = getActiveTake();
    if (take) requestAnimationFrame(() => drawSyncChartCanvas(state.currentJob?.analysis, take));
  }
}

function formatClock(sec) {
  const s = Math.max(0, Number(sec) || 0);
  const m = Math.floor(s / 60);
  const rem = Math.floor(s % 60);
  return `${m}:${String(rem).padStart(2, "0")}`;
}

function applyStemVolumes() {
  const mode = state.abMode || "scored";
  const mAudio = $("stemMusicAudio");
  const oAudio = $("stemOrigAudio");
  const sv = $("scoredVideo");
  const muted = Boolean(state.playerMuted);
  const mVol = ($("musicVolSlider") ? Number($("musicVolSlider").value) : 100) / 100;
  const oVol = ($("origVolSlider") ? Number($("origVolSlider").value) : 70) / 100;
  if ($("musicVolVal")) $("musicVolVal").textContent = `${Math.round(mVol * 100)}%`;
  if ($("origVolVal")) $("origVolVal").textContent = `${Math.round(oVol * 100)}%`;

  const hasOrigStem = Boolean(state.hasOrigAudioStem);
  const hasMusicStem = Boolean(state.hasMusicAudioStem);
  const badge = $("cinemaAudioBadgeText");
  const player = $("cinemaResultPlayer");
  if (player) player.dataset.audioMode = mode;

  if (hasMusicStem) {
    // Video stays silent while synced <audio> stems drive lossless live A/B/Mix switching!
    sv.muted = true;
    mAudio.muted = muted;
    oAudio.muted = muted || !hasOrigStem;
    if (mode === "scored") {
      mAudio.volume = mVol;
      oAudio.volume = 0;
      if (badge) badge.textContent = "СГЕНЕРИРОВАННАЯ ДОРОЖКА";
    } else if (mode === "original") {
      mAudio.volume = 0;
      oAudio.volume = hasOrigStem ? oVol : 0;
      if (badge) badge.textContent = hasOrigStem ? "ОРИГИНАЛЬНЫЙ ЗВУК" : "НЕТ ОРИГИНАЛЬНОГО ЗВУКА";
    } else {
      mAudio.volume = mVol;
      oAudio.volume = hasOrigStem ? oVol : 0;
      if (badge) badge.textContent = hasOrigStem ? "МИКС: МУЗЫКА + ОРИГИНАЛ" : "СГЕНЕРИРОВАННАЯ ДОРОЖКА";
    }
  } else {
    sv.muted = muted;
    if (badge) badge.textContent = "АУДИО ВИДЕО";
  }
}

function syncAudioStemsToVideo(forceSeek = false) {
  const sv = $("scoredVideo");
  const t = sv.currentTime || 0;
  const stems = [$("stemMusicAudio"), $("stemOrigAudio")];
  stems.forEach((a) => {
    if (!a || !a.src) return;
    if (forceSeek || Math.abs((a.currentTime || 0) - t) > 0.14) {
      try { a.currentTime = t; } catch {}
    }
  });
}

function initCinemaPlayer() {
  if (state._cinemaPlayerBound) return;
  state._cinemaPlayerBound = true;
  const player = $("cinemaResultPlayer");
  const sv = $("scoredVideo");
  const mAudio = $("stemMusicAudio");
  const oAudio = $("stemOrigAudio");
  const playBtn = $("cinemaPlayBtn");
  const centerPlay = $("cinemaCenterPlay");
  const muteBtn = $("cinemaMuteBtn");
  const fsBtn = $("cinemaFullscreenBtn");
  const scrubber = $("cinemaScrubber");
  const fill = $("cinemaProgressFill");
  const thumb = $("cinemaProgressThumb");
  const tcCur = $("cinemaTimeCurrent");
  const tcTot = $("cinemaTimeTotal");

  const setPlayingUI = (playing) => {
    if (player) player.dataset.playing = String(playing);
    $("cinemaPlaySvg")?.classList.toggle("hidden", playing);
    $("cinemaPauseSvg")?.classList.toggle("hidden", !playing);
  };

  const togglePlay = () => {
    if (!sv.src) return;
    if (sv.paused) {
      syncAudioStemsToVideo(true);
      sv.play().catch(() => {});
      if (state.hasMusicAudioStem && mAudio.src) mAudio.play().catch(() => {});
      if (state.hasOrigAudioStem && oAudio.src) oAudio.play().catch(() => {});
    } else {
      sv.pause();
      mAudio.pause();
      oAudio.pause();
    }
  };

  playBtn?.addEventListener("click", togglePlay);
  centerPlay?.addEventListener("click", togglePlay);
  sv.addEventListener("click", togglePlay);

  sv.addEventListener("play", () => {
    setPlayingUI(true);
    syncAudioStemsToVideo(true);
    if (state.hasMusicAudioStem && mAudio.src) mAudio.play().catch(() => {});
    if (state.hasOrigAudioStem && oAudio.src) oAudio.play().catch(() => {});
  });
  sv.addEventListener("pause", () => {
    setPlayingUI(false);
    mAudio.pause();
    oAudio.pause();
  });
  sv.addEventListener("ended", () => {
    setPlayingUI(false);
    mAudio.pause();
    oAudio.pause();
  });
  sv.addEventListener("seeked", () => syncAudioStemsToVideo(true));
  sv.addEventListener("loadedmetadata", () => {
    if (tcTot) tcTot.textContent = formatClock(sv.duration);
  });
  sv.addEventListener("timeupdate", () => {
    const dur = Math.max(0.01, sv.duration || 0);
    const cur = sv.currentTime || 0;
    const pct = Math.max(0, Math.min(100, (cur / dur) * 100));
    if (fill) fill.style.width = `${pct}%`;
    if (thumb) thumb.style.left = `${pct}%`;
    if (tcCur) tcCur.textContent = formatClock(cur);
    if (tcTot && sv.duration) tcTot.textContent = formatClock(sv.duration);
    if (scrubber) scrubber.setAttribute("aria-valuenow", String(Math.round(pct)));
    if (!sv.paused) syncAudioStemsToVideo(false);
  });

  // Smooth drag-seeking on scrubber
  let dragging = false;
  const seekAtClientX = (clientX) => {
    if (!scrubber || !sv.duration) return;
    const rect = scrubber.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, (clientX - rect.left) / Math.max(1, rect.width)));
    sv.currentTime = frac * sv.duration;
    syncAudioStemsToVideo(true);
  };
  scrubber?.addEventListener("pointerdown", (e) => { dragging = true; scrubber.setPointerCapture(e.pointerId); seekAtClientX(e.clientX); });
  scrubber?.addEventListener("pointermove", (e) => { if (dragging) seekAtClientX(e.clientX); });
  scrubber?.addEventListener("pointerup", () => { dragging = false; });

  muteBtn?.addEventListener("click", () => {
    state.playerMuted = !state.playerMuted;
    $("cinemaVolOnSvg")?.classList.toggle("hidden", state.playerMuted);
    $("cinemaVolOffSvg")?.classList.toggle("hidden", !state.playerMuted);
    applyStemVolumes();
  });

  fsBtn?.addEventListener("click", () => {
    if (!document.fullscreenElement) player?.requestFullscreen?.().catch(() => {});
    else document.exitFullscreen?.().catch(() => {});
  });

  $("musicVolSlider")?.addEventListener("input", applyStemVolumes);
  $("origVolSlider")?.addEventListener("input", applyStemVolumes);
}

function updateAbAvailability() {
  const job = state.currentJob;
  const hasOrig = Boolean(job?.analysis?.segment?.has_audio);
  const sw = $("abSwitcher");
  const origBtn = sw?.querySelector('[data-mode="original"]');
  const mixBtn = sw?.querySelector('[data-mode="mix"]');
  const origWrap = $("origVolWrap");
  sw?.classList.remove("hidden");
  if (origBtn) origBtn.disabled = !hasOrig;
  if (mixBtn) mixBtn.disabled = !hasOrig;
  if (origWrap) origWrap.classList.toggle("is-disabled", !hasOrig);
  if (!hasOrig && state.abMode !== "scored") {
    state.abMode = "scored";
  }
  applyStemVolumes();
}

function setAbMode(mode) {
  const next = (mode === "original" || mode === "mix" || mode === "scored") ? mode : "scored";
  state.abMode = next;
  document.querySelectorAll("#abSwitcher .ab-btn").forEach((b) => {
    const active = b.dataset.mode === next;
    b.setAttribute("aria-pressed", String(active));
    b.classList.toggle("active", active);
  });
  applyStemVolumes();
}

function renderResults(job, takeNum) {
  $("resultsEmptyState").classList.add("hidden");
  $("resultsContent").classList.remove("hidden");
  state.selectedTakeNum = takeNum;
  const selected = job.takes.find(t => t.take === takeNum);
  if (selected) {
    $("resultsTabBadge").textContent = Number(selected.overall_score || 0).toFixed(1);
    $("resultsTabBadge").className = "tab-badge " + (selected.passed ? "tab-badge--ok" : "");
  }

  $("resultsClipTitle").textContent = job.video_name || "Итоговый мастер";

  const tabs = $("takeTabs");
  tabs.innerHTML = "";
  job.takes.forEach((t) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("role", "tab");
    const active = t.take === takeNum;
    const isBest = t.take === job.best_take;
    btn.setAttribute("aria-selected", String(active));
    btn.className = "take-tab" + (active ? " active" : "");
    btn.textContent = `Дубль ${t.take} · ${Number(t.overall_score || 0).toFixed(1)}${isBest ? " ★" : ""}`;
    btn.addEventListener("click", () => renderResults(job, t.take));
    tabs.appendChild(btn);
  });

  const take = job.takes.find((t) => t.take === takeNum) || job.takes[0];
  if (!take) return;

  const baseArt = `/api/jobs/${encodeURIComponent(job.job_id)}/artifact`;
  const sv = $("scoredVideo");
  const mAudio = $("stemMusicAudio");
  const oAudio = $("stemOrigAudio");
  initCinemaPlayer();

  const vidSrc = `${baseArt}/${take.artifacts.scored_mp4}`;
  const musicSrc = take.artifacts.soundtrack_mp3 ? `${baseArt}/${take.artifacts.soundtrack_mp3}` : "";
  const hasOrig = Boolean(job?.analysis?.segment?.has_audio);
  const origSrc = hasOrig ? `${baseArt}/segment/original_audio.wav` : "";

  state.hasMusicAudioStem = Boolean(musicSrc);
  state.hasOrigAudioStem = Boolean(origSrc);

  if (!sv.src.endsWith(vidSrc)) {
    const cursor = sv.currentTime || 0;
    const playing = !sv.paused;
    sv.src = vidSrc;
    if (musicSrc) mAudio.src = musicSrc;
    else mAudio.removeAttribute("src");
    if (origSrc) oAudio.src = origSrc;
    else oAudio.removeAttribute("src");
    if (cursor > 0) {
      sv.currentTime = cursor;
      syncAudioStemsToVideo(true);
    }
    if (playing && state.activeTab === "results") {
      sv.play().catch(() => {});
    }
  } else {
    if (musicSrc && !mAudio.src.endsWith(musicSrc)) mAudio.src = musicSrc;
    if (origSrc && !oAudio.src.endsWith(origSrc)) oAudio.src = origSrc;
  }
  updateAbAvailability();

  $("takeTitle").textContent = take.title || `Дубль ${take.take}`;
  const trackCount = take.tracks?.length || 0;
  $("takeSpecs").textContent = `${take.bpm} BPM · ${take.time_sig} · ${trackCount} ${pluralRu(trackCount, "дорожка", "дорожки", "дорожек")} · ${formatRange(job.start_sec, job.end_sec)}`;

  const qa = take.audio_qa || {};
  $("qaBadges").innerHTML = `
    <span>Пик <strong>${qa.peak_db ?? "—"} dBFS</strong></span>
    <span>RMS <strong>${qa.rms_db ?? "—"} dBFS</strong></span>
    <span>Клиппинг <strong>${qa.clipped_samples ?? 0}</strong></span>
    ${qa.final_mix?.loudness_lufs != null ? `<span>Громкость <strong>${qa.final_mix.loudness_lufs} LUFS</strong></span>` : ""}
  `;

  // Downloads
  const items = [
    { href: take.artifacts.scored_mp4, name: `scored_video_take${take.take}.mp4`, label: "Скачать видео с музыкой · MP4", primary: true },
    { href: take.artifacts.soundtrack_wav, name: `soundtrack_take${take.take}.wav`, label: "Аудио · WAV" },
    { href: take.artifacts.soundtrack_mp3, name: `soundtrack_take${take.take}.mp3`, label: "Аудио · MP3" },
    { href: take.artifacts.project_flp, name: `project_take${take.take}.flp`, label: "FL Studio" },
    { href: take.artifacts.score_mid, name: `score_take${take.take}.mid`, label: "MIDI" },
    { href: take.artifacts.presets_zip, name: `fl_presets_take${take.take}.zip`, label: "Пресеты" },
  ].filter((x) => Boolean(x.href));

  $("downloadGrid").innerHTML = items.map((item) => `
    <a class="dl-link${item.primary ? " dl-link--primary" : ""}" href="${baseArt}/${item.href}" download="${esc(item.name)}">
      ${esc(item.label)}
    </a>
  `).join("");

  // Charts & Spectrogram
  $("alignmentChartImg").src = take.artifacts.alignment_chart ? `${baseArt}/${take.artifacts.alignment_chart}` : "";
  const hasSpec = Boolean(take.artifacts.spectrogram);
  $("spectrogramTabBtn").classList.toggle("hidden", !hasSpec);
  if (hasSpec) $("spectrogramImg").src = `${baseArt}/${take.artifacts.spectrogram}`;
  if (state.chartMode === "spectrogram" && !hasSpec) state.chartMode = "interactive";
  setChartMode(take.audio_timeline?.length ? state.chartMode : (take.artifacts.alignment_chart ? "alignment" : "interactive"));

  // Scorecard
  const critic = take.critic || {};
  const verdict = critic.judge_verdict || {};
  const ear = critic.audio_ear_report || {};
  const isLocal = verdict._model_used === "local_score_checks";

  $("scoreKindLabel").textContent = isLocal ? "Локальная проверка партитуры" : "Оценка критика";
  $("overallScoreValue").innerHTML = `${Number(take.overall_score || 0).toFixed(2)} <small>/ 10</small>`;
  const pb = $("passBadge");
  pb.className = "status-badge " + (take.passed ? "status-badge--ok" : "status-badge--warn");
  pb.textContent = job.quality_target
    ? (take.passed ? `Цель ${job.quality_target} достигнута` : `Нужна доработка (< ${job.quality_target})`)
    : (take.passed ? "Принят" : "Нужна доработка");

  const rBox = $("rubricsBox");
  rBox.innerHTML = "";
  Object.entries(verdict.rubrics || {}).forEach(([k, val]) => {
    const num = Number(val) || 0;
    const color = num >= 7.5 ? "var(--ok)" : num >= 5.5 ? "var(--accent)" : "var(--bad)";
    const row = document.createElement("div");
    row.className = "rubric-row";
    row.innerHTML = `
      <div class="rubric-row__head"><span>${esc(RUBRIC_LABELS[k] || humanizeToken(k))}</span><strong>${num.toFixed(1)}</strong></div>
      <div class="rubric-track"><div class="rubric-fill" style="width:${Math.min(100, num * 10)}%;background:${color}"></div></div>
    `;
    rBox.appendChild(row);
  });

  // Ear / Spectral Report
  const spec = ear.spectral_observations;
  if (spec) {
    const bands = spec.mean_band_levels_dbfs || {};
    $("earReportBox").innerHTML = `
      <div class="surface-head" style="margin-bottom:8px">
        <h2 class="section-heading">Спектральный анализ</h2>
        <span class="muted-inline">Автоизмерение</span>
      </div>
      <div class="critique-block">
        ${ear.mix_and_dynamics_notes ? `<div class="critique-row"><strong>Динамика и уровни</strong><p class="mono" style="font-size:0.78rem">${esc(ear.mix_and_dynamics_notes)}</p></div>` : ""}
        ${spec.strongest_global_pitch_classes?.length ? `<div class="critique-row"><strong>Опорные ноты</strong><p class="mono">${esc(spec.strongest_global_pitch_classes.join(" · "))}</p></div>` : ""}
        <div class="critique-row">
          <strong>Баланс частот (ср. dBFS)</strong>
          <p class="mono" style="font-size:0.76rem">Саб ${bands.sub ?? "—"} · Середина ${bands.mid ?? "—"} · Верх ${bands.high ?? "—"}</p>
        </div>
        ${ear.emotional_arc_heard?.start ? `<div class="critique-row"><strong>RMS по третям</strong><p class="mono" style="font-size:0.75rem">${esc(ear.emotional_arc_heard.start.replace("Mean frame RMS ", ""))} → ${esc((ear.emotional_arc_heard.middle || "").replace("Mean frame RMS ", ""))} → ${esc((ear.emotional_arc_heard.end || "").replace("Mean frame RMS ", ""))}</p></div>` : ""}
      </div>
    `;
  } else {
    $("earReportBox").innerHTML = `
      <div class="surface-head" style="margin-bottom:8px">
        <h2 class="section-heading">Слуховой разбор</h2>
      </div>
      <div class="critique-block">
        <div class="critique-row"><strong>Настроение и жанр</strong><p>${esc(ear.perceived_mood || "—")}${ear.perceived_genre ? ` (${esc(ear.perceived_genre)})` : ""}</p></div>
        ${ear.audible_instruments?.length ? `<div class="critique-row"><strong>Слышимые инструменты</strong><p>${esc(ear.audible_instruments.join(", "))}</p></div>` : ""}
        ${ear.emotional_arc_heard?.start ? `<div class="critique-row"><strong>Развитие динамики</strong><p>${esc(ear.emotional_arc_heard.start)} → ${esc(ear.emotional_arc_heard.middle || "")} → ${esc(ear.emotional_arc_heard.end || "")}</p></div>` : ""}
        ${ear.mix_and_dynamics_notes ? `<div class="critique-row"><strong>Микс</strong><p>${esc(ear.mix_and_dynamics_notes)}</p></div>` : ""}
        ${ear.flaws_heard?.length ? `<div class="critique-row"><strong>Замечания</strong><ul class="critique-list critique-list--bad">${ear.flaws_heard.map((f) => `<li>${esc(f)}</li>`).join("")}</ul></div>` : ""}
      </div>
    `;
  }

  // Judge Notes OR Local Event/Arrangement Audit — HIDDEN if empty!
  const jBox = $("judgeNotesBox");
  const strengths = verdict.strengths || [];
  const critical = verdict.critical_issues || [];
  const revSummary = verdict.revision_instructions?.summary || "";
  const evChecks = verdict.event_checks || [];
  const arrTracks = verdict.arrangement_audit?.tracks || [];

  if (strengths.length || critical.length || revSummary || evChecks.length || arrTracks.length) {
    jBox.classList.remove("hidden");
    let html = `<div class="surface-head" style="margin-bottom:8px"><h2 class="section-heading">${isLocal ? "Проверка акцентов и состава" : "Вердикт судьи"}</h2></div><div class="critique-block">`;
    if (strengths.length) {
      html += `<div class="critique-row"><strong>Сильные стороны</strong><ul class="critique-list">${strengths.map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>`;
    }
    if (critical.length) {
      html += `<div class="critique-row"><strong>Что исправить</strong><ul class="critique-list critique-list--bad">${critical.map((c) => `<li>${esc(c)}</li>`).join("")}</ul></div>`;
    }
    if (revSummary) {
      html += `<div class="critique-row"><strong>Директива доработки</strong><p>${esc(revSummary)}</p></div>`;
    }
    if (evChecks.length) {
      html += `<div class="critique-row"><strong>Попадания по событиям</strong><div class="audit-list">${evChecks.map((ev) => {
        const delta = Number(ev.level_delta_db ?? 0);
        const sign = delta > 0 ? "+" : "";
        return `<div class="audit-row"><span class="audit-row__time">${Number(ev.time_sec).toFixed(2)} с</span><span>${esc(humanizeToken(ev.gesture, HIT_LABELS))}</span><span class="audit-row__delta ${ev.audible_contrast ? "audit-row__delta--ok" : "audit-row__delta--warn"}">${sign}${delta.toFixed(1)} dB</span></div>`;
      }).join("")}</div></div>`;
    }
    if (arrTracks.length) {
      html += `<div class="critique-row"><strong>Партии в проекте</strong><div class="audit-list">${arrTracks.map((tr) => {
        const presetShort = String(tr.preset || "").split(/[/\\]/).pop().replace(/\.fst$/i, "");
        return `<div class="audit-row"><span class="audit-row__time">${tr.notes} ${pluralRu(tr.notes, "нота", "ноты", "нот")}</span><span>${esc(tr.name)}${presetShort ? ` <span class="muted-inline">· ${esc(presetShort)}</span>` : ""}</span><span class="muted-inline tabular">${Number(tr.first_note_sec).toFixed(1)}–${Number(tr.last_note_end_sec).toFixed(1)} с</span></div>`;
      }).join("")}</div></div>`;
    }
    html += `</div>`;
    jBox.innerHTML = html;
  } else {
    jBox.classList.add("hidden");
    jBox.innerHTML = "";
  }

  // Score code viewer (properly width-constrained)
  const planArt = take.artifacts.score_plan;
  const sourceArt = planArt || take.artifacts.compose_py;
  const codeBlock = $("composeCodeBlock");
  $("composeDetails").open = false;
  $("composeDetailsTitle").textContent = planArt ? "План партитуры (JSON)" : "Исходник партитуры (compose.py)";
  $("composeFileLabel").textContent = planArt ? "score_plan.json" : "compose.py";
  codeBlock.textContent = "Загрузка...";
  if (sourceArt) {
    const srcUrl = `${baseArt}/${sourceArt}`;
    codeBlock.dataset.source = srcUrl;
    fetch(srcUrl)
      .then((r) => (r.ok ? r.text() : ""))
      .then((txt) => {
        if (codeBlock.dataset.source === srcUrl) codeBlock.textContent = txt || "Файл пуст";
      })
      .catch(() => {
        if (codeBlock.dataset.source === srcUrl) codeBlock.textContent = "Не удалось загрузить файл.";
      });
  } else {
    codeBlock.textContent = "Файл отсутствует.";
  }
}

// ============================================================================
// History Slide-Over Drawer & Recent Runs Strip
// ============================================================================

async function loadHistory() {
  try {
    const res = await fetch("/api/jobs");
    const data = await res.json();
    state.jobsCache = (data.jobs || []).sort((a,b) => (Date.parse(b.created_at)||0) - (Date.parse(a.created_at)||0));
    $("historyCount").textContent = String(state.jobsCache.length);
    $("historySummarySubtitle").textContent = `${state.jobsCache.length} ${pluralRu(state.jobsCache.length, "сохранённый запуск", "сохранённых запуска", "сохранённых запусков")}`;
    renderRecentRuns();
    renderHistoryList();
  } catch {
    toast("Не удалось загрузить историю", "err");
  }
}

function openHistorySheet() {
  loadHistory();
  $("historyModal").classList.remove("hidden");
  $("historyBtn").setAttribute("aria-expanded", "true");
  setTimeout(() => $("historySearchInput").focus(), 40);
}

function closeHistorySheet() {
  $("historyModal").classList.add("hidden");
  $("historyBtn").setAttribute("aria-expanded", "false");
}

function statusPillHtml(j) {
  if (j.best_score != null) {
    const s = Number(j.best_score);
    const cls = s >= 7.5 ? "status-badge--ok" : s >= 5.5 ? "status-badge--warn" : "status-badge--err";
    return `<span class="status-badge tabular ${cls}">${s.toFixed(1)}</span>`;
  }
  if (j.status === "failed") return `<span class="status-badge status-badge--err">Ошибка</span>`;
  if (j.status === "running") return `<span class="status-badge status-badge--warn">В работе</span>`;
  return `<span class="status-badge">${esc(j.status || "—")}</span>`;
}

function renderRecentRuns() {
  const box = $("recentRunsList");
  const top = state.jobsCache.slice(0, 4);
  if (top.length === 0) {
    box.innerHTML = `<div class="muted-inline" style="padding:14px 4px">Запусков пока нет — выберите отрезок и нажмите «Создать саундтрек».</div>`;
    return;
  }
  box.innerHTML = "";
  top.forEach((j) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "recent-row";
    btn.innerHTML = `
      <span class="recent-row__name">${esc(j.video_name || j.job_id)}</span>
      <span class="recent-row__sub tabular">${esc(formatRange(j.start_sec, j.end_sec))}</span>
      ${statusPillHtml(j)}
    `;
    btn.addEventListener("click", () => openHistoryJob(j));
    box.appendChild(btn);
  });
}

function renderHistoryList() {
  const box = $("historyList");
  const filtered = state.jobsCache.filter((j) => {
    if (state.historyFilter === "completed" && j.status !== "completed" && j.best_score == null) return false;
    if (state.historyFilter === "failed" && j.status !== "failed") return false;
    if (state.historyQuery) {
      const hay = `${j.video_name || ""} ${j.job_id || ""}`.toLowerCase();
      if (!hay.includes(state.historyQuery)) return false;
    }
    return true;
  });

  if (filtered.length === 0) {
    box.innerHTML = `<div class="muted-inline" style="padding:18px 8px;text-align:center">Ничего не найдено.</div>`;
    return;
  }

  box.innerHTML = "";
  filtered.forEach((j) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "history-item";
    const meta = [formatRange(j.start_sec, j.end_sec), formatShortDate(j.created_at)].filter(Boolean).join(" · ");
    btn.innerHTML = `
      <div style="min-width:0">
        <span class="history-item__title">${esc(j.video_name || j.job_id)}</span>
        <span class="history-item__meta tabular">${esc(meta)}</span>
      </div>
      ${statusPillHtml(j)}
    `;
    btn.addEventListener("click", () => openHistoryJob(j));
    box.appendChild(btn);
  });
}

async function openHistoryJob(j) {
  enterStudio();
  closeHistorySheet();
  resetJobUI();
  $("startScoringBtn").disabled = false;
  $("startScoringLabel").textContent = "Создать саундтрек";
  $("analysisContent").classList.add("hidden");
  $("analysisEmptyState").classList.remove("hidden");
  try {
    const job = await refreshJobState(j.job_id, { syncSourceVideo: true });
    if (!job) return;
    if (job.status === "running") {
      $("startScoringBtn").disabled = true;
      $("startScoringLabel").textContent = "Создаём музыку…";
      switchTab("analysis");
      subscribeJobEvents(job.job_id);
    } else if (job.takes && job.takes.length > 0 && job.status !== "failed") {
      switchTab("results");
    } else if (job.takes && job.takes.length > 0 && job.status === "failed") {
      // Partial run: show error prominently on Analysis, user can click into saved take
      switchTab("analysis");
    } else {
      switchTab("analysis");
    }
  } catch {
    toast("Ошибка при открытии запуска", "err");
  }
}

function enterStudio() {
  if (!document.body.classList.contains("home")) return;
  document.body.classList.remove("home");
  window.scrollTo(0,0);
  $("brandHomeBtn").focus({preventScroll:true});
  switchTab(state.activeTab);
}
function bindHome(){
  const hero=document.querySelector("[data-lb]");
  $("brandHomeBtn").addEventListener("click",()=>{
    document.querySelectorAll("video").forEach(video=>video.pause());
    document.body.classList.add("home");
    window.scrollTo(0,0);
    $("lbStudio").focus({preventScroll:true});
  });
  $("lbStudio").addEventListener("click",enterStudio);
  $("lbUpload").addEventListener("click",()=>$("videoUploadInput").click());
  $("lbHistory").onclick=e=>{e.preventDefault();openHistorySheet()};
  $("lbSettings").onclick=e=>{e.preventDefault();$("openSettingsBtn").click()};
  async function example(e){
    e.preventDefault();
    if(!state.jobsCache.length) await loadHistory();
    const job=state.jobsCache.find(j=>j.video_name==="film_bunny_meadow.mp4" && j.best_score!=null && j.status!=="failed");
    if(job) await openHistoryJob(job);
    else {openHistorySheet();toast("Выберите готовый саундтрек из истории");}
  }
  $("lbExample").onclick=$("lbListen").onclick=example;
  window.LightBands?.mount(hero);
}
