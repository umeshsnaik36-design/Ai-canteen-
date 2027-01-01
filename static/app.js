/* ==========================================================================
   Smart Canteen AI — Interactive UI Controller
   Theme toggle, 3D tilt cards, menu filter/search, cart stepper, favorites,
   floating AI chatbot, loading bar, and live locker/queue sync.
   ========================================================================== */

(function () {
  // 1. Persistent Theme Toggle
  const root = document.documentElement;
  const savedTheme = localStorage.getItem("sc_theme") || "light";
  root.setAttribute("data-theme", savedTheme);
  root.setAttribute("data-bs-theme", savedTheme);

  function updateThemeIcon(theme) {
    document.querySelectorAll("[data-theme-icon]").forEach((el) => {
      el.className = theme === "dark" ? "bi bi-sun-fill" : "bi bi-moon-stars-fill";
    });
  }
  updateThemeIcon(savedTheme);

  document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      root.setAttribute("data-bs-theme", next);
      localStorage.setItem("sc_theme", next);
      updateThemeIcon(next);
      window.dispatchEvent(new CustomEvent("themechange", { detail: { theme: next } }));
    });
  });

  // 2. CSRF Helper
  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  // 3. Smooth 3D Hover Tilt Effect
  const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!prefersReduced) {
    document.querySelectorAll(".card-3d").forEach((card) => {
      card.addEventListener("pointermove", (e) => {
        if (window.innerWidth < 768) return;
        const r = card.getBoundingClientRect();
        const x = (e.clientX - r.left) / r.width;
        const y = (e.clientY - r.top) / r.height;
        const rx = (0.5 - y) * 7.5;
        const ry = (x - 0.5) * 7.5;
        card.style.transform = `perspective(950px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) translateY(-4px)`;
        card.style.setProperty("--mx", `${(x * 100).toFixed(1)}%`);
        card.style.setProperty("--my", `${(y * 100).toFixed(1)}%`);
      });
      card.addEventListener("pointerleave", () => {
        card.style.transform = "";
      });
    });
  }

  // 4. Top Loading Indicator on Form Submissions
  const loader = document.getElementById("top-loader");
  document.querySelectorAll("form:not(#chat-form):not([data-no-loader])").forEach((f) => {
    f.addEventListener("submit", () => {
      if (loader) loader.classList.add("active");
    });
  });

  // 5. Auto-dismiss flash alerts gently after 7 seconds
  document.querySelectorAll(".alert[data-auto-dismiss]").forEach((el) => {
    setTimeout(() => {
      if (typeof bootstrap !== "undefined" && bootstrap.Alert) {
        try {
          new bootstrap.Alert(el).close();
        } catch (e) {}
      }
    }, 7000);
  });

  // 6. Menu Search & Category Filter (Index & Student pages)
  const searchInput = document.getElementById("menu-search");
  const menuItems = document.querySelectorAll("[data-menu-item]");
  const catButtons = document.querySelectorAll("[data-cat-filter]");
  let activeCategory = "all";
  let activeCounter = "all";
  try {
    const initParams = new URLSearchParams(window.location.search);
    const cParam = initParams.get("counter");
    if (cParam) {
      if (cParam.toLowerCase() === "a") activeCounter = "1";
      else if (cParam.toLowerCase() === "b") activeCounter = "2";
      else if (cParam.toLowerCase() === "c") activeCounter = "3";
      else activeCounter = cParam;
    } else {
      const tabsBar = document.getElementById("counter-tabs-bar");
      if (tabsBar && tabsBar.dataset && tabsBar.dataset.defaultCounter) {
        activeCounter = tabsBar.dataset.defaultCounter;
      }
    }
  } catch (e) {}

  function applyMenuFilter() {
    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
    let visibleCount = 0;
    menuItems.forEach((item) => {
      const cat = (item.getAttribute("data-category") || "").toLowerCase();
      const name = (item.getAttribute("data-name") || "").toLowerCase();
      const desc = (item.getAttribute("data-desc") || "").toLowerCase();
      const counterId = item.getAttribute("data-counter-id") || "1";
      const isFav = item.getAttribute("data-favorite") === "1";
      const isSpecial = item.getAttribute("data-special") === "1";

      let catOk = activeCategory === "all" || cat === activeCategory;
      if (activeCategory === "favorites") catOk = isFav;
      if (activeCategory === "specials") catOk = isSpecial;

      let counterOk = activeCounter === "all" || counterId === String(activeCounter);

      const textOk = !q || name.includes(q) || desc.includes(q) || cat.includes(q);
      const show = catOk && counterOk && textOk;
      item.classList.toggle("d-none", !show);
      if (show) visibleCount++;
    });
    const emptyEl = document.getElementById("menu-empty-state");
    if (emptyEl) emptyEl.classList.toggle("d-none", visibleCount > 0);
    const countBadge = document.getElementById("counter-item-count-badge");
    if (countBadge) countBadge.textContent = `Showing ${visibleCount} items`;
  }

  function setCounterFilter(cid) {
    activeCounter = cid ? String(cid) : "all";
    document.querySelectorAll(".counter-tab-btn").forEach((b) => {
      const isActive = (b.getAttribute("data-counter-tab") || "all") === activeCounter;
      b.classList.toggle("active", isActive);
      b.setAttribute("aria-selected", isActive ? "true" : "false");
    });
    const prefSelect = document.getElementById("checkout-counter-select");
    if (prefSelect && activeCounter !== "all") {
      prefSelect.value = activeCounter;
    }
    applyMenuFilter();
  }

  if (activeCounter !== "all") {
    setCounterFilter(activeCounter);
  }

  document.querySelectorAll(".counter-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      setCounterFilter(btn.getAttribute("data-counter-tab"));
    });
  });

  document.querySelectorAll(".counter-select-btn, .select-rec-counter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cid = btn.getAttribute("data-counter-id");
      setCounterFilter(cid);
      const menuSection = document.getElementById("order-form") || document.getElementById("menu-grid");
      if (menuSection) menuSection.scrollIntoView({ behavior: "smooth" });
    });
  });

  if (searchInput) searchInput.addEventListener("input", applyMenuFilter);
  catButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      catButtons.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeCategory = (btn.getAttribute("data-cat-filter") || "all").toLowerCase();
      applyMenuFilter();
    });
  });

  // 7. Interactive Cart Stepper & Live Total Calculator (Student Dashboard)
  const cartBar = document.getElementById("sticky-cart-bar");
  const cartCountEl = document.getElementById("cart-item-count");
  const cartTotalEl = document.getElementById("cart-live-total");
  const cartCounterSummaryEl = document.getElementById("cart-counter-summary");
  const checkoutTotalEl = document.getElementById("checkout-subtotal");

  function shortCounterName(cid) {
    if (String(cid) === "1") return "Counter A";
    if (String(cid) === "2") return "Counter B";
    if (String(cid) === "3") return "Counter C";
    return "Canteen";
  }

  function recalculateCart() {
    let totalItems = 0;
    let totalPrice = 0;
    const countersUsed = new Set();
    document.querySelectorAll(".cart-qty-input").forEach((inp) => {
      const q = Math.max(0, parseInt(inp.value || "0", 10) || 0);
      const price = parseFloat(inp.getAttribute("data-price") || "0");
      totalItems += q;
      totalPrice += q * price;
      if (q > 0) {
        const itemWrap = inp.closest("[data-menu-item]");
        if (itemWrap) {
          countersUsed.add(shortCounterName(itemWrap.getAttribute("data-counter-id")));
        }
      }
    });
    if (cartCountEl) cartCountEl.textContent = `${totalItems} item${totalItems === 1 ? "" : "s"}`;
    if (cartTotalEl) cartTotalEl.textContent = `₹${totalPrice.toFixed(2)}`;
    if (checkoutTotalEl) checkoutTotalEl.textContent = `₹${totalPrice.toFixed(2)}`;
    if (cartCounterSummaryEl) {
      const labels = Array.from(countersUsed).sort();
      cartCounterSummaryEl.textContent = labels.join(", ");
      cartCounterSummaryEl.classList.toggle("d-none", labels.length === 0);
    }
    if (cartBar) cartBar.classList.toggle("visible", totalItems > 0);
  }

  document.querySelectorAll(".qty-stepper").forEach((stepper) => {
    const input = stepper.querySelector(".cart-qty-input");
    const minus = stepper.querySelector("[data-qty-minus]");
    const plus = stepper.querySelector("[data-qty-plus]");
    if (!input) return;
    const max = parseInt(input.getAttribute("max") || "99", 10);

    if (minus) {
      minus.addEventListener("click", () => {
        const cur = parseInt(input.value || "0", 10) || 0;
        input.value = Math.max(0, cur - 1);
        recalculateCart();
      });
    }
    if (plus) {
      plus.addEventListener("click", () => {
        const cur = parseInt(input.value || "0", 10) || 0;
        input.value = Math.min(max, cur + 1);
        recalculateCart();
      });
    }
    input.addEventListener("input", recalculateCart);
  });
  recalculateCart();

  // Payment method hint switcher (UPI/QR preview modal notice)
  const paySelect = document.getElementById("payment-method-select");
  const upiPreview = document.getElementById("upi-preview-box");
  if (paySelect && upiPreview) {
    paySelect.addEventListener("change", () => {
      const show = paySelect.value === "upi" || paySelect.value === "qr";
      upiPreview.classList.toggle("d-none", !show);
    });
  }

  // 8. Favorite Food Toggle (AJAX fetch)
  document.querySelectorAll("[data-fav-btn]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const fid = btn.getAttribute("data-fav-btn");
      try {
        const r = await fetch(`/favorite/${fid}`, {
          method: "POST",
          headers: {
            "X-CSRF-Token": getCsrfToken(),
            "X-Requested-With": "fetch",
          },
        });
        if (!r.ok) return;
        const data = await r.json();
        btn.classList.toggle("active", data.favorited);
        const icon = btn.querySelector("i");
        if (icon) icon.className = data.favorited ? "bi bi-heart-fill" : "bi bi-heart";
        const card = btn.closest("[data-menu-item]");
        if (card) card.setAttribute("data-favorite", data.favorited ? "1" : "0");
      } catch (e) {}
    });
  });

  // 9. Floating AI Chatbot Drawer + conversational ordering
  const chatFab = document.getElementById("chat-fab");
  const chatDrawer = document.getElementById("chat-drawer");
  const chatClose = document.getElementById("chat-close");
  const chatForm = document.getElementById("chat-form");
  const chatInput = document.getElementById("chat-message");
  const chatMessages = document.getElementById("chat-messages");
  let pendingOrderCard = null;

  if (chatFab && chatDrawer) {
    chatFab.addEventListener("click", () => {
      chatDrawer.classList.toggle("open");
      if (chatDrawer.classList.contains("open") && chatInput) chatInput.focus();
    });
  }
  if (chatClose && chatDrawer) {
    chatClose.addEventListener("click", () => chatDrawer.classList.remove("open"));
  }

  function appendChatBubble(text, who) {
    if (!chatMessages) return null;
    const div = document.createElement("div");
    div.className = `chat-bubble ${who}`;
    div.textContent = String(text || "");
    chatMessages.appendChild(div);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return div;
  }

  function renderChatOrderDraft(draft) {
    if (!chatMessages || !draft || !Array.isArray(draft.items) || !draft.items.length) return;

    if (pendingOrderCard && pendingOrderCard.parentNode) pendingOrderCard.remove();

    const card = document.createElement("div");
    card.className = "chat-bubble bot chat-order-draft";

    const heading = document.createElement("strong");
    heading.textContent = "Review your order";
    card.appendChild(heading);

    const itemList = document.createElement("div");
    itemList.className = "small mt-2";
    draft.items.forEach((item) => {
      const line = document.createElement("div");
      const qty = Math.max(1, Number(item.quantity) || 1);
      const price = Number(item.line_total);
      line.textContent = `${qty} × ${item.name} — ₹${Number.isFinite(price) ? price.toFixed(2) : "0.00"}`;
      itemList.appendChild(line);
    });
    card.appendChild(itemList);

    const total = document.createElement("div");
    total.className = "fw-bold mt-2";
    total.textContent = `Total: ₹${Number(draft.total || 0).toFixed(2)}`;
    card.appendChild(total);

    const note = document.createElement("div");
    note.className = "small text-muted mt-1";
    note.textContent = "Nothing has been ordered yet. Confirm to place this order. Payment is due at the canteen.";
    card.appendChild(note);

    const actions = document.createElement("div");
    actions.className = "d-flex flex-wrap gap-2 mt-3";

    const confirmButton = document.createElement("button");
    confirmButton.type = "button";
    confirmButton.className = "btn btn-primary btn-sm";
    confirmButton.textContent = "Confirm Order";

    const cancelButton = document.createElement("button");
    cancelButton.type = "button";
    cancelButton.className = "btn btn-outline-secondary btn-sm";
    cancelButton.textContent = "Cancel";

    cancelButton.addEventListener("click", () => {
      if (pendingOrderCard === card) pendingOrderCard = null;
      card.remove();
      appendChatBubble("Order cancelled. Nothing was placed.", "bot");
    });

    confirmButton.addEventListener("click", async () => {
      if (confirmButton.disabled) return;
      confirmButton.disabled = true;
      cancelButton.disabled = true;
      confirmButton.textContent = "Placing order…";
      try {
        const response = await fetch("/chat/confirm-order", {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": getCsrfToken(),
          },
          body: JSON.stringify({
            items: draft.items.map((item) => ({
              food_id: Number(item.food_id),
              quantity: Number(item.quantity),
            })),
          }),
        });

        const responseText = await response.text();
        let result = {};
        try { result = responseText ? JSON.parse(responseText) : {}; } catch (_) {}
        if (!response.ok || !result.success) {
          throw new Error(result.error || `Could not place order (HTTP ${response.status}).`);
        }

        if (pendingOrderCard === card) pendingOrderCard = null;
        card.remove();
        const confirmation = [
          result.message || `Order #${result.order_id} placed successfully!`,
          `Total: ₹${Number(result.total || 0).toFixed(2)}`,
          result.counter ? `Counter: ${result.counter}` : "",
          result.wait_minutes !== undefined ? `Estimated wait: ${result.wait_minutes} minutes` : "",
          result.sms_status === "sent" ? "SMS confirmation sent." : "",
        ].filter(Boolean).join("\n");
        appendChatBubble(confirmation, "bot");
      } catch (err) {
        confirmButton.disabled = false;
        cancelButton.disabled = false;
        confirmButton.textContent = "Try Confirm Again";
        appendChatBubble(err.message || "Unable to place the order. Please try again.", "bot");
      }
    });

    actions.appendChild(confirmButton);
    actions.appendChild(cancelButton);
    card.appendChild(actions);
    chatMessages.appendChild(card);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    pendingOrderCard = card;
  }

  // Chat quick buttons
  document.querySelectorAll("[data-chat-quick]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (chatInput) {
        chatInput.value = btn.getAttribute("data-chat-quick") || "";
        if (chatForm) chatForm.dispatchEvent(new Event("submit", { cancelable: true }));
      }
    });
  });

  // Chat form submission
  if (chatForm && chatInput) {
    let chatRequestInProgress = false;

    chatForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (chatRequestInProgress) return;

      const msg = chatInput.value.trim();
      if (!msg) return;

      chatRequestInProgress = true;
      appendChatBubble(msg, "user");
      chatInput.value = "";

      const thinkingId = "chat-thinking-" + Date.now() + "-" + Math.random().toString(16).slice(2);
      const thinking = document.createElement("div");
      thinking.id = thinkingId;
      thinking.className = "chat-bubble bot text-muted";
      thinking.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Thinking…';
      if (chatMessages) {
        chatMessages.appendChild(thinking);
        chatMessages.scrollTop = chatMessages.scrollHeight;
      }

      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 25000);

      try {
        // Send every message to Flask /chat.
        // Flask must handle queue, specials, order status,
        // normal conversation and food-order drafts.
        const response = await fetch("/chat", {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": getCsrfToken(),
          },
          body: JSON.stringify({ message: msg }),
          signal: controller.signal,
        });

        const responseText = await response.text();
        let data = {};
        try {
          data = responseText ? JSON.parse(responseText) : {};
        } catch (_) {
          throw new Error(`The server returned an unreadable response (HTTP ${response.status}).`);
        }

        if (!response.ok) {
          throw new Error(data.answer || data.error || `Chat request failed (HTTP ${response.status}).`);
        }

        appendChatBubble(
          data.answer || data.error || "I am here to help. Tell me what you need.",
          "bot"
        );

        if (data.order_draft) renderChatOrderDraft(data.order_draft);

      } catch (err) {
        const message = err.name === "AbortError"
          ? "The assistant is taking too long. Please try again in a moment."
          : (err.message || "Assistant is temporarily unavailable. Please try again.");
        appendChatBubble(message, "bot");
      } finally {
        clearTimeout(timeoutId);
        const el = document.getElementById(thinkingId);
        if (el) el.remove();
        chatRequestInProgress = false;
      }
    });
  }

  // 10. Interactive Locker Click Peek
  document.querySelectorAll(".locker-unit[data-locker-interactive]").forEach((unit) => {
    unit.addEventListener("click", () => {
      unit.classList.toggle("door-open");
    });
  });

  // 12. Interactive Food Details & Live Preparation Animation Modal Controller
  let activeModalFood = null;
  let foodModalInstance = null;
  const foodModalRefs = {
    el: document.getElementById("foodDetailModal"),
    title: document.getElementById("foodDetailModalLabel"),
    category: document.getElementById("modalFoodCategory"),
    counter: document.getElementById("modalFoodCounter"),
    desc: document.getElementById("modalFoodDesc"),
    prep: document.getElementById("modalFoodPrep"),
    calories: document.getElementById("modalFoodCalories"),
    stock: document.getElementById("modalFoodStock"),
    price: document.getElementById("modalFoodPrice"),
    qty: document.getElementById("modalQtyVal"),
    animStatus: document.getElementById("animStatusText"),
    addBtnText: document.getElementById("modalAddBtnText"),
    svgs: Array.from(document.querySelectorAll(".prep-svg")),
  };
  const COUNTER_LABELS = {
    1: "Counter A – Tiffin",
    2: "Counter B – Snacks",
    3: "Counter C – Lunch",
  };
  let activePrepSvg = null;
  let pendingSceneId = null;

  // Ensure modal always sits directly on <body> so no parent transform can trap it behind a backdrop
  if (foodModalRefs.el && foodModalRefs.el.parentNode !== document.body) {
    document.body.appendChild(foodModalRefs.el);
  }

  function clearStuckBackdrops() {
    document.querySelectorAll(".modal-backdrop").forEach((bd) => bd.remove());
    document.body.classList.remove("modal-open");
    document.body.style.removeProperty("overflow");
    document.body.style.removeProperty("padding-right");
  }

  function hideFoodModal() {
    const modalEl = foodModalRefs.el || document.getElementById("foodDetailModal");
    if (!modalEl) return;
    if (typeof bootstrap !== "undefined" && bootstrap.Modal) {
      const inst = bootstrap.Modal.getInstance(modalEl) || foodModalInstance;
      if (inst) {
        try {
          inst.hide();
        } catch (e) {}
      }
    }
    // Always ensure fallback state & stuck backdrop cannot linger
    setTimeout(() => {
      if (!modalEl.classList.contains("show")) {
        modalEl.classList.remove("fallback-open");
        modalEl.style.display = "none";
        modalEl.setAttribute("aria-hidden", "true");
        modalEl.removeAttribute("aria-modal");
        clearStuckBackdrops();
        if (activePrepSvg) activePrepSvg.classList.remove("prep-active");
      }
    }, 60);
  }

  function restartPrepAnimation(svgEl) {
    if (!svgEl) return;
    svgEl.classList.remove("prep-active");
    // Reset Web Animations API instances if supported so replays always start at frame 0
    if (typeof svgEl.getAnimations === "function") {
      try {
        svgEl.getAnimations({ subtree: true }).forEach((anim) => {
          try {
            anim.cancel();
          } catch (e) {}
        });
      } catch (e) {}
    }
    // Force clean reflow and re-enable animation on next frame so repeated opens always play
    void svgEl.offsetWidth;
    requestAnimationFrame(() => {
      if (!svgEl.classList.contains("d-none")) {
        svgEl.classList.add("prep-active");
      }
    });
  }

  function showFoodScene(targetSceneId) {
    pendingSceneId = targetSceneId;
    foodModalRefs.svgs.forEach((svg) => {
      if (svg.id !== targetSceneId) {
        svg.classList.remove("prep-active");
        svg.classList.add("d-none");
      }
    });
    const targetSvg = document.getElementById(targetSceneId);
    if (targetSvg) {
      targetSvg.classList.remove("d-none");
      activePrepSvg = targetSvg;
      restartPrepAnimation(targetSvg);
    }
  }

  const foodVideoEl = document.getElementById("foodPrepVideoEl");
  const fallbackSvgEl = document.getElementById("foodPrepVideoSvg");
  const fallbackTimerEl = document.getElementById("prepVideoTimer");
  const fallbackTagEl = document.getElementById("prepVideoDishTag");
  const fallbackStepsEl = document.getElementById("prepStepChips");
  const fallbackBarFillEl = document.getElementById("prepVideoProgressFill");
  let activeVideoMode = "video"; // "video" | "svg"
  let videoPlayToken = 0;

  function slugifyFoodName(name) {
    return String(name || "")
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "");
  }

  function resetFoodVideoEl() {
    if (!foodVideoEl) return;
    try {
      foodVideoEl.pause();
      foodVideoEl.currentTime = 0;
    } catch (e) {}
    foodVideoEl.onerror = null;
    foodVideoEl.onloadeddata = null;
    foodVideoEl.onplaying = null;
    foodVideoEl.removeAttribute("src");
    foodVideoEl.removeAttribute("poster");
    try {
      foodVideoEl.load();
    } catch (e) {}
    foodVideoEl.classList.add("d-none");
  }

  function setFallbackUiVisible(visible) {
    if (fallbackTimerEl) fallbackTimerEl.classList.toggle("d-none", !visible);
    if (fallbackTagEl) fallbackTagEl.classList.toggle("d-none", !visible);
    if (fallbackStepsEl) fallbackStepsEl.classList.toggle("d-none", !visible);
    if (fallbackBarFillEl && fallbackBarFillEl.parentElement) {
      fallbackBarFillEl.parentElement.classList.toggle("d-none", !visible);
    }
    if (!visible && fallbackSvgEl) {
      fallbackSvgEl.classList.add("d-none");
      fallbackSvgEl.classList.remove("vp-playing");
    }
  }

  function startSvgFallback(name, price) {
    activeVideoMode = "svg";
    if (foodVideoEl) foodVideoEl.classList.add("d-none");
    setFallbackUiVisible(true);
    if (typeof window.playFoodPrepVideo === "function") {
      window.playFoodPrepVideo(name, price);
    } else {
      showFoodScene("sceneGeneric");
    }
  }

  function playLocalDishVideo(name, price, image) {
    const token = ++videoPlayToken;
    const slug = slugifyFoodName(name);
    if (typeof window.stopFoodPrepVideo === "function") {
      window.stopFoodPrepVideo();
    }
    resetFoodVideoEl();

    if (!foodVideoEl || !slug) {
      startSvgFallback(name, price);
      return;
    }

    const videoUrl = `/assets/videos/${slug}.mp4?v=ghibli4`;
    activeVideoMode = "video";
    setFallbackUiVisible(false);
    document.querySelectorAll(".prep-svg").forEach((s) => {
      s.classList.add("d-none");
      s.classList.remove("prep-active");
    });

    if (foodModalRefs.animStatus) {
      foodModalRefs.animStatus.textContent = `${name} · Preparation Video`;
    }

    foodVideoEl.muted = true;
    foodVideoEl.defaultMuted = true;
    foodVideoEl.playsInline = true;
    foodVideoEl.setAttribute("muted", "");
    foodVideoEl.setAttribute("playsinline", "");
    foodVideoEl.setAttribute("webkit-playsinline", "");
    if (image) foodVideoEl.poster = image;
    foodVideoEl.classList.remove("d-none");

    foodVideoEl.onerror = () => {
      if (token !== videoPlayToken) return;
      resetFoodVideoEl();
      startSvgFallback(name, price);
    };

    foodVideoEl.onloadeddata = () => {
      if (token !== videoPlayToken) return;
      try {
        foodVideoEl.currentTime = 0;
      } catch (e) {}
      const p = foodVideoEl.play();
      if (p && typeof p.catch === "function") {
        p.catch(() => {
          // Stay visible with poster if autoplay is restricted by device policy
        });
      }
    };

    foodVideoEl.src = videoUrl;
    try {
      foodVideoEl.load();
      const playPromise = foodVideoEl.play();
      if (playPromise && typeof playPromise.catch === "function") {
        playPromise.catch(() => {});
      }
    } catch (e) {
      startSvgFallback(name, price);
    }
  }

  if (foodModalRefs.el) {
    foodModalRefs.el.addEventListener("hidden.bs.modal", () => {
      videoPlayToken++;
      resetFoodVideoEl();
      if (typeof window.stopFoodPrepVideo === "function") {
        window.stopFoodPrepVideo();
      }
      setFallbackUiVisible(false);
      if (activePrepSvg) {
        activePrepSvg.classList.remove("prep-active");
      }
      foodModalRefs.el.classList.remove("fallback-open");
      if (!document.querySelector(".modal.show")) {
        clearStuckBackdrops();
      }
    });

    // Guarantee dismiss buttons and backdrop clicks always close cleanly on repeat opens
    foodModalRefs.el.querySelectorAll('[data-bs-dismiss="modal"]').forEach((btn) => {
      btn.addEventListener("click", (e) => {
        if (typeof bootstrap === "undefined" || !bootstrap.Modal) {
          e.preventDefault();
        }
        hideFoodModal();
      });
    });

    foodModalRefs.el.addEventListener("click", (e) => {
      if (e.target === foodModalRefs.el && (typeof bootstrap === "undefined" || !bootstrap.Modal || foodModalRefs.el.classList.contains("fallback-open"))) {
        hideFoodModal();
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && foodModalRefs.el.classList.contains("fallback-open")) {
        hideFoodModal();
      }
    });
  }

  // Keyboard support for accessible food card tapping
  document.querySelectorAll(".food-interactive-card").forEach((card) => {
    card.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        card.click();
      }
    });
  });

  window.openFoodModal = function (id, name, price, image, stock, desc, prep, category, calories, counterId) {
    activeModalFood = { id: id, name: name, price: price, stock: stock, counterId: counterId, image: image };

    if (foodModalRefs.title) foodModalRefs.title.textContent = name;
    if (foodModalRefs.category) foodModalRefs.category.textContent = category || "Special";
    if (foodModalRefs.counter) {
      foodModalRefs.counter.textContent = COUNTER_LABELS[Number(counterId)] || "Canteen";
    }
    if (foodModalRefs.desc) foodModalRefs.desc.textContent = desc || "Fresh and hygienically prepared campus canteen specialty.";
    if (foodModalRefs.prep) foodModalRefs.prep.textContent = prep || 5;
    if (foodModalRefs.calories) foodModalRefs.calories.textContent = calories || 280;
    if (foodModalRefs.stock) {
      foodModalRefs.stock.textContent = stock > 0 ? `${stock} available` : "Out of stock";
      foodModalRefs.stock.className = stock > 0 ? "text-success fw-bold" : "text-danger fw-bold";
    }
    if (foodModalRefs.price) foodModalRefs.price.textContent = `₹${parseFloat(price).toFixed(2)}`;
    const inStock = Number(stock) > 0;
    if (foodModalRefs.qty) {
      foodModalRefs.qty.value = inStock ? 1 : 0;
      foodModalRefs.qty.max = inStock ? Math.min(10, Number(stock)) : 0;
    }
    const minusBtn = document.getElementById("modalQtyMinus");
    const plusBtn = document.getElementById("modalQtyPlus");
    const addBtn = document.getElementById("modalAddToCartBtn");
    if (minusBtn) minusBtn.disabled = !inStock;
    if (plusBtn) plusBtn.disabled = !inStock;
    if (addBtn) addBtn.disabled = !inStock;

    if (foodModalRefs.addBtnText) {
      const targetInput = document.querySelector(`input[name="food_id"][value="${id}"]`);
      foodModalRefs.addBtnText.textContent = !inStock ? "Out of Stock" : (targetInput ? "Add to Cart" : "Order / Add to Cart");
    }

    const modalEl = foodModalRefs.el || document.getElementById("foodDetailModal");
    if (!modalEl) return;
    if (modalEl.parentNode !== document.body) {
      document.body.appendChild(modalEl);
    }

    // Remove any orphaned backdrops before opening again
    if (!modalEl.classList.contains("show")) {
      clearStuckBackdrops();
    }

    if (typeof bootstrap !== "undefined" && bootstrap.Modal) {
      try {
        foodModalInstance = bootstrap.Modal.getOrCreateInstance(modalEl, { backdrop: true, keyboard: true });
        if (foodModalInstance._isTransitioning) {
          foodModalInstance._isTransitioning = false;
        }
        modalEl.style.display = "block";
        foodModalInstance.show();
      } catch (err) {
        modalEl.classList.add("show", "fallback-open");
        modalEl.style.display = "block";
        modalEl.setAttribute("aria-modal", "true");
        modalEl.removeAttribute("aria-hidden");
        document.body.classList.add("modal-open");
      }
    } else {
      // Safe fallback when Bootstrap JS CDN is slow or offline
      modalEl.classList.add("show", "fallback-open");
      modalEl.style.display = "block";
      modalEl.setAttribute("aria-modal", "true");
      modalEl.removeAttribute("aria-hidden");
      document.body.classList.add("modal-open");
    }

    // Play local MP4 preparation video automatically (muted & inline), falling back to CSS/SVG animation if missing
    playLocalDishVideo(name, price, image);
  };

  // Replay button (works for both MP4 video and CSS/SVG fallback)
  const replayBtn = document.getElementById("replayPrepAnimBtn");
  if (replayBtn) {
    replayBtn.addEventListener("click", () => {
      if (activeVideoMode === "video" && foodVideoEl && !foodVideoEl.classList.contains("d-none") && foodVideoEl.getAttribute("src")) {
        try {
          foodVideoEl.currentTime = 0;
          foodVideoEl.muted = true;
          const p = foodVideoEl.play();
          if (p && typeof p.catch === "function") p.catch(() => {});
        } catch (e) {}
      } else if (typeof window.replayFoodPrepVideo === "function") {
        window.replayFoodPrepVideo();
      } else {
        const visibleSvg = activePrepSvg || document.querySelector(".prep-svg:not(.d-none)");
        restartPrepAnimation(visibleSvg);
      }
    });
  }

  // Modal quantity stepper (clamped to live item stock)
  const modalMinus = document.getElementById("modalQtyMinus");
  const modalPlus = document.getElementById("modalQtyPlus");
  const modalQtyInput = document.getElementById("modalQtyVal");
  if (modalMinus && modalPlus && modalQtyInput) {
    modalMinus.addEventListener("click", () => {
      const cur = parseInt(modalQtyInput.value || "1", 10);
      modalQtyInput.value = Math.max(1, cur - 1);
    });
    modalPlus.addEventListener("click", () => {
      const maxAllowed = activeModalFood ? Math.max(1, Math.min(10, parseInt(activeModalFood.stock || "10", 10))) : 10;
      const cur = parseInt(modalQtyInput.value || "1", 10);
      modalQtyInput.value = Math.min(maxAllowed, cur + 1);
    });
  }

  let toastTimer = null;
  function showCartToast(message) {
    let el = document.getElementById("cart-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "cart-toast";
      el.className = "cart-toast";
      el.setAttribute("role", "status");
      el.setAttribute("aria-live", "polite");
      document.body.appendChild(el);
    }
    el.textContent = message;
    el.classList.add("show");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
  }

  // Modal Add to Cart button
  const modalAddBtn = document.getElementById("modalAddToCartBtn");
  if (modalAddBtn) {
    modalAddBtn.addEventListener("click", () => {
      if (!activeModalFood) return;
      if (Number(activeModalFood.stock) <= 0) return;
      const qtyToAdd = parseInt(modalQtyInput ? modalQtyInput.value : "1", 10) || 1;
      const targetInput = document.querySelector(`input[name="food_id"][value="${activeModalFood.id}"]`);
      if (targetInput) {
        const parent = targetInput.closest(".card-3d");
        const qtyInp = parent ? parent.querySelector(".cart-qty-input") : null;
        if (qtyInp) {
          const currentVal = parseInt(qtyInp.value || "0", 10) || 0;
          const maxStock = parseInt(qtyInp.getAttribute("max") || "99", 10);
          qtyInp.value = Math.min(maxStock, currentVal + qtyToAdd);
          recalculateCart();
          showCartToast(`Added ${qtyToAdd}× ${activeModalFood.name} (${shortCounterName(activeModalFood.counterId)}) to cart`);
        }
        hideFoodModal();
      } else {
        // From homepage: direct to dashboard or login
        const isUserLoggedIn = document.body.getAttribute("data-logged-in") === "true";
        if (isUserLoggedIn) {
          window.location.href = `/dashboard?add_food=${activeModalFood.id}&qty=${qtyToAdd}`;
        } else {
          window.location.href = `/login`;
        }
      }
    });
  }

  // 13. Animated Arc Speed Rating Gauges & Comparison Bars (NO clock stick — sweeps 0% -> target rating)
  const GAUGE_ARC_LENGTH = 150.8;

  function speedColorForValue(v) {
    if (v >= 75) return "#10b981";
    if (v >= 45) return "#f59e0b";
    return "#ef4444";
  }

  function renderGaugeFrame(widget, value) {
    const clamped = Math.max(0, Math.min(100, value));
    const arc = widget.querySelector(".speed-gauge-arc");
    const valEl = widget.querySelector(".speed-gauge-value");
    const color = speedColorForValue(clamped);

    if (arc) {
      arc.style.strokeDashoffset = (GAUGE_ARC_LENGTH * (1 - clamped / 100)).toFixed(2);
      arc.style.stroke = color;
    }
    if (valEl) {
      valEl.textContent = `${Math.round(clamped)}%`;
    }
  }

  function animateGaugeWidget(widget, durationMs = 1600, delayMs = 0) {
    const target = Math.max(0, Math.min(100, parseFloat(widget.getAttribute("data-target-score") || "0") || 0));
    if (widget._speedRaf) cancelAnimationFrame(widget._speedRaf);
    if (widget._speedTimer) clearTimeout(widget._speedTimer);

    if (target === 0) {
      renderGaugeFrame(widget, 0);
      return;
    }

    renderGaugeFrame(widget, 0);
    widget._speedTimer = setTimeout(() => {
      const start = performance.now();
      function step(now) {
        const progress = Math.min(1, (now - start) / durationMs);
        const eased = 1 - Math.pow(1 - progress, 3);
        const current = progress >= 1 ? target : target * eased;
        renderGaugeFrame(widget, current);
        if (progress < 1) {
          widget._speedRaf = requestAnimationFrame(step);
        } else {
          renderGaugeFrame(widget, target);
        }
      }
      widget._speedRaf = requestAnimationFrame(step);
    }, delayMs);
  }

  function animateSpeedBar(barEl, durationMs = 1500, delayMs = 0) {
    const target = Math.max(0, Math.min(100, parseFloat(barEl.getAttribute("data-speed-bar") || "0") || 0));
    const row = barEl.closest(".speed-compare-row");
    const valEl = row ? row.querySelector("[data-speed-bar-val]") : null;
    if (barEl._barRaf) cancelAnimationFrame(barEl._barRaf);
    if (barEl._barTimer) clearTimeout(barEl._barTimer);

    if (target === 0) {
      barEl.style.width = "0%";
      if (valEl) valEl.textContent = "0%";
      return;
    }

    barEl.style.width = "0%";
    if (valEl) valEl.textContent = "0%";
    barEl._barTimer = setTimeout(() => {
      const start = performance.now();
      function step(now) {
        const progress = Math.min(1, (now - start) / durationMs);
        const eased = 1 - Math.pow(1 - progress, 3);
        const current = target * eased;
        barEl.style.width = `${current.toFixed(1)}%`;
        if (valEl) valEl.textContent = `${Math.round(current)}%`;
        if (progress < 1) {
          barEl._barRaf = requestAnimationFrame(step);
        } else {
          barEl.style.width = `${target}%`;
          if (valEl) valEl.textContent = `${Math.round(target)}%`;
        }
      }
      barEl._barRaf = requestAnimationFrame(step);
    }, delayMs);
  }

  const speedGauges = Array.from(document.querySelectorAll("[data-speed-gauge]"));
  const speedBars = Array.from(document.querySelectorAll("[data-speed-bar]"));

  function runAllSpeedSweeps() {
    speedGauges.forEach((g, idx) => animateGaugeWidget(g, 1600, idx * 140));
    speedBars.forEach((b, idx) => animateSpeedBar(b, 1500, idx * 120));
  }

  if (speedGauges.length || speedBars.length) {
    // Run immediately on open so the counter visibly sweeps from 0% to rating (e.g. 0% -> 61%)
    requestAnimationFrame(() => runAllSpeedSweeps());
    window.addEventListener("pageshow", () => runAllSpeedSweeps());
    document.querySelectorAll("[data-replay-gauges]").forEach((btn) => {
      btn.addEventListener("click", () => runAllSpeedSweeps());
    });
  }

  // Auto-select food on dashboard if passed via URL parameters
  try {
    const urlParams = new URLSearchParams(window.location.search);
    const addFoodId = urlParams.get("add_food");
    const addQty = parseInt(urlParams.get("qty") || "1", 10);
    if (addFoodId) {
      const targetInput = document.querySelector(`input[name="food_id"][value="${addFoodId}"]`);
      if (targetInput) {
        const parent = targetInput.closest(".card-3d");
        const qtyInp = parent ? parent.querySelector(".cart-qty-input") : null;
        if (qtyInp) {
          const maxStock = parseInt(qtyInp.getAttribute("max") || "99", 10);
          qtyInp.value = Math.min(maxStock, addQty);
          recalculateCart();
          setTimeout(() => {
            parent.scrollIntoView({ behavior: "smooth", block: "center" });
            parent.classList.add("border-primary", "shadow-lg");
            setTimeout(() => parent.classList.remove("shadow-lg"), 2500);
          }, 300);
        }
      }
    }
    const counterInUrl = urlParams.get("counter");
    if (counterInUrl && !addFoodId) {
      setTimeout(() => {
        const menuTarget = document.getElementById("order-form") || document.getElementById("food-cards-grid");
        if (menuTarget) {
          menuTarget.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      }, 350);
    }
  } catch (err) {
    // Ignore URL parameter reading errors
  }

  // -------------------------------------------------------------------------
  // Live 10-Minute AI Best Counter Recommendation Auto-Refresh Controller
  // -------------------------------------------------------------------------
  const aiRecBanner = document.querySelector("[data-ai-rec-banner]");
  if (aiRecBanner) {
    const countdownEl = aiRecBanner.querySelector("[data-ai-countdown]");
    const utilityEl = aiRecBanner.querySelector("[data-ai-utility]");
    const messageEl = aiRecBanner.querySelector("[data-ai-message]");
    const reasonEl = aiRecBanner.querySelector("[data-ai-reason]");
    const ctaEl = aiRecBanner.querySelector("[data-ai-cta]");
    const prefCounter = aiRecBanner.getAttribute("data-preferred-counter") || "";
    const ctaMode = aiRecBanner.getAttribute("data-cta-mode") || "";

    let remainingSec = parseInt(aiRecBanner.getAttribute("data-next-update-sec") || "600", 10);
    if (!Number.isFinite(remainingSec) || remainingSec <= 0) remainingSec = 600;
    let fetchingRec = false;

    function formatMmSs(totalSec) {
      const s = Math.max(0, Math.floor(totalSec));
      const m = Math.floor(s / 60);
      const r = s % 60;
      return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
    }

    function applyLiveRecommendation(data) {
      if (!data || !data.counter_name) return;
      const shortName = data.counter_name.split("–")[0].trim();

      if (utilityEl) {
        utilityEl.innerHTML = `<i class="bi bi-graph-up-arrow me-1"></i>${data.utility}/100 Utility Score`;
      }
      if (messageEl && data.display_message) {
        messageEl.textContent = data.display_message;
      }
      if (reasonEl && data.reason) {
        reasonEl.textContent = data.reason;
      }
      if (ctaEl) {
        if (ctaMode === "dashboard") {
          ctaEl.setAttribute("href", `/dashboard?counter=${data.counter_id}`);
          ctaEl.innerHTML = `<i class="bi bi-shop me-1"></i>Select ${shortName} Menu`;
        } else if (ctaMode === "login") {
          ctaEl.setAttribute("href", `/login?counter=${data.counter_id}`);
          ctaEl.innerHTML = `<i class="bi bi-box-arrow-in-right me-1"></i>Login to Select ${shortName}`;
        } else {
          ctaEl.setAttribute("data-counter-id", String(data.counter_id));
          ctaEl.innerHTML = `<i class="bi bi-arrow-down-circle me-1"></i>Order from ${shortName}`;
        }
      }

      if (Array.isArray(data.ranked)) {
        data.ranked.forEach((c) => {
          const card = document.querySelector(`[data-counter-card="${c.id}"]`);
          if (!card) return;
          card.classList.toggle("border-primary", Boolean(c.recommended));
          card.classList.toggle("shadow-sm", Boolean(c.recommended));

          const fastestBadge = card.querySelector("[data-counter-fastest]");
          if (fastestBadge) fastestBadge.classList.toggle("d-none", !c.is_fastest);

          const bestBadge = card.querySelector("[data-counter-best]");
          if (bestBadge) bestBadge.classList.toggle("d-none", !c.recommended);

          const qEl = card.querySelector("[data-counter-queue]");
          if (qEl) qEl.textContent = String(c.queue_length);

          const wEl = card.querySelector("[data-counter-wait]");
          if (wEl) wEl.textContent = `~${c.wait_minutes}m`;

          const stEl = card.querySelector("[data-counter-status]");
          if (stEl) {
            stEl.textContent = c.queue_status || "Short";
            stEl.className = `badge-queue-status badge-queue-${String(c.queue_status || "short").toLowerCase()}`;
          }

          const btn = card.querySelector("[data-counter-btn]");
          if (btn) {
            btn.classList.toggle("btn-brand", Boolean(c.recommended));
            btn.classList.toggle("btn-glass", !c.recommended);
          }

          const gauge = card.querySelector("[data-speed-gauge]");
          if (gauge) {
            gauge.setAttribute("data-target-score", String(c.speed_score));
            gauge.setAttribute("data-is-fastest", c.is_fastest ? "1" : "0");
            gauge.setAttribute("data-speed-label", c.speed_label || "");
            const cap = gauge.querySelector(".speed-gauge-caption");
            if (cap) {
              cap.innerHTML = c.is_fastest
                ? '<span class="text-success"><i class="bi bi-lightning-charge-fill"></i> Fastest</span>'
                : `${c.speed_label || ""} Speed`.trim();
            }
            animateGaugeWidget(gauge, 1100, 0);
          }
        });
      }

      const nextSec = parseInt(data.next_update_in_sec || "600", 10);
      remainingSec = Number.isFinite(nextSec) && nextSec > 0 ? nextSec : 600;
      if (countdownEl) countdownEl.textContent = formatMmSs(remainingSec);
    }

    function refreshAiRecommendation() {
      if (fetchingRec) return;
      fetchingRec = true;
      const qs = prefCounter ? `?preferred_counter_id=${encodeURIComponent(prefCounter)}` : "";
      fetch(`/api/recommend${qs}`, { cache: "no-store", credentials: "same-origin" })
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => {
          if (data) applyLiveRecommendation(data);
        })
        .catch(() => {
          remainingSec = 60;
        })
        .finally(() => {
          fetchingRec = false;
        });
    }

    if (countdownEl) countdownEl.textContent = formatMmSs(remainingSec);
    setInterval(() => {
      remainingSec -= 1;
      if (remainingSec <= 0) {
        if (countdownEl) countdownEl.textContent = "00:00";
        refreshAiRecommendation();
      } else if (countdownEl) {
        countdownEl.textContent = formatMmSs(remainingSec);
      }
    }, 1000);

    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) refreshAiRecommendation();
    });
  }
})();