// Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
/* Home hero backdrop: warm particle constellation + floating wireframe film frames.
   Three.js r128 (local vendor). No-ops gracefully without THREE / WebGL or with reduced motion. */
(function () {
  'use strict';
  var canvas = document.getElementById('hero-canvas');
  if (!canvas) return;
  if (!window.THREE) { canvas.style.display = 'none'; return; }
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    canvas.style.display = 'none';
    return;
  }

  var THREE = window.THREE;
  var renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas: canvas, alpha: true, antialias: true, powerPreference: 'low-power' });
  } catch (err) {
    canvas.style.display = 'none';
    return;
  }
  if (!renderer || !renderer.getContext()) { canvas.style.display = 'none'; return; }

  var DPR_CAP = 1.75;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, DPR_CAP));
  renderer.setClearColor(0x000000, 0);

  var scene = new THREE.Scene();
  scene.fog = new THREE.FogExp2(0x0a0910, 0.038);
  var camera = new THREE.PerspectiveCamera(52, 1, 0.1, 60);
  camera.position.set(0, 0, 13);

  var root = new THREE.Group();
  scene.add(root);

  /* ----- particle constellation ----- */
  var COUNT = 72;
  var SPREAD = { x: 17, y: 9.5, z: 8 };
  var palette = [new THREE.Color(0xffb454), new THREE.Color(0xffb454), new THREE.Color(0xff5f7e), new THREE.Color(0x9c8cff), new THREE.Color(0x7be8c8)];
  var seeds = [];
  var pPos = new Float32Array(COUNT * 3);
  var pCol = new Float32Array(COUNT * 3);
  var rnd = (function () {
    var s = 20261225;
    return function () { s = (s * 1664525 + 1013904223) % 4294967296; return s / 4294967296; };
  })();

  for (var i = 0; i < COUNT; i++) {
    var bx = (rnd() - 0.5) * SPREAD.x * 2;
    var by = (rnd() - 0.5) * SPREAD.y * 2;
    var bz = (rnd() - 0.5) * SPREAD.z;
    var col = palette[Math.floor(rnd() * palette.length)];
    seeds.push({
      bx: bx, by: by, bz: bz,
      ax: 0.25 + rnd() * 0.65,
      ay: 0.2 + rnd() * 0.5,
      az: 0.3 + rnd() * 0.9,
      ph: rnd() * Math.PI * 2
    });
    pPos[i * 3] = bx; pPos[i * 3 + 1] = by; pPos[i * 3 + 2] = bz;
    pCol[i * 3] = col.r; pCol[i * 3 + 1] = col.g; pCol[i * 3 + 2] = col.b;
  }
  var pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
  pGeo.setAttribute('color', new THREE.BufferAttribute(pCol, 3));
  var pMat = new THREE.PointsMaterial({
    size: 0.13, vertexColors: true, transparent: true, opacity: 0.85,
    blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true
  });
  var points = new THREE.Points(pGeo, pMat);
  root.add(points);

  // near pairs -> constellation lines
  var pairs = [];
  var LINK_DIST = 3.3;
  for (var a = 0; a < COUNT; a++) {
    for (var b = a + 1; b < COUNT; b++) {
      var dx = seeds[a].bx - seeds[b].bx, dy = seeds[a].by - seeds[b].by, dz = seeds[a].bz - seeds[b].bz;
      if (dx * dx + dy * dy + dz * dz < LINK_DIST * LINK_DIST) pairs.push([a, b]);
    }
  }
  var linePos = new Float32Array(pairs.length * 6);
  var lineGeo = new THREE.BufferGeometry();
  lineGeo.setAttribute('position', new THREE.BufferAttribute(linePos, 3));
  var lineMat = new THREE.LineBasicMaterial({
    color: 0xffb454, transparent: true, opacity: 0.16,
    blending: THREE.AdditiveBlending, depthWrite: false
  });
  var lines = new THREE.LineSegments(lineGeo, lineMat);
  root.add(lines);

  /* ----- floating wireframe film frames ----- */
  function makeFrame(w, h, color, opacity) {
    var g = new THREE.Group();
    var outer = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.PlaneGeometry(w, h)),
      new THREE.LineBasicMaterial({ color: color, transparent: true, opacity: opacity, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    var inner = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.PlaneGeometry(w * 0.62, h * 0.62)),
      new THREE.LineBasicMaterial({ color: color, transparent: true, opacity: opacity * 0.55, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    g.add(outer); g.add(inner);
    // sprocket ticks along the top and bottom edges
    var sprockets = [];
    var n = 5, sw = w / (n * 2);
    for (var s = 0; s < n; s++) {
      var x0 = -w / 2 + sw * (s * 2 + 0.5);
      [h / 2 - 0.16, -h / 2 + 0.01].forEach(function (yy) {
        sprockets.push(x0, yy, 0, x0 + sw, yy, 0, x0, yy + 0.15, 0, x0 + sw, yy + 0.15, 0);
      });
    }
    var sg = new THREE.BufferGeometry();
    sg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(sprockets), 3));
    g.add(new THREE.LineSegments(sg, new THREE.LineBasicMaterial({ color: color, transparent: true, opacity: opacity * 0.8, depthWrite: false })));
    return g;
  }

  var frames = [
    { g: makeFrame(4.4, 3.1, 0xffb454, 0.26), pos: [5.0, 1.9, -2.6], rot: [0.16, -0.5, 0.08], spin: [0.02, 0.055, 0.01], amp: 0.25, ph: 0.2 },
    { g: makeFrame(3.4, 2.4, 0xff5f7e, 0.22), pos: [6.2, -2.2, -4.0], rot: [-0.22, -0.72, -0.1], spin: [-0.015, -0.04, 0.012], amp: 0.3, ph: 1.7 },
    { g: makeFrame(2.8, 2.0, 0x9c8cff, 0.2), pos: [-5.6, 2.6, -4.4], rot: [0.3, 0.55, 0.06], spin: [0.018, 0.045, -0.012], amp: 0.22, ph: 3.1 },
    { g: makeFrame(2.3, 1.65, 0x7be8c8, 0.16), pos: [-6.4, -2.8, -3.2], rot: [-0.18, 0.66, 0.12], spin: [-0.012, -0.05, 0.01], amp: 0.26, ph: 4.4 }
  ];
  frames.forEach(function (f) {
    f.g.position.set(f.pos[0], f.pos[1], f.pos[2]);
    f.g.rotation.set(f.rot[0], f.rot[1], f.rot[2]);
    root.add(f.g);
  });

  /* ----- sizing ----- */
  function resize() {
    var w = canvas.clientWidth || canvas.parentElement.clientWidth || window.innerWidth;
    var h = canvas.clientHeight || canvas.parentElement.clientHeight || window.innerHeight;
    if (!w || !h) return;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, DPR_CAP));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  resize();
  window.addEventListener('resize', resize, { passive: true });

  /* ----- pointer parallax ----- */
  var pointer = { x: 0, y: 0, tx: 0, ty: 0, fine: false };
  try { pointer.fine = window.matchMedia('(hover: hover) and (pointer: fine)').matches; } catch (err) {}
  if (pointer.fine) {
    window.addEventListener('pointermove', function (e) {
      pointer.tx = (e.clientX / window.innerWidth) * 2 - 1;
      pointer.ty = (e.clientY / window.innerHeight) * 2 - 1;
    }, { passive: true });
    document.addEventListener('pointerleave', function () { pointer.tx = 0; pointer.ty = 0; });
  }

  /* ----- loop with pause on hidden / offscreen ----- */
  var running = false;
  var rafId = 0;
  var clock = new THREE.Clock();
  var elapsed = 0;
  var visible = true;

  function update() {
    var dt = Math.min(clock.getDelta(), 0.05);
    elapsed += dt;
    var e = elapsed;

    for (var i = 0; i < COUNT; i++) {
      var s = seeds[i];
      var i3 = i * 3;
      pPos[i3] = s.bx + Math.sin(e * s.ax + s.ph) * 0.55;
      pPos[i3 + 1] = s.by + Math.cos(e * s.ay + s.ph * 1.3) * 0.45;
      pPos[i3 + 2] = s.bz + Math.sin(e * s.az + s.ph * 0.7) * 0.5;
    }
    pGeo.attributes.position.needsUpdate = true;

    for (var p = 0; p < pairs.length; p++) {
      var ia = pairs[p][0] * 3, ib = pairs[p][1] * 3, o = p * 6;
      linePos[o] = pPos[ia]; linePos[o + 1] = pPos[ia + 1]; linePos[o + 2] = pPos[ia + 2];
      linePos[o + 3] = pPos[ib]; linePos[o + 4] = pPos[ib + 1]; linePos[o + 5] = pPos[ib + 2];
    }
    lineGeo.attributes.position.needsUpdate = true;

    for (var f = 0; f < frames.length; f++) {
      var fr = frames[f];
      fr.g.rotation.x = fr.rot[0] + Math.sin(e * 0.31 + fr.ph) * 0.08;
      fr.g.rotation.y = fr.rot[1] + Math.sin(e * 0.23 + fr.ph) * 0.14;
      fr.g.rotation.z = fr.rot[2] + e * fr.spin[2] * 3.2;
      fr.g.position.y = fr.pos[1] + Math.sin(e * 0.42 + fr.ph) * fr.amp;
    }

    root.rotation.y = Math.sin(e * 0.07) * 0.06;

    pointer.x += (pointer.tx - pointer.x) * 0.045;
    pointer.y += (pointer.ty - pointer.y) * 0.045;
    camera.position.x = pointer.x * 0.9;
    camera.position.y = -pointer.y * 0.55;
    camera.lookAt(0, 0, 0);

    renderer.render(scene, camera);
  }

  function frame() {
    if (!running) return;
    update();
    rafId = window.requestAnimationFrame(frame);
  }
  function start() {
    if (running) return;
    running = true;
    clock.getDelta(); // drop accumulated pause time
    rafId = window.requestAnimationFrame(frame);
  }
  function stop() {
    running = false;
    if (rafId) window.cancelAnimationFrame(rafId);
    rafId = 0;
  }

  document.addEventListener('visibilitychange', function () {
    if (document.hidden) stop();
    else if (visible) start();
  });
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      visible = entries[0].isIntersecting;
      if (visible && !document.hidden) start();
      else stop();
    }, { threshold: 0.01 });
    io.observe(canvas);
  }

  // draw one frame immediately so the hero never looks empty before rAF starts
  update();
  if (!document.hidden) start();
})();
