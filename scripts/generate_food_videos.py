"""Generate cozy, sunlit hand-drawn anime step-by-step cooking MP4 videos for all 30 foods.

Output: assets/videos/<slug>.mp4 (640x360, 24fps, 3.2s, H.264 yuv420p, faststart, muted, no audio).

Two seamless modes share one unified warm sunlit culinary film aesthetic:
  - Storyboard Mode (automatic when assets/storyboards/<slug>.jpg exists):
      Splits the 2x2 hand-drawn anime cooking storyboard into 4 clean 16:9 scenes and animates
      them with cinematic pans/zooms, sunlit cross-dissolves, curling steam ribbons, floating
      kitchen dust motes, golden sunlight beams, and a warm parchment step-by-step HUD.
  - Painted Photo Mode (used for items without a 2x2 storyboard yet):
      Transforms the dish's authentic photograph (static/images/foods/*.jpg) into a warm
      watercolor-gouache + sepia ink-line illustration paired with a cozy animated kitchen
      prep stove/vessel opening scene, active macro cooking sweep, golden sizzle finish,
      and steaming plated hero reveal — matching the storyboard videos seamlessly.
"""
import concurrent.futures
import math
import os
import random
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE_DIR, "assets", "videos")
SB_DIR = os.path.join(BASE_DIR, "assets", "storyboards")
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

WIDTH, HEIGHT = 640, 360
WORK_W, WORK_H = 720, 405
FPS = 24
DURATION = 3.2
TOTAL_FRAMES = int(round(FPS * DURATION))  # 77 crisp smooth frames (0.8s per cooking step)
STEP_BOUNDARIES = (0.0, 0.25, 0.50, 0.75, 1.0)
FADE_HALF = 0.032  # smooth sunlit cross-dissolve between steps

# (Name, Counter Label, Price, Photo Path, Particle Theme, Kitchen Mode, 4 Prep Steps)
# Particle Theme: "steam" | "fry" | "fresh"
# Kitchen Mode:   "tawa" | "steam" | "fry" | "rice" | "thali" | "fresh"
FOOD_VIDEOS = [
    # Counter A – Tiffin
    ("Idli", "Counter A · Tiffin", 30, "static/images/foods/idli.jpg", "steam", "steam",
     ["Simmer water in steamer", "Pour soft rice batter", "Steam plump & fluffy", "Sambar & chutney ready"]),
    ("Masala Dosa", "Counter A · Tiffin", 45, "static/images/foods/masala_dosa.jpg", "steam", "tawa",
     ["Heat cast-iron tawa", "Swirl thin batter spiral", "Add spiced potato masala", "Roll crisp & serve hot"]),
    ("Plain Dosa", "Counter A · Tiffin", 35, "static/images/foods/plain_dosa.jpg", "steam", "tawa",
     ["Season hot iron tawa", "Spread delicate circle", "Crisp with golden ghee", "Fold & serve steaming"]),
    ("Set Dosa", "Counter A · Tiffin", 40, "static/images/foods/set_dosa.jpg", "steam", "tawa",
     ["Brush tawa with ghee", "Pour 3 thick soft discs", "Steam airy & spongy", "Stack with veg sagu"]),
    ("Rava Dosa", "Counter A · Tiffin", 50, "static/images/foods/rava_dosa.jpg", "fry", "tawa",
     ["Whisk spiced rava batter", "Pour lacy crisp net", "Roast amber edges", "Fold crisp & serve hot"]),
    ("Vada", "Counter A · Tiffin", 25, "static/images/foods/vada.jpg", "fry", "fry",
     ["Fluffy urad lentil batter", "Shape crisp vada rings", "Deep fry golden brown", "Serve hot with sambar"]),
    ("Poori", "Counter A · Tiffin", 40, "static/images/foods/poori.jpg", "fry", "fry",
     ["Roll soft wheat discs", "Slide into hot oil", "Puff golden & airy", "Plate with potato sagu"]),
    ("Upma", "Counter A · Tiffin", 30, "static/images/foods/upma.jpg", "steam", "rice",
     ["Temper mustard & leaves", "Roast fragrant rava", "Simmer soft & fluffy", "Top roasted cashews"]),
    ("Pongal", "Counter A · Tiffin", 35, "static/images/foods/pongal.jpg", "steam", "rice",
     ["Simmer rice & moong dal", "Pour warm melted ghee", "Fry cashews & pepper", "Toss hot & serve"]),
    ("Uttapam", "Counter A · Tiffin", 45, "static/images/foods/uttapam.jpg", "steam", "tawa",
     ["Pour thick rice batter", "Scatter onion & tomato", "Press & roast golden", "Serve crisp with chutney"]),

    # Counter B – Snacks
    ("Samosa", "Counter B · Snacks", 25, "static/images/foods/samosa_snacks.jpg", "fry", "fry",
     ["Spiced potato & pea mix", "Fold crisp triangle cones", "Deep fry golden flaky", "Serve mint & tamarind"]),
    ("Onion Bajji", "Counter B · Snacks", 30, "static/images/foods/onion_bajji.jpg", "fry", "fry",
     ["Slice sweet onion rings", "Coat spiced besan batter", "Fry sizzling golden", "Dust chaat & serve hot"]),
    ("Mirchi Bajji", "Counter B · Snacks", 30, "static/images/foods/mirchi_bajji.jpg", "fry", "fry",
     ["Stuff mild green chillies", "Dip golden gram batter", "Deep fry crispy puffed", "Serve tangy & steaming"]),
    ("Veg Sandwich", "Counter B · Snacks", 45, "static/images/foods/veg_sandwich.jpg", "fresh", "fresh",
     ["Spread fresh mint chutney", "Layer cucumber & tomato", "Melt cheese & toast", "Slice golden triangles"]),
    ("Veg Burger", "Counter B · Snacks", 60, "static/images/foods/veg_burger.jpg", "fry", "tawa",
     ["Toast warm sesame bun", "Sear crispy veg patty", "Melt cheese & lettuce", "Cap bun & serve hot"]),
    ("French Fries", "Counter B · Snacks", 50, "static/images/foods/french_fries.jpg", "fry", "fry",
     ["Slice crisp potato batons", "Fry basket sizzling gold", "Toss warm spice & salt", "Serve hot with ketchup"]),
    ("Veg Puff", "Counter B · Snacks", 25, "static/images/foods/veg_puff.jpg", "fry", "fry",
     ["Roll flaky pastry sheets", "Stuff spiced veg filling", "Bake golden & puffed", "Serve warm with dip"]),
    ("Cutlet", "Counter B · Snacks", 35, "static/images/foods/veg_cutlet.jpg", "fry", "tawa",
     ["Mash spiced veggie mix", "Coat golden bread crumbs", "Sear crisp on hot pan", "Plate with tangy dip"]),
    ("Momos", "Counter B · Snacks", 60, "static/images/foods/momos.jpg", "steam", "steam",
     ["Season cabbage & ginger", "Pleat soft dumplings", "Steam in bamboo basket", "Serve spicy red dip"]),
    ("Pani Puri", "Counter B · Snacks", 35, "static/images/foods/pani_puri.jpg", "fresh", "fresh",
     ["Crack crisp hollow puris", "Fill potato-chana mash", "Drizzle sweet tamarind", "Pour chilled mint pani"]),

    # Counter C – Lunch
    ("South Indian Meals", "Counter C · Lunch", 75, "static/images/foods/veg_meals.jpg", "steam", "thali",
     ["Lay fresh banana leaf", "Scoop hot steamed rice", "Pour sambar & rasam", "Add papad & payasam"]),
    ("North Indian Meals", "Counter C · Lunch", 85, "static/images/foods/north_indian_meals.jpg", "steam", "thali",
     ["Set gleaming steel thali", "Add 2 butter chapatis", "Pour paneer & dal gravy", "Jeera rice & sweet"]),
    ("Veg Thali", "Counter C · Lunch", 80, "static/images/foods/veg_thali.jpg", "steam", "thali",
     ["Arrange daily veg thali", "Scoop rice & dal tadka", "Add sabji & soft phulkas", "Finish curd & papad"]),
    ("Sambar Rice", "Counter C · Lunch", 45, "static/images/foods/sambar_rice.jpg", "steam", "rice",
     ["Simmer tangy sambar dal", "Fold hot steamed rice", "Swirl golden ghee", "Serve with crisp papad"]),
    ("Curd Rice", "Counter C · Lunch", 40, "static/images/foods/curd_rice.jpg", "fresh", "fresh",
     ["Mash soft warm rice", "Whip cool creamy curd", "Sizzle mustard tadka", "Top ruby pomegranate"]),
    ("Lemon Rice", "Counter C · Lunch", 40, "static/images/foods/lemon_rice.jpg", "fresh", "rice",
     ["Toss golden turmeric rice", "Squeeze fresh lemon", "Add crunchy peanuts", "Finish curry leaves"]),
    ("Tomato Rice", "Counter C · Lunch", 45, "static/images/foods/tomato_rice.jpg", "steam", "rice",
     ["Simmer ripe tomato masala", "Fold fluffy rice grains", "Infuse mint & spice", "Serve hot with raita"]),
    ("Veg Pulao", "Counter C · Lunch", 65, "static/images/foods/veg_fried_rice.jpg", "steam", "rice",
     ["Saute peas & carrots", "Toss fragrant basmati", "Simmer whole spices", "Plate steaming hot"]),
    ("Veg Biryani", "Counter C · Lunch", 85, "static/images/foods/veg_biryani.jpg", "steam", "rice",
     ["Saute spiced veggies", "Layer saffron basmati", "Seal handi for dum", "Open steam & raita"]),
    ("Chapati with Curry", "Counter C · Lunch", 50, "static/images/foods/chapati_curry.jpg", "steam", "tawa",
     ["Roll soft wheat dough", "Puff fresh on hot tawa", "Simmer mixed veg curry", "Plate 3 & fresh salad"]),
]


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_sine(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def apply_warm_sunlit_grade(rgb: Image.Image) -> Image.Image:
    """Apply subtle warm golden sunlit Studio-Ghibli film grade."""
    r, g, b = rgb.split()
    r = r.point(lambda x: min(255, int(x * 1.05 + 8)))
    g = g.point(lambda x: min(255, int(x * 1.02 + 4)))
    b = b.point(lambda x: max(0, min(255, int(x * 0.92))))
    out = Image.merge("RGB", (r, g, b))
    out = ImageEnhance.Color(out).enhance(1.16)
    return ImageEnhance.Contrast(out).enhance(1.04)


def stylize_anime_gouache(img_path: str) -> Image.Image:
    """Convert an authentic food photo into a cozy sunlit hand-painted gouache illustration."""
    im = Image.open(img_path).convert("RGB")
    sw, sh = im.size
    scale = max(WORK_W / sw, WORK_H / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    im = im.crop(((nw - WORK_W) // 2, (nh - WORK_H) // 2, (nw - WORK_W) // 2 + WORK_W, (nh - WORK_H) // 2 + WORK_H))

    # Gentle painterly smoothing while preserving appetizing food texture
    soft = im.filter(ImageFilter.MedianFilter(size=3)).filter(ImageFilter.SMOOTH_MORE)
    painted = Image.blend(im, soft, 0.58)
    painted = apply_warm_sunlit_grade(painted)

    # Subtle sepia hand-drawn ink outlines
    edges = im.convert("L").filter(ImageFilter.FIND_EDGES).filter(ImageFilter.GaussianBlur(radius=0.5))
    edge_alpha = edges.point(lambda p: 0 if p < 34 else min(115, int((p - 34) * 0.95)))
    ink = Image.new("RGBA", (WORK_W, WORK_H), (62, 37, 20, 255))
    ink.putalpha(edge_alpha)

    canvas = painted.convert("RGBA")
    canvas.alpha_composite(ink)

    # Warm cream sunlit glow from top-left window
    glow = Image.new("RGBA", (WORK_W, WORK_H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-120, -140, 380, 260), fill=(255, 240, 195, 58))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=46))
    canvas.alpha_composite(glow)
    return canvas.convert("RGB")


def load_storyboard_panels(sb_path: str):
    """Split a 2x2 anime storyboard cleanly with divider trimming into 4 crisp WORK_W x WORK_H RGB panels."""
    im = Image.open(sb_path).convert("RGB")
    w, h = im.size
    hw, hh = w // 2, h // 2
    mx, my = max(4, int(hw * 0.018)), max(4, int(hh * 0.018))
    boxes = [
        (mx, my, hw - mx, hh - my),          # Top-left: Step 1
        (hw + mx, my, w - mx, hh - my),      # Top-right: Step 2
        (mx, hh + my, hw - mx, h - my),      # Bottom-left: Step 3
        (hw + mx, hh + my, w - mx, h - my),  # Bottom-right: Step 4
    ]
    panels = []
    for box in boxes:
        crop = im.crop(box).resize((WORK_W, WORK_H), Image.Resampling.LANCZOS)
        panels.append(ImageEnhance.Contrast(ImageEnhance.Color(crop).enhance(1.06)).enhance(1.03))
    return panels


def build_cozy_kitchen_bg(kitchen_mode: str, painted_hero: Image.Image) -> Image.Image:
    """Create a rich, warm sunlit anime kitchen backdrop with an editorial recipe-card intro."""
    # Deeply softened, warm sunlit dish backdrop so colors harmonize perfectly with Step 2-4
    bg = painted_hero.filter(ImageFilter.GaussianBlur(radius=22))
    bg = ImageEnhance.Brightness(ImageEnhance.Color(bg).enhance(1.18)).enhance(0.68).convert("RGBA")

    # Warm cream sunlit window wash & soft wooden-table vignette at bottom
    wash = Image.new("RGBA", (WORK_W, WORK_H), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wash)
    wd.rectangle((0, 0, WORK_W, WORK_H), fill=(255, 232, 186, 42))
    wd.ellipse((-110, -130, 420, 290), fill=(255, 248, 214, 108))
    wd.rectangle((0, WORK_H - 120, WORK_W, WORK_H), fill=(52, 30, 14, 72))
    wash = wash.filter(ImageFilter.GaussianBlur(radius=28))
    bg.alpha_composite(wash)

    # Diagonal golden morning sunbeams
    beam = Image.new("RGBA", (WORK_W, WORK_H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(beam)
    bd.polygon([(10, 0), (195, 0), (490, WORK_H), (175, WORK_H)], fill=(255, 244, 198, 52))
    bd.polygon([(260, 0), (360, 0), (650, WORK_H), (470, WORK_H)], fill=(255, 238, 178, 30))
    beam = beam.filter(ImageFilter.GaussianBlur(radius=18))
    bg.alpha_composite(beam)

    # Subtle glowing heat/aroma bokeh ring behind center recipe card
    halo_col = (110, 231, 183, 92) if kitchen_mode == "fresh" else (253, 224, 71, 95)
    halo = Image.new("RGBA", (WORK_W, WORK_H), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.ellipse((WORK_W // 2 - 210, 56, WORK_W // 2 + 210, 296), fill=halo_col)
    halo = halo.filter(ImageFilter.GaussianBlur(radius=42))
    bg.alpha_composite(halo)

    # Editorial Polaroid-framed cozy illustrated preview card centered above HUD
    tw, th = 356, 198
    thumb = painted_hero.resize((tw, th), Image.Resampling.LANCZOS)
    shadow = Image.new("RGBA", (tw + 36, th + 38), (0, 0, 0, 0))
    shd = ImageDraw.Draw(shadow)
    shd.rounded_rectangle((12, 16, tw + 24, th + 28), radius=14, fill=(32, 16, 6, 128))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=10))

    card = Image.new("RGBA", (tw + 20, th + 22), (255, 250, 236, 250))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle((0, 0, tw + 19, th + 21), radius=12, fill=(255, 250, 236, 250), outline=(188, 146, 94, 210), width=3)
    card.paste(thumb, (10, 10))
    rot_shadow = shadow.rotate(-2.4, resample=Image.Resampling.BICUBIC, expand=True)
    rot_card = card.rotate(-2.4, resample=Image.Resampling.BICUBIC, expand=True)

    sx = (WORK_W - rot_shadow.width) // 2
    sy = 46
    bg.alpha_composite(rot_shadow, (sx, sy))
    bg.alpha_composite(rot_card, ((WORK_W - rot_card.width) // 2, 48))
    return bg.convert("RGB")


def crop_ken_burns(panel: Image.Image, zoom: float, pan_x: float, pan_y: float) -> Image.Image:
    """Smoothly zoom & pan inside WORK_W x WORK_H panel to output WIDTH x HEIGHT."""
    cw = WORK_W / zoom
    ch = WORK_H / zoom
    cx = WORK_W * (0.5 + pan_x)
    cy = WORK_H * (0.5 + pan_y)
    left = max(0.0, min(WORK_W - cw, cx - cw / 2.0))
    top = max(0.0, min(WORK_H - ch, cy - ch / 2.0))
    crop = panel.crop((int(round(left)), int(round(top)), int(round(left + cw)), int(round(top + ch))))
    return crop.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def make_particles(seed: int):
    rng = random.Random(seed)
    steam_ribbons = [
        {"x": rng.uniform(110, WIDTH - 110), "y0": rng.uniform(140, 265), "h": rng.uniform(75, 130),
         "w": rng.uniform(14, 26), "speed": rng.uniform(0.55, 0.95), "phase": rng.uniform(0, 1)}
        for _ in range(7)
    ]
    motes = [
        {"x": rng.uniform(24, WIDTH - 24), "y0": rng.uniform(30, HEIGHT - 80), "r": rng.uniform(1.8, 4.4),
         "speed": rng.uniform(0.35, 0.85), "phase": rng.uniform(0, 1), "sway": rng.uniform(8, 22)}
        for _ in range(18)
    ]
    return steam_ribbons, motes


def render_step_frame(step_idx: int, local_u: float, is_storyboard: bool, panels, kitchen_bg, painted_hero, kitchen_mode: str) -> Image.Image:
    u = ease_in_out_sine(local_u)
    if is_storyboard:
        # Distinct gentle animated camera movement on each hand-drawn anime panel
        poses = [
            (1.00 + 0.08 * u, -0.02 + 0.02 * u, -0.01 + 0.01 * u),  # Step 1: gentle zoom-in
            (1.07 - 0.04 * u, 0.02 - 0.04 * u, 0.0),                # Step 2: cozy pan left
            (1.01 + 0.09 * u, 0.0, 0.02 - 0.02 * u),                # Step 3: macro sizzle push
            (1.05 - 0.04 * u, 0.0, -0.01 + 0.01 * u),               # Step 4: warm hero reveal
        ]
        zoom, px, py = poses[step_idx]
        return crop_ken_burns(panels[step_idx], zoom, px, py)

    # Painted Photo Mode: 4 cohesive warm anime cooking scenes
    if step_idx == 0:
        return crop_ken_burns(kitchen_bg, 1.00 + 0.06 * u, -0.01 + 0.02 * u, 0.0)
    elif step_idx == 1:
        frame = crop_ken_burns(painted_hero, 1.18 - 0.05 * u, -0.05 + 0.07 * u, -0.02)
        rgba = frame.convert("RGBA")
        # Soft blurred golden/mint aroma bloom matching dish cooking mode
        ov = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        if kitchen_mode == "fresh":
            col = (134, 239, 172, int(68 * math.sin(u * math.pi)))
        else:
            col = (254, 230, 138, int(64 * math.sin(u * math.pi)))
        cx_g = int(WIDTH * (0.35 + 0.30 * u))
        od.ellipse((cx_g - 135, 88, cx_g + 135, 248), fill=col)
        ov = ov.filter(ImageFilter.GaussianBlur(radius=30))
        rgba.alpha_composite(ov)
        return rgba.convert("RGB")
    elif step_idx == 2:
        frame = crop_ken_burns(painted_hero, 1.08 + 0.09 * u, 0.04 - 0.06 * u, 0.02 - 0.02 * u)
        # Warm golden sizzling finish sheen
        frame = ImageEnhance.Color(ImageEnhance.Brightness(frame).enhance(1.05)).enhance(1.08)
        return frame
    else:
        return crop_ken_burns(painted_hero, 1.04 - 0.04 * u, 0.0, 0.0)


def draw_atmosphere(rgba: Image.Image, t: float, step_idx: int, theme: str, steam_ribbons, motes):
    """Layer gentle sunlit diagonal rays, curling anime steam wisps, and warm golden motes."""
    atm = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ad = ImageDraw.Draw(atm)

    # Drifting warm sunlit window glow top-left
    gx = -100 + int(math.sin(t * math.pi) * 35)
    ad.polygon([(gx, 0), (gx + 210, 0), (gx + 430, HEIGHT), (gx + 160, HEIGHT)], fill=(255, 240, 185, 26))

    # Curling translucent steam ribbons
    if theme in ("steam", "fry") or step_idx in (0, 3):
        steam_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        sd = ImageDraw.Draw(steam_layer)
        strength = 0.85 if theme == "steam" else 0.55
        if step_idx == 3:
            strength += 0.2
        for sr in steam_ribbons:
            ph = (t * sr["speed"] + sr["phase"]) % 1.0
            fade = math.sin(ph * math.pi)
            alpha = int(78 * fade * strength)
            if alpha < 6:
                continue
            y_base = sr["y0"] - ph * 85
            pts = []
            for s in range(6):
                frac = s / 5.0
                px = sr["x"] + math.sin(frac * math.pi * 2.1 + t * 5.0 + sr["phase"] * 6.0) * 11.0
                py = y_base - frac * sr["h"] * 0.72
                pts.append((px, py))
            sd.line(pts, fill=(255, 252, 244, alpha), width=int(sr["w"] * 0.45), joint="curve")
        steam_layer = steam_layer.filter(ImageFilter.GaussianBlur(radius=7))
        rgba.alpha_composite(steam_layer)

    # Golden dust motes / oil sizzle sparks / cool mint droplets
    for m in motes:
        ph = (t * m["speed"] + m["phase"]) % 1.0
        mx = m["x"] + math.sin(t * 4.2 + m["phase"] * 6.28) * m["sway"]
        my = m["y0"] - ph * 68
        alpha = int(170 * math.sin(ph * math.pi))
        if alpha < 12:
            continue
        r = m["r"] * (0.8 + 0.35 * math.sin(t * 7 + m["phase"] * 10))
        if theme == "fresh":
            col = (167, 243, 208, alpha)
        elif theme == "fry" and step_idx in (1, 2):
            col = (253, 224, 71, alpha)
        else:
            col = (255, 245, 200, int(alpha * 0.85))
        ad.ellipse((mx - r, my - r, mx + r, my + r), fill=col)

    rgba.alpha_composite(atm)


def generate_one(args):
    idx, entry = args
    name, counter_label, price, rel_img, theme, kitchen_mode, steps = entry
    img_path = os.path.join(BASE_DIR, rel_img)
    if not os.path.exists(img_path):
        raise FileNotFoundError(f"Missing photo for {name}: {img_path}")

    slug = slugify(name)
    sb_path = os.path.join(SB_DIR, f"{slug}.jpg")
    out_path = os.path.join(OUT_DIR, f"{slug}.mp4")

    is_storyboard = os.path.exists(sb_path)
    panels = load_storyboard_panels(sb_path) if is_storyboard else None
    painted_hero = None if is_storyboard else stylize_anime_gouache(img_path)
    kitchen_bg = None if is_storyboard else build_cozy_kitchen_bg(kitchen_mode, painted_hero)

    font_title = ImageFont.truetype(FONT_BOLD, 21)
    font_step = ImageFont.truetype(FONT_BOLD, 13)
    font_badge = ImageFont.truetype(FONT_BOLD, 11)
    font_sub = ImageFont.truetype(FONT_REG, 10)

    steam_ribbons, motes = make_particles(idx * 131 + 7)

    # Pre-build cozy espresso-amber gradient veil for crisp bottom typography
    veil = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    vd = ImageDraw.Draw(veil)
    for y in range(HEIGHT - 108, HEIGHT):
        f = (y - (HEIGHT - 108)) / 108.0
        alpha = int(208 * (f ** 1.15))
        vd.line([(0, y), (WIDTH, y)], fill=(30, 18, 10, alpha))

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS),
        "-i", "-",
        "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        out_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    try:
        for fi in range(TOTAL_FRAMES):
            t = fi / max(1, TOTAL_FRAMES - 1)
            sec = fi / FPS

            step_idx = min(3, int(t * 4.0))
            step_start = STEP_BOUNDARIES[step_idx]
            local_u = min(1.0, max(0.0, (t - step_start) / 0.25))

            base_rgb = render_step_frame(step_idx, local_u, is_storyboard, panels, kitchen_bg, painted_hero, kitchen_mode)

            # Smooth sunlit cross-dissolve across step boundaries
            if step_idx > 0 and (t - step_start) < FADE_HALF * 2:
                prev_rgb = render_step_frame(step_idx - 1, 1.0, is_storyboard, panels, kitchen_bg, painted_hero, kitchen_mode)
                blend_a = ease_in_out_sine((t - step_start) / (FADE_HALF * 2))
                base_rgb = Image.blend(prev_rgb, base_rgb, blend_a)

            rgba = base_rgb.convert("RGBA")
            draw_atmosphere(rgba, t, step_idx, theme, steam_ribbons, motes)
            rgba.alpha_composite(veil)

            # Draw ALL HUD elements on a dedicated RGBA layer so alpha blends cleanly
            hud = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            hd = ImageDraw.Draw(hud)

            # Top-left dynamic Counter pill
            c_txt = counter_label.upper()
            cb = hd.textbbox((0, 0), c_txt, font=font_badge)
            cw = (cb[2] - cb[0]) + 26
            hd.rounded_rectangle((16, 14, 16 + cw, 40), radius=13, fill=(21, 94, 69, 224), outline=(254, 243, 199, 170), width=1)
            hd.text((16 + 13, 21), c_txt, font=font_badge, fill=(255, 252, 242, 255))

            # Top-right dynamic Price / Ready pill (never clips!)
            if step_idx == 3:
                r_txt = "READY · SERVE HOT"
                rb = hd.textbbox((0, 0), r_txt, font=font_badge)
                rw = (rb[2] - rb[0]) + 28
                hd.rounded_rectangle((WIDTH - 16 - rw, 14, WIDTH - 16, 40), radius=13, fill=(16, 155, 108, 240), outline=(255, 252, 240, 220), width=1)
                hd.text((WIDTH - 16 - rw + 14, 21), r_txt, font=font_badge, fill=(255, 255, 255, 255))
            else:
                p_txt = f"₹{price}"
                pb = hd.textbbox((0, 0), p_txt, font=font_badge)
                pw = max(62, (pb[2] - pb[0]) + 28)
                tx = WIDTH - 16 - pw + (pw - (pb[2] - pb[0])) // 2
                hd.rounded_rectangle((WIDTH - 16 - pw, 14, WIDTH - 16, 40), radius=13, fill=(44, 26, 14, 220), outline=(251, 191, 36, 235), width=2)
                hd.text((tx, 20), p_txt, font=font_badge, fill=(254, 240, 138, 255))

            # Bottom dish title + gentle drop shadow
            hd.text((22, HEIGHT - 84), name, font=font_title, fill=(20, 12, 6, 190))
            hd.text((21, HEIGHT - 85), name, font=font_title, fill=(255, 251, 240, 255))

            # Active step pill + caption (subtle 6px ease-in slide, zero overlap with bar)
            pop_y = int((1.0 - ease_out_cubic(min(1.0, local_u / 0.35))) * 6)
            pill_col = (16, 185, 129, 245) if step_idx == 3 else (245, 158, 11, 245)
            pill_txt = "READY" if step_idx == 3 else f"STEP {step_idx + 1}/4"
            spb = hd.textbbox((0, 0), pill_txt, font=font_badge)
            spw = max(66, (spb[2] - spb[0]) + 18)
            cy_pill = HEIGHT - 56 + pop_y
            hd.rounded_rectangle((21, cy_pill, 21 + spw, cy_pill + 22), radius=6, fill=pill_col)
            hd.text((21 + (spw - (spb[2] - spb[0])) // 2, cy_pill + 5), pill_txt, font=font_badge, fill=(24, 16, 8, 255))
            hd.text((21 + spw + 10, cy_pill + 3), steps[step_idx], font=font_step, fill=(255, 248, 232, 255))

            # 4 connected step dots bottom-right
            for di in range(4):
                dx = WIDTH - 102 + di * 26
                dy = HEIGHT - 45
                if di < 3:
                    lcol = (52, 211, 153, 230) if di < step_idx else (255, 244, 214, 105)
                    hd.line([(dx + 6, dy), (dx + 20, dy)], fill=lcol, width=2)
                done = di < step_idx or (step_idx == 3 and di == 3)
                active = di == step_idx and step_idx < 3
                dcol = (16, 185, 129, 255) if done else ((251, 191, 36, 255) if active else (255, 244, 214, 115))
                r = 7 if active or (di == 3 and step_idx == 3) else 5
                hd.ellipse((dx - r, dy - r, dx + r, dy + r), fill=dcol, outline=(255, 255, 255, 235) if active else None, width=1)

            # Translucent warm timeline track + golden→emerald progress bar
            hd.rounded_rectangle((21, HEIGHT - 23, WIDTH - 21, HEIGHT - 17), radius=3, fill=(255, 248, 232, 74))
            fw = max(12, int((WIDTH - 42) * min(1.0, t)))
            bcol = (52, 211, 153, 255) if step_idx == 3 else (251, 191, 36, 255)
            hd.rounded_rectangle((21, HEIGHT - 23, 21 + fw, HEIGHT - 17), radius=3, fill=bcol)

            tag = "Cozy Anime Kitchen Reel · Hand-Drawn" if is_storyboard else "Cozy Anime Kitchen Reel · Illustrated"
            hd.text((21, HEIGHT - 14), tag, font=font_sub, fill=(254, 243, 199, 210))
            hd.text((WIDTH - 80, HEIGHT - 14), f"{sec:.1f}s / {DURATION:.1f}s", font=font_sub, fill=(254, 243, 199, 215))

            rgba.alpha_composite(hud)
            proc.stdin.write(rgba.convert("RGB").tobytes())

        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg failed for {name} (exit {ret})")
    except Exception:
        proc.kill()
        proc.wait()
        raise

    mode_tag = "STORYBOARD" if is_storyboard else "PAINTED"
    return slug, mode_tag, os.path.getsize(out_path)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    tasks = list(enumerate(FOOD_VIDEOS))
    print(f"Rendering {len(tasks)} cozy hand-drawn anime MP4 videos across 4 workers...")
    total_bytes = 0
    sb_count = 0
    with concurrent.futures.ProcessPoolExecutor(max_workers=4) as ex:
        for slug, mode_tag, nbytes in ex.map(generate_one, tasks):
            total_bytes += nbytes
            if mode_tag == "STORYBOARD":
                sb_count += 1
            print(f"  [{mode_tag:10s}] {slug}.mp4 ({nbytes / 1024:.1f} KB)")
    print(f"Done! {len(tasks)} videos ready ({sb_count} full 4-panel storyboards, {len(tasks) - sb_count} painted photo reels). Total: {total_bytes / (1024 * 1024):.2f} MB")


if __name__ == "__main__":
    sys.exit(main())
