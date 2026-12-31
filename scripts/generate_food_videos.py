"""Generate lightweight, web-ready photo-based preparation MP4 videos for all 30 foods.

Output: assets/videos/<slug>.mp4 (640x360, H.264 yuv420p, faststart, muted, no audio).
Each video animates the dish's authentic photograph from static/images/foods/ with:
  - Smooth Ken Burns zoom & gentle pan across the real food photo
  - Animated rising translucent steam wisps
  - 4 dish-specific sequential preparation step cards + golden progress bar
  - Final served badge reveal with dish name, counter, and price
"""
import math
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE_DIR, "assets", "videos")
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

WIDTH, HEIGHT = 640, 360
FPS = 24
DURATION = 3.6
TOTAL_FRAMES = int(FPS * DURATION)

FOOD_VIDEOS = [
    # Counter A – Tiffin
    ("Idli", "Counter A · Tiffin", 30, "static/images/foods/idli.jpg",
     ["Heat steamer with fresh water", "Pour rice-urad batter in moulds", "Steam till soft & fluffy", "Serve with sambar & chutney"]),
    ("Masala Dosa", "Counter A · Tiffin", 45, "static/images/foods/masala_dosa.jpg",
     ["Heat cast-iron tawa evenly", "Swirl golden fermented batter", "Add spiced potato masala", "Fold crisp & serve hot"]),
    ("Plain Dosa", "Counter A · Tiffin", 35, "static/images/foods/plain_dosa.jpg",
     ["Season hot cast-iron tawa", "Spread thin crispy batter circle", "Roast with butter till golden", "Fold & serve with chutney"]),
    ("Set Dosa", "Counter A · Tiffin", 40, "static/images/foods/set_dosa.jpg",
     ["Heat lightly oiled tawa", "Pour 3 soft spongy batter discs", "Cover & cook till airy", "Stack with veg sagu & chutney"]),
    ("Rava Dosa", "Counter A · Tiffin", 50, "static/images/foods/rava_dosa.jpg",
     ["Mix crisp semolina lacy batter", "Pour net pattern on hot tawa", "Add pepper, cumin & chilli", "Crisp golden fold & serve"]),
    ("Vada", "Counter A · Tiffin", 25, "static/images/foods/vada.jpg",
     ["Whisk fluffy urad lentil batter", "Shape crisp rings & drop in oil", "Deep fry till golden brown", "Serve hot with sambar & dip"]),
    ("Poori", "Counter A · Tiffin", 40, "static/images/foods/poori.jpg",
     ["Roll soft whole-wheat dough", "Slide gently into hot oil", "Watch pooris puff golden", "Plate with spiced potato sagu"]),
    ("Upma", "Counter A · Tiffin", 30, "static/images/foods/upma.jpg",
     ["Temper mustard & curry leaves", "Roast fragrant rava & veggies", "Simmer softly till fluffy", "Top with cashews & serve warm"]),
    ("Pongal", "Counter A · Tiffin", 35, "static/images/foods/pongal.jpg",
     ["Simmer rice & yellow moong dal", "Drizzle rich pure melted ghee", "Fry pepper, ginger & cashews", "Toss tadka & serve hot"]),
    ("Uttapam", "Counter A · Tiffin", 45, "static/images/foods/uttapam.jpg",
     ["Pour thick batter on hot tawa", "Top with onion & ripe tomato", "Scatter fresh green coriander", "Roast golden & serve hot"]),

    # Counter B – Snacks
    ("Samosa", "Counter B · Snacks", 25, "static/images/foods/samosa_snacks.jpg",
     ["Stuff crisp cones with spiced potato", "Seal flaky pyramid pastry edges", "Deep fry till crunchy golden", "Serve with mint & tamarind"]),
    ("Onion Bajji", "Counter B · Snacks", 30, "static/images/foods/onion_bajji.jpg",
     ["Slice sweet onion rings thinly", "Coat in spiced besan batter", "Fry till crispy golden brown", "Dust chaat & serve hot"]),
    ("Mirchi Bajji", "Counter B · Snacks", 30, "static/images/foods/mirchi_bajji.jpg",
     ["Stuff mild green chillies with spice", "Dip evenly in golden gram batter", "Fry sizzling until crisp", "Garnish onion & serve tangy"]),
    ("Veg Sandwich", "Counter B · Snacks", 45, "static/images/foods/veg_sandwich.jpg",
     ["Spread fresh green mint chutney", "Layer cucumber & red tomato", "Add cheese & double-deck toast", "Slice diagonal & serve crisp"]),
    ("Veg Burger", "Counter B · Snacks", 60, "static/images/foods/veg_burger.jpg",
     ["Toast golden sesame burger bun", "Place crispy spiced veg patty", "Add cheese, tomato & lettuce", "Cap bun & serve hot"]),
    ("French Fries", "Counter B · Snacks", 50, "static/images/foods/french_fries.jpg",
     ["Cut crisp golden potato batons", "Fry basket till extra crunchy", "Toss rock salt & peri-peri", "Serve hot with ketchup dip"]),
    ("Veg Puff", "Counter B · Snacks", 25, "static/images/foods/veg_puff.jpg",
     ["Prep flaky layered puff pastry", "Fill savory curried vegetables", "Bake golden till crisp & puffed", "Serve warm with tomato dip"]),
    ("Cutlet", "Counter B · Snacks", 35, "static/images/foods/veg_cutlet.jpg",
     ["Mash spiced garden vegetables", "Coat patties in golden crumbs", "Sear crisp on hot griddle", "Plate fresh with tangy dip"]),
    ("Momos", "Counter B · Snacks", 60, "static/images/foods/momos.jpg",
     ["Stuff minced cabbage & ginger", "Pleat tender dumpling wrappers", "Steam in hot bamboo basket", "Serve with fiery chilli dip"]),
    ("Pani Puri", "Counter B · Snacks", 35, "static/images/foods/pani_puri.jpg",
     ["Crack crisp hollow golden puris", "Fill spiced potato & chickpea", "Drizzle sweet tamarind chutney", "Pour chilled zesty mint pani"]),

    # Counter C – Lunch
    ("South Indian Meals", "Counter C · Lunch", 75, "static/images/foods/veg_meals.jpg",
     ["Lay clean fresh banana leaf", "Scoop hot fluffy steamed rice", "Add sambar, rasam & kootu", "Finish with papad & payasam"]),
    ("North Indian Meals", "Counter C · Lunch", 85, "static/images/foods/north_indian_meals.jpg",
     ["Arrange sparkling steel thali", "Add 2 soft butter chapatis", "Pour paneer curry & dal makhani", "Finish jeera rice & gulab jamun"]),
    ("Veg Thali", "Counter C · Lunch", 80, "static/images/foods/veg_thali.jpg",
     ["Set balanced daily campus thali", "Add steamed rice & dal tadka", "Place dry sabji & soft phulkas", "Finish with cool curd & papad"]),
    ("Sambar Rice", "Counter C · Lunch", 45, "static/images/foods/sambar_rice.jpg",
     ["Simmer tangy dal & drumsticks", "Fold soft hot cooked rice", "Swirl pure aromatic ghee", "Serve hot with crisp papad"]),
    ("Curd Rice", "Counter C · Lunch", 40, "static/images/foods/curd_rice.jpg",
     ["Mash soft warm rice smoothly", "Mix cool creamy fresh curd", "Temper mustard & curry leaves", "Garnish ruby pomegranate"]),
    ("Lemon Rice", "Counter C · Lunch", 40, "static/images/foods/lemon_rice.jpg",
     ["Toss fragrant turmeric rice", "Squeeze fresh zesty lemon juice", "Add roasted crunchy peanuts", "Finish with curry leaves"]),
    ("Tomato Rice", "Counter C · Lunch", 45, "static/images/foods/tomato_rice.jpg",
     ["Cook spiced ripe tomato masala", "Fold fragrant rice into gravy", "Infuse whole spices & mint", "Serve hot with cool raita"]),
    ("Veg Pulao", "Counter C · Lunch", 65, "static/images/foods/veg_fried_rice.jpg",
     ["Saute peas, carrots & beans", "Toss long-grain basmati rice", "Infuse cardamom & aromatic spice", "Plate steaming hot & serve"]),
    ("Veg Biryani", "Counter C · Lunch", 85, "static/images/foods/veg_biryani.jpg",
     ["Layer saffron basmati & masala", "Top herbs & caramelized onions", "Seal clay handi for dum cook", "Open steaming & serve raita"]),
    ("Chapati with Curry", "Counter C · Lunch", 50, "static/images/foods/chapati_curry.jpg",
     ["Roll soft whole-wheat chapatis", "Puff fresh on hot iron tawa", "Simmer rich mixed veg curry", "Plate 3 chapatis & salad"]),
]


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")


def ease_out_cubic(t: float) -> float:
    return 1.0 - (1.0 - max(0.0, min(1.0, t))) ** 3


def load_cover(img_path: str, target_w: int, target_h: int) -> Image.Image:
    im = Image.open(img_path).convert("RGB")
    sw, sh = im.size
    # Upscale slightly so Ken Burns zoom/pan stays sharp with zero black bars
    pad_w, pad_h = int(target_w * 1.24), int(target_h * 1.24)
    scale = max(pad_w / sw, pad_h / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    return im


def build_gradient_overlay(w: int, h: int) -> Image.Image:
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    # Subtle top vignette + rich bottom readability gradient
    for y in range(72):
        alpha = int(125 * (1.0 - y / 72.0))
        draw.line([(0, y), (w, y)], fill=(10, 15, 28, alpha))
    for y in range(h - 140, h):
        frac = (y - (h - 140)) / 140.0
        alpha = int(205 * (frac ** 1.15))
        draw.line([(0, y), (w, y)], fill=(10, 15, 28, alpha))
    return overlay


def generate_one(entry, font_title, font_sub, font_step, font_badge, grad_overlay):
    name, counter_label, price, rel_img, steps = entry
    img_path = os.path.join(BASE_DIR, rel_img)
    if not os.path.exists(img_path):
        raise FileNotFoundError(f"Missing photo for {name}: {img_path}")

    slug = slugify(name)
    out_path = os.path.join(OUT_DIR, f"{slug}.mp4")

    base_big = load_cover(img_path, WIDTH, HEIGHT)
    bw, bh = base_big.size

    # Pre-create warm appetizing slightly enriched copy for final hero shot
    base_hero = ImageEnhance.Contrast(ImageEnhance.Color(base_big).enhance(1.10)).enhance(1.05)

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS),
        "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        out_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    try:
        for fi in range(TOTAL_FRAMES):
            t = fi / max(1, TOTAL_FRAMES - 1)  # 0.0 -> 1.0
            sec = fi / FPS

            # Ken Burns dynamic camera motion (zoom in + gentle pan)
            zoom = 1.0 + 0.14 * ease_out_cubic(t)
            pan_x = (math.sin(t * math.pi) * 0.5 + 0.5) * 0.55 + 0.22 * t
            pan_y = 0.5 - 0.12 * math.sin(t * math.pi)

            crop_w = min(bw, int(WIDTH * 1.24 / zoom))
            crop_h = min(bh, int(HEIGHT * 1.24 / zoom))
            left = max(0, min(bw - crop_w, int((bw - crop_w) * pan_x)))
            top = max(0, min(bh - crop_h, int((bh - crop_h) * pan_y)))

            src = base_hero if sec >= 2.75 else base_big
            frame = src.crop((left, top, left + crop_w, top + crop_h)).resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)

            # Soft cinematic fade-in on first 0.25s
            if sec < 0.25:
                frame = ImageEnhance.Brightness(frame).enhance(0.55 + 0.45 * (sec / 0.25))

            rgba = frame.convert("RGBA")
            rgba.alpha_composite(grad_overlay)

            # Subtle rising translucent steam wisps floating over the food
            steam_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            sd = ImageDraw.Draw(steam_layer)
            for si in range(3):
                phase = (t * 2.1 + si * 0.33) % 1.0
                sx = 200 + si * 120 + int(math.sin((t + si) * 5.0) * 14)
                sy = int(215 - phase * 125)
                sr = int(24 + phase * 26)
                sa = int(38 * math.sin(phase * math.pi))
                if sa > 2:
                    sd.ellipse((sx - sr, sy - sr * 1.3, sx + sr, sy + sr * 1.3), fill=(255, 255, 255, sa))
            steam_layer = steam_layer.filter(ImageFilter.GaussianBlur(radius=9))
            rgba.alpha_composite(steam_layer)

            # Soft golden diagonal shimmer sweep during final hero reveal (2.8s -> 3.4s)
            if 2.78 <= sec <= 3.42:
                sp = (sec - 2.78) / 0.64
                sx = int(-140 + sp * (WIDTH + 280))
                shimmer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
                shd = ImageDraw.Draw(shimmer)
                shd.polygon([(sx, 0), (sx + 75, 0), (sx - 45, HEIGHT), (sx - 120, HEIGHT)], fill=(255, 245, 200, 42))
                shimmer = shimmer.filter(ImageFilter.GaussianBlur(radius=10))
                rgba.alpha_composite(shimmer)

            draw = ImageDraw.Draw(rgba)

            # Top-left Counter pill
            draw.rounded_rectangle((18, 16, 186, 42), radius=13, fill=(15, 118, 83, 225))
            draw.text((30, 22), counter_label.upper(), font=font_badge, fill=(255, 255, 255, 255))

            # Top-right Price badge (or SERVED check badge at end)
            if sec >= 2.85:
                draw.rounded_rectangle((WIDTH - 148, 16, WIDTH - 18, 42), radius=13, fill=(16, 185, 129, 240))
                draw.text((WIDTH - 134, 22), "FRESH & READY", font=font_badge, fill=(255, 255, 255, 255))
            else:
                price_txt = f"Rs. {price}"
                draw.rounded_rectangle((WIDTH - 104, 16, WIDTH - 18, 42), radius=13, fill=(15, 23, 42, 205), outline=(251, 191, 36, 220), width=2)
                draw.text((WIDTH - 89, 22), price_txt, font=font_badge, fill=(254, 240, 138, 255))

            # Bottom Dish Name
            draw.text((22, HEIGHT - 108), name, font=font_title, fill=(255, 255, 255, 255))

            # Active Step Card (4 sequential cooking steps across 0.15s -> 2.95s)
            step_idx = min(3, max(0, int((sec - 0.15) / 0.70)))
            step_local = ((sec - 0.15) % 0.70) / 0.70 if sec >= 0.15 else 0.0
            slide = int((1.0 - ease_out_cubic(min(1.0, step_local * 3.0))) * 18) if sec < 2.95 else 0
            label_prefix = "READY" if sec >= 2.95 else f"STEP {step_idx + 1}/4"
            step_text = "Served fresh — tap Add to Cart!" if sec >= 2.95 else steps[step_idx]
            card_color = (16, 185, 129, 230) if sec >= 2.95 else (245, 158, 11, 235)

            card_y = HEIGHT - 70 + slide
            draw.rounded_rectangle((22, card_y, 92, card_y + 24), radius=6, fill=card_color)
            draw.text((31, card_y + 5), label_prefix, font=font_badge, fill=(15, 23, 42, 255))
            draw.text((102, card_y + 3), step_text, font=font_step, fill=(241, 245, 249, 255))

            # Step indicator dots bottom-right
            for di in range(4):
                dx = WIDTH - 86 + di * 18
                dy = HEIGHT - 58
                is_done = (sec >= 2.95) or (di < step_idx)
                is_cur = (sec < 2.95) and (di == step_idx)
                dcol = (16, 185, 129, 255) if is_done else ((251, 191, 36, 255) if is_cur else (148, 163, 184, 150))
                r = 6 if is_cur else 4
                draw.ellipse((dx - r, dy - r, dx + r, dy + r), fill=dcol)

            # Bottom sleek video timeline bar (0% -> 100%)
            draw.rounded_rectangle((22, HEIGHT - 28, WIDTH - 22, HEIGHT - 21), radius=4, fill=(255, 255, 255, 65))
            fill_w = max(8, int((WIDTH - 44) * min(1.0, t)))
            bar_col = (16, 185, 129, 255) if t >= 0.8 else (251, 191, 36, 255)
            draw.rounded_rectangle((22, HEIGHT - 28, 22 + fill_w, HEIGHT - 21), radius=4, fill=bar_col)

            # Live cooking label bottom sub-line
            draw.text((22, HEIGHT - 17), f"Smart Canteen AI  ·  {sec:.1f}s / {DURATION:.1f}s", font=font_sub, fill=(203, 213, 225, 220))

            proc.stdin.write(rgba.convert("RGB").tobytes())

        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg failed for {name} (exit {ret})")
    except Exception:
        proc.kill()
        proc.wait()
        raise

    size_kb = os.path.getsize(out_path) / 1024
    print(f"  [OK] {slug}.mp4 ({size_kb:.1f} KB)")
    return out_path


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    font_title = ImageFont.truetype(FONT_BOLD, 28)
    font_step = ImageFont.truetype(FONT_BOLD, 15)
    font_badge = ImageFont.truetype(FONT_BOLD, 12)
    font_sub = ImageFont.truetype(FONT_REG, 10)
    grad_overlay = build_gradient_overlay(WIDTH, HEIGHT)

    print(f"Generating {len(FOOD_VIDEOS)} preparation MP4 videos in {OUT_DIR}...")
    total_bytes = 0
    for entry in FOOD_VIDEOS:
        p = generate_one(entry, font_title, font_sub, font_step, font_badge, grad_overlay)
        total_bytes += os.path.getsize(p)
    print(f"Done! {len(FOOD_VIDEOS)} videos generated. Total size: {total_bytes / (1024 * 1024):.2f} MB")


if __name__ == "__main__":
    sys.exit(main())
