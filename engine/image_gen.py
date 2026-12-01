from __future__ import annotations

import gc
import os
import time
from pathlib import Path

DEFAULT_HF_CACHE = Path("/mnt/s/Video_Studio/models/hf_cache")
DEFAULT_MODEL_ID = "Lykon/dreamshaper-8"

DEFAULT_NEGATIVE_PROMPT = (
    "text, watermark, logo, letters, words, blurry, low quality, deformed, distorted, "
    "extra limbs, ugly, cartoon watermark, signature, border, frame, nsfw"
)

ASPECT_GEN_SIZES: dict[str, tuple[int, int]] = {
    "9:16": (512, 768),
    "16:9": (768, 512),
    "1:1": (640, 640),
}


def generate_images_batch(
    prompts: list[tuple[str, Path]],
    fmt: str = "9:16",
    model_id: str = DEFAULT_MODEL_ID,
    steps: int = 20,
    guidance_scale: float = 7.2,
    seed_base: int = 42,
) -> list[Path]:
    """Generate a batch of local AI illustrations on GTX 1070 (FP32, NaN-safe)."""
    if not prompts:
        return []

    cache_dir = DEFAULT_HF_CACHE
    cache_dir.mkdir(parents=True, exist_ok=True)
    os.environ["HF_HOME"] = str(cache_dir)

    import torch
    from diffusers import DPMSolverMultistepScheduler, StableDiffusionPipeline

    width, height = ASPECT_GEN_SIZES.get(fmt, (512, 768))
    device = "cuda" if torch.cuda.is_available() else "cpu"

    print(f"[image_gen] Loading {model_id} on {device} (FP32 safe mode)...", flush=True)
    t_load = time.time()
    pipe = StableDiffusionPipeline.from_pretrained(
        model_id,
        torch_dtype=torch.float32,
        safety_checker=None,
        requires_safety_checker=False,
        cache_dir=str(cache_dir),
    )
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(
        pipe.scheduler.config,
        algorithm_type="dpmsolver++",
        final_sigmas_type="sigma_min",
        use_karras_sigmas=True,
    )
    pipe = pipe.to(device)
    pipe.enable_attention_slicing()
    pipe.enable_vae_slicing()
    print(f"[image_gen] Model ready in {time.time() - t_load:.1f}s", flush=True)

    outputs: list[Path] = []
    try:
        for idx, (prompt, out_path) in enumerate(prompts):
            t0 = time.time()
            gen = torch.Generator(device=device).manual_seed(seed_base + idx * 101)
            styled_prompt = (
                f"{prompt}, cinematic editorial photography, German regional news aesthetic, "
                "sharp focus, rich natural lighting, high detail, 8k, no text"
            )
            result = pipe(
                prompt=styled_prompt,
                negative_prompt=DEFAULT_NEGATIVE_PROMPT,
                width=width,
                height=height,
                num_inference_steps=steps,
                guidance_scale=guidance_scale,
                generator=gen,
            )
            img = result.images[0]
            out_path.parent.mkdir(parents=True, exist_ok=True)
            img.save(out_path, "PNG")
            print(f"[image_gen] Saved {out_path.name} ({width}x{height}) in {time.time() - t0:.1f}s", flush=True)
            outputs.append(out_path)
    finally:
        del pipe
        gc.collect()
        if device == "cuda":
            torch.cuda.empty_cache()

    return outputs
