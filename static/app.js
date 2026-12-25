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

  function applyMenuFilter() {
    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
    let visibleCount = 0;
    menuItems.forEach((item) => {
      const cat = (item.getAttribute("data-category") || "").toLowerCase();
      const name = (item.getAttribute("data-name") || "").toLowerCase();
      const desc = (item.getAttribute("data-desc") || "").toLowerCase();
      const isFav = item.getAttribute("data-favorite") === "1";
      const isSpecial = item.getAttribute("data-special") === "1";

      let catOk = activeCategory === "all" || cat === activeCategory;
      if (activeCategory === "favorites") catOk = isFav;
      if (activeCategory === "specials") catOk = isSpecial;

      const textOk = !q || name.includes(q) || desc.includes(q) || cat.includes(q);
      const show = catOk && textOk;
      item.classList.toggle("d-none", !show);
      if (show) visibleCount++;
    });
    const emptyEl = document.getElementById("menu-empty-state");
    if (emptyEl) emptyEl.classList.toggle("d-none", visibleCount > 0);
  }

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
  const checkoutTotalEl = document.getElementById("checkout-subtotal");

  function recalculateCart() {
    let totalItems = 0;
    let totalPrice = 0;
    document.querySelectorAll(".cart-qty-input").forEach((inp) => {
      const q = Math.max(0, parseInt(inp.value || "0", 10) || 0);
      const price = parseFloat(inp.getAttribute("data-price") || "0");
      totalItems += q;
      totalPrice += q * price;
    });
    if (cartCountEl) cartCountEl.textContent = `${totalItems} item${totalItems === 1 ? "" : "s"}`;
    if (cartTotalEl) cartTotalEl.textContent = `₹${totalPrice.toFixed(2)}`;
    if (checkoutTotalEl) checkoutTotalEl.textContent = `₹${totalPrice.toFixed(2)}`;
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
      const timeoutId = setTimeout(() => controller.abort(), 15000);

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
          ? "The chatbot did not respond within 15 seconds. Check the Flask CMD window for the [CHAT] error, then test /chat/ping."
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

  // 11. Mark In-App Notifications Read
  const markReadBtn = document.getElementById("mark-notifications-read");
  if (markReadBtn) {
    markReadBtn.addEventListener("click", async () => {
      try {
        await fetch("/notifications/read", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": getCsrfToken(),
          },
        });
        document.querySelectorAll(".notif-unread-badge").forEach((b) => b.remove());
        document.querySelectorAll(".notif-item-unread").forEach((i) => i.classList.remove("notif-item-unread", "fw-semibold"));
      } catch (e) {}
    });
  }
})();