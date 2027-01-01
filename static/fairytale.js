// Vero — Minimal 3D card tilt and scroll-reveal interactions.
// Zero external dependencies; strictly CSP-safe.

(function () {
    'use strict';

    const prefersReduced =
        window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    function bindTiltCard(card) {
        if (!card || card.dataset.tiltBound === '1') return;
        card.dataset.tiltBound = '1';
        card.classList.add('fairy-tilt');

        if (prefersReduced) return;

        card.addEventListener('pointermove', (e) => {
            const rect = card.getBoundingClientRect();
            const px = (e.clientX - rect.left) / rect.width;
            const py = (e.clientY - rect.top) / rect.height;
            const rx = (0.5 - py) * 8;
            const ry = (px - 0.5) * 9;

            card.style.setProperty('--mx', `${(px * 100).toFixed(1)}%`);
            card.style.setProperty('--my', `${(py * 100).toFixed(1)}%`);
            card.style.transform = `perspective(900px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) translateY(-3px)`;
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

    function observeDynamicCards() {
        const observer = new MutationObserver(() => {
            applyTiltToAll();
        });
        ['sources-grid', 'team-grid', 'analysis-results'].forEach((id) => {
            const el = document.getElementById(id);
            if (el) observer.observe(el, { childList: true, subtree: true });
        });
    }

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
            el.style.transitionDelay = `${Math.min(idx % 4, 3) * 60}ms`;
            io.observe(el);
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        applyTiltToAll();
        observeDynamicCards();
        initScrollReveal();
    });
})();
