<p align="center">
  <strong>🇷🇺 Русский</strong> &nbsp;|&nbsp; <a href="README.en.md"><strong>🇬🇧 English</strong></a>
</p>

<p align="center">
  <a href="#-демонстрация">
    <img src="CineScore-film-cover.png" alt="CineScore AI — Нажмите, чтобы смотреть демонстрацию" width="100%" />
  </a>
</p>

<h1 align="center">CineScore AI</h1>

<p align="center">
  <strong>Локальная веб-студия для автоматического создания живого кинематографичного саундтрека под видео</strong><br/>
  Сцены из фильмов · Трейлеры · Геймплей · Экспорт видео, MP3/WAV и редактируемого проекта FL Studio
</p>

<p align="center">
  <a href="#-демонстрация">
    <img src="https://img.shields.io/badge/▶_Смотреть_демо-CineScore--film.mp4-7C3AED?style=for-the-badge" alt="Смотреть демо" />
  </a>
  &nbsp;
  <a href="https://marozby.top/">
    <img src="https://img.shields.io/badge/Сайт-marozby.top-0EA5E9?style=for-the-badge" alt="Сайт marozby.top" />
  </a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Backend-FastAPI_%2B_SSE-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Audio-Multi--Sampled_Acoustic-7C3AED?style=flat-square" alt="Multi-Sampled Acoustic" />
  <img src="https://img.shields.io/badge/DSP-Pedalboard-3B82F6?style=flat-square" alt="Pedalboard" />
  <img src="https://img.shields.io/badge/DAW-FL_Studio_%2F_MIDI_Type_1-F97316?style=flat-square" alt="FL Studio" />
  <img src="https://img.shields.io/badge/Analysis-4--Layer_Video_Pipeline-6366F1?style=flat-square" alt="4-Layer Pipeline" />
</p>

<p align="center">
  <a href="#-демонстрация">Демо</a> ·
  <a href="#-как-работает-пайплайн">Пайплайн</a> ·
  <a href="#-стили-и-композиция">Стили</a> ·
  <a href="#-живой-аудиорендер">Аудиорендер</a> ·
  <a href="#-сведение-qa-и-критик">QA и критик</a> ·
  <a href="#-веб-интерфейс-и-экспорт">Экспорт</a> ·
  <a href="#-быстрый-старт">Запуск</a> ·
  <a href="https://marozby.top/">Сайт</a>
</p>

---

> [!NOTE]
> **Открытый исходный код (MIT)** — локальный бэкенд (`FastAPI`), фронтенд, 4-слойный анализатор видео, органический композитор и рендер. **Работает без FL Studio из коробки** (встроенный акустический синтезатор + `pedalboard` DSP + экспорт `MP4`/`WAV`/`MP3`/`MIDI Type 1`). При наличии локального FL Studio автоматически подключаются мультисэмплы и экспорт редактируемого `project.flp`.

---

## 🎬 Демонстрация


https://github.com/user-attachments/assets/1873ba38-7b65-4e83-9ce1-03122585e256


<p align="center">
  <a href="https://github.com/UserBanshi/cinescore-ai/raw/main/CineScore-film.mp4">
    <img src="https://img.shields.io/badge/Скачать_Full_HD-1080p_(17.4_MB)-1E293B?style=for-the-badge" alt="Скачать MP4" />
  </a>
</p>

---

## ⚙️ Как работает пайплайн

CineScore AI превращает любую видеосцену в многодорожечный саундтрек, синхронизированный с монтажом, движением камеры, паузами и речью.

| Шаг | Этап | Результат |
| :---: | :--- | :--- |
| **1** | **Загрузка и обрезка сцены** | Выбор ролика, лента кадров, lossless-копирование или быстрая нарезка |
| **2** | **4-слойный анализ видео** | `Visual` · `Kinetic` · `Acoustic` · `Semantic` (с локальным фолбэком) |
| **3** | **Композиция** | Облачный LLM-скрипт на DSL или локальный `organic_composer` (6 стилей) |
| **4** | **Живой аудиорендер** | Автоматически: мультисэмплы FL Studio или встроенный автономный синтезатор + `pedalboard` DSP |
| **5** | **Сведение, QA и критик** | Синхронизация, дакинг под речь, LUFS / True Peak, графики и оценка |
| **6** | **Экспорт** | Готовое видео `MP4`, `WAV / MP3`, `FLP`, `MIDI Type 1`, `presets.zip` |

### 1. Загрузка и обрезка сцены (`video_utils.py`)
- Выбор ролика из библиотеки или загрузка собственного файла.
- Интерактивный таймлайн с **лентой кадров (filmstrip)**.
- Для полных MP4 используется быстрый lossless-копир (`-c copy`), для обрезанных фрагментов — `libx264 veryfast`.

### 2. 4-слойный анализ видео (`backend/analyzers/`)

| Слой | Что измеряет | Зачем это нужно музыке |
| :--- | :--- | :--- |
| **Layer 1 · Visual** | Цвет, температура, контраст и кривая «визуального давления» | Определяет лад, тембровую окраску и общую драматургию |
| **Layer 2 · Kinetic** | Оптический поток, тряска камеры, склейки и микрофризы (`sudden_tension`) | Синхронизирует удары, смены фактуры, нарастания и акценты |
| **Layer 3 · Acoustic** | RMS, детекция речи (VAD) и эмоциональные паузы | Автоматически прореживает музыку под диалоги и оставляет воздух |
| **Layer 4 · Semantic** | Разбор ключевых кадров через **NVIDIA NIM / OpenRouter** | Понимает жанр и контекст сцены; при недоступности API срабатывает локальный фолбэк по слоям 1–3 |

---

## 🎼 Стили и композиция

Поддерживаются два режима создания партитуры (`composer.py` / `organic_composer.py` / `score_plan.py`):

- **Облачный режим** — LLM пишет безопасный Python-скрипт на музыкальном DSL с поддержкой `strum_chord`, `CC11` (экспрессия), `CC64` (педаль) и `set_tremolo`.
- **Локальный органический композитор** (`organic_composer.py`) — понимает `director_note` **на русском и английском языках** и строит трёхактную форму с учётом тишины, дыхания и развития мотивов.

### Доступные пресеты

| Стиль | Характер и звучание |
| :--- | :--- |
| `bass_to_strings_elegy` | Напряжённые басы → строгие струнные → грустная элегическая кульминация |
| `tlou_guitar_cello` | Камерная гитара в размере **6/8** + выразительная виолончель (в духе *The Last of Us* / *True Detective*) |
| `sicario_minimal_dread` | Глубокая тишина, низкий контрабасовый дроун, редкие импульсы и холодный саспенс |
| `noir_piano_rain` | Одинокое тёмное фортепиано, далёкое тремоло-гитара и сдержанные струнные |
| `tense_pulse_percussion` | Живые томы/римы и приглушённый остинатный пульс баса и гитары |
| `ambient_cinematic` | Широкие смычковые струнные, далёкое дыхание хора и разреженное пространство |

---

## 🎹 Живой аудиорендер

По умолчанию используется **`CINESCORE_RENDERER=organic`** (`organic_renderer.py`):

- **Работа без FL Studio (из коробки, Windows / Linux / macOS)** — если FL Studio не установлен, автоматически включается встроенный автономный акустический синтезатор (бас, гитары, фортепиано, смычковые струнные, хор, ударные, кино-эффекты) с той же студийной цепочкой `pedalboard`, а на выходе доступны `scored_video.mp4`, `WAV`/`MP3` и `score.mid`.
- **С локальным FL Studio (опционально)** — если указан `FL_STUDIO_DIR` и найдены сэмплы, движок автоматически переключается на мультисэмплированные акустические инструменты FL Studio и дополнительно экспортирует редактируемый `project.flp` + `.fst` пресеты.

### Мультисэмплированные акустические инструменты FL Studio (опционально)

| Группа | Инструменты |
| :--- | :--- |
| **Басы** | `Acoustic Bass`, `Ibanez` |
| **Гитары** | `Classical Acoustic`, `Piezo`, `Jazz`, `Strat Mute`, `Strat Tremelo` |
| **Клавишные** | `Close Grand` |
| **Оркестр и хор** | `VRZ Strings Solo`, `Strings Section`, `Woodwind`, `Choir Ooh/Ahh` |
| **Ударные** | `HQ Jazz Kit`, `Groove Bias` |

### Студийная DSP-цепочка (`pedalboard`)
`EQ` → `Reverb` → `Delay` → `Chorus` → `Stereo Tremolo` → `лёгкая плёночная сатурация` → `Compression` → `Limiter`

При необходимости доступен альтернативный режим рендера напрямую через **`FL64.exe`** (`CINESCORE_RENDERER=fl_studio`).

---

## 🎚 Сведение, QA и критик

- **Финальное сведение (`flp_engine.py`)** — точная синхронизация аудио с видео, опциональный микс с оригинальной дорожкой и автоматический **дакинг под речь**.
- **Технический контроль (`audio_qa.py`)** — измерение **LUFS** и **True Peak**, генерация графиков синхронизации (`alignment_chart.png`) и спектрограммы (`spectrogram.png`).
- **Независимая оценка (`critic.py`)** — объективный разбор дублей; при сбое облачных моделей включается честный локальный чекер без завышения оценки.

---

## 🖥 Веб-интерфейс и экспорт

- **Стек**: `FastAPI` + `SSE` (живой лог всех этапов в реальном времени) на бэкенде; чистый `HTML / CSS / JS` на фронтенде (тёмная тема, `Onest` + `IBM Plex Mono`).
- **Локальный запуск**: `http://127.0.0.1:8765`.
- **Управление генерацией**: стиль/вайб (по умолчанию *По сцене*), плотность, главный голос, BPM, `director_note`, переключатель оригинального звука видео, режим бесшовного лупа.
- **Кастомный кино-плеер**: стеклянная панель управления, скраббер и синхронный тумблер **Сгенерированная / Микс / Оригинал** с независимыми ползунками громкости музыки и оригинала.

### Готовые артефакты экспорта

| Файл | Описание |
| :--- | :--- |
| `scored_video.mp4` | Готовое видео с синхронизированным саундтреком |
| `soundtrack_synced.wav` / `.mp3` | Финальная дорожка (`MP3 320 kbps` и lossless `WAV`) |
| `project.flp` | Редактируемый проект для **FL Studio** *(создаётся при наличии установленного FL Studio)* |
| `score.mid` | MIDI **Type 1** с контроллерами `CC11` / `CC64` и корректным размером **6/8** |
| `presets.zip` | Архив пресетов для инструментов |
| `alignment_chart.png` | График синхронизации музыки с динамикой сцены |
| `spectrogram.png` | Спектрограмма итогового аудио |

---

## 🚀 Быстрый старт

```bash
git clone https://github.com/UserBanshi/cinescore-ai.git
cd cinescore-ai
python -m venv .venv
.venv\Scripts\activate  # Linux/macOS: source .venv/bin/activate
pip install -r requirements-server.txt
copy .env.example .env  # Linux/macOS: cp .env.example .env
uvicorn backend.app:app --host 127.0.0.1 --port 8765
```

Откройте `http://127.0.0.1:8765`. Для облачного анализа и композиции укажите `OPENROUTER_API_KEY` (или `NVIDIA_API_KEYS`) в `.env`; для полностью локальной работы без API-ключей задайте `CINESCORE_LOCAL_COMPOSER=1`.

> [!TIP]
> Сервер рассчитан на локальный запуск (`127.0.0.1`). Если планируете разворачивать его в сети, закройте доступ reverse-proxy с авторизацией и оставьте `ALLOW_RUNTIME_KEY_UPDATE=0`.

### Структура репозитория

```text
├── backend/
│   ├── app.py               # FastAPI + SSE сервер
│   ├── config.py            # Профили моделей и пути (FL Studio, .env)
│   ├── llm_client.py        # Клиент OpenRouter / NVIDIA NIM
│   ├── supabase_store.py    # Опциональное хранилище Supabase
│   ├── analyzers/           # 4-слойный анализ видео (Visual/Kinetic/Acoustic/Semantic)
│   ├── ai/                  # Оркестратор, композитор, критик и промпты
│   └── music/               # DSL, organic_composer, organic_renderer, flp_engine, audio_qa
├── frontend/                # Чистый HTML / CSS / JS интерфейс
├── samples/                 # Демо-фрагменты CC BY 3.0 (Sintel, Big Buck Bunny)
├── supabase/
│   └── schema.sql           # Опциональная SQL-схема таблиц Supabase
├── tools/                   # Скрипты аудита пресетов, бенчмарков и smoke-теста
├── .env.example             # Шаблон переменных окружения
├── LICENSE                  # MIT License
├── requirements.txt
└── requirements-server.txt
```

## 📄 Лицензия

Код проекта распространяется под лицензией [MIT](LICENSE). Демо-видеофрагменты в папке `samples/` распространяются под лицензией CC BY 3.0 (подробности в [`samples/FILM_SOURCES.md`](samples/FILM_SOURCES.md)).

---

<p align="center">
  <sub>CineScore AI · <a href="https://marozby.top/">marozby.top</a></sub>
</p>
