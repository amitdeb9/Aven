/* Living Orb — a glowing blob on <canvas> that morphs between states:
 *   idle       slow breathing
 *   listening  ripples with the live microphone level
 *   thinking   calm core with a rotating cyan arc
 *   speaking   lively waveform edge
 *   muted      small and grey
 * All parameters ease toward their targets, so state changes never jump.
 */
(function () {
  const STATES = {
    idle:      { amp: 0.035, speed: 0.6, size: 0.92, glow: 0.55, hue: [0, 240, 255], arc: 0 },
    listening: { amp: 0.05,  speed: 1.4, size: 1.0,  glow: 0.85, hue: [0, 240, 255], arc: 0 },
    thinking:  { amp: 0.03,  speed: 0.9, size: 0.95, glow: 0.7,  hue: [80, 170, 255], arc: 1 },
    speaking:  { amp: 0.11,  speed: 2.4, size: 1.0,  glow: 1.0,  hue: [0, 240, 255], arc: 0 },
    muted:     { amp: 0.015, speed: 0.3, size: 0.8,  glow: 0.15, hue: [110, 120, 140], arc: 0 },
  };

  class Orb {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.state = "idle";
      this.level = 0;
      this.cur = Object.assign({}, STATES.idle, { hue: STATES.idle.hue.slice() });
      this.t = 0;
      this.arcAngle = 0;
      this.resize();
      window.addEventListener("resize", () => this.resize());
      requestAnimationFrame((ts) => this.frame(ts));
    }

    resize() {
      const dpr = window.devicePixelRatio || 1;
      const rect = this.canvas.getBoundingClientRect();
      this.w = rect.width || 280;
      this.h = rect.height || 280;
      this.canvas.width = this.w * dpr;
      this.canvas.height = this.h * dpr;
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    set(state, level) {
      if (STATES[state]) this.state = state;
      if (typeof level === "number") this.level = Math.max(0, Math.min(1, level));
    }

    ease(dt) {
      const target = STATES[this.state];
      const k = 1 - Math.pow(0.002, dt);  // ~frame-rate independent smoothing
      for (const key of ["amp", "speed", "size", "glow", "arc"]) {
        this.cur[key] += (target[key] - this.cur[key]) * k;
      }
      for (let i = 0; i < 3; i++) this.cur.hue[i] += (target.hue[i] - this.cur.hue[i]) * k;
      this.smoothLevel = (this.smoothLevel || 0) + (this.level - (this.smoothLevel || 0)) * Math.min(1, dt * 12);
    }

    frame(ts) {
      const dt = this.last ? Math.min(0.05, (ts - this.last) / 1000) : 0.016;
      this.last = ts;
      this.ease(dt);
      this.t += dt * this.cur.speed;
      this.arcAngle += dt * 2.6;
      this.draw();
      requestAnimationFrame((n) => this.frame(n));
    }

    draw() {
      const { ctx, w, h, cur } = this;
      const cx = w / 2, cy = h / 2;
      const [r, g, b] = cur.hue.map(Math.round);
      const listenBoost = this.state === "listening" ? this.smoothLevel * 0.22 : 0;
      const speakPulse = this.state === "speaking" ? 0.5 + 0.5 * Math.sin(this.t * 3.1) * Math.sin(this.t * 1.7) : 0;
      const base = Math.min(w, h) * 0.27 * (cur.size + listenBoost * 0.6);
      const amp = cur.amp + listenBoost + speakPulse * 0.05;

      ctx.clearRect(0, 0, w, h);

      // Outer glow
      const glow = ctx.createRadialGradient(cx, cy, base * 0.4, cx, cy, base * 1.9);
      glow.addColorStop(0, `rgba(${r},${g},${b},${0.35 * cur.glow})`);
      glow.addColorStop(1, `rgba(${r},${g},${b},0)`);
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, w, h);

      // Blob: three layered outlines with offset noise for depth
      for (let layer = 2; layer >= 0; layer--) {
        const scale = 1 - layer * 0.08;
        const phase = layer * 1.3;
        ctx.beginPath();
        const N = 96;
        for (let i = 0; i <= N; i++) {
          const a = (i / N) * Math.PI * 2;
          const n =
            Math.sin(a * 3 + this.t * 1.1 + phase) * 0.5 +
            Math.sin(a * 5 - this.t * 1.7 + phase) * 0.3 +
            Math.sin(a * 2 + this.t * 0.7) * 0.2;
          const rad = base * scale * (1 + n * amp);
          const x = cx + Math.cos(a) * rad, y = cy + Math.sin(a) * rad;
          i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
        }
        ctx.closePath();
        const fill = ctx.createRadialGradient(cx - base * 0.3, cy - base * 0.35, base * 0.1, cx, cy, base * 1.1);
        const alpha = layer === 0 ? 0.95 : 0.18 + 0.1 * cur.glow;
        fill.addColorStop(0, `rgba(${Math.min(255, r + 140)},${Math.min(255, g + 15)},${Math.min(255, b)},${alpha})`);
        fill.addColorStop(0.55, `rgba(${r},${g},${b},${alpha * 0.55})`);
        fill.addColorStop(1, `rgba(${r * 0.2},${g * 0.25},${b * 0.4},${alpha * 0.2})`);
        ctx.fillStyle = fill;
        ctx.fill();
      }

      // Listening ring follows the mic level
      if (this.state === "listening") {
        ctx.beginPath();
        ctx.arc(cx, cy, base * (1.28 + this.smoothLevel * 0.35), 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(${r},${g},${b},${0.25 + this.smoothLevel * 0.6})`;
        ctx.lineWidth = 2;
        ctx.stroke();
      }

      // Thinking arc
      if (cur.arc > 0.02) {
        ctx.beginPath();
        ctx.arc(cx, cy, base * 1.32, this.arcAngle, this.arcAngle + Math.PI * 0.6);
        ctx.strokeStyle = `rgba(0,240,255,${0.85 * cur.arc})`;
        ctx.lineWidth = 3;
        ctx.lineCap = "round";
        ctx.shadowColor = "#00F0FF";
        ctx.shadowBlur = 14 * cur.arc;
        ctx.stroke();
        ctx.shadowBlur = 0;
      }
    }
  }

  window.Orb = Orb;
})();
