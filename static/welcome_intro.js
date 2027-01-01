/* ==========================================================================
   Smart Canteen AI — Welcome Sign-Assembly Intro Controller
   Plays when the website link is first opened (fresh tab, direct link open,
   or external referral — skipping only when navigating back to Home from
   another internal page in the same session), then cleanly reveals Home.
   Can also be replayed anytime via "Replay Welcome" or ?intro=1.
   ========================================================================== */

(function () {
  const SESSION_KEY = "sc_welcome_intro_seen";
  const PLAY_DURATION_MS = 4650;
  const EXIT_DURATION_MS = 720;

  const overlay = document.getElementById("scWelcomeIntro");
  if (!overlay) return;

  const skipBtn = document.getElementById("scIntroSkip");
  const replayBtns = document.querySelectorAll("[data-replay-welcome]");
  const eyebrowEl = document.getElementById("scSignEyebrow");
  const wordlineEl = document.getElementById("scSignWordline");

  const FLY_PRESETS = [
    { dx: "-90px", dy: "-48px", dz: "240px", rx: "48deg", ry: "-58deg", rz: "-22deg" },
    { dx: "68px", dy: "-66px", dz: "210px", rx: "-52deg", ry: "46deg", rz: "18deg" },
    { dx: "-44px", dy: "58px", dz: "260px", rx: "38deg", ry: "62deg", rz: "-15deg" },
    { dx: "95px", dy: "42px", dz: "200px", rx: "-44deg", ry: "-50deg", rz: "24deg" },
    { dx: "0px", dy: "-74px", dz: "280px", rx: "65deg", ry: "-28deg", rz: "-12deg" },
    { dx: "-76px", dy: "16px", dz: "230px", rx: "-30deg", ry: "68deg", rz: "20deg" },
    { dx: "54px", dy: "64px", dz: "250px", rx: "50deg", ry: "36deg", rz: "-26deg" },
  ];

  function shouldPlayOnLoad() {
    try {
      if (new URLSearchParams(window.location.search).get("intro") === "1") {
        return { play: true, force: true };
      }
    } catch (e) {}

    let navType = "navigate";
    try {
      const entries = performance.getEntriesByType && performance.getEntriesByType("navigation");
      if (entries && entries.length && entries[0].type) navType = entries[0].type;
    } catch (e) {}

    if (navType === "back_forward") {
      return { play: false, force: false };
    }

    let sameOriginReferrer = false;
    try {
      if (document.referrer) {
        sameOriginReferrer = new URL(document.referrer).origin === window.location.origin;
      }
    } catch (e) {}

    let seen = false;
    try {
      seen = sessionStorage.getItem(SESSION_KEY) === "1";
    } catch (e) {}

    // Always play on first visit OR when opening the website link directly/externally;
    // skip only when returning Home from an internal page (e.g. clicking Home from /login).
    if (!seen || (!sameOriginReferrer && navType === "navigate")) {
      return { play: true, force: false };
    }
    return { play: false, force: false };
  }

  function buildChars(container, text, options) {
    if (!container) return;
    container.textContent = "";
    const { baseDelay, step, extraClassFn } = options;
    let charIdx = 0;

    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (ch === " ") {
        const sp = document.createElement("span");
        sp.className = "sc-space";
        sp.setAttribute("aria-hidden", "true");
        container.appendChild(sp);
        continue;
      }

      const span = document.createElement("span");
      const preset = FLY_PRESETS[(charIdx * 3 + i) % FLY_PRESETS.length];
      span.className = "sc-char " + (extraClassFn ? extraClassFn(i, ch) : "");
      span.textContent = ch;
      span.style.setProperty("--d", (baseDelay + charIdx * step).toFixed(3) + "s");
      span.style.setProperty("--dx", preset.dx);
      span.style.setProperty("--dy", preset.dy);
      span.style.setProperty("--dz", preset.dz);
      span.style.setProperty("--rx", preset.rx);
      span.style.setProperty("--ry", preset.ry);
      span.style.setProperty("--rz", preset.rz);
      container.appendChild(span);
      charIdx++;
    }
  }

  function populateLetters() {
    buildChars(eyebrowEl, "WELCOME TO", {
      baseDelay: 0.42,
      step: 0.055,
      extraClassFn: () => "sc-char-eyebrow",
    });

    buildChars(wordlineEl, "SMART AI CANTEEN", {
      baseDelay: 0.92,
      step: 0.088,
      extraClassFn: (idx) => (idx === 6 || idx === 7 ? "sc-char-ai" : "sc-char-gold"),
    });
  }

  let autoCloseTimer = null;
  let removeTimer = null;
  let failsafeTimer = null;
  let isOpen = false;

  function clearTimers() {
    clearTimeout(autoCloseTimer);
    clearTimeout(removeTimer);
    clearTimeout(failsafeTimer);
    autoCloseTimer = null;
    removeTimer = null;
    failsafeTimer = null;
  }

  function markSeen() {
    try {
      sessionStorage.setItem(SESSION_KEY, "1");
    } catch (e) {}
  }

  function finishIntro() {
    if (!isOpen) return;
    isOpen = false;
    clearTimers();
    markSeen();
    overlay.classList.add("sc-intro-exiting");
    document.body.classList.remove("sc-intro-open");

    const replayGaugeBtn = document.querySelector("[data-replay-gauges]");
    if (replayGaugeBtn) {
      setTimeout(() => {
        try {
          replayGaugeBtn.click();
        } catch (e) {}
      }, 220);
    }

    removeTimer = setTimeout(() => {
      overlay.classList.remove("sc-intro-playing", "sc-intro-exiting");
      overlay.classList.add("sc-intro-hidden");
      overlay.setAttribute("aria-hidden", "true");
    }, EXIT_DURATION_MS);
  }

  function startIntro(force) {
    const prefersReduced =
      window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced && !force) {
      markSeen();
      overlay.classList.add("sc-intro-hidden");
      document.body.classList.remove("sc-intro-open");
      return;
    }

    clearTimers();
    isOpen = true;
    populateLetters();

    overlay.classList.remove("sc-intro-hidden", "sc-intro-exiting", "sc-intro-playing");
    overlay.setAttribute("aria-hidden", "false");
    document.body.classList.add("sc-intro-open");

    void overlay.offsetWidth;
    overlay.classList.add("sc-intro-playing");

    autoCloseTimer = setTimeout(finishIntro, prefersReduced ? 1200 : PLAY_DURATION_MS);
    failsafeTimer = setTimeout(() => {
      if (isOpen) finishIntro();
    }, 6800);
  }

  if (skipBtn) {
    skipBtn.addEventListener("click", finishIntro);
  }

  document.addEventListener("keydown", (e) => {
    if (isOpen && (e.key === "Escape" || e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      finishIntro();
    }
  });

  replayBtns.forEach((btn) => {
    btn.addEventListener("click", () => startIntro(true));
  });

  window.replaySmartCanteenIntro = () => startIntro(true);

  const decision = shouldPlayOnLoad();
  if (decision.play) {
    startIntro(decision.force);
  } else {
    overlay.classList.add("sc-intro-hidden");
    overlay.setAttribute("aria-hidden", "true");
    document.body.classList.remove("sc-intro-open");
  }
})();
