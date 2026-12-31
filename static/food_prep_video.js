/* ==========================================================================
   Smart Canteen AI — 1-Second Part-by-Part Food Preparation Video Engine
   Generates crisp 5-part animated SVG cooking sequences (0.00s -> 1.00s)
   for ALL 30 menu dishes across Counter A, Counter B, and Counter C.
   Zero external video files — lightweight pure SVG + CSS/rAF playback.
   ========================================================================== */
(function () {
  // Reusable vector building blocks for clean, authentic Indian campus dishes
  const U = {
    tawa: () =>
      `<ellipse cx="160" cy="126" rx="108" ry="30" fill="#1e293b" stroke="#64748b" stroke-width="3"/>
       <ellipse cx="160" cy="126" rx="92" ry="23" fill="#0f172a"/>
       <path d="M52 126 L16 136" stroke="#475569" stroke-width="8" stroke-linecap="round"/>`,
    kadhai: () =>
      `<path d="M62 110 Q160 174 258 110 Z" fill="#334155" stroke="#64748b" stroke-width="3"/>
       <path d="M52 110 Q64 98 76 110 M244 110 Q256 98 268 110" stroke="#94a3b8" stroke-width="4" fill="none" stroke-linecap="round"/>
       <ellipse cx="160" cy="110" rx="92" ry="18" fill="#d97706"/>
       <ellipse cx="160" cy="109" rx="82" ry="14" fill="#f59e0b" opacity="0.88"/>`,
    plate: (w = 104, h = 26) =>
      `<ellipse cx="160" cy="134" rx="${w}" ry="${h}" fill="#cbd5e1" stroke="#94a3b8" stroke-width="2.5"/>
       <ellipse cx="160" cy="132" rx="${w - 14}" ry="${h - 6}" fill="#f1f5f9"/>`,
    thali: () =>
      `<ellipse cx="160" cy="124" rx="116" ry="42" fill="#cbd5e1" stroke="#94a3b8" stroke-width="3"/>
       <ellipse cx="160" cy="122" rx="106" ry="36" fill="#e2e8f0"/>`,
    leaf: () =>
      `<path d="M38 118 Q85 78 162 84 Q242 78 286 116 Q252 162 160 160 Q72 162 38 118 Z" fill="#16a34a" stroke="#15803d" stroke-width="2.5"/>
       <path d="M46 119 L278 117" stroke="#22c55e" stroke-width="2.2" opacity="0.85"/>`,
    bowl: (cx, cy, r, fill, rim = "#cbd5e1") =>
      `<ellipse cx="${cx}" cy="${cy + 5}" rx="${r}" ry="${Math.round(r * 0.45)}" fill="${rim}"/>
       <ellipse cx="${cx}" cy="${cy}" rx="${r - 2}" ry="${Math.round(r * 0.36)}" fill="${fill}"/>`,
    pot: (body = "#b45309", rim = "#fde68a") =>
      `<path d="M98 98 C86 140 112 162 160 162 C208 162 234 140 222 98 Z" fill="${body}" stroke="#78350f" stroke-width="3"/>
       <ellipse cx="160" cy="98" rx="62" ry="15" fill="${rim}" stroke="#92400e" stroke-width="2"/>`,
    steam: (color = "#e0f2fe") =>
      `<path d="M126 78 Q118 58 128 38" stroke="${color}" stroke-width="3" fill="none" stroke-linecap="round" opacity="0.85"/>
       <path d="M160 72 Q168 50 158 26" stroke="${color}" stroke-width="3.5" fill="none" stroke-linecap="round" opacity="0.9"/>
       <path d="M194 78 Q202 58 192 38" stroke="${color}" stroke-width="3" fill="none" stroke-linecap="round" opacity="0.85"/>`,
    bubbles: () =>
      `<circle cx="112" cy="111" r="4" fill="#fef08a"/>
       <circle cx="144" cy="116" r="3" fill="#fef9c3"/>
       <circle cx="182" cy="114" r="4.5" fill="#fef08a"/>
       <circle cx="212" cy="109" r="3" fill="#fef9c3"/>`,
    sides: (leftFill = "#f8fafc", rightFill = "#ea580c") =>
      `${U.bowl(76, 114, 18, leftFill)}${U.bowl(244, 114, 18, rightFill)}`,
    readyStamp: () =>
      `<g>
         <circle cx="268" cy="40" r="14" fill="#10b981" opacity="0.95"/>
         <path d="M261 40 L266 45 L276 34" stroke="#fff" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
         <text x="268" y="64" font-size="8" font-weight="800" fill="#6ee7b7" text-anchor="middle" letter-spacing="0.8">SERVED</text>
       </g>`,
    part: (idx, content) => `<g class="vp-part vp-p${idx}">${content}</g>`,
  };

  function makeRecipe(steps, p1, p2, p3, p4, p5) {
    return {
      steps: steps,
      svg: () =>
        U.part(1, p1) +
        U.part(2, p2) +
        U.part(3, p3) +
        U.part(4, p4) +
        U.part(5, p5),
    };
  }

  // Exact 5-part cooking recipes for ALL 30 canteen foods
  const RECIPES = {
    // ── COUNTER A: TIFFIN (10 items) ───────────────────────────────────────
    "idli": makeRecipe(
      ["Steamer Pot", "Batter Moulds", "Steam Puff", "Chutney & Sambar", "Ready!"],
      `<path d="M98 142 L108 88 L212 88 L222 142 Z" fill="#64748b" stroke="#94a3b8" stroke-width="2.5"/>
       <ellipse cx="160" cy="94" rx="56" ry="13" fill="#475569"/>`,
      `<ellipse cx="128" cy="96" rx="16" ry="9" fill="#e2e8f0"/>
       <ellipse cx="160" cy="92" rx="16" ry="9" fill="#e2e8f0"/>
       <ellipse cx="192" cy="96" rx="16" ry="9" fill="#e2e8f0"/>`,
      `<ellipse cx="128" cy="93" rx="18" ry="12" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>
       <ellipse cx="160" cy="88" rx="19" ry="13" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>
       <ellipse cx="192" cy="93" rx="18" ry="12" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>`,
      U.sides("#fefce8", "#d97706"),
      U.steam("#bae6fd") + U.readyStamp()
    ),
    "masala dosa": makeRecipe(
      ["Hot Tawa", "Batter Swirl", "Potato Masala", "Golden Fold", "Serve Hot!"],
      U.tawa(),
      `<ellipse cx="160" cy="122" rx="76" ry="20" fill="#fef08a" stroke="#eab308" stroke-width="2"/>`,
      `<ellipse cx="160" cy="121" rx="34" ry="10" fill="#f59e0b" stroke="#b45309" stroke-width="1.5"/>
       <circle cx="148" cy="120" r="2.2" fill="#16a34a"/><circle cx="170" cy="122" r="2.2" fill="#b91c1c"/>`,
      `<path d="M98 122 L222 108 L228 134 L92 134 Z" fill="#d97706" stroke="#92400e" stroke-width="2.5"/>
       <path d="M112 122 L212 114" stroke="#fde047" stroke-width="2" opacity="0.6"/>`,
      U.sides("#f8fafc", "#dc2626") + U.steam("#fef08a") + U.readyStamp()
    ),
    "plain dosa": makeRecipe(
      ["Hot Tawa", "Batter Circle", "Butter Melt", "Crisp Fold", "Ready!"],
      U.tawa(),
      `<ellipse cx="160" cy="122" rx="78" ry="20" fill="#fef9c3" stroke="#d97706" stroke-width="2"/>`,
      `<rect x="150" y="114" width="18" height="10" rx="2" fill="#facc15" stroke="#ca8a04"/>
       <ellipse cx="160" cy="122" rx="68" ry="15" fill="#fbbf24" opacity="0.45"/>`,
      `<polygon points="88,132 165,98 234,132" fill="#d97706" stroke="#92400e" stroke-width="2.5"/>
       <polygon points="105,129 165,104 218,129" fill="#f59e0b" opacity="0.5"/>`,
      U.sides("#f8fafc", "#ea580c") + U.steam("#fef08a") + U.readyStamp()
    ),
    "set dosa": makeRecipe(
      ["Hot Tawa", "3 Batter Drops", "Spongy Rise", "Stack of 3", "Sagu & Dip!"],
      U.tawa(),
      `<ellipse cx="115" cy="122" rx="22" ry="9" fill="#fef9c3"/>
       <ellipse cx="160" cy="126" rx="22" ry="9" fill="#fef9c3"/>
       <ellipse cx="205" cy="122" rx="22" ry="9" fill="#fef9c3"/>`,
      `<ellipse cx="115" cy="120" rx="24" ry="10" fill="#fde68a" stroke="#d97706" stroke-width="1.5"/>
       <ellipse cx="160" cy="124" rx="24" ry="10" fill="#fde68a" stroke="#d97706" stroke-width="1.5"/>
       <ellipse cx="205" cy="120" rx="24" ry="10" fill="#fde68a" stroke="#d97706" stroke-width="1.5"/>`,
      `<ellipse cx="160" cy="126" rx="46" ry="13" fill="#fde68a" stroke="#b45309" stroke-width="1.5"/>
       <ellipse cx="160" cy="117" rx="46" ry="13" fill="#fef08a" stroke="#b45309" stroke-width="1.5"/>
       <ellipse cx="160" cy="108" rx="46" ry="13" fill="#fef9c3" stroke="#ca8a04" stroke-width="1.5"/>`,
      U.sides("#ecfccb", "#f8fafc") + U.steam() + U.readyStamp()
    ),
    "rava dosa": makeRecipe(
      ["Hot Tawa", "Lacy Net", "Pepper & Chilli", "Crisp Triangle", "Serve Hot!"],
      U.tawa(),
      `<ellipse cx="160" cy="122" rx="78" ry="20" fill="none" stroke="#fde047" stroke-width="4" stroke-dasharray="10 5"/>
       <ellipse cx="160" cy="122" rx="56" ry="13" fill="none" stroke="#f59e0b" stroke-width="3" stroke-dasharray="8 4"/>`,
      `<circle cx="132" cy="120" r="2.2" fill="#16a34a"/><circle cx="156" cy="116" r="2" fill="#1f2937"/>
       <circle cx="182" cy="124" r="2.2" fill="#16a34a"/><circle cx="168" cy="128" r="2" fill="#1f2937"/>
       <circle cx="144" cy="126" r="2.2" fill="#fef08a"/><circle cx="195" cy="119" r="2" fill="#fef08a"/>`,
      `<polygon points="94,132 162,92 228,132" fill="#b45309" stroke="#78350f" stroke-width="2.5"/>
       <polygon points="108,129 162,99 214,129" fill="#d97706" stroke="#fde047" stroke-dasharray="6 4"/>`,
      U.sides("#f8fafc", "#ea580c") + U.steam("#fef08a") + U.readyStamp()
    ),
    "vada": makeRecipe(
      ["Hot Oil Kadhai", "Ring Batter", "Bubble Fry", "Golden Vadas", "Sambar & Dip!"],
      U.kadhai(),
      `<circle cx="132" cy="108" r="18" fill="#fef08a" stroke="#eab308" stroke-width="2"/>
       <circle cx="132" cy="108" r="6" fill="#d97706"/>
       <circle cx="188" cy="108" r="18" fill="#fef08a" stroke="#eab308" stroke-width="2"/>
       <circle cx="188" cy="108" r="6" fill="#d97706"/>`,
      U.bubbles(),
      `<ellipse cx="130" cy="124" rx="22" ry="16" fill="#b45309" stroke="#78350f" stroke-width="2.5"/>
       <ellipse cx="130" cy="124" rx="7" ry="5" fill="#1e293b"/>
       <ellipse cx="190" cy="124" rx="22" ry="16" fill="#d97706" stroke="#78350f" stroke-width="2.5"/>
       <ellipse cx="190" cy="124" rx="7" ry="5" fill="#1e293b"/>`,
      U.sides("#f8fafc", "#ea580c") + U.steam("#fde68a") + U.readyStamp()
    ),
    "poori": makeRecipe(
      ["Hot Oil Kadhai", "Wheat Disc", "Puffing Up!", "2 Golden Pooris", "Potato Sagu!"],
      U.kadhai(),
      `<ellipse cx="160" cy="110" rx="34" ry="8" fill="#fde68a" stroke="#b45309" stroke-width="2"/>`,
      U.bubbles() + `<ellipse cx="160" cy="98" rx="36" ry="20" fill="#f59e0b" stroke="#b45309" stroke-width="2"/>`,
      `<ellipse cx="132" cy="124" rx="34" ry="20" fill="#eab308" stroke="#92400e" stroke-width="2.5"/>
       <ellipse cx="190" cy="120" rx="34" ry="20" fill="#f59e0b" stroke="#92400e" stroke-width="2.5"/>`,
      U.bowl(238, 130, 20, "#facc15") + U.steam("#fde68a") + U.readyStamp()
    ),
    "upma": makeRecipe(
      ["Hot Pan", "Mustard Tadka", "Semolina Stir", "Cashew Upma", "Serve Warm!"],
      U.pot("#475569", "#94a3b8"),
      `<circle cx="138" cy="100" r="2.5" fill="#111827"/><circle cx="160" cy="96" r="2.5" fill="#111827"/>
       <circle cx="182" cy="100" r="2.5" fill="#111827"/><path d="M142 94 L154 102 M176 94 L164 102" stroke="#16a34a" stroke-width="3"/>`,
      `<path d="M108 118 Q160 66 212 118 Z" fill="#fef3c7" stroke="#d97706" stroke-width="2"/>`,
      `<circle cx="145" cy="96" r="4" fill="#d97706"/><circle cx="176" cy="100" r="4" fill="#d97706"/>
       <circle cx="162" cy="88" r="2.5" fill="#16a34a"/><circle cx="134" cy="104" r="2.5" fill="#ea580c"/>`,
      U.sides("#f8fafc", "#facc15") + U.steam() + U.readyStamp()
    ),
    "pongal": makeRecipe(
      ["Brass Vessel", "Rice & Dal", "Pure Ghee", "Pepper & Cashew", "Ready!"],
      U.pot("#ca8a04", "#fef08a"),
      `<path d="M106 112 Q160 72 214 112 Z" fill="#fef9c3" stroke="#eab308" stroke-width="2"/>`,
      `<path d="M128 96 Q160 112 194 96" stroke="#facc15" stroke-width="5" fill="none" stroke-linecap="round"/>`,
      `<circle cx="144" cy="94" r="4.5" fill="#d97706"/><circle cx="178" cy="96" r="4.5" fill="#d97706"/>
       <circle cx="156" cy="88" r="2.2" fill="#111827"/><circle cx="168" cy="94" r="2.2" fill="#111827"/>`,
      U.sides("#f8fafc", "#ea580c") + U.steam("#fef08a") + U.readyStamp()
    ),
    "uttapam": makeRecipe(
      ["Hot Tawa", "Thick Batter", "Onion & Tomato", "Herb Garnish", "Golden Serve!"],
      U.tawa(),
      `<ellipse cx="160" cy="120" rx="64" ry="22" fill="#fef08a" stroke="#d97706" stroke-width="2.5"/>`,
      `<circle cx="132" cy="118" r="5" fill="#ef4444"/><circle cx="156" cy="114" r="5" fill="#e9d5ff"/>
       <circle cx="182" cy="122" r="5" fill="#ef4444"/><circle cx="164" cy="126" r="4.5" fill="#e9d5ff"/>
       <circle cx="142" cy="126" r="4.5" fill="#e9d5ff"/>`,
      `<circle cx="148" cy="114" r="3" fill="#16a34a"/><circle cx="174" cy="114" r="3" fill="#16a34a"/>
       <circle cx="160" cy="120" r="3" fill="#22c55e"/><circle cx="192" cy="119" r="3" fill="#22c55e"/>`,
      U.sides("#f8fafc", "#ea580c") + U.steam("#fef08a") + U.readyStamp()
    ),

    // ── COUNTER B: SNACKS (10 items) ───────────────────────────────────────
    "samosa": makeRecipe(
      ["Hot Oil Kadhai", "Pastry Pocket", "Bubble Fry", "Crispy Samosas", "Mint & Tamarind"],
      U.kadhai(),
      `<polygon points="106,118 134,88 148,122" fill="#fde68a" stroke="#b45309" stroke-width="2"/>
       <polygon points="168,120 198,86 212,122" fill="#fde68a" stroke="#b45309" stroke-width="2"/>`,
      U.bubbles(),
      `<polygon points="100,136 138,80 162,138" fill="#d97706" stroke="#92400e" stroke-width="2.5"/>
       <polygon points="158,136 196,82 222,138" fill="#f59e0b" stroke="#92400e" stroke-width="2.5"/>`,
      U.sides("#22c55e", "#7c2d12") + U.steam("#fde68a") + U.readyStamp()
    ),
    "onion bajji": makeRecipe(
      ["Hot Oil Kadhai", "Onion Batter", "Sizzle Fry", "Crispy Fritters", "Chutney Dip!"],
      U.kadhai(),
      `<ellipse cx="136" cy="108" rx="18" ry="11" fill="#fde68a" stroke="#d97706" stroke-width="2"/>
       <ellipse cx="182" cy="108" rx="18" ry="11" fill="#fde68a" stroke="#d97706" stroke-width="2"/>`,
      U.bubbles(),
      `<circle cx="132" cy="126" r="16" fill="#d97706" stroke="#92400e" stroke-width="2"/>
       <circle cx="162" cy="116" r="18" fill="#f59e0b" stroke="#92400e" stroke-width="2"/>
       <circle cx="192" cy="126" r="16" fill="#b45309" stroke="#78350f" stroke-width="2"/>`,
      U.bowl(242, 128, 18, "#22c55e") + U.steam("#fde68a") + U.readyStamp()
    ),
    "mirchi bajji": makeRecipe(
      ["Hot Oil Kadhai", "Green Chillies", "Besan Coat", "Crisp Bajjis", "Chaat & Dip!"],
      U.kadhai(),
      `<path d="M126 116 Q130 82 138 116 Z" fill="#16a34a" stroke="#14532d" stroke-width="2"/>
       <path d="M160 116 Q164 80 172 116 Z" fill="#16a34a" stroke="#14532d" stroke-width="2"/>
       <path d="M194 116 Q198 82 206 116 Z" fill="#16a34a" stroke="#14532d" stroke-width="2"/>`,
      `<path d="M118 122 Q132 70 146 122 Z" fill="#f59e0b" stroke="#92400e" stroke-width="2"/>
       <path d="M150 122 Q164 68 178 122 Z" fill="#d97706" stroke="#92400e" stroke-width="2"/>
       <path d="M182 122 Q196 70 210 122 Z" fill="#f59e0b" stroke="#92400e" stroke-width="2"/>` + U.bubbles(),
      `<ellipse cx="160" cy="130" rx="68" ry="14" fill="#cbd5e1"/>
       <circle cx="152" cy="108" r="2.5" fill="#7c2d12"/><circle cx="176" cy="112" r="2.5" fill="#e9d5ff"/>`,
      U.bowl(244, 128, 17, "#22c55e") + U.steam("#fde68a") + U.readyStamp()
    ),
    "veg sandwich": makeRecipe(
      ["Serving Plate", "Toast & Chutney", "Veggie Stack", "Cheese & Cut", "Club Serve!"],
      U.plate(108, 24),
      `<rect x="106" y="114" width="108" height="14" rx="4" fill="#d97706" stroke="#92400e" stroke-width="2"/>
       <rect x="110" y="108" width="100" height="7" rx="2" fill="#22c55e"/>`,
      `<rect x="112" y="100" width="44" height="8" rx="3" fill="#4ade80"/>
       <rect x="160" y="100" width="46" height="8" rx="3" fill="#ef4444"/>`,
      `<rect x="108" y="92" width="104" height="8" rx="2" fill="#facc15"/>
       <polygon points="104,92 216,92 160,62" fill="#f59e0b" stroke="#92400e" stroke-width="2"/>`,
      `<path d="M160 62 L160 128" stroke="#fff" stroke-width="2" opacity="0.8"/>` + U.bowl(246, 128, 16, "#dc2626") + U.readyStamp()
    ),
    "veg burger": makeRecipe(
      ["Base Bun", "Veg Patty", "Cheese Slice", "Tomato & Leaf", "Top Bun Snap!"],
      U.plate(92, 20) + `<path d="M106 130 Q160 138 214 130 L208 140 Q160 146 112 140 Z" fill="#d97706" stroke="#92400e" stroke-width="2"/>`,
      `<rect x="102" y="116" width="116" height="14" rx="6" fill="#78350f" stroke="#451a03" stroke-width="2"/>`,
      `<polygon points="100,116 220,116 212,124 160,127 108,124" fill="#facc15" stroke="#ca8a04" stroke-width="1"/>`,
      `<rect x="110" y="105" width="46" height="9" rx="4" fill="#ef4444"/>
       <rect x="164" y="105" width="46" height="9" rx="4" fill="#ef4444"/>
       <path d="M100 102 Q125 95 150 102 Q175 95 200 102 Q212 98 220 102" stroke="#22c55e" stroke-width="7" fill="none" stroke-linecap="round"/>`,
      `<path d="M102 98 Q160 44 218 98 Z" fill="#f59e0b" stroke="#b45309" stroke-width="2.5"/>
       <circle cx="136" cy="80" r="2.2" fill="#fef3c7"/><circle cx="160" cy="68" r="2.2" fill="#fef3c7"/><circle cx="186" cy="79" r="2.2" fill="#fef3c7"/>` + U.readyStamp()
    ),
    "french fries": makeRecipe(
      ["Oil Fryer", "Wire Basket", "Crispy Sizzle", "Red Fry Cup", "Salt & Ketchup!"],
      `<rect x="86" y="108" width="148" height="44" rx="8" fill="#1e293b" stroke="#64748b" stroke-width="2.5"/>
       <ellipse cx="160" cy="116" rx="64" ry="12" fill="#d97706"/>`,
      `<rect x="120" y="78" width="80" height="46" rx="4" fill="none" stroke="#94a3b8" stroke-width="2.5" stroke-dasharray="5 3"/>` + U.bubbles(),
      `<g stroke-linecap="round" stroke-width="7">
         <line x1="134" y1="108" x2="128" y2="54" stroke="#fbbf24"/>
         <line x1="148" y1="108" x2="146" y2="48" stroke="#f59e0b"/>
         <line x1="162" y1="108" x2="162" y2="46" stroke="#fde047"/>
         <line x1="176" y1="108" x2="178" y2="50" stroke="#f59e0b"/>
         <line x1="190" y1="108" x2="194" y2="56" stroke="#fbbf24"/>
       </g>`,
      `<polygon points="122,94 198,94 188,150 132,150" fill="#dc2626" stroke="#991b1b" stroke-width="2.5"/>
       <text x="160" y="128" font-size="11" font-weight="800" fill="#fef08a" text-anchor="middle">FRIES</text>`,
      U.bowl(238, 134, 17, "#b91c1c") + U.steam("#fef08a") + U.readyStamp()
    ),
    "veg puff": makeRecipe(
      ["Baking Tray", "Pastry Base", "Curry Filling", "Golden Layers", "Hot Serve!"],
      `<rect x="78" y="122" width="164" height="16" rx="4" fill="#64748b" stroke="#94a3b8" stroke-width="2"/>`,
      `<polygon points="104,122 216,122 204,104 116,104" fill="#fde68a" stroke="#d97706" stroke-width="2"/>`,
      `<ellipse cx="160" cy="108" rx="34" ry="8" fill="#ea580c"/>`,
      `<path d="M104 122 L120 76 L200 76 L216 122 Z" fill="#f59e0b" stroke="#92400e" stroke-width="2.5"/>
       <line x1="112" y1="102" x2="208" y2="102" stroke="#fef08a" stroke-width="2.5"/>
       <line x1="116" y1="90" x2="204" y2="90" stroke="#fde047" stroke-width="2"/>`,
      U.bowl(248, 128, 16, "#dc2626") + U.steam("#fef08a") + U.readyStamp()
    ),
    "cutlet": makeRecipe(
      ["Hot Griddle", "Crumb Patties", "Golden Sear", "Plated Cutlets", "Dip & Serve!"],
      U.tawa(),
      `<ellipse cx="132" cy="120" rx="28" ry="14" fill="#d97706" stroke="#92400e" stroke-width="2"/>
       <ellipse cx="188" cy="120" rx="28" ry="14" fill="#d97706" stroke="#92400e" stroke-width="2"/>`,
      `<ellipse cx="132" cy="118" rx="28" ry="14" fill="#b45309" stroke="#78350f" stroke-width="2.5"/>
       <ellipse cx="188" cy="118" rx="28" ry="14" fill="#b45309" stroke="#78350f" stroke-width="2.5"/>
       <circle cx="122" cy="116" r="2" fill="#fde68a"/><circle cx="196" cy="116" r="2" fill="#fde68a"/>`,
      U.plate(102, 22) + `<path d="M110 128 Q160 112 210 128" stroke="#22c55e" stroke-width="6" fill="none" stroke-linecap="round"/>`,
      U.bowl(244, 126, 17, "#dc2626") + U.steam("#fef08a") + U.readyStamp()
    ),
    "momos": makeRecipe(
      ["Bamboo Basket", "Pleated Momos", "Steam Rising", "5 Hot Momos", "Red Chilli Dip!"],
      `<rect x="86" y="96" width="148" height="52" rx="8" fill="#d97706" stroke="#92400e" stroke-width="2.5"/>
       <line x1="86" y1="122" x2="234" y2="122" stroke="#92400e" stroke-width="2"/>
       <ellipse cx="160" cy="96" rx="70" ry="16" fill="#fde68a" stroke="#b45309" stroke-width="2"/>`,
      `<path d="M112 96 Q128 70 144 96 Z" fill="#fff" stroke="#cbd5e1" stroke-width="1.5"/>
       <path d="M146 94 Q160 66 174 94 Z" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.5"/>
       <path d="M176 96 Q192 70 208 96 Z" fill="#fff" stroke="#cbd5e1" stroke-width="1.5"/>`,
      U.steam("#e0f2fe"),
      `<path d="M126 106 Q140 82 154 106 Z" fill="#fff" stroke="#cbd5e1" stroke-width="1.5"/>
       <path d="M166 106 Q180 82 194 106 Z" fill="#fff" stroke="#cbd5e1" stroke-width="1.5"/>`,
      U.bowl(248, 126, 18, "#dc2626") + U.readyStamp()
    ),
    "pani puri": makeRecipe(
      ["Serving Tray", "Hollow Puris", "Potato Mash", "Sweet Tamarind", "Mint Pani!"],
      `<rect x="64" y="118" width="192" height="24" rx="10" fill="#cbd5e1" stroke="#94a3b8" stroke-width="2.5"/>`,
      `<circle cx="106" cy="112" r="18" fill="#f59e0b" stroke="#92400e" stroke-width="2"/>
       <circle cx="160" cy="108" r="20" fill="#fbbf24" stroke="#92400e" stroke-width="2"/>
       <circle cx="214" cy="112" r="18" fill="#f59e0b" stroke="#92400e" stroke-width="2"/>`,
      `<ellipse cx="106" cy="106" rx="11" ry="6" fill="#ca8a04"/>
       <ellipse cx="160" cy="102" rx="12" ry="7" fill="#ca8a04"/>
       <ellipse cx="214" cy="106" rx="11" ry="6" fill="#ca8a04"/>`,
      `<circle cx="106" cy="106" r="5" fill="#7c2d12"/><circle cx="160" cy="102" r="6" fill="#7c2d12"/><circle cx="214" cy="106" r="5" fill="#7c2d12"/>`,
      `<path d="M150 56 L162 94" stroke="#22c55e" stroke-width="5" stroke-linecap="round"/>
       <circle cx="106" cy="104" r="7" fill="#16a34a" opacity="0.78"/>
       <circle cx="160" cy="100" r="8" fill="#16a34a" opacity="0.78"/>
       <circle cx="214" cy="104" r="7" fill="#16a34a" opacity="0.78"/>` + U.readyStamp()
    ),

    // ── COUNTER C: LUNCH (10 items) ────────────────────────────────────────
    "south indian meals": makeRecipe(
      ["Banana Leaf", "Steamed Rice", "Sambar & Rasam", "Papad & Kootu", "Payasam Ready!"],
      U.leaf(),
      `<ellipse cx="132" cy="126" rx="34" ry="20" fill="#ffffff" stroke="#e2e8f0" stroke-width="2"/>`,
      U.bowl(192, 102, 16, "#ea580c") + U.bowl(232, 110, 15, "#b91c1c") + U.bowl(196, 134, 14, "#16a34a"),
      `<ellipse cx="86" cy="122" rx="22" ry="12" fill="#fde047" stroke="#ca8a04" stroke-width="2"/>`,
      U.bowl(238, 138, 14, "#fde68a") + U.steam() + U.readyStamp()
    ),
    "north indian meals": makeRecipe(
      ["Steel Thali", "2 Chapatis", "Paneer & Dal", "Jeera Rice", "Gulab Jamun!"],
      U.thali(),
      `<ellipse cx="108" cy="128" rx="30" ry="15" fill="#fde68a" stroke="#b45309" stroke-width="2"/>
       <ellipse cx="116" cy="120" rx="30" ry="15" fill="#fef3c7" stroke="#b45309" stroke-width="2"/>`,
      U.bowl(176, 102, 18, "#ea580c") + U.bowl(220, 106, 18, "#78350f"),
      `<ellipse cx="188" cy="136" rx="30" ry="14" fill="#fefce8" stroke="#cbd5e1" stroke-width="1.5"/>`,
      U.bowl(238, 134, 14, "#92400e") + `<circle cx="238" cy="132" r="6" fill="#451a03"/>` + U.steam("#fef08a") + U.readyStamp()
    ),
    "veg thali": makeRecipe(
      ["Steel Thali", "Rice & Dal", "Dry Sabji", "2 Soft Phulkas", "Curd & Papad!"],
      U.thali(),
      `<ellipse cx="136" cy="132" rx="28" ry="14" fill="#ffffff"/>` + U.bowl(174, 102, 17, "#eab308"),
      U.bowl(218, 106, 17, "#16a34a"),
      `<ellipse cx="96" cy="116" rx="24" ry="12" fill="#fde68a" stroke="#b45309" stroke-width="1.8"/>`,
      U.bowl(222, 136, 15, "#f8fafc") + U.steam() + U.readyStamp()
    ),
    "sambar rice": makeRecipe(
      ["Brass Pot", "Rice & Lentils", "Veggies Drop", "Ghee Tadka", "Serve Hot!"],
      U.pot("#b45309", "#fde68a"),
      `<path d="M104 108 Q160 72 216 108 Z" fill="#ea580c" stroke="#9a3412" stroke-width="2"/>`,
      `<circle cx="134" cy="96" r="4.5" fill="#fb923c"/><circle cx="164" cy="92" r="4.5" fill="#16a34a"/><circle cx="188" cy="98" r="4" fill="#fde047"/>`,
      `<path d="M126 98 Q160 112 194 98" stroke="#facc15" stroke-width="4" fill="none" stroke-linecap="round"/>`,
      U.bowl(244, 134, 18, "#fde047") + U.steam("#fed7aa") + U.readyStamp()
    ),
    "curd rice": makeRecipe(
      ["Ceramic Bowl", "Soft Rice", "Creamy Curd", "Mustard Tadka", "Pomegranate!"],
      U.pot("#f8fafc", "#cbd5e1"),
      `<path d="M108 108 Q160 76 212 108 Z" fill="#f1f5f9"/>`,
      `<path d="M104 104 Q160 66 216 104 Z" fill="#ffffff" stroke="#e2e8f0" stroke-width="2"/>`,
      `<circle cx="144" cy="92" r="2.2" fill="#111827"/><circle cx="164" cy="88" r="2.2" fill="#111827"/><circle cx="180" cy="94" r="2.2" fill="#16a34a"/>`,
      `<circle cx="134" cy="96" r="3.5" fill="#e11d48"/><circle cx="154" cy="96" r="3.5" fill="#e11d48"/><circle cx="172" cy="90" r="3.5" fill="#e11d48"/><circle cx="190" cy="97" r="3.5" fill="#e11d48"/>` + U.readyStamp()
    ),
    "lemon rice": makeRecipe(
      ["Hot Wok", "Turmeric Rice", "Lemon Squeeze", "Peanuts & Herb", "Serve Zesty!"],
      U.pot("#334155", "#94a3b8"),
      `<path d="M104 108 Q160 66 216 108 Z" fill="#facc15" stroke="#ca8a04" stroke-width="2"/>`,
      `<circle cx="160" cy="56" r="10" fill="#fde047" stroke="#eab308" stroke-width="2"/>
       <circle cx="158" cy="74" r="2.5" fill="#fef08a"/><circle cx="166" cy="80" r="2" fill="#fef08a"/>`,
      `<circle cx="136" cy="94" r="4" fill="#92400e"/><circle cx="178" cy="96" r="4" fill="#92400e"/><circle cx="156" cy="88" r="3" fill="#16a34a"/>`,
      U.steam("#fef08a") + U.readyStamp()
    ),
    "tomato rice": makeRecipe(
      ["Hot Pan", "Tomato Masala", "Rice Fold", "Spices & Mint", "Hot Serve!"],
      U.pot("#475569", "#94a3b8"),
      `<ellipse cx="160" cy="100" rx="52" ry="14" fill="#dc2626"/>`,
      `<path d="M106 108 Q160 68 214 108 Z" fill="#ef4444" stroke="#b91c1c" stroke-width="2"/>`,
      `<circle cx="142" cy="94" r="3.2" fill="#fef08a"/><circle cx="166" cy="88" r="3.2" fill="#16a34a"/><circle cx="186" cy="96" r="3.2" fill="#fef08a"/>`,
      U.bowl(244, 134, 17, "#f8fafc") + U.steam("#fecaca") + U.readyStamp()
    ),
    "veg pulao": makeRecipe(
      ["Copper Pot", "Basmati Rice", "Peas & Carrots", "Aromatic Toss", "Raita Serve!"],
      U.pot("#b45309", "#fcd34d"),
      `<path d="M106 108 Q160 68 214 108 Z" fill="#fefce8" stroke="#cbd5e1" stroke-width="2"/>`,
      `<circle cx="138" cy="96" r="4" fill="#22c55e"/><circle cx="158" cy="88" r="4" fill="#f97316"/>
       <circle cx="176" cy="96" r="4" fill="#22c55e"/><circle cx="164" cy="100" r="3.5" fill="#f97316"/>`,
      `<path d="M148 80 Q160 72 172 80" stroke="#78350f" stroke-width="3" fill="none"/>`,
      U.bowl(244, 134, 17, "#f8fafc") + U.steam() + U.readyStamp()
    ),
    "veg biryani": makeRecipe(
      ["Clay Handi", "Saffron Layers", "Fried Onions", "Dum Seal Lid", "Royal Serve!"],
      U.pot("#b45309", "#fde68a"),
      `<path d="M104 106 Q160 66 216 106 Z" fill="#f59e0b" stroke="#d97706" stroke-width="2"/>
       <circle cx="142" cy="94" r="3.5" fill="#ffffff"/><circle cx="172" cy="92" r="3.5" fill="#16a34a"/>`,
      `<path d="M126 98 Q144 88 160 96 Q178 88 196 98" stroke="#78350f" stroke-width="3" fill="none"/>`,
      `<path d="M114 92 Q160 56 206 92 Z" fill="#92400e" stroke="#78350f" stroke-width="2"/>
       <circle cx="160" cy="68" r="6" fill="#fde68a"/>`,
      U.steam("#fed7aa") + U.bowl(244, 134, 17, "#f8fafc") + U.readyStamp()
    ),
    "chapati with curry": makeRecipe(
      ["Hot Tawa", "Wheat Puff", "3 Chapatis", "Mixed Veg Curry", "Salad & Ready!"],
      U.plate(108, 26),
      `<ellipse cx="122" cy="130" rx="34" ry="18" fill="#fde68a" stroke="#b45309" stroke-width="2"/>`,
      `<ellipse cx="128" cy="122" rx="34" ry="18" fill="#fef3c7" stroke="#b45309" stroke-width="2"/>
       <ellipse cx="134" cy="114" rx="34" ry="18" fill="#fef9c3" stroke="#92400e" stroke-width="2"/>`,
      U.bowl(210, 120, 26, "#ea580c") + `<circle cx="204" cy="118" r="3" fill="#16a34a"/><circle cx="218" cy="122" r="3" fill="#facc15"/>`,
      U.steam("#fef08a") + U.readyStamp()
    ),
  };

  const GENERIC_RECIPE = makeRecipe(
    ["Hot Counter", "Fresh Base", "Spice Toss", "Plate Serve", "Ready!"],
    U.tawa(),
    `<ellipse cx="160" cy="120" rx="58" ry="18" fill="#f59e0b" stroke="#b45309" stroke-width="2"/>`,
    `<circle cx="138" cy="118" r="4" fill="#ef4444"/><circle cx="162" cy="114" r="4" fill="#22c55e"/><circle cx="184" cy="120" r="4" fill="#fef08a"/>`,
    U.plate(102, 22),
    U.steam() + U.readyStamp()
  );

  let videoRaf = null;
  let videoStepTimers = [];
  let lastVideoArgs = null;

  function clearVideoTimers() {
    if (videoRaf) cancelAnimationFrame(videoRaf);
    videoRaf = null;
    videoStepTimers.forEach((id) => clearTimeout(id));
    videoStepTimers = [];
  }

  function resolveRecipe(foodName) {
    const key = String(foodName || "").trim().toLowerCase();
    if (RECIPES[key]) return RECIPES[key];
    // Soft partial matching for admin-added custom items
    if (key.includes("dosa")) return RECIPES["masala dosa"];
    if (key.includes("idli")) return RECIPES["idli"];
    if (key.includes("samosa")) return RECIPES["samosa"];
    if (key.includes("burger")) return RECIPES["veg burger"];
    if (key.includes("fries")) return RECIPES["french fries"];
    if (key.includes("momo")) return RECIPES["momos"];
    if (key.includes("biryani")) return RECIPES["veg biryani"];
    if (key.includes("rice")) return RECIPES["lemon rice"];
    if (key.includes("sandwich")) return RECIPES["veg sandwich"];
    if (key.includes("chapati") || key.includes("roti")) return RECIPES["chapati with curry"];
    return GENERIC_RECIPE;
  }

  window.playFoodPrepVideo = function (foodName, foodPrice) {
    lastVideoArgs = [foodName, foodPrice];
    clearVideoTimers();

    const svgEl = document.getElementById("foodPrepVideoSvg");
    const statusEl = document.getElementById("animStatusText");
    const tagEl = document.getElementById("prepVideoDishTag");
    const timerEl = document.getElementById("prepVideoTimer");
    const fillEl = document.getElementById("prepVideoProgressFill");
    const stepsWrap = document.getElementById("prepStepChips");
    if (!svgEl) return;

    const recipe = resolveRecipe(foodName);
    const priceNum = Number(foodPrice);
    if (tagEl) {
      tagEl.textContent = `${foodName || "Dish"} · ₹${Number.isFinite(priceNum) ? priceNum.toFixed(2) : "0.00"}`;
    }

    // Build 5-part chips strip
    if (stepsWrap) {
      stepsWrap.innerHTML = recipe.steps
        .map((label, i) => `<span class="vp-step-chip" data-vp-step="${i}"><span class="vp-step-num">${i + 1}</span>${label}</span>`)
        .join("");
    }
    const chips = stepsWrap ? Array.from(stepsWrap.querySelectorAll(".vp-step-chip")) : [];

    // Hide fallback static scenes while crisp 1s video SVG plays
    document.querySelectorAll(".prep-svg").forEach((s) => {
      s.classList.add("d-none");
      s.classList.remove("prep-active");
    });

    // Inject fresh 5-part SVG and restart cleanly from 0.00s
    svgEl.classList.remove("vp-playing", "d-none");
    svgEl.innerHTML = recipe.svg();
    if (fillEl) {
      fillEl.classList.remove("vp-running");
      fillEl.style.width = "0%";
    }
    if (timerEl) timerEl.textContent = "0.0s / 1.0s";
    if (statusEl) statusEl.textContent = `Part 1/5: ${recipe.steps[0]}`;

    // Force synchronous reflow so CSS keyframes always start from frame 0
    void svgEl.getBoundingClientRect();
    svgEl.classList.add("vp-playing");
    if (fillEl) {
      void fillEl.offsetWidth;
      fillEl.classList.add("vp-running");
    }

    // Drive exact 1.0s timeline readout & sequential step highlights
    const DURATION_MS = 1000;
    const stepDelays = [0, 180, 360, 540, 720];
    stepDelays.forEach((delay, idx) => {
      const tid = setTimeout(() => {
        chips.forEach((c, ci) => {
          c.classList.toggle("active", ci === idx);
          c.classList.toggle("done", ci < idx);
        });
        if (statusEl) {
          statusEl.textContent =
            idx === 4
              ? `Ready! ${foodName} prepared in 1.0s`
              : `Part ${idx + 1}/5: ${recipe.steps[idx]}`;
        }
      }, delay);
      videoStepTimers.push(tid);
    });

    // Mark all 5 done right at 1.0s
    videoStepTimers.push(
      setTimeout(() => {
        chips.forEach((c) => {
          c.classList.remove("active");
          c.classList.add("done");
        });
      }, DURATION_MS)
    );

    const startTime = performance.now();
    function tick(now) {
      const elapsed = Math.min(DURATION_MS, now - startTime);
      if (timerEl) {
        timerEl.textContent = `${(elapsed / 1000).toFixed(1)}s / 1.0s`;
      }
      if (elapsed < DURATION_MS) {
        videoRaf = requestAnimationFrame(tick);
      } else {
        if (timerEl) timerEl.textContent = "1.0s / 1.0s";
      }
    }
    videoRaf = requestAnimationFrame(tick);
  };

  window.replayFoodPrepVideo = function () {
    if (lastVideoArgs) {
      window.playFoodPrepVideo(lastVideoArgs[0], lastVideoArgs[1]);
    }
  };

  window.stopFoodPrepVideo = function () {
    clearVideoTimers();
  };

  window.FOOD_PREP_RECIPES_COUNT = Object.keys(RECIPES).length;
})();
