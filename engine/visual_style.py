from __future__ import annotations

from datetime import datetime
from typing import Any

VALID_LAYOUTS = (
    "broadcast_card",
    "split_editorial",
    "headline_kinetic",
    "terminal_pulse",
)

LAYOUT_ROTATIONS: dict[str, tuple[str, ...]] = {
    "hessen": ("split_editorial", "headline_kinetic", "broadcast_card"),
    "hessen_jobs": ("broadcast_card", "split_editorial", "headline_kinetic"),
    "crypto": (
        "terminal_pulse",
        "headline_kinetic",
        "split_editorial",
        "broadcast_card",
    ),
    "generic": ("split_editorial", "broadcast_card", "headline_kinetic"),
}

TRANSITION_ROTATIONS: tuple[str, ...] = (
    "slide_up",
    "wipe_left",
    "zoom_punch",
    "crossfade",
)

SUBTITLE_ROTATIONS: tuple[str, ...] = ("kinetic", "pill")

COUNTER_PREFIXES: dict[str, str] = {
    "hessen": "THEMA",
    "hessen_jobs": "JOB",
    "crypto": "SIGNAL",
    "generic": "STORY",
}

PALETTE_ROTATIONS: dict[str, tuple[dict[str, str], ...]] = {
    "hessen": (
        # Classic Hessen Editorial Crimson + Warm Amber
        {
            "bgTop": "#0B1220",
            "bgBottom": "#111C33",
            "accent": "#DC2626",
            "accentSecondary": "#F59E0B",
        },
        # Deep Slate Cobalt + Sky Blue
        {
            "bgTop": "#091322",
            "bgBottom": "#0F223D",
            "accent": "#2563EB",
            "accentSecondary": "#38BDF8",
        },
        # Editorial Burgundy + Gold
        {
            "bgTop": "#120D1D",
            "bgBottom": "#1D1430",
            "accent": "#E11D48",
            "accentSecondary": "#FBBF24",
        },
    ),
    "hessen_jobs": (
        # Career Emerald + Bright Cyan (clearly distinct from Hessen News!)
        {
            "bgTop": "#071816",
            "bgBottom": "#0C2926",
            "accent": "#10B981",
            "accentSecondary": "#22D3EE",
        },
        # Modern Teal + Lime Accent
        {
            "bgTop": "#08171F",
            "bgBottom": "#0D2735",
            "accent": "#0D9488",
            "accentSecondary": "#34D399",
        },
        # Fresh Indigo + Mint
        {
            "bgTop": "#0C1226",
            "bgBottom": "#142042",
            "accent": "#0EA5E9",
            "accentSecondary": "#10B981",
        },
    ),
    "crypto": (
        # Bitcoin Gold + Electric Cyan
        {
            "bgTop": "#070C17",
            "bgBottom": "#0E172A",
            "accent": "#F59E0B",
            "accentSecondary": "#38BDF8",
        },
        # Cyber Emerald + Gold
        {
            "bgTop": "#061214",
            "bgBottom": "#0B2024",
            "accent": "#10B981",
            "accentSecondary": "#FBBF24",
        },
        # Electric Blue + Amber
        {
            "bgTop": "#070E1F",
            "bgBottom": "#0F1D3A",
            "accent": "#3B82F6",
            "accentSecondary": "#F59E0B",
        },
    ),
}


def resolve_daily_visual_recipe(
    domain_style: str,
    dt: datetime,
    base_theme: dict[str, str],
    layout_override: str = "auto",
) -> dict[str, Any]:
    """Deterministically rotate layout, palette, transitions, and subtitles by date & channel."""
    day_num = dt.toordinal()
    domain = domain_style if domain_style in LAYOUT_ROTATIONS else "generic"

    layouts = LAYOUT_ROTATIONS[domain]
    if layout_override in VALID_LAYOUTS:
        layout_variant = layout_override
    else:
        layout_variant = layouts[day_num % len(layouts)]

    # Offset subtitle/transition cycle by channel so same-day uploads feel fresh
    domain_offset = {"hessen": 0, "hessen_jobs": 1, "crypto": 2}.get(domain, 0)
    subtitle_style = SUBTITLE_ROTATIONS[
        (day_num + domain_offset) % len(SUBTITLE_ROTATIONS)
    ]
    transition_style = TRANSITION_ROTATIONS[
        (day_num + domain_offset) % len(TRANSITION_ROTATIONS)
    ]

    theme = {
        "bgTop": base_theme.get("bg_top", base_theme.get("bgTop", "#0B1220")),
        "bgBottom": base_theme.get("bg_bottom", base_theme.get("bgBottom", "#111C33")),
        "accent": base_theme.get("accent", "#2563EB"),
        "accentSecondary": base_theme.get(
            "accent_secondary", base_theme.get("accentSecondary", "#38BDF8")
        ),
        "cardBg": base_theme.get("card_bg", base_theme.get("cardBg", "#0F172A")),
        "textPrimary": base_theme.get(
            "text_primary", base_theme.get("textPrimary", "#F8FAFC")
        ),
        "textSecondary": base_theme.get(
            "text_secondary", base_theme.get("textSecondary", "#CBD5E1")
        ),
    }
    palettes = PALETTE_ROTATIONS.get(domain)
    if palettes:
        theme.update(palettes[day_num % len(palettes)])

    return {
        "layoutVariant": layout_variant,
        "subtitleStyle": subtitle_style,
        "transitionStyle": transition_style,
        "storyCounterPrefix": COUNTER_PREFIXES.get(domain, "STORY"),
        "theme": theme,
    }
