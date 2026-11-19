/**
 * ThinkingOrbs — Pixel-Art Edition (Inspired by Jakubantalik/thinking-orbs)
 * Palette: Obsidian Black (#09080E) + Electric Amethyst Purple (#8B5CF6 / #C084FC) + Biscayne Mint-Teal (#2DD4BF / #14B8A6)
 *
 * Renders 3D spherical thought-orbs snapped to an integer pixel grid with retro pixel dithering,
 * crisp square pixel blocks, and 7 semantic agent states:
 *   breathing | listening | searching | working | solving | composing | shaping
 */
(function (global) {
  "use strict";

  const PRESETS = {
    hero:   { size: 72, pixelSize: 4, dots: 96, radiusScale: 0.40, ring: true },
    avatar: { size: 40, pixelSize: 3, dots: 52, radiusScale: 0.39, ring: true },
    inline: { size: 28, pixelSize: 2, dots: 36, radiusScale: 0.38, ring: false },
  };

  const STATE_META = {
    breathing: { label: "IDLE · READY",       primary: [168, 85, 247],  secondary: [45, 212, 191],  highlight: [233, 213, 255], speed: 0.9 },
    listening: { label: "LISTENING...",       primary: [192, 132, 252], secondary: [45, 212, 191],  highlight: [240, 253, 250], speed: 1.8 },
    searching: { label: "SEARCHING LAWS...",  primary: [139, 92, 246],  secondary: [45, 212, 191],  highlight: [94, 234, 212],  speed: 2.3 },
    working:   { label: "AUDITING GATES...",  primary: [168, 85, 247],  secondary: [251, 191, 36],  highlight: [254, 243, 199], speed: 2.4 },
    solving:   { label: "SOLVING MATH...",    primary: [45, 212, 191],  secondary: [168, 85, 247],  highlight: [204, 251, 241], speed: 2.3 },
    composing: { label: "WRITING REPLY...",   primary: [180, 155, 248], secondary: [45, 212, 191],  highlight: [243, 232, 255], speed: 1.9 },
    shaping:   { label: "SHAPING DATA...",    primary: [45, 212, 191],  secondary: [251, 191, 36],  highlight: [253, 230, 138], speed: 1.7 },
  };

  function buildLattice(preset) {
    const points = [];
    const n = preset.dots;
    const golden = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < n; i++) {
      const y = 1 - (i / Math.max(1, n - 1)) * 2;
      const r = Math.sqrt(Math.max(0, 1 - y * y));
      const theta = golden * i;
      points.push({
        index: i,
        ux: Math.cos(theta) * r,
        uy: y,
        uz: Math.sin(theta) * r,
        lat: Math.asin(y),
        lon: ((theta % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2),
        band: i % 3,
        seed: (i * 0.61803398875) % 1,
      });
    }
    return points;
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function lerpColor(c1, c2, t) {
    const k = Math.max(0, Math.min(1, t));
    return [
      Math.round(lerp(c1[0], c2[0], k)),
      Math.round(lerp(c1[1], c2[1], k)),
      Math.round(lerp(c1[2], c2[2], k)),
    ];
  }

  function snapPixel(v, px) {
    return Math.floor(v / px) * px;
  }

  class ThinkingOrb {
    constructor(mountEl, options = {}) {
      if (!mountEl) throw new Error("ThinkingOrb requires a mount element");
      this.mountEl = mountEl;
      const presetName = options.preset || "hero";
      this.preset = Object.assign({}, PRESETS[presetName] || PRESETS.hero, options);
      this.state = options.state in STATE_META ? options.state : "breathing";
      this.points = buildLattice(this.preset);
      this.time = 0;
      this.lastFrame = performance.now();
      this.running = false;
      this._raf = null;

      this._initCanvas();
      this.start();
    }

    _initCanvas() {
      const s = this.preset.size;
      this.canvas = document.createElement("canvas");
      this.canvas.width = s;
      this.canvas.height = s;
      this.canvas.style.width = s + "px";
      this.canvas.style.height = s + "px";
      this.canvas.style.display = "block";
      this.canvas.style.imageRendering = "pixelated";
      this.ctx = this.canvas.getContext("2d");
      this.ctx.imageSmoothingEnabled = false;
      this.mountEl.innerHTML = "";
      this.mountEl.appendChild(this.canvas);
    }

    setState(nextState) {
      if (nextState in STATE_META) {
        this.state = nextState;
      }
      return this;
    }

    start() {
      if (this.running) return;
      this.running = true;
      this.lastFrame = performance.now();
      const tick = (now) => {
        if (!this.running) return;
        const dt = Math.min(0.05, (now - this.lastFrame) / 1000);
        this.lastFrame = now;
        const meta = STATE_META[this.state] || STATE_META.breathing;
        this.time += dt * meta.speed;
        this._render(meta);
        this._raf = requestAnimationFrame(tick);
      };
      this._raf = requestAnimationFrame(tick);
    }

    stop() {
      this.running = false;
      if (this._raf) cancelAnimationFrame(this._raf);
    }

    _computePoint(p, t, radius) {
      let x = p.ux;
      let y = p.uy;
      let z = p.uz;
      let colorMix = 0.25;
      let sizeBoost = 1.0;

      switch (this.state) {
        case "breathing": {
          const breath = 1 + 0.08 * Math.sin(t * 1.9 + p.lat * 1.4);
          const rot = t * 0.65;
          const rx = x * Math.cos(rot) - z * Math.sin(rot);
          const rz = x * Math.sin(rot) + z * Math.cos(rot);
          x = rx * breath;
          y = y * breath;
          z = rz * breath;
          colorMix = 0.5 + 0.5 * Math.sin(t + p.lat * 2);
          break;
        }
        case "listening": {
          const wave = 0.22 * Math.sin(p.ux * 4.5 - t * 3.8);
          const rot = t * 0.5;
          const rx = x * Math.cos(rot) - z * Math.sin(rot);
          const rz = x * Math.sin(rot) + z * Math.cos(rot);
          x = rx;
          y = y + wave;
          z = rz;
          colorMix = Math.abs(Math.sin(p.ux * 2.5 - t * 2.5));
          sizeBoost = 1 + 0.45 * Math.max(0, Math.sin(p.ux * 4.5 - t * 3.8));
          break;
        }
        case "searching": {
          const rot = t * 1.25;
          const rx = x * Math.cos(rot) - z * Math.sin(rot);
          const rz = x * Math.sin(rot) + z * Math.cos(rot);
          const scanY = Math.sin(t * 2.1) * 0.85;
          const dist = Math.abs(y - scanY);
          const onBeam = Math.max(0, 1 - dist * 3.4);
          x = rx * (1 + onBeam * 0.14);
          z = rz * (1 + onBeam * 0.14);
          colorMix = onBeam > 0.2 ? 0.95 : 0.18;
          sizeBoost = 1 + onBeam * 0.9;
          break;
        }
        case "working": {
          const tilt = (p.band - 1) * 0.68;
          const angle = p.lon + t * (1.8 + p.band * 0.45);
          const ox = Math.cos(angle);
          const oz = Math.sin(angle);
          const oy = Math.sin(angle * 2) * 0.22;
          x = ox * Math.cos(tilt) - oy * Math.sin(tilt);
          y = ox * Math.sin(tilt) + oy * Math.cos(tilt);
          z = oz;
          colorMix = p.band === 1 ? 0.88 : 0.28;
          sizeBoost = 1 + 0.35 * Math.sin(angle);
          break;
        }
        case "solving": {
          const lock = 0.5 + 0.5 * Math.sin(t * 1.9);
          const jitter = (1 - lock) * 0.24 * Math.sin(t * 5.2 + p.index);
          const rot = t * 1.1;
          const gx = Math.round(x * 3) / 3;
          const gy = Math.round(y * 3) / 3;
          const gz = Math.round(z * 3) / 3;
          const bx = lerp(x, gx, lock * 0.55) + jitter;
          const by = lerp(y, gy, lock * 0.55);
          const bz = lerp(z, gz, lock * 0.55) - jitter;
          x = bx * Math.cos(rot) - bz * Math.sin(rot);
          y = by;
          z = bx * Math.sin(rot) + bz * Math.cos(rot);
          colorMix = lock;
          sizeBoost = 1 + lock * 0.4;
          break;
        }
        case "composing": {
          const u = p.index / Math.max(1, this.points.length - 1);
          const ribbonAngle = u * Math.PI * 4 + t * 1.7;
          const ribbonY = Math.sin(ribbonAngle) * 0.58 + (p.band - 1) * 0.18;
          const ribbonR = Math.sqrt(Math.max(0.15, 1 - ribbonY * ribbonY));
          x = Math.cos(ribbonAngle) * ribbonR;
          y = ribbonY;
          z = Math.sin(ribbonAngle) * ribbonR;
          colorMix = 0.5 + 0.5 * Math.cos(ribbonAngle);
          sizeBoost = 1.15;
          break;
        }
        case "shaping": {
          const phase = (t * 0.65) % 2;
          const morph = phase < 1 ? phase : 2 - phase;
          const major = 0.72;
          const minor = 0.28;
          const tx = (major + minor * Math.cos(p.lat * 3)) * Math.cos(p.lon + t);
          const tz = (major + minor * Math.cos(p.lat * 3)) * Math.sin(p.lon + t);
          const ty = minor * Math.sin(p.lat * 3);
          const rot = t * 0.8;
          const sx = x * Math.cos(rot) - z * Math.sin(rot);
          const sz = x * Math.sin(rot) + z * Math.cos(rot);
          x = lerp(sx, tx, morph);
          y = lerp(y, ty, morph);
          z = lerp(sz, tz, morph);
          colorMix = morph;
          break;
        }
      }

      return {
        x: x * radius,
        y: y * radius,
        z,
        colorMix,
        sizeBoost,
      };
    }

    _render(meta) {
      const ctx = this.ctx;
      const s = this.preset.size;
      const px = this.preset.pixelSize;
      const half = s / 2;
      const radius = s * this.preset.radiusScale;

      ctx.clearRect(0, 0, s, s);

      // 1. Pixel-art dithered background core & pixelated outer ring
      if (this.preset.ring) {
        const ringR = radius + px * 1.5;
        for (let py = 0; py < s; py += px) {
          for (let qx = 0; qx < s; qx += px) {
            const dx = qx + px / 2 - half;
            const dy = py + px / 2 - half;
            const d = Math.sqrt(dx * dx + dy * dy);
            // Outer pixel ring
            if (Math.abs(d - ringR) < px * 0.72) {
              ctx.fillStyle = "rgba(139, 92, 246, 0.28)";
              ctx.fillRect(qx, py, px, px);
            } else if (d < radius * 0.82 && ((qx / px + py / px) % 2 === 0)) {
              // Subtle checkerboard dither core
              ctx.fillStyle = "rgba(45, 212, 191, 0.06)";
              ctx.fillRect(qx, py, px, px);
            }
          }
        }
      }

      // 2. Project 3D points -> snap to integer pixel grid -> depth sort
      const projected = [];
      for (let i = 0; i < this.points.length; i++) {
        const pt = this._computePoint(this.points[i], this.time, radius);
        projected.push(pt);
      }
      projected.sort((a, b) => a.z - b.z);

      for (let i = 0; i < projected.length; i++) {
        const pt = projected[i];
        const depth = (pt.z + 1.2) / 2.4; // 0 (back) .. 1 (front)
        const alpha = Math.max(0.22, Math.min(1, 0.25 + depth * 0.78));
        const rgb = depth > 0.84 && pt.sizeBoost > 1.25
          ? meta.highlight
          : lerpColor(meta.primary, meta.secondary, pt.colorMix);

        const gx = snapPixel(half + pt.x, px);
        const gy = snapPixel(half + pt.y, px);

        // Front-most active pixels render a crisp pixel block (with optional +1px highlight)
        const block = depth > 0.78 && pt.sizeBoost > 1.3 ? px : Math.max(2, px - 1);
        ctx.fillStyle = `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${alpha.toFixed(2)})`;
        ctx.fillRect(gx, gy, block, block);
      }
    }
  }

  /**
   * Draw an 8x8 pixel-art sprite onto a canvas element.
   * kind: "bot" | "buyer" | "palm"
   */
  const SPRITES = {
    bot: [
      "..PPPP..",
      ".PPPPPP.",
      "PPTPPTPP",
      "PPPPPPPP",
      ".PTTTTP.",
      "..PPPP..",
      ".P.PP.P.",
      "P......P",
    ],
    buyer: [
      "..TTTT..",
      ".TTTTTT.",
      ".TPTTPT.",
      ".TTTTTT.",
      "..TTTT..",
      ".PPPPPP.",
      "PPPPPPPP",
      "PP....PP",
    ],
    palm: [
      "..TTTT..",
      "TTTTTTTT",
      "TT.AA.TT",
      "...PP...",
      "...PP...",
      "..PPPP..",
      ".PPPPPP.",
      "TTTTTTTT",
    ],
  };

  const PALETTE = {
    P: "#A855F7",
    T: "#2DD4BF",
    A: "#FBBF24",
  };

  function drawPixelSprite(mountEl, kind = "bot", scale = 4) {
    if (!mountEl) return;
    const grid = SPRITES[kind] || SPRITES.bot;
    const c = document.createElement("canvas");
    c.width = 8 * scale;
    c.height = 8 * scale;
    c.style.width = 8 * scale + "px";
    c.style.height = 8 * scale + "px";
    c.style.imageRendering = "pixelated";
    const ctx = c.getContext("2d");
    ctx.imageSmoothingEnabled = false;
    for (let y = 0; y < 8; y++) {
      const row = grid[y];
      for (let x = 0; x < 8; x++) {
        const ch = row[x];
        if (PALETTE[ch]) {
          ctx.fillStyle = PALETTE[ch];
          ctx.fillRect(x * scale, y * scale, scale, scale);
        }
      }
    }
    mountEl.innerHTML = "";
    mountEl.appendChild(c);
  }

  global.ThinkingOrb = ThinkingOrb;
  global.THINKING_ORB_STATES = Object.keys(STATE_META);
  global.drawPixelSprite = drawPixelSprite;
})(window);
