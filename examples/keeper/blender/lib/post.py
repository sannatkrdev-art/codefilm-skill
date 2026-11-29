"""Film finishing pass, run inside Blender's bundled Python (it ships numpy).

    Blender -b --factory-startup --python lib/post.py -- raw.png out.png out.jpg [preset]

Steps (display-referred, after AgX): warm ochre grade, lifted warm blacks,
halation (red-orange glow around the hottest edges), soft bloom, vignette,
luma-weighted film grain that lives in the shadows.
"""
import sys
import os
import numpy as np
import bpy

PRESETS = {
    "storm": dict(
        lift=(0.010, 0.012, 0.022), gain=(1.0, 1.0, 1.0), gamma=(1.0, 1.0, 1.0), sat=1.22,
        hal_thresh=0.70, hal_sigma=0.004, hal_amount=0.45, hal_color=(1.0, 0.5, 0.2),
        bloom_thresh=0.75, bloom_sigma=0.025, bloom_amount=0.16,
        vignette=0.28, contrast=0.12, grain=0.011, grain_size=0.8, warm_boost=0.45,
    ),
    "dawn": dict(
        lift=(0.016, 0.012, 0.012), gain=(1.02, 1.0, 0.97), gamma=(1.0, 1.0, 1.0), sat=1.15,
        hal_thresh=0.78, hal_sigma=0.004, hal_amount=0.35, hal_color=(1.0, 0.5, 0.25),
        bloom_thresh=0.85, bloom_sigma=0.012, bloom_amount=0.08,
        vignette=0.22, contrast=0.12, grain=0.009, grain_size=0.8, warm_boost=0.6,
    ),
    "default": dict(
        lift=(0.016, 0.011, 0.006),      # warm brown black point
        gain=(1.02, 0.985, 0.92),        # amber highlights
        gamma=(0.98, 1.0, 1.04),
        sat=0.95,
        hal_thresh=0.72, hal_sigma=0.0045, hal_amount=0.30, hal_color=(1.0, 0.38, 0.12),
        bloom_thresh=0.80, bloom_sigma=0.03, bloom_amount=0.10,
        vignette=0.30, contrast=0.35,
        grain=0.012, grain_size=0.8,
    ),
}


def load(path):
    img = bpy.data.images.load(path)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    a = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)[::-1, :, :3].copy()
    bpy.data.images.remove(img)
    return a


def save(arr, path, fmt):
    h, w, _ = arr.shape
    img = bpy.data.images.new("post", w, h, alpha=False, float_buffer=False)
    img.colorspace_settings.name = "Non-Color"
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[..., :3] = np.clip(arr, 0, 1)
    img.pixels.foreach_set(rgba[::-1].ravel())
    img.filepath_raw = path
    img.file_format = fmt
    sc = bpy.context.scene
    if fmt == "JPEG":
        sc.render.image_settings.quality = 95
    img.save(filepath=path, quality=95) if fmt == "JPEG" else img.save(filepath=path)
    bpy.data.images.remove(img)


def gauss_blur(a, sigma_px):
    """FFT Gaussian blur of an (h, w, c) array."""
    h, w = a.shape[:2]
    ph, pw = int(h + 4 * sigma_px), int(w + 4 * sigma_px)
    fy = np.fft.fftfreq(ph)[:, None]
    fx = np.fft.rfftfreq(pw)[None, :]
    k = np.exp(-2 * (np.pi * sigma_px) ** 2 * (fx ** 2 + fy ** 2))
    out = np.empty_like(a)
    for c in range(a.shape[2]):
        pad = np.pad(a[..., c], ((0, ph - h), (0, pw - w)), mode="reflect")
        out[..., c] = np.fft.irfft2(np.fft.rfft2(pad) * k, s=(ph, pw))[:h, :w]
    return out


def luma(a):
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def finish(a, p, seed=7):
    h, w, _ = a.shape
    diag = np.hypot(h, w)
    # --- halation and bloom from the original highlights
    L = luma(a)
    hot = np.clip((L - p["hal_thresh"]) / (1 - p["hal_thresh"]), 0, 1)[..., None] * a
    hal = gauss_blur(hot, p["hal_sigma"] * diag)
    halL = luma(hal)[..., None]
    hal_col = halL * np.array(p["hal_color"])
    bl = np.clip((L - p["bloom_thresh"]) / (1 - p["bloom_thresh"]), 0, 1)[..., None] * a
    bloom = gauss_blur(bl, p["bloom_sigma"] * diag)
    a = a + p["hal_amount"] * hal_col * (1 - a) + p["bloom_amount"] * bloom
    # --- grade
    a = np.clip(a, 0, None)
    a = a * np.array(p["gain"])
    a = np.power(np.clip(a, 0, None), np.array(p["gamma"]))
    L = luma(a)[..., None]
    a = L + (a - L) * p["sat"]
    # gentle filmic S-curve around mid grey
    c = p.get("contrast", 0.0)
    a = np.clip(a, 0, 1)
    a = a + c * (a * a * (3 - 2 * a) - a)
    wb = p.get("warm_boost", 0.0)
    if wb > 0:
        # push warm highlights (the beam, lanterns, the lit sea) back toward gold: AgX
        # rolls bright saturated orange off to cream, which reads green next to violet
        L = luma(a)[..., None]
        warm = np.clip((a[..., 0:1] - a[..., 2:3]) * 4.0, 0, 1) * np.clip((L - 0.25) / 0.4, 0, 1)
        a = a + (a - L) * (wb * warm)
        a = a * (1 + 0.0 * warm)
    lift = np.array(p["lift"])
    a = lift + (1 - lift) * a
    # --- vignette (elliptical, soft)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w / 2) / (w / 2)
    ny = (yy - h / 2) / (h / 2)
    r = np.sqrt(nx ** 2 * 0.9 + ny ** 2 * 0.75)
    vig = 1 - p["vignette"] * np.clip(r - 0.35, 0, None) ** 1.6
    a = a * vig[..., None]
    # --- grain: mostly in the shadows and mids
    rng = np.random.default_rng(seed)
    g = rng.standard_normal((h, w, 3)).astype(np.float32)
    g = 0.7 * g[..., :1] + 0.3 * g          # mostly luma grain, a bit of colour
    if p["grain_size"] > 0.5:
        g = gauss_blur(g, p["grain_size"] * (w / 1080)) * (1.6 + p["grain_size"])
    L = luma(a)[..., None]
    amt = p["grain"] * (0.35 + 1.0 * (1 - np.clip(L, 0, 1)) ** 1.5) * (1 - 0.6 * np.clip(L - 0.8, 0, 1) / 0.2)
    a = a + g * amt
    return np.clip(a, 0, 1)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    src, dst_png, dst_jpg = argv[:3]
    preset = argv[3] if len(argv) > 3 else "default"
    p = dict(PRESETS["default"])
    p.update(PRESETS.get(preset, {}))
    a = load(src)
    out = finish(a, p)
    save(out, dst_png, "PNG")
    save(out, dst_jpg, "JPEG")
    print("[post] wrote", dst_png, dst_jpg)


if __name__ == "__main__":
    main()
