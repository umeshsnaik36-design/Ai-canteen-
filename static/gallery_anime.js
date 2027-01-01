/* ==========================================================================
   Smart Canteen AI — Anime Kitchen Gallery Filter & Lightbox Controller
   ========================================================================== */

(function () {
  // 1. Counter A / B / C Filter Buttons on Home Anime Gallery
  const filterBtns = document.querySelectorAll("[data-gal-filter]");
  const galleryCards = document.querySelectorAll("[data-gal-counter]");
  if (filterBtns.length && galleryCards.length) {
    filterBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const val = btn.getAttribute("data-gal-filter") || "all";
        filterBtns.forEach((b) => b.classList.toggle("active", b === btn));
        galleryCards.forEach((card) => {
          const cid = card.getAttribute("data-gal-counter") || "";
          card.classList.toggle("d-none", val !== "all" && cid !== val);
        });
      });
    });
  }

  // 2. Storyboard Lightbox Modal (Home & Admin)
  const previewCards = document.querySelectorAll("[data-sb-preview]");
  const modalEl = document.getElementById("animeLightboxModal");
  if (!previewCards.length || !modalEl) return;

  const imgEl = document.getElementById("animeLightboxImg");
  const titleEl = document.getElementById("animeLightboxTitle");
  const subEl = document.getElementById("animeLightboxSub");

  previewCards.forEach((card) => {
    card.addEventListener("click", () => {
      const src = card.getAttribute("data-sb-preview") || "";
      const title = card.getAttribute("data-sb-title") || "";
      const sub = card.getAttribute("data-sb-sub") || "";
      if (imgEl) imgEl.src = src;
      if (imgEl) imgEl.alt = title;
      if (titleEl) titleEl.textContent = title;
      if (subEl) subEl.textContent = sub;
      if (typeof bootstrap !== "undefined" && bootstrap.Modal) {
        bootstrap.Modal.getOrCreateInstance(modalEl).show();
      }
    });
  });
})();
