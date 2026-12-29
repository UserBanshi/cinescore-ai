-- Optional Supabase persistence schema for CineScore AI (backend/supabase_store.py)
-- The backend accesses these tables strictly server-side using SUPABASE_SERVICE_ROLE_KEY.
-- Row Level Security is enabled with no public policies so anon/client keys cannot read or modify data.

create table if not exists public.cinescore_videos (
    video_id text primary key,
    filename text not null,
    source text not null check (source in ('sample', 'upload')),
    duration_sec double precision,
    width integer,
    height integer,
    fps double precision,
    has_audio boolean not null default false,
    meta jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create table if not exists public.cinescore_jobs (
    job_id text primary key,
    video_id text references public.cinescore_videos(video_id) on delete set null,
    video_name text,
    status text not null default 'running',
    stage text not null default 'analysis',
    start_sec double precision not null default 0,
    end_sec double precision not null default 0,
    max_rounds integer not null default 3,
    is_loop boolean not null default false,
    director_note text not null default '',
    style_preset text not null default 'auto',
    density text not null default 'minimal',
    lead_voice text not null default 'auto',
    bpm_override double precision,
    keep_source_audio boolean not null default false,
    profile text,
    best_take integer,
    best_score double precision,
    quality_passed boolean not null default false,
    elapsed_sec double precision,
    error text,
    payload jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists idx_cinescore_jobs_created_at
    on public.cinescore_jobs (created_at desc);

create index if not exists idx_cinescore_jobs_video_id
    on public.cinescore_jobs (video_id);

alter table public.cinescore_videos enable row level security;
alter table public.cinescore_jobs enable row level security;
