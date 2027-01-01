/* ==========================================================================
   Smart Canteen AI — Three.js Interactive 3D Hero Scene
   Full 360° finger-touch & mouse-drag orbit rotation with inertia,
   pinch-to-zoom, double-tap reset, floating golden cloche lid reaction,
   and graceful 2D touch-rotatable fallback if WebGL is unavailable.
   ========================================================================== */
(function () {
  const canvas = document.getElementById("hero-three-canvas");
  if (!canvas) return;

  const dragHint = document.getElementById("heroRotateHint");
  canvas.style.touchAction = "none";
  canvas.style.cursor = "grab";
  canvas.style.userSelect = "none";
  canvas.style.webkitUserSelect = "none";

  function markHintUsed() {
    if (dragHint && !dragHint.classList.contains("hint-used")) {
      dragHint.classList.add("hint-used");
    }
  }

  function runFallback2D() {
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    function resize2d() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = (canvas.clientWidth || 480) * dpr;
      canvas.height = (canvas.clientHeight || 360) * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    resize2d();
    window.addEventListener("resize", resize2d);

    let spinAngle = 0;
    let tilt = 0;
    let velSpin = 0;
    let dragging = false;
    let lastX = 0;
    let lastY = 0;

    canvas.addEventListener("pointerdown", (e) => {
      dragging = true;
      lastX = e.clientX;
      lastY = e.clientY;
      velSpin = 0;
      canvas.style.cursor = "grabbing";
      markHintUsed();
      try { canvas.setPointerCapture(e.pointerId); } catch (err) {}
    });
    canvas.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      const dx = e.clientX - lastX;
      const dy = e.clientY - lastY;
      lastX = e.clientX;
      lastY = e.clientY;
      spinAngle += dx * 0.015;
      velSpin = dx * 0.012;
      tilt = Math.max(-0.4, Math.min(0.4, tilt + dy * 0.004));
    });
    const endDrag = () => { dragging = false; canvas.style.cursor = "grab"; };
    canvas.addEventListener("pointerup", endDrag);
    canvas.addEventListener("pointercancel", endDrag);

    let t = 0;
    function draw() {
      t += 0.025;
      if (!dragging) {
        spinAngle += velSpin + 0.006;
        velSpin *= 0.93;
      }
      const w = canvas.clientWidth || 480;
      const h = canvas.clientHeight || 360;
      const cx = w / 2, cy = h / 2 + 12;
      ctx.clearRect(0, 0, w, h);

      ctx.save();
      ctx.translate(cx, cy + 8);
      const squash = 1 + tilt * 0.45;

      // Orbit ring
      ctx.strokeStyle = "rgba(16, 185, 129, 0.35)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.ellipse(0, 0, Math.min(185, w * 0.38), 64 * squash, -0.06, 0, Math.PI * 2);
      ctx.stroke();

      // Tray base
      const gradTray = ctx.createLinearGradient(-130, 0, 130, 0);
      gradTray.addColorStop(0, "#0b6142");
      gradTray.addColorStop(0.5, "#10b981");
      gradTray.addColorStop(1, "#047857");
      ctx.fillStyle = "#064e3b";
      ctx.beginPath(); ctx.ellipse(0, 34, 132, 42 * squash, 0, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = gradTray;
      ctx.beginPath(); ctx.ellipse(0, 24, 132, 42 * squash, 0, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = "#f59e0b"; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.ellipse(0, 24, 132, 42 * squash, 0, 0, Math.PI * 2); ctx.stroke();

      // Cloche Dome (moves slightly around tray when spun)
      const dy = Math.sin(t * 1.4) * 8;
      const domeX = Math.sin(spinAngle) * 20;
      ctx.fillStyle = "rgba(255,255,255,0.85)";
      ctx.beginPath(); ctx.ellipse(domeX, 16, 68, 20 * squash, 0, 0, Math.PI * 2); ctx.fill();
      const domeGrad = ctx.createRadialGradient(domeX - 20, -35 + dy, 8, domeX, -10 + dy, 74);
      domeGrad.addColorStop(0, "#fef08a");
      domeGrad.addColorStop(0.55, "#f59e0b");
      domeGrad.addColorStop(1, "#b45309");
      ctx.fillStyle = domeGrad;
      ctx.beginPath(); ctx.arc(domeX, 12 + dy, 60, Math.PI, 0); ctx.closePath(); ctx.fill();
      ctx.fillStyle = "#0f5132";
      ctx.beginPath(); ctx.arc(domeX, -52 + dy, 9, 0, Math.PI * 2); ctx.fill();

      // Coffee Cup rotating around tray
      const cupX = Math.cos(spinAngle + 0.3) * 82;
      const cupY = Math.sin(spinAngle + 0.3) * 14 - 22;
      ctx.fillStyle = "#fef3c7";
      ctx.beginPath(); ctx.roundRect(cupX - 18, cupY, 36, 46, 8); ctx.fill();
      ctx.strokeStyle = "#d97706"; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.arc(cupX + 18, cupY + 22, 9, -Math.PI / 2, Math.PI / 2); ctx.stroke();

      // Orbiting AI utility nodes
      const colors = ["#10b981", "#f59e0b", "#38bdf8", "#fb7185", "#34d399"];
      for (let i = 0; i < 5; i++) {
        const a = spinAngle + (i * Math.PI * 2) / 5;
        const nx = Math.cos(a) * Math.min(185, w * 0.38);
        const ny = Math.sin(a) * 64 * squash;
        ctx.fillStyle = colors[i];
        ctx.beginPath(); ctx.arc(nx, ny, 8, 0, Math.PI * 2); ctx.fill();
      }
      ctx.restore();
      requestAnimationFrame(draw);
    }
    draw();
  }

  if (typeof THREE === "undefined") {
    runFallback2D();
    return;
  }

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  } catch (e) {
    runFallback2D();
    return;
  }

  const DEFAULT_CAM_Z = 6.4;
  const MIN_CAM_Z = 4.6;
  const MAX_CAM_Z = 8.4;
  const DEFAULT_ROT_X = 0.08;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, canvas.clientWidth / Math.max(1, canvas.clientHeight), 0.1, 100);
  camera.position.set(0, 2.35, DEFAULT_CAM_Z);
  camera.lookAt(0, 0.2, 0);

  function resize() {
    const w = canvas.clientWidth || 480;
    const h = canvas.clientHeight || 360;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h, false);
    camera.aspect = w / Math.max(1, h);
    camera.updateProjectionMatrix();
  }
  resize();
  window.addEventListener("resize", resize);

  // Soft studio lighting
  const hemi = new THREE.HemisphereLight(0xf6fff9, 0x1b4332, 1.18);
  scene.add(hemi);

  const keyLight = new THREE.DirectionalLight(0xfff4dd, 1.38);
  keyLight.position.set(5, 7, 5);
  scene.add(keyLight);

  const rimLight = new THREE.PointLight(0x10b981, 1.6, 16);
  rimLight.position.set(-4, 2.5, -2);
  scene.add(rimLight);

  const warmLight = new THREE.PointLight(0xf59e0b, 1.2, 14);
  warmLight.position.set(4, 1.5, 3);
  scene.add(warmLight);

  // Root interactive group (rotates full 360° with finger/mouse!)
  const root = new THREE.Group();
  root.rotation.x = DEFAULT_ROT_X;
  scene.add(root);

  // 1. Sleek Serving Tray Base
  const trayGeo = new THREE.CylinderGeometry(2.25, 2.05, 0.16, 48);
  const trayMat = new THREE.MeshStandardMaterial({
    color: 0x0f7a53,
    roughness: 0.28,
    metalness: 0.45,
  });
  const tray = new THREE.Mesh(trayGeo, trayMat);
  tray.position.y = -0.55;
  root.add(tray);

  const trayRim = new THREE.Mesh(
    new THREE.TorusGeometry(2.22, 0.06, 16, 64),
    new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.25, metalness: 0.85 })
  );
  trayRim.rotation.x = Math.PI / 2;
  trayRim.position.y = -0.46;
  root.add(trayRim);

  // 2. Golden Serving Cloche Dome
  const plateMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.2, metalness: 0.1 });
  const plate = new THREE.Mesh(new THREE.CylinderGeometry(1.02, 0.88, 0.1, 40), plateMat);
  plate.position.set(-0.2, -0.42, 0.2);
  root.add(plate);

  // Delicious glowing meal base peeking underneath when dome lifts!
  const mealCore = new THREE.Mesh(
    new THREE.CylinderGeometry(0.68, 0.72, 0.24, 32),
    new THREE.MeshStandardMaterial({ color: 0xd97706, roughness: 0.65, emissive: 0x92400e, emissiveIntensity: 0.15 })
  );
  mealCore.position.set(-0.2, -0.26, 0.2);
  root.add(mealCore);

  const domeGroup = new THREE.Group();
  const dome = new THREE.Mesh(
    new THREE.SphereGeometry(0.88, 36, 20, 0, Math.PI * 2, 0, Math.PI / 2),
    new THREE.MeshStandardMaterial({ color: 0xfbbf24, roughness: 0.18, metalness: 0.78 })
  );
  const knob = new THREE.Mesh(
    new THREE.SphereGeometry(0.13, 20, 20),
    new THREE.MeshStandardMaterial({ color: 0x0f5132, roughness: 0.25, metalness: 0.6 })
  );
  knob.position.y = 0.92;
  domeGroup.add(dome, knob);
  domeGroup.position.set(-0.2, -0.18, 0.2);
  root.add(domeGroup);

  // 3. Filter Coffee / Masala Chai Cup with Floating Steam Orbs
  const cupGroup = new THREE.Group();
  const cupBody = new THREE.Mesh(
    new THREE.CylinderGeometry(0.36, 0.28, 0.78, 28),
    new THREE.MeshStandardMaterial({ color: 0xfef3c7, roughness: 0.35, metalness: 0.15 })
  );
  const cupHandle = new THREE.Mesh(
    new THREE.TorusGeometry(0.19, 0.045, 12, 24, Math.PI * 1.15),
    new THREE.MeshStandardMaterial({ color: 0xd97706, roughness: 0.3, metalness: 0.5 })
  );
  cupHandle.rotation.z = -Math.PI / 2;
  cupHandle.position.set(0.34, 0.02, 0);
  const coffeeTop = new THREE.Mesh(
    new THREE.CylinderGeometry(0.32, 0.32, 0.04, 24),
    new THREE.MeshStandardMaterial({ color: 0x5c3317, roughness: 0.25 })
  );
  coffeeTop.position.y = 0.38;
  cupGroup.add(cupBody, cupHandle, coffeeTop);
  cupGroup.position.set(1.22, -0.05, -0.35);
  root.add(cupGroup);

  const steamOrbs = [];
  const steamMat = new THREE.MeshStandardMaterial({
    color: 0xffffff,
    transparent: true,
    opacity: 0.45,
    roughness: 0.8,
  });
  for (let i = 0; i < 4; i++) {
    const s = new THREE.Mesh(new THREE.SphereGeometry(0.08 + i * 0.025, 16, 16), steamMat);
    s.userData = { baseY: 0.55 + i * 0.28, phase: i * 1.35 };
    s.position.set(1.22 + (i % 2 === 0 ? -0.06 : 0.07), s.userData.baseY, -0.35);
    steamOrbs.push(s);
    root.add(s);
  }

  // 4. Stylized Food Bowl (Emerald & Saffron accent)
  const bowlGroup = new THREE.Group();
  const bowlOuter = new THREE.Mesh(
    new THREE.SphereGeometry(0.55, 28, 16, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2),
    new THREE.MeshStandardMaterial({ color: 0x10b981, roughness: 0.32, metalness: 0.2 })
  );
  const riceMound = new THREE.Mesh(
    new THREE.SphereGeometry(0.5, 24, 14, 0, Math.PI * 2, 0, Math.PI / 2),
    new THREE.MeshStandardMaterial({ color: 0xfde68a, roughness: 0.72 })
  );
  bowlOuter.position.y = 0.12;
  riceMound.scale.y = 0.48;
  riceMound.position.y = 0.1;
  bowlGroup.add(bowlOuter, riceMound);
  bowlGroup.position.set(-1.12, -0.22, -0.58);
  root.add(bowlGroup);

  // 5. Orbiting AI Utility Nodes
  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(2.65, 0.024, 10, 96),
    new THREE.MeshStandardMaterial({
      color: 0x34d399,
      transparent: true,
      opacity: 0.62,
      emissive: 0x059669,
      emissiveIntensity: 0.45,
    })
  );
  ring.rotation.x = Math.PI / 2.25;
  ring.position.y = 0.15;
  root.add(ring);

  const floatNodes = [];
  const nodePalette = [0x10b981, 0xf59e0b, 0x38bdf8, 0xfb7185, 0x34d399];
  for (let i = 0; i < 5; i++) {
    const geo = i % 2 === 0 ? new THREE.OctahedronGeometry(0.18, 0) : new THREE.TorusKnotGeometry(0.11, 0.04, 40, 8);
    const mat = new THREE.MeshStandardMaterial({
      color: nodePalette[i],
      roughness: 0.25,
      metalness: 0.45,
      emissive: nodePalette[i],
      emissiveIntensity: 0.22,
    });
    const m = new THREE.Mesh(geo, mat);
    m.userData = { angle: (i / 5) * Math.PI * 2, radius: 2.55, speed: 0.35 + i * 0.05, yOff: (i % 2 === 0 ? 0.45 : -0.05) };
    floatNodes.push(m);
    root.add(m);
  }

  // Full 360° Touch Finger-Drag + Mouse-Drag + Pinch-to-Zoom + Inertia!
  const activePointers = new Map();
  let isDragging = false;
  let lastPointerX = 0;
  let lastPointerY = 0;
  let lastPinchDist = 0;
  let rotY = 0.2;
  let rotX = DEFAULT_ROT_X;
  let velY = 0;
  let velX = 0;
  let targetCamZ = DEFAULT_CAM_Z;
  let lastInteractionMs = 0;
  let lastTapMs = 0;

  function clamp(v, min, max) {
    return Math.max(min, Math.min(max, v));
  }

  function getPinchDistance() {
    const pts = Array.from(activePointers.values());
    if (pts.length < 2) return 0;
    const dx = pts[0].x - pts[1].x;
    const dy = pts[0].y - pts[1].y;
    return Math.hypot(dx, dy);
  }

  canvas.addEventListener("pointerdown", (e) => {
    activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    try { canvas.setPointerCapture(e.pointerId); } catch (err) {}
    markHintUsed();
    lastInteractionMs = performance.now();

    if (activePointers.size === 1) {
      // Double-tap / double-click resets view angle smoothly
      const now = performance.now();
      if (now - lastTapMs < 290) {
        rotX = DEFAULT_ROT_X;
        targetCamZ = DEFAULT_CAM_Z;
        velX = 0;
        velY = 0.03;
      }
      lastTapMs = now;

      isDragging = true;
      lastPointerX = e.clientX;
      lastPointerY = e.clientY;
      velX = 0;
      velY = 0;
      canvas.style.cursor = "grabbing";
    } else if (activePointers.size === 2) {
      isDragging = false;
      lastPinchDist = getPinchDistance();
    }
  });

  canvas.addEventListener("pointermove", (e) => {
    if (!activePointers.has(e.pointerId)) return;
    activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    lastInteractionMs = performance.now();

    if (activePointers.size === 2) {
      const dist = getPinchDistance();
      if (lastPinchDist > 0 && dist > 0) {
        const delta = lastPinchDist - dist;
        targetCamZ = clamp(targetCamZ + delta * 0.014, MIN_CAM_Z, MAX_CAM_Z);
      }
      lastPinchDist = dist;
      return;
    }

    if (isDragging && activePointers.size === 1) {
      const dx = e.clientX - lastPointerX;
      const dy = e.clientY - lastPointerY;
      lastPointerX = e.clientX;
      lastPointerY = e.clientY;

      const dRotY = dx * 0.0115;
      const dRotX = dy * 0.0075;
      rotY += dRotY;
      rotX = clamp(rotX + dRotX, -0.45, 0.72);
      velY = dRotY;
      velX = dRotX;
    }
  });

  function onPointerRelease(e) {
    activePointers.delete(e.pointerId);
    if (activePointers.size === 1) {
      const rem = Array.from(activePointers.values())[0];
      lastPointerX = rem.x;
      lastPointerY = rem.y;
      isDragging = true;
      lastPinchDist = 0;
    } else if (activePointers.size === 0) {
      isDragging = false;
      lastPinchDist = 0;
      lastInteractionMs = performance.now();
      canvas.style.cursor = "grab";
    }
  }

  canvas.addEventListener("pointerup", onPointerRelease);
  canvas.addEventListener("pointercancel", onPointerRelease);
  canvas.addEventListener("pointerleave", onPointerRelease);

  const clock = new THREE.Clock();
  function animate() {
    requestAnimationFrame(animate);
    const t = clock.getElapsedTime();
    const now = performance.now();

    if (!isDragging && activePointers.size === 0) {
      // Smooth inertia decay after finger release
      rotY += velY;
      rotX = clamp(rotX + velX, -0.45, 0.72);
      velY *= 0.935;
      velX *= 0.92;

      // Gently resume graceful slow rotation after 1.1s idle
      if (now - lastInteractionMs > 1100) {
        rotY += 0.0038;
        rotX += (DEFAULT_ROT_X - rotX) * 0.012;
      }
    }

    root.rotation.y += (rotY - root.rotation.y) * 0.22;
    root.rotation.x += (rotX - root.rotation.x) * 0.22;
    root.position.y = Math.sin(t * 1.1) * 0.1;

    camera.position.z += (targetCamZ - camera.position.z) * 0.12;
    camera.lookAt(0, 0.2, 0);

    // Fun tactile reaction: cloche dome lifts higher when you spin faster!
    const spinBoost = Math.min(0.42, Math.abs(velY) * 6.5);
    domeGroup.position.y = -0.1 + Math.sin(t * 1.7) * 0.16 + spinBoost;
    domeGroup.rotation.z = Math.sin(t * 0.9) * 0.04;

    // Steam animation
    steamOrbs.forEach((s) => {
      const cycle = (t * 0.65 + s.userData.phase) % 1.2;
      s.position.y = 0.52 + cycle * 0.85;
      s.scale.setScalar(0.65 + cycle * 0.55);
    });

    // Orbit nodes
    floatNodes.forEach((n) => {
      const a = n.userData.angle + t * n.userData.speed;
      n.position.set(
        Math.cos(a) * n.userData.radius,
        n.userData.yOff + Math.sin(t * 1.6 + n.userData.angle) * 0.25,
        Math.sin(a) * n.userData.radius * 0.65
      );
      n.rotation.x = t * 0.7;
      n.rotation.y = t * 0.9;
    });

    renderer.render(scene, camera);
  }
  animate();
})();
