"""Multi-video end-to-end benchmark & prompt-tuning runner for CineScore AI."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.ai.critic import QUALITY_TARGET
from backend.ai.orchestrator import run_scoring_job
from backend.config import MODEL_PROFILE, RUNS_DIR, SAMPLES_DIR


def main():
    parser = argparse.ArgumentParser(description="Render and grade CineScore AI soundtracks for sample videos.")
    parser.add_argument("--api-key", default=None, help="OpenRouter API key (overrides .env)")
    parser.add_argument("--profile", default=None, help="Model profile: openrouter_pro | openrouter_mistral | openrouter_free")
    parser.add_argument("--rounds", type=int, default=3, help="Max critic refinement rounds per video")
    parser.add_argument("--samples", nargs="*", default=None, help="Specific sample filenames to test")
    args = parser.parse_args()

    all_mp4s = sorted(SAMPLES_DIR.glob("*.mp4"))
    if args.samples is not None:
        missing = set(args.samples) - {p.name for p in all_mp4s}
        if missing:
            parser.error(f"Unknown sample(s): {', '.join(sorted(missing))}")
        all_mp4s = [p for p in all_mp4s if p.name in args.samples]

    if not all_mp4s:
        print("No .mp4 samples found in", SAMPLES_DIR)
        sys.exit(1)

    profile = args.profile or MODEL_PROFILE
    target = "local score checks" if profile == "openrouter_free" else f"{QUALITY_TARGET}/10"
    print(f"Running benchmark on {len(all_mp4s)} videos (target={target}, max_rounds={args.rounds}, profile={profile})...")
    summary = []
    for mp4 in all_mp4s:
        job_id = f"bench_{mp4.stem}_{int(time.time())}_{uuid4().hex[:6]}"
        run_dir = RUNS_DIR / job_id
        print(f"\n>>> Benchmarking: {mp4.name} -> {job_id}")
        try:
            res = run_scoring_job(
                job_id=job_id,
                video_path=mp4,
                start_sec=0.0,
                end_sec=0.0,
                run_dir=run_dir,
                max_rounds=args.rounds,
                is_loop=False,
                api_key=args.api_key,
                profile=args.profile,
                emit=lambda ev, d: print(f"  [{ev}] {d}"),
            )
        except Exception as exc:
            summary.append({"video": mp4.name, "job_id": job_id, "passed": False, "error": str(exc)})
            continue
        best = next((t for t in res["takes"] if t["take"] == res["best_take"]), None)
        summary.append({
            "video": mp4.name,
            "job_id": job_id,
            "takes": len(res["takes"]),
            "best_take": res["best_take"],
            "best_score": best["overall_score"] if best else 0,
            "passed": best["passed"] if best else False,
            "scores": [t["overall_score"] for t in res["takes"]],
            "audio_evaluator": best["critic"]["audio_ear_report"].get("_model_used") if best else None,
            "refinement_error": res.get("refinement_error"),
            "usage": res["usage"],
        })

    print("\n=== BENCHMARK SUMMARY ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if all(item["passed"] for item in summary) else 1


if __name__ == "__main__":
    sys.exit(main())
