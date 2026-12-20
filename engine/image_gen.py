from __future__ import annotations

import gc
import os
import re
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "60")

DEFAULT_HF_CACHE = Path("/mnt/s/Video_Studio/models/hf_cache")
DEFAULT_MODEL_ID = "SG161222/Realistic_Vision_V5.1_noVAE"
DEFAULT_VAE_ID = "stabilityai/sd-vae-ft-mse"
DEFAULT_IMAGE_STEPS = 26
DEFAULT_GUIDANCE_SCALE = 6.0

DEFAULT_NEGATIVE_PROMPT = (
    "(person:1.4), (people:1.4), (human:1.4), (man:1.3), (woman:1.3), (child:1.3), (crowd:1.4), (pedestrian:1.3), "
    "(face:1.4), (portrait:1.4), (hands:1.3), (fingers:1.3), (limbs:1.3), (officer:1.3), (police uniform:1.3), "
    "(close-up face, deformed face, deformed eyes, mutated hands, extra fingers, extra limbs, distorted body), "
    "(semi-realistic, cgi, 3d, render, sketch, cartoon, drawing, anime), "
    "text, letters, numbers, words, destination sign, route board, display text, chart, graph, spreadsheet, table, ticker, newspaper, watermark, brand logo, trademark, "
    "blurry, low quality, deformed, distorted, ugly, signature, border, frame, futuristic sci-fi, nsfw"
)

ASPECT_GEN_SIZES: dict[str, tuple[int, int]] = {
    "9:16": (512, 896),
    "16:9": (768, 512),
    "web16:9": (768, 448),
    "1:1": (640, 640),
}


def _build_styled_prompt(prompt: str) -> str:
    """Wrap scene prompt with editorial framing and guarantee empty/unoccupied anchor."""
    clean = (prompt or "").strip().strip(",")
    if clean and not re.search(
        r"\b(?:empty|unoccupied|vacant|deserted)\b", clean, flags=re.IGNORECASE
    ):
        clean = f"empty unoccupied scene, {clean}"
    return (
        f"RAW candid editorial photo, {clean}, 35mm lens, "
        "natural cinematic lighting, sharp focus, authentic documentary colors"
    )


def generate_images_batch(
    prompts: list[tuple[str, Path]],
    fmt: str = "9:16",
    model_id: str = DEFAULT_MODEL_ID,
    steps: int = DEFAULT_IMAGE_STEPS,
    guidance_scale: float = DEFAULT_GUIDANCE_SCALE,
    seed_base: int = 42,
) -> list[Path]:
    """Generate a batch of local photorealistic illustrations on GTX 1070 (FP32, NaN-safe)."""
    if not prompts:
        return []

    cache_dir = DEFAULT_HF_CACHE
    cache_dir.mkdir(parents=True, exist_ok=True)
    os.environ["HF_HOME"] = str(cache_dir)
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "60")

    import torch
    from diffusers import (
        AutoencoderKL,
        DPMSolverMultistepScheduler,
        StableDiffusionPipeline,
    )

    width, height = ASPECT_GEN_SIZES.get(fmt, (512, 768))
    device = "cuda" if torch.cuda.is_available() else "cpu"

    print(f"[image_gen] Loading {model_id} on {device} (FP32 safe mode)...", flush=True)
    t_load = time.time()
    if model_id == DEFAULT_MODEL_ID:
        vae = AutoencoderKL.from_pretrained(
            "stabilityai/sd-vae-ft-mse",
            revision="31f26fdeee1355a5c34592e401dd41e45d25a493",
            torch_dtype=torch.float32,
            cache_dir=str(cache_dir),
        )
        pipe = StableDiffusionPipeline.from_pretrained(
            "SG161222/Realistic_Vision_V5.1_noVAE",
            revision="1e9f017a7b1eaefb63a1900ea6c5953d2739fd21",
            vae=vae,
            torch_dtype=torch.float32,
            safety_checker=None,
            requires_safety_checker=False,
            cache_dir=str(cache_dir),
        )
    else:
        pipe = StableDiffusionPipeline.from_pretrained(
            model_id,
            revision="main",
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
            styled_prompt = _build_styled_prompt(prompt)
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
            if out_path.suffix.lower() == ".webp":
                if fmt == "web16:9" and img.size == (768, 448):
                    img = img.crop((0, 8, 768, 440))
                img.save(out_path, "WEBP", quality=84, method=6)
            else:
                img.save(out_path, "PNG")
            print(
                f"[image_gen] Saved {out_path.name} ({img.size[0]}x{img.size[1]}) in {time.time() - t0:.1f}s",
                flush=True,
            )
            outputs.append(out_path)
    finally:
        del pipe
        gc.collect()
        if device == "cuda":
            torch.cuda.empty_cache()

    return outputs
