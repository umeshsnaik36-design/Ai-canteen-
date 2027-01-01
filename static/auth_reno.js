/* ==========================================================================
   Smart Canteen AI — Shared Auth Renovation Animation Controller
   Powers kinetic letter-by-letter heading assembly, password eye toggles,
   submit spinner feedback, and subtle desktop 3D tilt across Login,
   Registration, and Forgot Password.
   ========================================================================== */

(function () {
  const reduced =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // 1. Kinetic letter-by-letter heading assembly
  if (!reduced) {
    document.querySelectorAll("[data-auth-title]").forEach((heading) => {
      const text = (heading.textContent || "").trim();
      if (!text) return;
      heading.setAttribute("aria-label", text);
      heading.textContent = "";
      let idx = 0;
      for (let i = 0; i < text.length; i++) {
        const ch = text[i];
        if (ch === " ") {
          heading.appendChild(document.createTextNode(" "));
          continue;
        }
        const span = document.createElement("span");
        span.className = "auth-title-char";
        span.textContent = ch;
        span.setAttribute("aria-hidden", "true");
        span.style.setProperty("--cd", (0.48 + idx * 0.032).toFixed(3) + "s");
        heading.appendChild(span);
        idx++;
      }
    });
  }

  // 2. Password show/hide fallback (yields to anime_eye.js when active)
  document.querySelectorAll("[data-pwd-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.dataset.animeEyeBound === "1") return;
      const targetId = btn.getAttribute("data-pwd-toggle");
      const input = targetId ? document.getElementById(targetId) : null;
      const icon = btn.querySelector("i");
      if (!input) return;
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      if (icon) icon.className = show ? "bi bi-eye-slash" : "bi bi-eye";
    });
  });

  // 3. Submit button spinner feedback
  document.querySelectorAll("[data-auth-form]").forEach((form) => {
    form.addEventListener("submit", () => {
      const btn = form.querySelector('button[type="submit"]');
      const txt = btn ? btn.querySelector("[data-btn-label]") : null;
      if (btn) btn.classList.add("is-loading");
      if (txt) {
        const loadingLabel = btn.getAttribute("data-loading-text") || "Please wait...";
        txt.innerHTML = `<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>${loadingLabel}`;
      }
    });
  });

  // 4. Subtle desktop 3D tilt on card shell
  const shell = document.querySelector(".auth-reno-shell");
  if (shell && !reduced) {
    shell.addEventListener("pointermove", (e) => {
      if (e.pointerType !== "mouse" || window.innerWidth < 768) return;
      const r = shell.getBoundingClientRect();
      const rx = (0.5 - (e.clientY - r.top) / r.height) * 4.5;
      const ry = ((e.clientX - r.left) / r.width - 0.5) * 4.5;
      shell.style.transform = `perspective(1100px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg)`;
    });
    shell.addEventListener("pointerleave", () => {
      shell.style.transform = "";
    });
  }
})();
