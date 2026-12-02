from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from .schema import SceneSpec, ThemeConfig, VideoProject

FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]
FONT_REG_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
]


def _pick_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont:
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def hex_to_rgba(hex_color: str, alpha: int) -> tuple[int, int, int, int]:
    r, g, b = hex_to_rgb(hex_color)
    return (r, g, b, alpha)


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int, max_lines: int = 5) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    cur: list[str] = []
    for w in words:
        test = " ".join(cur + [w])
        bbox = draw.textbbox((0, 0), test, font=font)
        if cur and (bbox[2] - bbox[0]) > max_width:
            lines.append(" ".join(cur))
            cur = [w]
            if len(lines) >= max_lines - 1:
                break
        else:
            cur.append(w)

    # Handle remaining words if we hit max_lines - 1
    used = sum(len(line.split()) for line in lines)
    rem = words[used:]
    if rem:
        last_line = " ".join(rem)
        while draw.textbbox((0, 0), last_line, font=font)[2] > max_width and len(last_line) > 8:
            last_line = last_line[:-4].rstrip() + "..."
        lines.append(last_line)
    elif cur:
        lines.append(" ".join(cur))

    return lines[:max_lines]


def create_fallback_background(out_path: Path, width: int, height: int, theme: ThemeConfig) -> Path:
    top = hex_to_rgb(theme.bg_top)
    bot = hex_to_rgb(theme.bg_bottom)
    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / max(height - 1, 1)
        r = int(top[0] * (1 - t) + bot[0] * t)
        g = int(top[1] * (1 - t) + bot[1] * t)
        b = int(top[2] * (1 - t) + bot[2] * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Subtle accent glow circles
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    ar, ag, ab = hex_to_rgb(theme.accent)
    sr, sg, sb = hex_to_rgb(theme.accent_secondary)
    od.ellipse([int(-width * 0.2), int(-height * 0.08), int(width * 0.65), int(height * 0.35)], fill=(ar, ag, ab, 42))
    od.ellipse([int(width * 0.35), int(height * 0.60), int(width * 1.25), int(height * 1.05)], fill=(sr, sg, sb, 36))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")
    return out_path


def _paste_rounded_logo(canvas: Image.Image, logo_path: str, x: int, y: int, size: int) -> bool:
    if not logo_path or not Path(logo_path).exists():
        return False
    try:
        logo = Image.open(logo_path).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
        mask = Image.new("L", (size, size), 0)
        md = ImageDraw.Draw(mask)
        md.rounded_rectangle([0, 0, size, size], radius=max(size // 5, 10), fill=255)
        canvas.paste(logo, (x, y), mask)
        return True
    except Exception:
        return False


def _draw_gradient_scrim(canvas: Image.Image, theme: ThemeConfig, top_alpha: int = 125, mid_alpha: int = 80, bot_alpha: int = 230) -> None:
    width, height = canvas.size
    cr, cg, cb = hex_to_rgb(theme.card_bg)
    scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    for y in range(height):
        frac = y / max(height - 1, 1)
        if frac < 0.28:
            t = frac / 0.28
            a = int(top_alpha * (1 - t) + mid_alpha * t)
        else:
            t = (frac - 0.28) / 0.72
            a = int(mid_alpha * (1 - t) + bot_alpha * t)
        sd.line([(0, y), (width, y)], fill=(cr, cg, cb, a))
    canvas.alpha_composite(scrim)


def _draw_top_chrome(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    project: VideoProject,
    scene_idx: int,
    total_scenes: int,
) -> None:
    w, h = canvas.size
    is_vertical = h > w
    pad_x = 64 if is_vertical else 72
    bar_y = 48 if is_vertical else 34

    # Segmented progress bar across top
    gap = 12
    usable_w = w - 2 * pad_x
    seg_w = (usable_w - gap * (total_scenes - 1)) / max(total_scenes, 1)
    for i in range(total_scenes):
        x1 = int(pad_x + i * (seg_w + gap))
        x2 = int(x1 + seg_w)
        fill = hex_to_rgba(project.theme.accent, 245) if i <= scene_idx else (255, 255, 255, 70)
        draw.rounded_rectangle([x1, bar_y, x2, bar_y + 8], radius=4, fill=fill)

    # Header bar (logo + brand + date pill)
    header_y = bar_y + 34
    logo_size = 58 if is_vertical else 50
    has_logo = _paste_rounded_logo(canvas, project.logo_path, pad_x, header_y, logo_size)
    text_x = pad_x + (logo_size + 18 if has_logo else 0)

    f_brand = _pick_font(FONT_BOLD_CANDIDATES, 32 if is_vertical else 28)
    f_date = _pick_font(FONT_BOLD_CANDIDATES, 24 if is_vertical else 22)

    draw.text((text_x, header_y + 12), project.brand_name.upper(), font=f_brand, fill=hex_to_rgba(project.theme.text_primary, 245))

    if project.date_label:
        db = draw.textbbox((0, 0), project.date_label, font=f_date)
        dw = db[2] - db[0]
        pill_w = dw + 36
        pill_h = 44
        px1 = w - pad_x - pill_w
        py1 = header_y + 7
        draw.rounded_rectangle(
            [px1, py1, px1 + pill_w, py1 + pill_h],
            radius=22,
            fill=hex_to_rgba(project.theme.card_bg, 195),
            outline=hex_to_rgba(project.theme.text_secondary, 90),
            width=2,
        )
        draw.text((px1 + 18, py1 + 9), project.date_label, font=f_date, fill=hex_to_rgba(project.theme.text_primary, 240))


def render_scene_overlay(
    project: VideoProject,
    scene: SceneSpec,
    scene_idx: int,
    total_scenes: int,
    out_path: Path,
) -> Path:
    w, h = project.resolution
    is_vertical = h > w
    theme = project.theme
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    if scene.kind == "intro":
        _draw_gradient_scrim(canvas, theme, top_alpha=175, mid_alpha=170, bot_alpha=235)
    elif scene.kind == "outro":
        _draw_gradient_scrim(canvas, theme, top_alpha=185, mid_alpha=195, bot_alpha=240)
    else:
        _draw_gradient_scrim(canvas, theme, top_alpha=120, mid_alpha=95, bot_alpha=235)

    draw = ImageDraw.Draw(canvas)
    _draw_top_chrome(canvas, draw, project, scene_idx, total_scenes)

    pad_x = 64 if is_vertical else 96

    if scene.kind == "intro":
        logo_size = 156 if is_vertical else 128
        ly = int(h * 0.25) if is_vertical else int(h * 0.19)
        _paste_rounded_logo(canvas, project.logo_path, (w - logo_size) // 2, ly, logo_size)

        y = ly + logo_size + 42
        if scene.badge:
            f_badge = _pick_font(FONT_BOLD_CANDIDATES, 30 if is_vertical else 26)
            bb = draw.textbbox((0, 0), scene.badge.upper(), font=f_badge)
            bw = bb[2] - bb[0] + 48
            bh = 52
            bx = (w - bw) // 2
            draw.rounded_rectangle([bx, y, bx + bw, y + bh], radius=26, fill=hex_to_rgba(theme.accent, 245))
            draw.text((bx + 24, y + 10), scene.badge.upper(), font=f_badge, fill=(255, 255, 255, 255))
            y += bh + 38

        f_title = _pick_font(FONT_BOLD_CANDIDATES, 74 if is_vertical else 66)
        title_lines = wrap_text(draw, scene.title, f_title, w - 2 * pad_x, max_lines=4)
        for line in title_lines:
            lb = draw.textbbox((0, 0), line, font=f_title)
            lw = lb[2] - lb[0]
            draw.text(((w - lw) // 2 + 2, y + 3), line, font=f_title, fill=(0, 0, 0, 140))
            draw.text(((w - lw) // 2, y), line, font=f_title, fill=hex_to_rgba(theme.text_primary, 255))
            y += (lb[3] - lb[1]) + 22

        if scene.body:
            y += 14
            f_sub = _pick_font(FONT_REG_CANDIDATES, 38 if is_vertical else 32)
            sub_lines = wrap_text(draw, scene.body, f_sub, w - 2 * pad_x - 40, max_lines=3)
            for line in sub_lines:
                lb = draw.textbbox((0, 0), line, font=f_sub)
                lw = lb[2] - lb[0]
                draw.text(((w - lw) // 2, y), line, font=f_sub, fill=hex_to_rgba(theme.text_secondary, 245))
                y += (lb[3] - lb[1]) + 16

    elif scene.kind == "outro":
        logo_size = 152 if is_vertical else 124
        ly = int(h * 0.25) if is_vertical else int(h * 0.20)
        _paste_rounded_logo(canvas, project.logo_path, (w - logo_size) // 2, ly, logo_size)

        y = ly + logo_size + 46
        f_title = _pick_font(FONT_BOLD_CANDIDATES, 64 if is_vertical else 58)
        for line in wrap_text(draw, scene.title or project.brand_name, f_title, w - 2 * pad_x, max_lines=3):
            lb = draw.textbbox((0, 0), line, font=f_title)
            lw = lb[2] - lb[0]
            draw.text(((w - lw) // 2, y), line, font=f_title, fill=hex_to_rgba(theme.text_primary, 255))
            y += (lb[3] - lb[1]) + 20

        if scene.body:
            y += 12
            f_sub = _pick_font(FONT_REG_CANDIDATES, 36 if is_vertical else 30)
            for line in wrap_text(draw, scene.body, f_sub, w - 2 * pad_x - 40, max_lines=3):
                lb = draw.textbbox((0, 0), line, font=f_sub)
                lw = lb[2] - lb[0]
                draw.text(((w - lw) // 2, y), line, font=f_sub, fill=hex_to_rgba(theme.text_secondary, 245))
                y += (lb[3] - lb[1]) + 14

        url_text = scene.source or project.website
        if url_text:
            y += 38
            f_url = _pick_font(FONT_BOLD_CANDIDATES, 32 if is_vertical else 28)
            ub = draw.textbbox((0, 0), url_text, font=f_url)
            uw = ub[2] - ub[0] + 64
            uh = 68
            ux = (w - uw) // 2
            draw.rounded_rectangle([ux, y, ux + uw, y + uh], radius=34, fill=hex_to_rgba(theme.accent, 245))
            draw.text((ux + 32, y + 16), url_text, font=f_url, fill=(255, 255, 255, 255))

    else:
        # Modern broadcast news / ad card positioned in middle-upper safe area
        # leaving room at bottom for ASS subtitles
        card_pad = 44 if is_vertical else 42
        card_x1 = pad_x
        card_x2 = w - pad_x
        card_inner_w = (card_x2 - card_x1) - 2 * card_pad

        f_badge = _pick_font(FONT_BOLD_CANDIDATES, 27 if is_vertical else 24)
        f_title = _pick_font(FONT_BOLD_CANDIDATES, 54 if is_vertical else 46)
        f_body = _pick_font(FONT_REG_CANDIDATES, 35 if is_vertical else 30)
        f_src = _pick_font(FONT_BOLD_CANDIDATES, 25 if is_vertical else 22)

        title_lines = wrap_text(draw, scene.title, f_title, card_inner_w, max_lines=4)
        body_lines = wrap_text(draw, scene.body, f_body, card_inner_w, max_lines=5 if is_vertical else 3)

        # Measure card height dynamically
        content_h = card_pad
        if scene.badge:
            content_h += 50 + 26
        for line in title_lines:
            bb = draw.textbbox((0, 0), line, font=f_title)
            content_h += (bb[3] - bb[1]) + 16
        content_h += 24  # divider spacing
        for line in body_lines:
            bb = draw.textbbox((0, 0), line, font=f_body)
            content_h += (bb[3] - bb[1]) + 14
        if scene.source:
            content_h += 24 + 34
        content_h += card_pad

        if is_vertical:
            # Anchor comfortably in middle-lower-upper area above subtitles (subtitles sit around y=1550..1720)
            max_card_bottom = int(h * 0.77)
            card_y2 = min(max_card_bottom, max(int(h * 0.42) + content_h, int(h * 0.62)))
            card_y1 = max(210, card_y2 - content_h)
            card_y2 = card_y1 + content_h
        else:
            card_y1 = max(140, int((h - content_h) * 0.44))
            card_y2 = card_y1 + content_h

        # Glass card background + subtle border + left accent bar
        draw.rounded_rectangle(
            [card_x1, card_y1, card_x2, card_y2],
            radius=32,
            fill=hex_to_rgba(theme.card_bg, 212),
            outline=hex_to_rgba(theme.text_secondary, 55),
            width=2,
        )
        draw.rounded_rectangle(
            [card_x1, card_y1 + 28, card_x1 + 10, card_y2 - 28],
            radius=5,
            fill=hex_to_rgba(theme.accent, 250),
        )

        cy = card_y1 + card_pad
        cx = card_x1 + card_pad

        if scene.badge:
            badge_txt = scene.badge.upper()
            bb = draw.textbbox((0, 0), badge_txt, font=f_badge)
            bw = bb[2] - bb[0] + 36
            bh = 46
            draw.rounded_rectangle([cx, cy, cx + bw, cy + bh], radius=23, fill=hex_to_rgba(theme.accent, 240))
            draw.text((cx + 18, cy + 9), badge_txt, font=f_badge, fill=(255, 255, 255, 255))
            cy += bh + 26

        for line in title_lines:
            bb = draw.textbbox((0, 0), line, font=f_title)
            draw.text((cx, cy), line, font=f_title, fill=hex_to_rgba(theme.text_primary, 255))
            cy += (bb[3] - bb[1]) + 16

        cy += 16
        draw.rounded_rectangle([cx, cy, cx + 110, cy + 5], radius=3, fill=hex_to_rgba(theme.accent_secondary, 220))
        cy += 24

        for line in body_lines:
            bb = draw.textbbox((0, 0), line, font=f_body)
            draw.text((cx, cy), line, font=f_body, fill=hex_to_rgba(theme.text_secondary, 245))
            cy += (bb[3] - bb[1]) + 14

        if scene.source:
            cy += 20
            draw.text((cx, cy), scene.source, font=f_src, fill=hex_to_rgba(theme.accent_secondary, 235))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, "PNG")
    return out_path
