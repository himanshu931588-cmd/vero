// Vero — Smooth 60fps UI interactions: rAF tilt, navbar scroll state, active nav, reveal.
// Zero external dependencies; strictly CSP-safe.

(function () {
    'use strict';

    const prefersReduced =
        window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const finePointer =
        window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;

    function bindTiltCard(card) {
        if (!card || card.dataset.tiltBound === '1') return;
        card.dataset.tiltBound = '1';
        card.classList.add('fairy-tilt');

        if (prefersReduced || !finePointer) return;

        let rafId = 0;
        let lastEvent = null;

        const applyFrame = () => {
            rafId = 0;
            if (!lastEvent) return;
            const rect = card.getBoundingClientRect();
            if (!rect.width || !rect.height) return;
            const px = (lastEvent.clientX - rect.left) / rect.width;
            const py = (lastEvent.clientY - rect.top) / rect.height;
            const rx = (0.5 - py) * 3.5;
            const ry = (px - 0.5) * 4;
            card.style.transform = `perspective(900px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) translateY(-2px)`;
        };

        card.addEventListener('pointerenter', () => {
            card.classList.add('is-tilting');
        });

        card.addEventListener('pointermove', (e) => {
            lastEvent = e;
            if (!rafId) rafId = window.requestAnimationFrame(applyFrame);
        }, { passive: true });

        card.addEventListener('pointerleave', () => {
            if (rafId) {
                window.cancelAnimationFrame(rafId);
                rafId = 0;
            }
            lastEvent = null;
            card.style.transform = '';
            card.classList.remove('is-tilting');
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
        ];
        document.querySelectorAll(selectors.join(',')).forEach(bindTiltCard);
    }

    function observeDynamicCards() {
        let timer = 0;
        const observer = new MutationObserver(() => {
            if (timer) return;
            timer = window.requestAnimationFrame(() => {
                timer = 0;
                applyTiltToAll();
            });
        });
        ['sources-grid', 'team-grid'].forEach((id) => {
            const el = document.getElementById(id);
            if (el) observer.observe(el, { childList: true });
        });
    }

    function initNavbarScroll() {
        const nav = document.querySelector('.navbar');
        if (!nav) return;
        let rafId = 0;
        const update = () => {
            rafId = 0;
            nav.classList.toggle('is-scrolled', window.scrollY > 12);
        };
        window.addEventListener(
            'scroll',
            () => {
                if (!rafId) rafId = window.requestAnimationFrame(update);
            },
            { passive: true }
        );
        update();
    }

    function initActiveNavLinks() {
        const links = Array.from(document.querySelectorAll('.nav-link[href^="#"]'));
        if (!links.length || !('IntersectionObserver' in window)) return;

        const map = new Map();
        links.forEach((link) => {
            const target = document.querySelector(link.getAttribute('href'));
            if (target) map.set(target, link);
        });

        const io = new IntersectionObserver(
            (entries) => {
                for (const entry of entries) {
                    if (!entry.isIntersecting) continue;
                    links.forEach((l) => l.classList.remove('active'));
                    const active = map.get(entry.target);
                    if (active) active.classList.add('active');
                }
            },
            { rootMargin: '-30% 0px -55% 0px', threshold: 0 }
        );

        map.forEach((_link, section) => io.observe(section));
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
            { threshold: 0.08, rootMargin: '0px 0px -24px 0px' }
        );
        targets.forEach((el, idx) => {
            el.classList.add('fairy-reveal');
            el.style.transitionDelay = `${Math.min(idx % 4, 3) * 45}ms`;
            io.observe(el);
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        applyTiltToAll();
        observeDynamicCards();
        initNavbarScroll();
        initActiveNavLinks();
        initScrollReveal();
    });
})();
