/* ==========================================================================
   Smart Canteen AI — Three.js Interactive 3D Hero Scene
   Renders floating stylized 3D food tray, cloche dome, ceramic bowl,
   coffee cup & orbiting citrus/spice spheres with pointer parallax.
   Gracefully degrades if WebGL or Three.js CDN is unavailable.
   ========================================================================== */
(function () {
  const canvas = document.getElementById("hero-three-canvas");
  if (!canvas) return;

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
    let t = 0;
    function draw() {
      t += 0.025;
      const w = canvas.clientWidth || 480;
      const h = canvas.clientHeight || 360;
      const cx = w / 2, cy = h / 2 + 12;
      ctx.clearRect(0, 0, w, h);

      // Orbit ring
      ctx.save();
      ctx.translate(cx, cy + 8);
      ctx.strokeStyle = "rgba(16, 185, 129, 0.35)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.ellipse(0, 0, Math.min(185, w * 0.38), 64, -0.06, 0, Math.PI * 2);
      ctx.stroke();

      // Tray base (3D ellipse stack)
      const gradTray = ctx.createLinearGradient(-130, 0, 130, 0);
      gradTray.addColorStop(0, "#0b6142");
      gradTray.addColorStop(0.5, "#10b981");
      gradTray.addColorStop(1, "#047857");
      ctx.fillStyle = "#064e3b";
      ctx.beginPath(); ctx.ellipse(0, 34, 132, 42, 0, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = gradTray;
      ctx.beginPath(); ctx.ellipse(0, 24, 132, 42, 0, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = "#f59e0b"; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.ellipse(0, 24, 132, 42, 0, 0, Math.PI * 2); ctx.stroke();

      // Floating Golden Cloche Dome
      const dy = Math.sin(t * 1.4) * 8;
      ctx.fillStyle = "rgba(255,255,255,0.85)";
      ctx.beginPath(); ctx.ellipse(-10, 16, 68, 20, 0, 0, Math.PI * 2); ctx.fill();
      const domeGrad = ctx.createRadialGradient(-30, -35 + dy, 8, -10, -10 + dy, 74);
      domeGrad.addColorStop(0, "#fef08a");
      domeGrad.addColorStop(0.55, "#f59e0b");
      domeGrad.addColorStop(1, "#b45309");
      ctx.fillStyle = domeGrad;
      ctx.beginPath(); ctx.arc(-10, 12 + dy, 60, Math.PI, 0); ctx.closePath(); ctx.fill();
      ctx.fillStyle = "#0f5132";
      ctx.beginPath(); ctx.arc(-10, -52 + dy, 9, 0, Math.PI * 2); ctx.fill();

      // Stylized Coffee Cup & Steam
      ctx.fillStyle = "#fef3c7";
      ctx.beginPath(); ctx.roundRect(62, -26, 36, 46, 8); ctx.fill();
      ctx.strokeStyle = "#d97706"; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.arc(98, -4, 9, -Math.PI / 2, Math.PI / 2); ctx.stroke();
      for (let i = 0; i < 3; i++) {
        const sy = -38 - ((t * 22 + i * 16) % 44);
        ctx.fillStyle = `rgba(255,255,255,${0.55 - ((t * 22 + i * 16) % 44) / 88})`;
        ctx.beginPath(); ctx.arc(76 + Math.sin(t * 2 + i) * 5, sy, 6 + i * 1.5, 0, Math.PI * 2); ctx.fill();
      }

      // Orbiting AI utility nodes
      const colors = ["#10b981", "#f59e0b", "#38bdf8", "#fb7185", "#34d399"];
      for (let i = 0; i < 5; i++) {
        const a = t * 0.7 + (i * Math.PI * 2) / 5;
        const nx = Math.cos(a) * Math.min(185, w * 0.38);
        const ny = Math.sin(a) * 64;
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

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, canvas.clientWidth / Math.max(1, canvas.clientHeight), 0.1, 100);
  camera.position.set(0, 2.35, 6.4);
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
  const hemi = new THREE.HemisphereLight(0xf6fff9, 0x1b4332, 1.15);
  scene.add(hemi);

  const keyLight = new THREE.DirectionalLight(0xfff4dd, 1.35);
  keyLight.position.set(5, 7, 5);
  scene.add(keyLight);

  const rimLight = new THREE.PointLight(0x10b981, 1.5, 16);
  rimLight.position.set(-4, 2.5, -2);
  scene.add(rimLight);

  const warmLight = new THREE.PointLight(0xf59e0b, 1.1, 14);
  warmLight.position.set(4, 1.5, 3);
  scene.add(warmLight);

  // Root interactive group
  const root = new THREE.Group();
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

  // 2. Golden Serving Cloche Dome (floating gently above center plate)
  const plateMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.2, metalness: 0.1 });
  const plate = new THREE.Mesh(new THREE.CylinderGeometry(1.02, 0.88, 0.1, 40), plateMat);
  plate.position.set(-0.2, -0.42, 0.2);
  root.add(plate);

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

  // Steam orbs above cup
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

  // 5. Orbiting AI Utility Nodes (representing smart queue routing!)
  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(2.65, 0.022, 10, 96),
    new THREE.MeshStandardMaterial({
      color: 0x34d399,
      transparent: true,
      opacity: 0.55,
      emissive: 0x059669,
      emissiveIntensity: 0.4,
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
      emissiveIntensity: 0.2,
    });
    const m = new THREE.Mesh(geo, mat);
    m.userData = { angle: (i / 5) * Math.PI * 2, radius: 2.55, speed: 0.35 + i * 0.05, yOff: (i % 2 === 0 ? 0.45 : -0.05) };
    floatNodes.push(m);
    root.add(m);
  }

  // Pointer parallax
  let targetX = 0;
  let targetY = 0;
  canvas.addEventListener("pointermove", (e) => {
    const rect = canvas.getBoundingClientRect();
    targetX = ((e.clientX - rect.left) / rect.width - 0.5) * 0.65;
    targetY = ((e.clientY - rect.top) / rect.height - 0.5) * 0.35;
  });
  canvas.addEventListener("pointerleave", () => {
    targetX = 0;
    targetY = 0;
  });

  const clock = new THREE.Clock();
  function animate() {
    requestAnimationFrame(animate);
    const t = clock.getElapsedTime();

    root.rotation.y += (t * 0.18 + targetX - root.rotation.y) * 0.05;
    root.rotation.x += (targetY * 0.5 - root.rotation.x) * 0.05;
    root.position.y = Math.sin(t * 1.1) * 0.1;

    // Subtle hover float on cloche dome
    domeGroup.position.y = -0.1 + Math.sin(t * 1.7) * 0.16;
    domeGroup.rotation.z = Math.sin(t * 0.9) * 0.04;

    // Steam animation
    steamOrbs.forEach((s) => {
      const cycle = ((t * 0.65 + s.userData.phase) % 1.2);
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
