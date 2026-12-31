"""Render cozy sunlit hand-drawn SVG + Canvas anime cooking MP4 reels for all non-storyboard foods.

Keeps the 5 existing AI-painted 2x2 storyboards untouched (idli, masala-dosa, rava-dosa,
set-dosa, uttapam) unless --include-storyboards is explicitly passed.

Output: assets/videos/<slug>.mp4 (640x360, 24fps, 3.2s, H.264 yuv420p, faststart, muted).
Requires: playwright + Chromium + ffmpeg.
"""
import argparse
import io
import json
import os
import re
import subprocess
import sys
import time

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE_DIR, "assets", "videos")
SB_DIR = os.path.join(BASE_DIR, "assets", "storyboards")
STAGE_HTML = os.path.join(BASE_DIR, "scripts", "anime_reel_stage.html")

WIDTH, HEIGHT = 640, 360
FPS = 24
DURATION = 3.2
TOTAL_FRAMES = int(round(FPS * DURATION))  # 77 frames

# (Name, Counter Label, Price, Particle Theme, Template, Style, 4 Steps)
DISH_SPECS = [
    # Counter A — Tiffin
    ("Plain Dosa", "Counter A · Tiffin", 35, "steam", "tawa_dosa", "plain",
     ["Season hot iron tawa", "Spread delicate circle", "Crisp with golden ghee", "Fold & serve steaming"]),
    ("Vada", "Counter A · Tiffin", 25, "fry", "fry_kadai", "vada",
     ["Fluffy urad lentil batter", "Shape crisp vada rings", "Deep fry golden brown", "Serve hot with sambar"]),
    ("Poori", "Counter A · Tiffin", 40, "fry", "fry_kadai", "poori",
     ["Roll soft wheat discs", "Slide into hot oil", "Puff golden & airy", "Plate with potato sagu"]),
    ("Upma", "Counter A · Tiffin", 30, "steam", "rice_dish", "upma",
     ["Temper mustard & leaves", "Roast fragrant rava", "Simmer soft & fluffy", "Top roasted cashews"]),
    ("Pongal", "Counter A · Tiffin", 35, "steam", "rice_dish", "pongal",
     ["Simmer rice & moong dal", "Pour warm melted ghee", "Fry cashews & pepper", "Toss hot & serve"]),

    # Counter B — Snacks
    ("Samosa", "Counter B · Snacks", 25, "fry", "fry_kadai", "samosa",
     ["Spiced potato & pea mix", "Fold crisp triangle cones", "Deep fry golden flaky", "Serve mint & tamarind"]),
    ("Onion Bajji", "Counter B · Snacks", 30, "fry", "fry_kadai", "onion-bajji",
     ["Slice sweet onion rings", "Coat spiced besan batter", "Fry sizzling golden", "Dust chaat & serve hot"]),
    ("Mirchi Bajji", "Counter B · Snacks", 30, "fry", "fry_kadai", "mirchi-bajji",
     ["Stuff mild green chillies", "Dip golden gram batter", "Deep fry crispy puffed", "Serve tangy & steaming"]),
    ("Veg Sandwich", "Counter B · Snacks", 45, "fresh", "sandwich", "veg",
     ["Spread fresh mint chutney", "Layer cucumber & tomato", "Melt cheese & toast", "Slice golden triangles"]),
    ("Veg Burger", "Counter B · Snacks", 60, "fry", "burger", "veg",
     ["Toast warm sesame bun", "Sear crispy veg patty", "Melt cheese & lettuce", "Cap bun & serve hot"]),
    ("French Fries", "Counter B · Snacks", 50, "fry", "fry_kadai", "french-fries",
     ["Slice crisp potato batons", "Fry basket sizzling gold", "Toss warm spice & salt", "Serve hot with ketchup"]),
    ("Veg Puff", "Counter B · Snacks", 25, "fry", "bake_puff", "veg",
     ["Roll flaky pastry sheets", "Stuff spiced veg filling", "Bake golden & puffed", "Serve warm with dip"]),
    ("Cutlet", "Counter B · Snacks", 35, "fry", "tawa_cutlet", "veg",
     ["Mash spiced veggie mix", "Coat golden bread crumbs", "Sear crisp on hot pan", "Plate with tangy dip"]),
    ("Momos", "Counter B · Snacks", 60, "steam", "momos", "veg",
     ["Season cabbage & ginger", "Pleat soft dumplings", "Steam in bamboo basket", "Serve spicy red dip"]),
    ("Pani Puri", "Counter B · Snacks", 35, "fresh", "pani_puri", "chaat",
     ["Crack crisp hollow puris", "Fill potato-chana mash", "Drizzle sweet tamarind", "Pour chilled mint pani"]),

    # Counter C — Lunch
    ("South Indian Meals", "Counter C · Lunch", 75, "steam", "thali", "banana-leaf",
     ["Lay fresh banana leaf", "Scoop hot steamed rice", "Pour sambar & rasam", "Add papad & payasam"]),
    ("North Indian Meals", "Counter C · Lunch", 85, "steam", "thali", "north-steel",
     ["Set gleaming steel thali", "Add 2 butter chapatis", "Pour paneer & dal gravy", "Jeera rice & sweet"]),
    ("Veg Thali", "Counter C · Lunch", 80, "steam", "thali", "veg-steel",
     ["Arrange daily veg thali", "Scoop rice & dal tadka", "Add sabji & soft phulkas", "Finish curd & papad"]),
    ("Sambar Rice", "Counter C · Lunch", 45, "steam", "rice_dish", "sambar",
     ["Simmer tangy sambar dal", "Fold hot steamed rice", "Swirl golden ghee", "Serve with crisp papad"]),
    ("Curd Rice", "Counter C · Lunch", 40, "fresh", "curd_bowl", "curd",
     ["Mash soft warm rice", "Whip cool creamy curd", "Sizzle mustard tadka", "Top ruby pomegranate"]),
    ("Lemon Rice", "Counter C · Lunch", 40, "fresh", "rice_dish", "lemon",
     ["Toss golden turmeric rice", "Squeeze fresh lemon", "Add crunchy peanuts", "Finish curry leaves"]),
    ("Tomato Rice", "Counter C · Lunch", 45, "steam", "rice_dish", "tomato",
     ["Simmer ripe tomato masala", "Fold fluffy rice grains", "Infuse mint & spice", "Serve hot with raita"]),
    ("Veg Pulao", "Counter C · Lunch", 65, "steam", "rice_dish", "pulao",
     ["Saute peas & carrots", "Toss fragrant basmati", "Simmer whole spices", "Plate steaming hot"]),
    ("Veg Biryani", "Counter C · Lunch", 85, "steam", "rice_dish", "biryani",
     ["Saute spiced veggies", "Layer saffron basmati", "Seal handi for dum", "Open steam & raita"]),
    ("Chapati with Curry", "Counter C · Lunch", 50, "steam", "chapati_curry", "veg",
     ["Roll soft wheat dough", "Puff fresh on hot tawa", "Simmer mixed veg curry", "Plate 3 & fresh salad"]),
]


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")


def render_preview_sheet(targets, out_jpg: str):
    """Capture 1 mid-action + 1 plated frame per sample dish into a quick visual audit grid."""
    cols = 2
    rows = len(targets)
    sheet = Image.new("RGB", (cols * 320, rows * 180), (30, 20, 12))
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--disable-gpu-sandbox"])
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        page.goto(f"file://{STAGE_HTML}")
        page.wait_for_load_state("networkidle")
        for r, (idx, spec) in enumerate(targets):
            name, counter, price, theme, template, style, steps = spec
            cfg = {"name": name, "counter": counter, "price": price, "theme": theme,
                   "template": template, "style": style, "steps": steps, "seed": idx * 97 + 13}
            for c, fi in enumerate((int(TOTAL_FRAMES * 0.56), TOTAL_FRAMES - 6)):
                page.evaluate("([c, fi, tot, dur]) => window.renderFrame(c, fi, tot, dur)", [cfg, fi, TOTAL_FRAMES, DURATION])
                png = page.screenshot(type="png")
                im = Image.open(io.BytesIO(png)).resize((320, 180), Image.Resampling.LANCZOS)
                sheet.paste(im, (c * 320, r * 180))
        browser.close()
    sheet.save(out_jpg, quality=90)
    print(f"Saved preview sheet: {out_jpg} ({os.path.getsize(out_jpg) / 1024:.1f} KB)")


def render_videos(targets):
    os.makedirs(OUT_DIR, exist_ok=True)
    t0 = time.time()
    total_bytes = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--disable-gpu-sandbox"])
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        page.goto(f"file://{STAGE_HTML}")
        page.wait_for_load_state("networkidle")

        for count, (idx, spec) in enumerate(targets, 1):
            name, counter, price, theme, template, style, steps = spec
            slug = slugify(name)
            out_path = os.path.join(OUT_DIR, f"{slug}.mp4")
            cfg = {"name": name, "counter": counter, "price": price, "theme": theme,
                   "template": template, "style": style, "steps": steps, "seed": idx * 97 + 13}

            cmd = [
                "ffmpeg", "-y", "-loglevel", "error",
                "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(FPS), "-i", "-",
                "-an",
                "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                out_path,
            ]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            try:
                for fi in range(TOTAL_FRAMES):
                    page.evaluate("([c, fi, tot, dur]) => window.renderFrame(c, fi, tot, dur)",
                                  [cfg, fi, TOTAL_FRAMES, DURATION])
                    jpg = page.screenshot(type="jpeg", quality=93)
                    proc.stdin.write(jpg)
                proc.stdin.close()
                ret = proc.wait()
                if ret != 0:
                    raise RuntimeError(f"ffmpeg exited {ret} for {slug}")
            except Exception:
                proc.kill()
                proc.wait()
                raise

            sz = os.path.getsize(out_path)
            total_bytes += sz
            print(f"  [{count:02d}/{len(targets):02d}] {slug}.mp4 ({sz / 1024:.1f} KB) [{template}:{style}]")

        browser.close()
    elapsed = time.time() - t0
    print(f"Rendered {len(targets)} cozy anime MP4 reels in {elapsed:.1f}s ({total_bytes / (1024 * 1024):.2f} MB)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--slugs", nargs="*", help="Only render these dish slugs")
    parser.add_argument("--include-storyboards", action="store_true", help="Also overwrite dishes with AI storyboards")
    parser.add_argument("--preview-sheet", help="Write a 2-column audit JPEG instead of MP4s")
    args = parser.parse_args()

    selected = []
    for idx, spec in enumerate(DISH_SPECS):
        slug = slugify(spec[0])
        if args.slugs and slug not in args.slugs:
            continue
        sb_path = os.path.join(SB_DIR, f"{slug}.jpg")
        if os.path.exists(sb_path) and not args.include_storyboards:
            print(f"  [SKIP AI-SB] {slug}")
            continue
        selected.append((idx, spec))

    if not selected:
        print("No matching dishes selected.")
        return 0

    if args.preview_sheet:
        render_preview_sheet(selected, args.preview_sheet)
    else:
        render_videos(selected)
    return 0


if __name__ == "__main__":
    sys.exit(main())
