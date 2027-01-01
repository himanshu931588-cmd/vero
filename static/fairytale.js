// Vero — Enchanted 3D Fairytale Interactive Layer
// Pure Canvas particles + CSS 3D tilt + scroll reveal + fairy sparkle bursts.
// Zero external dependencies; strictly CSP-safe.

(function () {
    'use strict';

    const prefersReduced =
        window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const pointer = { x: window.innerWidth / 2, y: window.innerHeight / 2, nx: 0, ny: 0 };

    function isDark() {
        return document.documentElement.getAttribute('data-theme') === 'dark';
    }

    // ---------- 1. Enchanted Sky Particle Canvas ----------
    function initFairySky() {
        const canvas = document.getElementById('fairy-sky');
        if (!canvas || prefersReduced) return;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;

        let width = 0;
        let height = 0;
        const dpr = Math.min(window.devicePixelRatio || 1, 2);

        function resize() {
            width = window.innerWidth;
            height = window.innerHeight;
            canvas.width = Math.floor(width * dpr);
            canvas.height = Math.floor(height * dpr);
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        }
        resize();
        window.addEventListener('resize', resize, { passive: true });

        const starCount = Math.min(90, Math.floor((window.innerWidth * window.innerHeight) / 14000));
        const fireflyCount = 26;

        const stars = Array.from({ length: starCount }, () => ({
            x: Math.random() * width,
            y: Math.random() * height,
            r: Math.random() * 1.8 + 0.6,
            phase: Math.random() * Math.PI * 2,
            speed: Math.random() * 0.018 + 0.008,
            depth: Math.random() * 0.8 + 0.2,
        }));

        const fireflies = Array.from({ length: fireflyCount }, () => ({
            x: Math.random() * width,
            y: Math.random() * height,
            r: Math.random() * 2.8 + 1.4,
            vx: (Math.random() - 0.5) * 0.42,
            vy: -(Math.random() * 0.36 + 0.12),
            phase: Math.random() * Math.PI * 2,
            hue: Math.random() > 0.45 ? 'gold' : Math.random() > 0.5 ? 'rose' : 'mint',
        }));

        function drawDiamond(x, y, size, alpha, color) {
            ctx.save();
            ctx.globalAlpha = alpha;
            ctx.fillStyle = color;
            ctx.translate(x, y);
            ctx.beginPath();
            ctx.moveTo(0, -size * 1.8);
            ctx.quadraticCurveTo(0, 0, size * 1.8, 0);
            ctx.quadraticCurveTo(0, 0, 0, size * 1.8);
            ctx.quadraticCurveTo(0, 0, -size * 1.8, 0);
            ctx.quadraticCurveTo(0, 0, 0, -size * 1.8);
            ctx.closePath();
            ctx.fill();
            ctx.restore();
        }

        function tick() {
            ctx.clearRect(0, 0, width, height);
            const dark = isDark();
            const starColor = dark ? '#f2ebde' : '#6c6f76';

            // Twinkling diamond stars with gentle mouse parallax
            for (const s of stars) {
                s.phase += s.speed;
                const twinkle = 0.28 + 0.72 * (0.5 + 0.5 * Math.sin(s.phase));
                const px = s.x + pointer.nx * -18 * s.depth;
                const py = s.y + pointer.ny * -14 * s.depth;
                drawDiamond(px, py, s.r, dark ? twinkle * 0.85 : twinkle * 0.38, starColor);
            }

            // Rising golden/rose/mint fireflies
            for (const f of fireflies) {
                f.phase += 0.032;
                f.x += f.vx + Math.sin(f.phase * 0.7) * 0.25;
                f.y += f.vy;

                if (f.y < -20) {
                    f.y = height + 15;
                    f.x = Math.random() * width;
                }
                if (f.x < -20) f.x = width + 15;
                if (f.x > width + 20) f.x = -15;

                const glow = 0.4 + 0.6 * (0.5 + 0.5 * Math.sin(f.phase));
                const coreRgb =
                    f.hue === 'gold'
                        ? dark ? '235, 226, 208' : '156, 142, 120'
                        : f.hue === 'rose'
                        ? dark ? '194, 197, 204' : '132, 136, 144'
                        : dark ? '218, 212, 200' : '116, 118, 124';

                const grad = ctx.createRadialGradient(f.x, f.y, 0, f.x, f.y, f.r * 5.2);
                grad.addColorStop(0, `rgba(255, 252, 240, ${glow * 0.9})`);
                grad.addColorStop(0.28, `rgba(${coreRgb}, ${glow * 0.68})`);
                grad.addColorStop(1, `rgba(${coreRgb}, 0)`);

                ctx.fillStyle = grad;
                ctx.beginPath();
                ctx.arc(f.x, f.y, f.r * 5.2, 0, Math.PI * 2);
                ctx.fill();
            }

            requestAnimationFrame(tick);
        }

        requestAnimationFrame(tick);
    }

    // ---------- 2. 3D Pointer Tilt & Specular Spotlight on Cards ----------
    function bindTiltCard(card) {
        if (!card || card.dataset.tiltBound === '1') return;
        card.dataset.tiltBound = '1';
        card.classList.add('fairy-tilt');

        if (prefersReduced) return;

        card.addEventListener('pointermove', (e) => {
            const rect = card.getBoundingClientRect();
            const px = (e.clientX - rect.left) / rect.width;
            const py = (e.clientY - rect.top) / rect.height;
            const rx = (0.5 - py) * 11;
            const ry = (px - 0.5) * 12;

            card.style.setProperty('--mx', `${(px * 100).toFixed(1)}%`);
            card.style.setProperty('--my', `${(py * 100).toFixed(1)}%`);
            card.style.transform = `perspective(900px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) translateY(-4px)`;
        });

        card.addEventListener('pointerleave', () => {
            card.style.transform = '';
        });
    }

    function applyTiltToAll() {
        const selectors = [
            '.analysis-card',
            '.source-card',
            '.team-member-card',
            '.about-card',
            '.stat-card',
            '.overview-stat',
            '.credibility-level',
            '.capability-card',
        ];
        document.querySelectorAll(selectors.join(',')).forEach(bindTiltCard);
    }

    // Observe dynamically rendered source / team / history cards
    function observeDynamicCards() {
        const observer = new MutationObserver(() => {
            applyTiltToAll();
        });
        ['sources-grid', 'team-grid', 'analysis-results'].forEach((id) => {
            const el = document.getElementById(id);
            if (el) observer.observe(el, { childList: true, subtree: true });
        });
    }

    // ---------- 3. 3D Parallax Hero Stage ----------
    function initHeroParallax() {
        const stage = document.getElementById('fairy-stage');
        if (!stage || prefersReduced) return;

        window.addEventListener(
            'pointermove',
            (e) => {
                pointer.x = e.clientX;
                pointer.y = e.clientY;
                pointer.nx = (e.clientX / Math.max(1, window.innerWidth) - 0.5) * 2;
                pointer.ny = (e.clientY / Math.max(1, window.innerHeight) - 0.5) * 2;

                const rx = -pointer.ny * 10;
                const ry = pointer.nx * 14;
                stage.style.transform = `rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg)`;
            },
            { passive: true }
        );
    }

    // ---------- 4. Scroll Reveal ----------
    function initScrollReveal() {
        const targets = document.querySelectorAll(
            '.analysis-card, .credibility-level, .stat-card, .about-card, .history-panel, .input-section'
        );
        if (prefersReduced || !('IntersectionObserver' in window)) {
            targets.forEach((el) => el.classList.add('is-visible'));
            return;
        }
        const io = new IntersectionObserver(
            (entries) => {
                for (const entry of entries) {
                    if (entry.isIntersecting) {
                        entry.target.classList.add('is-visible');
                        io.unobserve(entry.target);
                    }
                }
            },
            { threshold: 0.12 }
        );
        targets.forEach((el, idx) => {
            el.classList.add('fairy-reveal');
            el.style.transitionDelay = `${Math.min(idx % 4, 3) * 70}ms`;
            io.observe(el);
        });
    }

    // ---------- 5. Enchanted Sparkle Burst on Primary Buttons ----------
    function initSparkleClicks() {
        if (prefersReduced) return;
        document.addEventListener('click', (e) => {
            const btn = e.target.closest('.btn--primary, .analysis-card, #theme-toggle');
            if (!btn) return;
            const count = 9;
            for (let i = 0; i < count; i++) {
                const spark = document.createElement('span');
                spark.className = 'fairy-spark';
                const angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.4;
                const dist = 28 + Math.random() * 44;
                spark.style.left = `${e.clientX}px`;
                spark.style.top = `${e.clientY}px`;
                spark.style.setProperty('--dx', `${Math.cos(angle) * dist}px`);
                spark.style.setProperty('--dy', `${Math.sin(angle) * dist}px`);
                document.body.appendChild(spark);
                setTimeout(() => spark.remove(), 700);
            }
        });
    }

    // ---------- Boot ----------
    document.addEventListener('DOMContentLoaded', () => {
        initFairySky();
        initHeroParallax();
        applyTiltToAll();
        observeDynamicCards();
        initScrollReveal();
        initSparkleClicks();
    });
})();
