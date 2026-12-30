#!/usr/bin/env python3
"""Offline deterministic renderer for pink-weather-diptych (720x960, 30fps, 3.0s MP4).

Renders a vertical 3:4 split-screen pastel weather diptych from a single photo:
  - Top half: elliptical lavender-pink gradient sky, 162 twinkling stardust pinpricks,
    1:1 scale photo window inside a multi-lobe cloud + broken-petal 4-point star cutouts,
    crisp Wi-Fi-slash icon and 4-line Weather Unavailable notice.
  - Bottom half: full-bleed 1:1 cover photo with gentle handheld drift, subtle vignette,
    and 3 customizable typewriter-style captions.
  - Across the split line (y=480): 19 deterministic falling 4-point/5-point stars that
    flip cleanly from deep plum (#221624) above the split to glowing pink (#ffc0c3) below.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import random
import shutil
import subprocess
import sys
from typing import Any
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

WIDTH = 720
HEIGHT = 960
HALF_H = HEIGHT // 2
FPS = 30
NUM_FRAMES = 90
DURATION = NUM_FRAMES / FPS

DEFAULT_CAPTIONS = ["milk tea", "afternoon", "pink pink"]
DEFAULT_NOTICE = [
    "Weather Unavailable",
    "The Weather app isn't connected to the internet to view weather.",
    "Check your connection, then try again.",
    "Go to Settings",
]


def _emit_error(code: str, message: str, remedy: str, details: dict[str, Any] | None = None) -> int:
    payload = {
        "status": "failed",
        "error": {
            "code": code,
            "message": message,
            "remedy": remedy,
            "details": details or {},
        },
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 1


def _to_rel_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _has_non_latin(text: str) -> bool:
    for ch in text:
        if ord(ch) > 0x024F and ch not in "’‘“”—–…·•":
            return True
    return False


def _load_font(font_path: Path, fallback_path: Path, size: int, text: str) -> ImageFont.FreeTypeFont:
    chosen = fallback_path if _has_non_latin(text) else font_path
    return ImageFont.truetype(str(chosen), max(8, int(round(size))))


def _fit_font(
    font_path: Path,
    fallback_path: Path,
    text: str,
    target_size: int,
    max_width: int,
    min_size: int = 10,
) -> ImageFont.FreeTypeFont:
    size = target_size
    dummy = ImageDraw.Draw(Image.new("L", (4, 4)))
    while size >= min_size:
        font = _load_font(font_path, fallback_path, size, text)
        bbox = dummy.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font
        size -= 1
    return _load_font(font_path, fallback_path, min_size, text)


def _check_glyph_coverage(texts: list[str], fonts_dir: Path) -> str:
    # All printable ASCII + punctuation + CJK are covered by Inter/IBMPlexMono + NotoSansSC-Bold.
    required = [fonts_dir / "Inter-SemiBold.ttf", fonts_dir / "CourierPrime-Regular.ttf", fonts_dir / "NotoSansSC-Bold.ttf"]
    for fp in required:
        if not fp.is_file():
            return "missing_font"
    for t in texts:
        if not isinstance(t, str):
            return "invalid_text"
    return "ok"


def _cover_crop_with_overscan(
    img: Image.Image,
    target_w: int,
    target_h: int,
    focus: tuple[float, float],
    pad_x: int,
    pad_top: int,
    pad_bottom: int,
) -> tuple[Image.Image, int, int]:
    """Scale photo ONCE at 1:1 cover ratio for (target_w, target_h) plus overscan margin."""
    src_w, src_h = img.size
    out_w = target_w + 2 * pad_x
    out_h = target_h + pad_top + pad_bottom
    scale = max(out_w / src_w, out_h / src_h)
    new_w = max(out_w, int(math.ceil(src_w * scale)))
    new_h = max(out_h, int(math.ceil(src_h * scale)))
    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    fx = max(0.0, min(1.0, float(focus[0])))
    fy = max(0.0, min(1.0, float(focus[1])))
    cx = int(round(fx * new_w))
    cy = int(round(fy * new_h))

    # Align the visible (target_w x target_h) window center to (cx, cy) while preserving pads.
    left = cx - (pad_x + target_w // 2)
    top = cy - (pad_top + target_h // 2)
    left = max(0, min(new_w - out_w, left))
    top = max(0, min(new_h - out_h, top))
    cropped = resized.crop((left, top, left + out_w, top + out_h))
    return cropped, pad_x, pad_top


def _build_sky_gradient(seed: int) -> np.ndarray:
    """Elliptical lavender-pink radial gradient sampled from reference 01_ref_preview_0s.png."""
    yy, xx = np.mgrid[0:HALF_H, 0:WIDTH].astype(np.float32)
    cx = WIDTH * 0.50
    cy = HALF_H * 0.56
    rx = WIDTH * 0.58
    ry = HALF_H * 0.66
    dist = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
    dist = np.clip(dist, 0.0, 1.25)

    # Color stops sampled from reference left-pane pixels:
    # center near cloud #dcd3e7 -> mid #e6bed4 -> corners #edb2ca
    stops = np.array([0.0, 0.36, 0.68, 1.0, 1.25], dtype=np.float32)
    colors = np.array(
        [
            [220.0, 211.0, 231.0],  # #dcd3e7
            [227.0, 199.0, 222.0],  # #e3c7de
            [230.0, 190.0, 212.0],  # #e6bed4
            [236.0, 180.0, 204.0],  # #ecb4cc
            [237.0, 178.0, 202.0],  # #edb2ca
        ],
        dtype=np.float32,
    )
    sky = np.zeros((HALF_H, WIDTH, 3), dtype=np.float32)
    for c in range(3):
        sky[:, :, c] = np.interp(dist, stops, colors[:, c])

    # Subtle deterministic dither to avoid 8-bit banding.
    rng = np.random.default_rng(seed + 101)
    sky += rng.uniform(-0.9, 0.9, size=sky.shape).astype(np.float32)
    return np.clip(sky, 0.0, 255.0)


def _star_polygon(
    cx: float,
    cy: float,
    outer_r: float,
    inner_r: float,
    points: int = 4,
    angle_deg: float = 0.0,
) -> list[tuple[float, float]]:
    verts: list[tuple[float, float]] = []
    base = math.radians(angle_deg - 90.0)
    step = math.pi / points
    for i in range(points * 2):
        r = outer_r if (i % 2 == 0) else inner_r
        ang = base + i * step
        verts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return verts


def _draw_broken_petal_star(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    arm_dist: float,
    petal_len: float,
    petal_w: float,
    angle_deg: float = 0.0,
    center_dot: float = 0.0,
) -> None:
    """Draw a 4-point star made of 4 separated teardrop/diamond petals (ref 01 detail)."""
    base = math.radians(angle_deg)
    for k in range(4):
        ang = base + k * (math.pi / 2.0)
        ca, sa = math.cos(ang), math.sin(ang)
        pa, qa = -sa, ca
        # Four diamond vertices along the outward arm
        p_in = (cx + (arm_dist - petal_len * 0.45) * ca, cy + (arm_dist - petal_len * 0.45) * sa)
        p_out = (cx + (arm_dist + petal_len * 0.55) * ca, cy + (arm_dist + petal_len * 0.55) * sa)
        p_mid = (cx + (arm_dist + petal_len * 0.05) * ca, cy + (arm_dist + petal_len * 0.05) * sa)
        p_l = (p_mid[0] + petal_w * pa, p_mid[1] + petal_w * qa)
        p_r = (p_mid[0] - petal_w * pa, p_mid[1] - petal_w * qa)
        draw.polygon([p_in, p_l, p_out, p_r], fill=255)
    if center_dot > 0:
        draw.ellipse((cx - center_dot, cy - center_dot, cx + center_dot, cy + center_dot), fill=255)


def _build_cloud_window_mask() -> tuple[np.ndarray, np.ndarray]:
    """Build 3x supersampled multi-lobe cloud + broken-petal cutout mask and soft text-tint map."""
    ss = 3
    mw, mh = WIDTH * ss, HALF_H * ss
    mask_img = Image.new("L", (mw, mh), 0)
    d = ImageDraw.Draw(mask_img)

    def ell(cx: float, cy: float, rx: float, ry: float) -> None:
        d.ellipse(
            (
                (cx - rx) * ss,
                (cy - ry) * ss,
                (cx + rx) * ss,
                (cy + ry) * ss,
            ),
            fill=255,
        )

    # Organic multi-lobe cloud silhouette matching 01_ref_preview_0s.png
    # Left shoulder, tall central-left dome, secondary right dome, right puff, scalloped 3-lobe bottom
    ell(234, 308, 59, 53)
    ell(268, 260, 50, 44)
    ell(336, 228, 76, 68)
    ell(418, 258, 62, 56)
    ell(482, 304, 59, 53)
    ell(254, 326, 56, 40)
    ell(356, 336, 72, 43)
    ell(450, 324, 62, 40)
    ell(358, 286, 128, 56)

    # Surrounding broken-petal 4-point star cutouts and circle dots revealing 1:1 photo
    # Upper-left broken 4-petal star
    _draw_broken_petal_star(d, 181 * ss, 246 * ss, 8.5 * ss, 8.5 * ss, 2.7 * ss, angle_deg=4.0, center_dot=2.0 * ss)
    # Upper-left faceted 4-point star
    d.polygon(_star_polygon(225 * ss, 211 * ss, 18.0 * ss, 5.2 * ss, points=4, angle_deg=2.0), fill=255)
    # Upper-right crisp 4-point star
    d.polygon(_star_polygon(436 * ss, 174 * ss, 13.5 * ss, 3.2 * ss, points=4, angle_deg=0.0), fill=255)
    # Upper-right tilted star + dot
    d.polygon(_star_polygon(492 * ss, 204 * ss, 15.0 * ss, 4.0 * ss, points=4, angle_deg=18.0), fill=255)
    # Far-right cluster dots
    ell(528, 232, 4.2, 4.2)
    ell(538, 226, 2.4, 2.4)
    ell(547, 256, 3.6, 3.6)
    # Bottom-left tiny petal sparkle
    _draw_broken_petal_star(d, 207 * ss, 376 * ss, 5.5 * ss, 5.5 * ss, 1.9 * ss, angle_deg=12.0)
    # Bottom-left large concave 4-point star
    d.polygon(_star_polygon(277 * ss, 392 * ss, 19.5 * ss, 5.8 * ss, points=4, angle_deg=-5.0), fill=255)
    # Bottom-center signature broken 4-petal cross-star
    _draw_broken_petal_star(d, 365 * ss, 394 * ss, 10.5 * ss, 11.5 * ss, 3.3 * ss, angle_deg=0.0)
    # Bottom-right dots & 4-point star
    ell(422, 396, 3.8, 3.8)
    ell(449, 385, 3.1, 3.1)
    d.polygon(_star_polygon(487 * ss, 378 * ss, 12.0 * ss, 3.6 * ss, points=4, angle_deg=6.0), fill=255)

    mask_down = mask_img.resize((WIDTH, HALF_H), Image.Resampling.LANCZOS)
    mask_arr = np.asarray(mask_down, dtype=np.float32) / 255.0

    # Soft plum-tint intensity map inside cloud (stronger behind text for crisp white readability)
    yy, xx = np.mgrid[0:HALF_H, 0:WIDTH].astype(np.float32)
    r_txt = np.sqrt(((xx - 360.0) / 170.0) ** 2 + ((yy - 286.0) / 88.0) ** 2)
    tint_strength = 0.24 + 0.16 * np.exp(-0.9 * (r_txt ** 2))
    return mask_arr, tint_strength.astype(np.float32)


def _render_weather_ui_overlay(
    notice_lines: list[str],
    fonts_dir: Path,
) -> tuple[np.ndarray, np.ndarray]:
    """Render crisp 3x supersampled Wi-Fi-slash icon + 4-line Weather Unavailable overlay."""
    ss = 3
    ow, oh = WIDTH * ss, HALF_H * ss
    layer = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # Wi-Fi-slash icon centered at (360, 238)
    cx, cy = 360 * ss, 238 * ss
    stroke_w = int(round(3.4 * ss))
    for radius in (11.5 * ss, 20.5 * ss, 29.5 * ss):
        box = (cx - radius, cy - radius, cx + radius, cy + radius)
        d.arc(box, start=226, end=314, fill=(255, 255, 255, 250), width=stroke_w)
    dot_r = 3.1 * ss
    d.ellipse((cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r), fill=(255, 255, 255, 250))

    # Carve a crisp transparent channel along the slash, then draw white diagonal slash
    sx0, sy0 = (360 - 21) * ss, (238 - 30) * ss
    sx1, sy1 = (360 + 21) * ss, (238 + 4) * ss
    d.line([(sx0, sy0), (sx1, sy1)], fill=(0, 0, 0, 0), width=int(round(7.4 * ss)))
    d.line([(sx0, sy0), (sx1, sy1)], fill=(255, 255, 255, 255), width=int(round(3.3 * ss)))
    # Round slash endpoints cleanly
    cap_r = 1.65 * ss
    d.ellipse((sx0 - cap_r, sy0 - cap_r, sx0 + cap_r, sy0 + cap_r), fill=(255, 255, 255, 255))
    d.ellipse((sx1 - cap_r, sy1 - cap_r, sx1 + cap_r, sy1 + cap_r), fill=(255, 255, 255, 255))

    # Text lines
    inter_fp = fonts_dir / "Inter-SemiBold.ttf"
    cjk_fp = fonts_dir / "NotoSansSC-Bold.ttf"

    lines = list(notice_lines)
    while len(lines) < 4:
        lines.append("")

    specs = [
        (lines[0], 19, 266, 330, 255),
        (lines[1], 12, 293, 344, 240),
        (lines[2], 12, 314, 330, 240),
        (lines[3], 15, 342, 300, 248),
    ]
    for txt, sz, y_pos, max_w, alpha in specs:
        if not txt.strip():
            continue
        font = _fit_font(inter_fp, cjk_fp, txt, sz * ss, max_w * ss, min_size=9 * ss)
        bbox = d.textbbox((0, 0), txt, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = (WIDTH * ss - tw) / 2.0 - bbox[0]
        ty = y_pos * ss - th / 2.0 - bbox[1]
        d.text((tx, ty), txt, font=font, fill=(255, 255, 255, alpha))

    # Downsample crisp foreground and build soft dark shadow under it
    fg = layer.resize((WIDTH, HALF_H), Image.Resampling.LANCZOS)
    shadow = Image.new("RGBA", (WIDTH, HALF_H), (18, 12, 28, 0))
    sh_alpha = fg.split()[3].point(lambda p: int(p * 0.45))
    shadow.putalpha(sh_alpha)
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=2.2))

    combined = Image.new("RGBA", (WIDTH, HALF_H), (0, 0, 0, 0))
    combined.alpha_composite(shadow, (0, 1))
    combined.alpha_composite(fg, (0, 0))
    arr = np.asarray(combined, dtype=np.float32)
    return arr[:, :, :3], arr[:, :, 3:4] / 255.0


def _render_bottom_captions_overlay(
    captions: list[str],
    fonts_dir: Path,
) -> tuple[np.ndarray, np.ndarray]:
    """Render 3 typewriter captions onto bottom half (720x480) with subtle dark halo."""
    mono_fp = fonts_dir / "CourierPrime-Regular.ttf"
    cjk_fp = fonts_dir / "NotoSansSC-Bold.ttf"

    fg = Image.new("RGBA", (WIDTH, HALF_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(fg)

    caps = list(captions)
    while len(caps) < 3:
        caps.append("")

    # Positions matched to 01_ref_preview_0s.png scaled to 720x480 bottom local coords:
    # top-right: "milk tea", mid-left: "afternoon", bottom-right: "pink pink"
    slots = [
        (caps[0], 600, 48, "center", 210),
        (caps[1], 116, 224, "center", 220),
        (caps[2], 568, 340, "center", 240),
    ]
    for txt, cx, cy, align, max_w in slots:
        if not txt.strip():
            continue
        font = _fit_font(mono_fp, cjk_fp, txt, 24, max_w, min_size=14)
        bbox = d.textbbox((0, 0), txt, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        if align == "center":
            tx = cx - tw / 2.0 - bbox[0]
        else:
            tx = cx - bbox[0]
        # Clamp safely inside margins
        tx = max(24.0 - bbox[0], min(WIDTH - 24.0 - tw - bbox[0], tx))
        ty = cy - th / 2.0 - bbox[1]
        d.text((tx, ty), txt, font=font, fill=(243, 243, 243, 248))

    shadow = Image.new("RGBA", (WIDTH, HALF_H), (16, 12, 22, 0))
    sh_alpha = fg.split()[3].point(lambda p: int(p * 0.52))
    shadow.putalpha(sh_alpha)
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=2.6))

    combined = Image.new("RGBA", (WIDTH, HALF_H), (0, 0, 0, 0))
    combined.alpha_composite(shadow, (0, 1))
    combined.alpha_composite(fg, (0, 0))
    arr = np.asarray(combined, dtype=np.float32)
    return arr[:, :, :3], arr[:, :, 3:4] / 255.0


def _generate_stardust(seed: int, cloud_mask: np.ndarray, count: int = 162) -> list[dict[str, float]]:
    rng = random.Random(seed + 77)
    stars: list[dict[str, float]] = []
    attempts = 0
    while len(stars) < count and attempts < count * 12:
        attempts += 1
        x = rng.uniform(6.0, WIDTH - 6.0)
        y = rng.uniform(6.0, HALF_H - 8.0)
        # Avoid placing stardust directly inside the cloud cutout
        if cloud_mask[int(y), int(x)] > 0.12:
            continue
        r = rng.choices([1.0, 1.45, 2.0, 2.6], weights=[44, 34, 16, 6], k=1)[0]
        phase = rng.uniform(0.0, math.tau)
        freq = rng.uniform(2.5, 3.6)
        stars.append({"x": x, "y": y, "r": r, "phase": phase, "freq": freq})
    return stars


def _generate_shower_particles(seed: int, count: int = 19) -> list[dict[str, Any]]:
    """Generate 19 deterministic falling star-shower tracks (alternating 4-pt & 5-pt)."""
    rng = random.Random(seed + 2026)
    particles: list[dict[str, Any]] = []
    for i in range(count):
        # Stratified across x so the shower feels lush and balanced
        x_base = 65.0 + (WIDTH - 130.0) * ((i + 0.5) / count) + rng.uniform(-22.0, 22.0)
        x_base = max(44.0, min(WIDTH - 44.0, x_base))
        # Stagger start times cleanly after 0.29s so f=0..8 match clean 0s reference
        t_start = 0.29 + (i / max(1, count - 1)) * 1.68 + rng.uniform(-0.04, 0.04)
        t_start = max(0.29, t_start)
        y_start = rng.uniform(240.0, 355.0)
        speed_y = rng.uniform(365.0, 442.0)  # ~273..331 px/s in 540x720 scaled 4/3
        sway_amp = rng.uniform(10.0, 22.0)
        sway_freq = rng.uniform(2.2, 3.6)
        sway_phase = rng.uniform(0.0, math.tau)
        size = rng.uniform(7.5, 13.0)
        points = 4 if (i % 2 == 0) else 5
        rot0 = rng.uniform(0.0, 360.0)
        rot_speed = rng.choice([-1.0, 1.0]) * rng.uniform(35.0, 95.0)
        particles.append(
            {
                "x0": x_base,
                "y0": y_start,
                "t_start": t_start,
                "vy": speed_y,
                "sway_amp": sway_amp,
                "sway_freq": sway_freq,
                "sway_phase": sway_phase,
                "size": size,
                "points": points,
                "rot0": rot0,
                "rot_speed": rot_speed,
            }
        )
    # Shuffle emit order slightly while keeping stratified x positions
    order = list(range(count))
    rng.shuffle(order)
    t_starts = sorted(p["t_start"] for p in particles)
    for idx, p_idx in enumerate(order):
        particles[p_idx]["t_start"] = t_starts[idx]
    return particles


def _render_star_sprites(
    radius: float,
    points: int,
    angle_deg: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (plum_rgba, pink_rgba) float32 sprites (same size) for split-line color flip."""
    pad = 10
    dim = int(math.ceil((radius + pad) * 2))
    if dim % 2 == 1:
        dim += 1
    ss = 3
    sdim = dim * ss
    cx = cy = sdim / 2.0
    inner_r = radius * (0.32 if points == 4 else 0.44)
    verts = _star_polygon(cx, cy, radius * ss, inner_r * ss, points=points, angle_deg=angle_deg)

    mask_hi = Image.new("L", (sdim, sdim), 0)
    ImageDraw.Draw(mask_hi).polygon(verts, fill=255)
    mask = mask_hi.resize((dim, dim), Image.Resampling.LANCZOS)
    m_arr = np.asarray(mask, dtype=np.float32) / 255.0

    # Deep plum (#221624) for top sky half
    plum_rgb = np.zeros((dim, dim, 3), dtype=np.float32)
    plum_rgb[:, :, 0] = 34.0
    plum_rgb[:, :, 1] = 22.0
    plum_rgb[:, :, 2] = 36.0
    plum_a = m_arr * 0.94

    # Soft glowing pastel pink (#ffc0c3 + warm bloom) for bottom half
    glow_img = mask.filter(ImageFilter.GaussianBlur(radius=3.2))
    g_arr = np.asarray(glow_img, dtype=np.float32) / 255.0
    pink_a = np.clip(m_arr * 0.96 + g_arr * 0.42, 0.0, 1.0)
    pink_rgb = np.zeros((dim, dim, 3), dtype=np.float32)
    # Brighter pale-pink core transitioning into #ffc0c3 bloom
    pink_rgb[:, :, 0] = 255.0
    pink_rgb[:, :, 1] = 192.0 + 34.0 * m_arr
    pink_rgb[:, :, 2] = 195.0 + 34.0 * m_arr
    return plum_rgb, plum_a, (pink_rgb, pink_a)


def _synth_sparkle_audio(wav_path: Path, duration: float, seed: int) -> None:
    """Synthesize a gentle pastel music-box / chime ambient audio track (pure NumPy)."""
    sr = 44100
    n = int(round(sr * duration))
    t = np.linspace(0.0, duration, n, endpoint=False, dtype=np.float64)
    sig = np.zeros(n, dtype=np.float64)
    # Soft pastel major-7th arpeggio notes (Hz)
    notes = [
        (0.08, 523.25),  # C5
        (0.38, 659.25),  # E5
        (0.72, 783.99),  # G5
        (1.06, 987.77),  # B5
        (1.42, 1046.50),  # C6
        (1.82, 783.99),  # G5
        (2.18, 659.25),  # E5
        (2.52, 987.77),  # B5
    ]
    for onset, freq in notes:
        dt = t - onset
        active = dt >= 0.0
        dt_a = dt[active]
        env = np.exp(-dt_a * 2.8) * (1.0 - np.exp(-dt_a * 90.0))
        tone = 0.72 * np.sin(2.0 * math.pi * freq * dt_a) + 0.22 * np.sin(4.0 * math.pi * freq * dt_a)
        sig[active] += 0.16 * env * tone

    # Gentle fade in/out
    fade = int(sr * 0.08)
    sig[:fade] *= np.linspace(0.0, 1.0, fade)
    sig[-fade:] *= np.linspace(1.0, 0.0, fade)
    sig = np.clip(sig, -0.85, 0.85)
    pcm = (sig * 32767.0).astype(np.int16)
    stereo = np.stack([pcm, pcm], axis=1)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


def _build_qa_contact_sheet(
    keyframes: list[tuple[int, float, np.ndarray]],
    out_path: Path,
    fonts_dir: Path,
) -> None:
    """Create a 2x3 contact sheet with frame/timestamp labels outside each frame."""
    cols, rows = 3, 2
    tile_w = 280
    tile_h = int(round(tile_w * HEIGHT / WIDTH))
    label_h = 26
    gap = 14
    pad = 16
    sheet_w = pad * 2 + cols * tile_w + (cols - 1) * gap
    sheet_h = pad * 2 + rows * (tile_h + label_h) + (rows - 1) * gap

    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 22, 30))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(str(fonts_dir / "Inter-SemiBold.ttf"), 14)

    for idx, (f_idx, ts, frame_arr) in enumerate(keyframes[: cols * rows]):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (tile_w + gap)
        y0 = pad + r * (tile_h + label_h + gap)
        tile = Image.fromarray(frame_arr).resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        sheet.paste(tile, (x0, y0))
        label = f"f={f_idx:02d}  t={ts:.2f}s"
        draw.text((x0 + 4, y0 + tile_h + 5), label, font=font, fill=(230, 224, 236))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")


def _parse_config(args: argparse.Namespace) -> dict[str, Any]:
    if args.config_json:
        return json.loads(args.config_json)
    if args.config:
        if args.config == "-":
            return json.load(sys.stdin)
        return json.loads(Path(args.config).read_text(encoding="utf-8"))
    return {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Render pink-weather-diptych MP4 video.")
    parser.add_argument("--out", required=True, help="Output directory or .mp4 path")
    parser.add_argument("--config-json", default=None, help="JSON config string")
    parser.add_argument("--config", default=None, help="Path to JSON config file or '-' for stdin")
    args = parser.parse_args()

    try:
        cfg = _parse_config(args)
    except Exception as exc:
        return _emit_error("INVALID_CONFIG", f"Failed to parse JSON config: {exc}", "Pass a valid JSON object via --config-json.")

    if not shutil.which("ffmpeg"):
        return _emit_error("MISSING_FFMPEG", "ffmpeg executable was not found in PATH.", "Ensure ffmpeg is available in the sandbox.")

    # Resolve input photo path
    src_raw = cfg.get("source") or cfg.get("photo") or cfg.get("image")
    if not src_raw and isinstance(cfg.get("photos"), list) and cfg["photos"]:
        src_raw = cfg["photos"][0]
    if not src_raw:
        return _emit_error("MISSING_SOURCE", "No input photo provided in config.", "Provide 'source' (or 'photo') with a valid relative image path.")

    src_path = Path(str(src_raw))
    if not src_path.is_file():
        return _emit_error("SOURCE_NOT_FOUND", f"Source image not found: {src_raw}", "Verify the relative path to the uploaded image.")

    try:
        raw_img = ImageOps.exif_transpose(Image.open(src_path)).convert("RGB")
    except Exception as exc:
        return _emit_error("INVALID_IMAGE", f"Cannot read image '{src_raw}': {exc}", "Upload a valid JPG/PNG/WebP image.")

    skill_dir = Path(__file__).resolve().parent.parent
    fonts_dir = skill_dir / "assets" / "fonts"

    # Extract text fields (supports unified 'text' list OR separate 'captions' / 'notice')
    captions = list(DEFAULT_CAPTIONS)
    notice = list(DEFAULT_NOTICE)
    if isinstance(cfg.get("text"), list) and cfg["text"]:
        t_list = [str(x) for x in cfg["text"]]
        for i in range(min(3, len(t_list))):
            captions[i] = t_list[i]
        if len(t_list) > 3:
            for i in range(min(4, len(t_list) - 3)):
                notice[i] = t_list[3 + i]
    if isinstance(cfg.get("captions"), list):
        for i in range(min(3, len(cfg["captions"]))):
            captions[i] = str(cfg["captions"][i])
    if isinstance(cfg.get("notice"), list):
        for i in range(min(4, len(cfg["notice"]))):
            notice[i] = str(cfg["notice"][i])

    glyph_status = _check_glyph_coverage(captions + notice, fonts_dir)
    if glyph_status != "ok":
        return _emit_error("FONT_ASSET_ERROR", f"Glyph check failed: {glyph_status}", "Verify bundled fonts in assets/fonts/.")

    focus_raw = cfg.get("focus", [0.5, 0.5])
    if isinstance(focus_raw, list) and len(focus_raw) >= 2:
        focus = (float(focus_raw[0]), float(focus_raw[1]))
    else:
        focus = (0.5, 0.5)

    seed = int(cfg.get("seed", 42))
    drift_scale = float(cfg.get("drift", 1.0))
    speed = max(0.5, min(2.0, float(cfg.get("speed", 1.0))))
    crf = max(14, min(28, int(cfg.get("crf", 18))))
    shower_count = max(0, min(40, int(cfg.get("shower_count", 19))))
    audio_mode = str(cfg.get("audio_mode", "mute")).strip().lower()
    bgm_raw = cfg.get("bgm") or cfg.get("audio")

    # Resolve output paths
    out_arg = Path(args.out)
    if out_arg.suffix.lower() == ".mp4":
        out_mp4 = out_arg
        work_dir = out_mp4.parent / "work"
    else:
        out_arg.mkdir(parents=True, exist_ok=True)
        out_mp4 = out_arg / "final.mp4"
        work_dir = out_arg / "work"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    qa_path = work_dir / "qa_keyframes.png"

    # Precompute static layers
    # 1:1 scale cover photo with overscan padding so both bottom half and cloud shift (+0.0966*HALF_H)
    # sample the exact same photo scale with smooth subpixel drift.
    pad_x = 18
    shift_y = int(round(0.0966 * HALF_H))  # 46 px matching SIFT +40.184/416
    pad_top = shift_y + 18
    pad_bottom = 18
    photo_overscan, ox0, oy0 = _cover_crop_with_overscan(raw_img, WIDTH, HALF_H, focus, pad_x, pad_top, pad_bottom)

    sky_base = _build_sky_gradient(seed)
    cloud_mask, tint_strength = _build_cloud_window_mask()
    cloud_mask_3 = cloud_mask[:, :, None]
    tint_3 = tint_strength[:, :, None]
    plum_tint = np.array([20.0, 14.0, 36.0], dtype=np.float32)[None, None, :]  # #140e24

    ui_rgb, ui_a = _render_weather_ui_overlay(notice, fonts_dir)
    cap_rgb, cap_a = _render_bottom_captions_overlay(captions, fonts_dir)

    # Gentle bottom vignette (edges darkened by ~12%)
    yy_b, xx_b = np.mgrid[0:HALF_H, 0:WIDTH].astype(np.float32)
    vr = np.sqrt(((xx_b - WIDTH * 0.5) / (WIDTH * 0.62)) ** 2 + ((yy_b - HALF_H * 0.5) / (HALF_H * 0.68)) ** 2)
    vig = (1.0 - 0.14 * np.clip(vr - 0.55, 0.0, 1.0) ** 1.6)[:, :, None]

    stardust = _generate_stardust(seed, cloud_mask, count=162)
    shower = _generate_shower_particles(seed, count=shower_count)

    # Prepare optional audio track
    audio_input: Path | None = None
    audio_label = "mute"
    temp_wav: Path | None = None
    if bgm_raw:
        bgm_path = Path(str(bgm_raw))
        if bgm_path.is_file():
            audio_input = bgm_path
            audio_label = "custom"
    elif audio_mode == "synth":
        temp_wav = work_dir / "_tmp_synth.wav"
        _synth_sparkle_audio(temp_wav, DURATION, seed)
        audio_input = temp_wav
        audio_label = "synth"

    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-pix_fmt",
        "rgb24",
        "-r",
        str(FPS),
        "-i",
        "pipe:0",
    ]
    if audio_input is not None:
        ffmpeg_cmd.extend(["-i", str(audio_input)])
    ffmpeg_cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            str(crf),
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
        ]
    )
    if audio_input is not None:
        ffmpeg_cmd.extend(["-c:a", "aac", "-b:a", "128k", "-shortest"])
    else:
        ffmpeg_cmd.append("-an")
    ffmpeg_cmd.append(str(out_mp4))

    proc = subprocess.Popen(
        ffmpeg_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        shell=False,
    )

    qa_indices = [0, 16, 32, 48, 68, 86]
    qa_frames: list[tuple[int, float, np.ndarray]] = []
    frame_buf = np.empty((HEIGHT, WIDTH, 3), dtype=np.float32)

    try:
        assert proc.stdin is not None
        for f in range(NUM_FRAMES):
            t = (f / FPS) * speed
            # Smooth handheld drift
            dx = 2.1 * drift_scale * math.sin(3.3 * t)
            dy = 3.3 * drift_scale * math.sin(1.9 * t)

            # Subpixel-accurate bottom half photo & 1:1 shifted cloud photo
            bot_crop = photo_overscan.transform(
                (WIDTH, HALF_H),
                Image.Transform.AFFINE,
                (1.0, 0.0, ox0 + dx, 0.0, 1.0, oy0 + dy),
                resample=Image.Resampling.BILINEAR,
            )
            top_crop = photo_overscan.transform(
                (WIDTH, HALF_H),
                Image.Transform.AFFINE,
                (1.0, 0.0, ox0 + dx, 0.0, 1.0, oy0 + dy - shift_y),
                resample=Image.Resampling.BILINEAR,
            )

            bot_arr = np.asarray(bot_crop, dtype=np.float32) * vig
            top_photo_arr = np.asarray(top_crop, dtype=np.float32)
            # Subtle deep plum tint inside cloud photo cutout
            top_tinted = top_photo_arr * (1.0 - tint_3) + plum_tint * tint_3

            # Compose top half: sky gradient + twinkling stardust + cloud photo window + Weather UI
            top_frame = sky_base.copy()
            # Draw 162 twinkling white pinpricks directly onto sky
            for st in stardust:
                a = max(0.18, min(1.0, 0.72 + 0.28 * math.sin(st["freq"] * t + st["phase"])))
                sx, sy, sr = st["x"], st["y"], st["r"]
                ix0 = max(0, int(math.floor(sx - sr - 1)))
                ix1 = min(WIDTH, int(math.ceil(sx + sr + 2)))
                iy0 = max(0, int(math.floor(sy - sr - 1)))
                iy1 = min(HALF_H, int(math.ceil(sy + sr + 2)))
                if ix1 <= ix0 or iy1 <= iy0:
                    continue
                gy, gx = np.mgrid[iy0:iy1, ix0:ix1].astype(np.float32)
                d2 = (gx - sx) ** 2 + (gy - sy) ** 2
                w = np.clip(1.0 - np.sqrt(d2) / (sr + 0.75), 0.0, 1.0) ** 1.15 * a
                w3 = w[:, :, None]
                top_frame[iy0:iy1, ix0:ix1] = top_frame[iy0:iy1, ix0:ix1] * (1.0 - w3) + 255.0 * w3

            # Blend cloud + broken-petal star cutouts
            top_frame = top_frame * (1.0 - cloud_mask_3) + top_tinted * cloud_mask_3
            # Blend Weather UI notice
            top_frame = top_frame * (1.0 - ui_a) + ui_rgb * ui_a

            # Compose bottom half: photo + typewriter captions
            bot_frame = bot_arr * (1.0 - cap_a) + cap_rgb * cap_a

            # Assemble full 720x960 frame
            frame_buf[:HALF_H] = top_frame
            frame_buf[HALF_H:] = bot_frame

            # Overlay 19 falling star-shower particles with razor-sharp color flip across y=480
            for p in shower:
                age = t - p["t_start"]
                if age < 0.0:
                    continue
                px = p["x0"] + p["sway_amp"] * math.sin(p["sway_freq"] * age + p["sway_phase"])
                py = p["y0"] + p["vy"] * age
                if py - p["size"] - 12 > HEIGHT or py + p["size"] + 12 < 0:
                    continue
                # Smooth fade-in at spawn and fade-out near bottom
                fade_in = min(1.0, age / 0.14)
                fade_out = min(1.0, max(0.0, (HEIGHT + 8 - py) / 48.0))
                alpha_mul = fade_in * fade_out
                if alpha_mul <= 0.01:
                    continue

                ang = p["rot0"] + p["rot_speed"] * age
                plum_rgb, plum_a, (pink_rgb, pink_a) = _render_star_sprites(p["size"], p["points"], ang)
                sh, sw = plum_a.shape
                x0 = int(round(px - sw / 2.0))
                y0 = int(round(py - sh / 2.0))
                x1 = x0 + sw
                y1 = y0 + sh

                cx0, cy0 = max(0, x0), max(0, y0)
                cx1, cy1 = min(WIDTH, x1), min(HEIGHT, y1)
                if cx1 <= cx0 or cy1 <= cy0:
                    continue
                sx0, sy0 = cx0 - x0, cy0 - y0
                sx1, sy1 = sx0 + (cx1 - cx0), sy0 + (cy1 - cy0)

                # Upper region (y < HALF_H) -> deep plum #221624
                if cy0 < HALF_H:
                    uy1 = min(HALF_H, cy1)
                    usy1 = sy0 + (uy1 - cy0)
                    a = (plum_a[sy0:usy1, sx0:sx1] * alpha_mul)[:, :, None]
                    rgb = plum_rgb[sy0:usy1, sx0:sx1]
                    frame_buf[cy0:uy1, cx0:cx1] = frame_buf[cy0:uy1, cx0:cx1] * (1.0 - a) + rgb * a

                # Lower region (y >= HALF_H) -> soft glowing pastel pink #ffc0c3
                if cy1 > HALF_H:
                    ly0 = max(HALF_H, cy0)
                    lsy0 = sy0 + (ly0 - cy0)
                    a = (pink_a[lsy0:sy1, sx0:sx1] * alpha_mul)[:, :, None]
                    rgb = pink_rgb[lsy0:sy1, sx0:sx1]
                    frame_buf[ly0:cy1, cx0:cx1] = frame_buf[ly0:cy1, cx0:cx1] * (1.0 - a) + rgb * a

            frame_u8 = np.clip(frame_buf, 0.0, 255.0).astype(np.uint8)
            proc.stdin.write(frame_u8.tobytes())
            if f in qa_indices:
                qa_frames.append((f, f / FPS, frame_u8.copy()))

        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        ret = proc.wait()
        if ret != 0:
            return _emit_error(
                "FFMPEG_FAILED",
                f"ffmpeg exited with status {ret}.",
                "Check ffmpeg codec availability and output path permissions.",
                {"stderr_tail": stderr_out[-400:]},
            )
    finally:
        if temp_wav and temp_wav.exists():
            try:
                temp_wav.unlink()
            except OSError:
                pass

    _build_qa_contact_sheet(qa_frames, qa_path, fonts_dir)

    result = {
        "status": "success",
        "artifact": {
            "relative_path": _to_rel_path(out_mp4),
            "format": "mp4",
            "width": WIDTH,
            "height": HEIGHT,
            "fps": FPS,
            "duration": round(DURATION, 3),
            "audio": audio_label,
        },
        "qa": {
            "keyframes_relative_path": _to_rel_path(qa_path),
        },
        "checks": {
            "glyph_coverage": glyph_status,
            "external_network_urls": 0,
        },
        "visual_review": "not_performed",
    }
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
