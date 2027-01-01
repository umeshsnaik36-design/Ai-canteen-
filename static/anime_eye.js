/* ==========================================================================
   Smart Canteen AI — Anime Hide-and-Seek Password Eye Toggle
   Upgrades every password field (Login, Register, Reset Password, Profile)
   with an expressive animated anime eye SVG that:
     - Closes shyly with curved lashes when password is hidden
     - Springs open with glossy emerald iris + catchlights when peeking
     - Tracks typing caret position & pointer subtly while open
     - Blinks naturally every few seconds
   ========================================================================== */

(function () {
  const reduced =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  let uidCounter = 0;

  function buildAnimeEyeSvg() {
    uidCounter += 1;
    const gradId = `aeIrisGrad_${uidCounter}`;
    const clipId = `aeEyeClip_${uidCounter}`;
    return `
      <svg class="anime-eye-svg" viewBox="0 0 36 28" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        <defs>
          <radialGradient id="${gradId}" cx="50%" cy="38%" r="58%">
            <stop offset="0%" stop-color="#6ee7b7"/>
            <stop offset="48%" stop-color="#10b981"/>
            <stop offset="100%" stop-color="#065f46"/>
          </radialGradient>
          <clipPath id="${clipId}">
            <path d="M 3 14 Q 18 2 33 14 Q 18 25 3 14 Z"/>
          </clipPath>
        </defs>

        <!-- Shy blush dots (visible when hiding) -->
        <g class="ae-closed-group">
          <ellipse class="ae-blush" cx="6.5" cy="19.5" rx="3.1" ry="1.8"/>
          <ellipse class="ae-blush" cx="29.5" cy="19.5" rx="3.1" ry="1.8"/>
          <!-- Cute shut anime eyebrow arc -->
          <path d="M 10 6.5 Q 18 3.2 26 6.5" fill="none" stroke="var(--text-secondary)" stroke-width="1.5" stroke-linecap="round" opacity="0.65"/>
          <!-- Curved closed eyelid -->
          <path d="M 5 13 Q 18 22 31 13" fill="none" stroke="var(--text-primary)" stroke-width="2.35" stroke-linecap="round"/>
          <!-- 3 cute downward anime lashes -->
          <path d="M 10.5 16.2 L 8.2 20.6" stroke="var(--text-primary)" stroke-width="1.9" stroke-linecap="round"/>
          <path d="M 18 18.2 L 18 22.8" stroke="var(--text-primary)" stroke-width="1.9" stroke-linecap="round"/>
          <path d="M 25.5 16.2 L 27.8 20.6" stroke="var(--text-primary)" stroke-width="1.9" stroke-linecap="round"/>
        </g>

        <!-- Open glossy anime eye (visible when peeking) -->
        <g class="ae-open-group">
          <!-- Playful lifted brow -->
          <path d="M 9.5 4.2 Q 18 0.6 26.5 4.2" fill="none" stroke="var(--brand-primary)" stroke-width="1.55" stroke-linecap="round" opacity="0.85"/>
          <!-- Sclera -->
          <path d="M 3 14 Q 18 2.5 33 14 Q 18 24.5 3 14 Z" fill="#ffffff" stroke="var(--text-primary)" stroke-width="1.9" stroke-linejoin="round"/>
          <!-- Clip inner iris so pupil glides cleanly inside the eye -->
          <g clip-path="url(#${clipId})">
            <g class="ae-iris-wrap">
              <circle cx="18" cy="14" r="6.4" fill="url(#${gradId})"/>
              <!-- Dark pupil -->
              <circle cx="18" cy="14.2" r="3.0" fill="#062c22"/>
              <!-- Lower emerald glow crescent -->
              <path d="M 13.8 16.4 Q 18 19.6 22.2 16.4" fill="none" stroke="#a7f3d0" stroke-width="1.4" stroke-linecap="round" opacity="0.9"/>
              <!-- Dual white kawaii catchlights -->
              <circle cx="15.3" cy="11.2" r="1.95" fill="#ffffff"/>
              <circle cx="20.6" cy="16.2" r="0.95" fill="#ffffff" opacity="0.92"/>
              <!-- Tiny warm saffron twinkle inside iris -->
              <circle cx="20.5" cy="11.5" r="0.85" fill="#fde68a"/>
            </g>
          </g>
          <!-- Thick expressive anime upper lash line with side wing -->
          <path d="M 2.5 13.8 Q 18 1.8 33.5 13.8" fill="none" stroke="var(--text-primary)" stroke-width="2.7" stroke-linecap="round"/>
          <path d="M 31 11.2 L 34.4 9.2" stroke="var(--text-primary)" stroke-width="1.9" stroke-linecap="round"/>
          <path d="M 5 11.2 L 1.8 9.2" stroke="var(--text-primary)" stroke-width="1.6" stroke-linecap="round"/>
        </g>

        <!-- Saffron star twinkle popping on reveal -->
        <path class="ae-sparkle-pop" d="M 30 2 L 31.1 5.2 L 34.3 6.3 L 31.1 7.4 L 30 10.6 L 28.9 7.4 L 25.7 6.3 L 28.9 5.2 Z" fill="var(--brand-accent)"/>
      </svg>
    `;
  }

  function triggerAnimClass(btn, cls) {
    btn.classList.remove("is-pop-peek", "is-pop-hide");
    void btn.offsetWidth;
    btn.classList.add(cls);
  }

  function attachAnimeEye(input) {
    if (!input || input.dataset.animeEyeReady === "1") return;
    input.dataset.animeEyeReady = "1";

    // Reuse existing toggle button when present (e.g. #toggleLoginPwd, register button)
    const inputId = input.id;
    let btn = inputId ? document.querySelector(`[data-pwd-toggle="${inputId}"]`) : null;
    if (!btn) {
      const parent = input.parentElement;
      if (parent) {
        btn = parent.querySelector("[data-pwd-toggle], .auth-eye-btn");
      }
    }

    if (btn) {
      btn.classList.add("anime-eye-btn");
      btn.innerHTML = buildAnimeEyeSvg();
      btn.setAttribute("aria-label", "Show password");
      btn.setAttribute("aria-pressed", "false");
    } else {
      // Wrap standalone password inputs (Reset Password / Profile) cleanly
      const wrap = document.createElement("div");
      wrap.className = "anime-eye-field";
      input.parentNode.insertBefore(wrap, input);
      wrap.appendChild(input);

      btn = document.createElement("button");
      btn.type = "button";
      btn.className = "anime-eye-btn";
      btn.setAttribute("aria-label", "Show password");
      btn.setAttribute("aria-pressed", "false");
      btn.innerHTML = buildAnimeEyeSvg();
      wrap.appendChild(btn);
    }

    btn.dataset.animeEyeBound = "1";

    function updatePupilFromCaret() {
      if (reduced || !btn.classList.contains("is-peeking")) return;
      const len = (input.value || "").length;
      const caret = typeof input.selectionStart === "number" ? input.selectionStart : len;
      const ratio = len > 0 ? Math.min(1, caret / Math.max(8, Math.min(20, len + 2))) : 0.25;
      // Eye looks slightly left across the password text as it grows
      const px = (-2.6 + ratio * 3.8).toFixed(2);
      const py = "0.6";
      btn.style.setProperty("--ae-px", `${px}px`);
      btn.style.setProperty("--ae-py", `${py}px`);
    }

    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const willShow = input.type === "password";
      input.type = willShow ? "text" : "password";
      btn.classList.toggle("is-peeking", willShow);
      btn.setAttribute("aria-label", willShow ? "Hide password" : "Show password");
      btn.setAttribute("aria-pressed", willShow ? "true" : "false");
      triggerAnimClass(btn, willShow ? "is-pop-peek" : "is-pop-hide");
      if (willShow) {
        updatePupilFromCaret();
      } else {
        btn.style.setProperty("--ae-px", "0px");
        btn.style.setProperty("--ae-py", "0px");
      }
      input.focus({ preventScroll: true });
    });

    input.addEventListener("input", updatePupilFromCaret);
    input.addEventListener("keyup", updatePupilFromCaret);
    input.addEventListener("click", updatePupilFromCaret);

    // Subtle pointer tracking while peeking
    const hostGroup = input.closest(".input-group, .anime-eye-field") || input;
    hostGroup.addEventListener("pointermove", (e) => {
      if (reduced || e.pointerType !== "mouse" || !btn.classList.contains("is-peeking")) return;
      const r = btn.getBoundingClientRect();
      const cx = r.left + r.width / 2;
      const cy = r.top + r.height / 2;
      const dx = Math.max(-2.6, Math.min(2.6, (e.clientX - cx) / 55));
      const dy = Math.max(-1.6, Math.min(1.6, (e.clientY - cy) / 28));
      btn.style.setProperty("--ae-px", `${dx.toFixed(2)}px`);
      btn.style.setProperty("--ae-py", `${dy.toFixed(2)}px`);
    });

    // Cute periodic blink when open
    if (!reduced) {
      setInterval(() => {
        if (!btn.classList.contains("is-peeking") || document.hidden) return;
        btn.classList.add("is-blinking");
        setTimeout(() => btn.classList.remove("is-blinking"), 135);
      }, 3600 + (uidCounter * 410) % 1200);
    }
  }

  function initAllPasswordEyes() {
    document.querySelectorAll('input[type="password"]').forEach(attachAnimeEye);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initAllPasswordEyes);
  } else {
    initAllPasswordEyes();
  }
})();
