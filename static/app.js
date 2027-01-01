// Vero v2.0 — Clean, secure frontend wired to the Python FastAPI backend.

const API_BASE = '/api';

const ANALYSIS_META = {
    video: { name: 'YouTube Video Analysis', icon: '', desc: 'Analyze metadata, clickbait signals, channel info, and audience comments.' },
    news: { name: 'News Article Analysis', icon: '', desc: 'Fetch a live article URL or paste text to inspect credibility, bias, and claims.' },
    image: { name: 'Image & Meme Analysis', icon: '', desc: 'Run EXIF inspection, AI/editor metadata detection, ELA forensics, and optional OCR.' },
    social: { name: 'Social & WhatsApp Analysis', icon: '', desc: 'Detect chain-message patterns, viral hoax cues, and suspicious embedded links.' },
};

const SAMPLES = {
    'news-credible':
        "According to an official press release published by the Press Information Bureau (PIB) on Monday, " +
        "the Reserve Bank of India clarified that all existing currency notes remain legal tender. " +
        "Spokesperson remarks confirmed that no new deadline has been announced for exchanging banknotes. " +
        "However, officials advised citizens to rely only on verified notices on rbi.org.in and avoid unverified social media forwards.",
    'news-clickbait':
        "SHOCKING TRUTH EXPOSED!! You won't believe what they don't want you to know! " +
        "A miracle cure using boiled garlic and lemon is 100% confirmed to cure all infections overnight! " +
        "Big revelation — media won't show this! Share before deleted!! URGENT!!",
    'whatsapp-hoax':
        "🚨🚨 URGENT ALERT!! Forward this message to 10 groups right now or your WhatsApp account will be deleted tonight! " +
        "WhatsApp will be paid from tomorrow. Also claim free recharge here: https://bit.ly/free-bonus-claim " +
        "Act fast and share karo sabko bhejo before it is deleted!!",
    'whatsapp-clean':
        "According to an official circular on https://pib.gov.in, students applying for the scholarship scheme " +
        "should submit documents only through the official government portal before the listed closing date. " +
        "No fees are collected over WhatsApp.",
    'social-viral':
        "BREAKING!! UNESCO declared this the world's best anthem and NASA confirmed a secret chip in 2000 rupee notes! " +
        "MUST SHARE to all maximum groups immediately!!",
};

const state = {
    currentType: null,
    historyFilter: '',
    historyQuery: '',
    historySort: 'newest',
    lastResult: null,
    progressTimer: null,
    selectedFile: null,
    searchTimer: null,
    historyAbort: null,
};

// ---------- Safe HTML / URL helpers ----------

function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function safeUrl(raw) {
    if (!raw) return '';
    try {
        const parsed = new URL(String(raw), window.location.origin);
        if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
            return parsed.href;
        }
    } catch (_) {
        return '';
    }
    return '';
}

function formatNumber(num) {
    const n = Number(num);
    if (!Number.isFinite(n)) return 'N/A';
    if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
    if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
    return n.toLocaleString();
}

function formatDate(iso) {
    if (!iso) return 'N/A';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleDateString('en-IN', { year: 'numeric', month: 'short', day: 'numeric' });
}

function modeLabel(mode) {
    const map = {
        youtube_api_v3: 'YouTube API v3',
        oembed_fallback: 'Public oEmbed Mode',
        live_backend: 'Live Backend Analysis',
        live_forensics: 'Pillow Forensics',
        live_forensics_with_ocr: 'Forensics + OCR',
        domain_only_fallback: 'Domain Lookup',
        sample_seed: 'Sample Record',
    };
    return map[mode] || mode;
}

function gaugeColor(score) {
    if (score >= 90) return 'var(--success)';
    if (score >= 75) return 'var(--likely-true)';
    if (score >= 50) return 'var(--warning)';
    return 'var(--danger)';
}

// ---------- UI helpers ----------

function showToast(message, kind = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = `toast ${kind}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 4500);
}

function scrollToSection(id) {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    const btn = document.getElementById('theme-toggle');
    if (btn) btn.textContent = theme === 'dark' ? 'Light' : 'Dark';
}

function initTheme() {
    const saved = localStorage.getItem('vero-theme');
    applyTheme(saved || 'light');
}

function showLoading(title, description) {
    const modal = document.getElementById('loading-modal');
    const titleEl = document.getElementById('loading-title');
    const descEl = document.getElementById('loading-description');
    const progressEl = document.getElementById('analysis-progress');
    const steps = modal.querySelectorAll('.step');

    titleEl.textContent = title;
    descEl.textContent = description;
    progressEl.style.width = '10%';
    modal.classList.remove('hidden');

    let idx = 0;
    const updateSteps = () => {
        steps.forEach((step, i) => {
            const icon = step.querySelector('.step-icon');
            step.classList.toggle('completed', i < idx);
            step.classList.toggle('active', i === idx);
            if (icon) icon.textContent = i < idx ? 'Done' : i === idx ? 'Active' : '';
        });
        const pct = Math.min(92, Math.round(((idx + 1) / steps.length) * 95));
        progressEl.style.width = `${pct}%`;
    };
    updateSteps();

    clearInterval(state.progressTimer);
    state.progressTimer = setInterval(() => {
        if (idx < steps.length - 1) {
            idx += 1;
            updateSteps();
        }
    }, 550);
}

function hideLoading() {
    clearInterval(state.progressTimer);
    const modal = document.getElementById('loading-modal');
    const progressEl = document.getElementById('analysis-progress');
    if (progressEl) progressEl.style.width = '100%';
    setTimeout(() => modal?.classList.add('hidden'), 120);
}

// ---------- API helpers ----------

async function apiJson(path, options = {}) {
    const resp = await fetch(`${API_BASE}${path}`, options);
    let data = null;
    try {
        data = await resp.json();
    } catch (_) {
        data = null;
    }
    if (!resp.ok) {
        const msg = data?.detail || `Request failed with HTTP ${resp.status}`;
        throw new Error(msg);
    }
    return data;
}

// ---------- Initialization ----------

document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    bindEvents();
    loadBackendState();
});

function bindEvents() {
    // Theme toggle
    document.getElementById('theme-toggle')?.addEventListener('click', () => {
        const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
        localStorage.setItem('vero-theme', next);
        applyTheme(next);
    });

    // Mobile nav toggle
    const navToggle = document.getElementById('nav-toggle');
    const navMenu = document.getElementById('nav-menu');
    navToggle?.addEventListener('click', () => {
        const open = navMenu.classList.toggle('active');
        navToggle.setAttribute('aria-expanded', String(open));
    });
    navMenu?.querySelectorAll('.nav-link').forEach((link) => {
        link.addEventListener('click', () => {
            navMenu.classList.remove('active');
            navToggle?.setAttribute('aria-expanded', 'false');
        });
    });

    // Hero buttons
    document.getElementById('start-analysis-btn')?.addEventListener('click', () => scrollToSection('analysis-types'));
    document.getElementById('view-sources-btn')?.addEventListener('click', () => scrollToSection('fact-sources'));

    // Analysis card selection (single listener, keyboard accessible)
    document.querySelectorAll('.analysis-card').forEach((card) => {
        const choose = () => selectAnalysisType(card.dataset.type);
        card.addEventListener('click', choose);
        card.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                choose();
            }
        });
    });

    // Tab switching
    document.querySelectorAll('.tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
            const section = btn.closest('.input-section');
            if (!section) return;
            const target = btn.dataset.tab;
            section.querySelectorAll('.tab-btn').forEach((b) => b.classList.toggle('active', b === btn));
            section.querySelectorAll('.tab-content').forEach((c) => {
                c.classList.toggle('active', c.dataset.content === target);
            });
        });
    });

    // Sample buttons
    document.querySelectorAll('[data-sample]').forEach((btn) => {
        btn.addEventListener('click', () => {
            const key = btn.dataset.sample;
            const text = SAMPLES[key];
            if (!text) return;
            if (key.startsWith('news-')) document.getElementById('news-text').value = text;
            if (key.startsWith('whatsapp-')) document.getElementById('whatsapp-text').value = text;
            if (key.startsWith('social-')) document.getElementById('social-text').value = text;
            showToast('Sample loaded — click Analyze to test.', 'success');
        });
    });

    // Action buttons
    document.getElementById('analyze-video-btn')?.addEventListener('click', runVideoAnalysis);
    document.getElementById('analyze-news-url-btn')?.addEventListener('click', () => runNewsAnalysis('url'));
    document.getElementById('analyze-news-text-btn')?.addEventListener('click', () => runNewsAnalysis('text'));
    document.getElementById('analyze-image-btn')?.addEventListener('click', runImageAnalysis);
    document.getElementById('analyze-whatsapp-btn')?.addEventListener('click', () => runSocialAnalysis('whatsapp'));
    document.getElementById('analyze-social-btn')?.addEventListener('click', () => runSocialAnalysis('social'));

    // Enter key submit for URL inputs
    document.getElementById('video-url')?.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') runVideoAnalysis();
    });
    document.getElementById('news-url')?.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') runNewsAnalysis('url');
    });
    document.getElementById('image-url')?.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') runImageAnalysis();
    });

    // Image upload handling
    setupImageUpload();

    // History filters & refresh
    document.getElementById('history-filters')?.addEventListener('click', (e) => {
        const btn = e.target.closest('.filter-btn');
        if (!btn) return;
        document.querySelectorAll('.filter-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        state.historyFilter = btn.dataset.filter || '';
        loadHistory();
    });
    document.getElementById('refresh-history-btn')?.addEventListener('click', () => {
        loadMonitoring();
        loadHistory();
    });
    document.getElementById('history-search-input')?.addEventListener('input', (e) => {
        state.historyQuery = e.target.value.trim();
        clearTimeout(state.searchTimer);
        state.searchTimer = setTimeout(() => loadHistory(), 100);
    });
    document.getElementById('history-sort-select')?.addEventListener('change', (e) => {
        state.historySort = e.target.value || 'newest';
        loadHistory();
    });

    // Quick Verification Tools bindings
    document.getElementById('check-domain-btn')?.addEventListener('click', runDomainCheck);
    document.getElementById('domain-check-input')?.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') runDomainCheck();
    });
    document.getElementById('load-sim-sample-btn')?.addEventListener('click', () => {
        document.getElementById('sim-text-a').value =
            'URGENT!! Forward this message to 10 groups tonight or your WhatsApp account will be deleted!';
        document.getElementById('sim-text-b').value =
            'ALERT!! Share this message with 10 groups before midnight or your WhatsApp account will be blocked!';
        showToast('Variant samples loaded — click Compare Similarity.', 'success');
    });
    document.getElementById('compare-texts-btn')?.addEventListener('click', runSimilarityCheck);
    document.getElementById('check-claim-btn')?.addEventListener('click', runQuickClaimCheck);

    // Escape closes loading modal
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            document.getElementById('loading-modal')?.classList.add('hidden');
        }
    });
}

function setupImageUpload() {
    const area = document.getElementById('image-upload-area');
    const fileInput = document.getElementById('image-file');
    const clearBtn = document.getElementById('clear-image-btn');
    if (!area || !fileInput) return;

    const showFilePreview = (file) => {
        if (!file || !file.type.startsWith('image/')) {
            showToast('Please select a valid image file (JPG, PNG, GIF, WEBP).', 'error');
            return;
        }
        state.selectedFile = file;
        const reader = new FileReader();
        reader.onload = (ev) => {
            document.getElementById('preview-img').src = ev.target.result;
            document.getElementById('preview-filename').textContent = `${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
            document.getElementById('upload-placeholder').classList.add('hidden');
            document.getElementById('upload-preview').classList.remove('hidden');
        };
        reader.readAsDataURL(file);
    };

    const clearFile = () => {
        state.selectedFile = null;
        fileInput.value = '';
        document.getElementById('preview-img').removeAttribute('src');
        document.getElementById('upload-preview').classList.add('hidden');
        document.getElementById('upload-placeholder').classList.remove('hidden');
    };

    fileInput.addEventListener('change', () => {
        if (fileInput.files?.length) showFilePreview(fileInput.files[0]);
    });

    clearBtn?.addEventListener('click', (e) => {
        e.stopPropagation();
        clearFile();
    });

    area.addEventListener('dragover', (e) => {
        e.preventDefault();
        area.classList.add('dragover');
    });
    area.addEventListener('dragleave', () => area.classList.remove('dragover'));
    area.addEventListener('drop', (e) => {
        e.preventDefault();
        area.classList.remove('dragover');
        const files = e.dataTransfer?.files;
        if (files?.length) showFilePreview(files[0]);
    });
}

function selectAnalysisType(type) {
    if (!ANALYSIS_META[type]) return;
    state.currentType = type;

    document.querySelectorAll('.analysis-card').forEach((card) => {
        card.classList.toggle('active', card.dataset.type === type);
    });
    document.querySelectorAll('.analysis-interface').forEach((panel) => {
        panel.classList.toggle('hidden', panel.id !== `${type}-interface`);
    });

    const meta = ANALYSIS_META[type];
    const titleEl = document.getElementById('analysis-title');
    titleEl.innerHTML = `${escapeHtml(meta.name)} <button type="button" class="btn btn--outline btn--sm" id="back-btn">Change Type</button>`;
    document.getElementById('analysis-description').textContent = meta.desc;
    document.getElementById('back-btn')?.addEventListener('click', () => scrollToSection('analysis-types'));

    scrollToSection('analysis-interface');
}

// ---------- Initial data loading ----------

async function loadBackendState() {
    const pill = document.getElementById('backend-status');
    const statusText = pill?.querySelector('.status-text');

    try {
        const [health, config] = await Promise.all([apiJson('/health'), apiJson('/config')]);

        pill.classList.add('online');
        pill.classList.remove('offline');
        if (statusText) statusText.textContent = 'API Online';

        renderCapabilities(health.capabilities);
        renderSources(config.sources || []);
        renderTeam(config.team || []);
        await Promise.all([loadMonitoring(), loadHistory()]);
    } catch (err) {
        pill.classList.add('offline');
        pill.classList.remove('online');
        if (statusText) statusText.textContent = 'API Offline';
        document.getElementById('capability-list').innerHTML =
            '<span class="cap-chip limited">Start server with: python run.py</span>';
        showToast(`Cannot reach Python backend: ${err.message}`, 'error');
    }
}

function renderCapabilities(caps = {}) {
    const el = document.getElementById('capability-list');
    if (!el) return;
    const items = [
        { label: caps.youtube_api_configured ? 'YouTube API v3 Active' : 'YouTube oEmbed Mode', ok: caps.youtube_api_configured },
        { label: 'News URL Extractor', ok: true },
        { label: 'Pillow ELA Forensics', ok: true },
        { label: caps.ocr_available ? 'Tesseract OCR Ready' : 'OCR Unavailable (optional)', ok: caps.ocr_available },
        { label: caps.factcheck_api_configured ? 'Google Fact Check API' : 'Curated FC Links', ok: caps.factcheck_api_configured },
        { label: 'SQLite History', ok: true },
    ];
    el.innerHTML = items
        .map((it) => `<span class="cap-chip ${it.ok ? 'ok' : 'limited'}">${escapeHtml(it.label)}</span>`)
        .join('');
}

function renderSources(sources) {
    const grid = document.getElementById('sources-grid');
    if (!grid) return;
    document.getElementById('hero-sources-count').textContent = `${sources.length}`;
    grid.innerHTML = sources
        .map(
            (s) => `
            <div class="source-card">
                <span class="source-badge">${escapeHtml(s.type)}</span>
                <h3>${escapeHtml(s.name)}</h3>
                <p>${escapeHtml((s.specialization || []).join(' · '))}</p>
                <a href="${escapeHtml(safeUrl(s.url))}" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">Visit Source</a>
            </div>
        `
        )
        .join('');
}

function renderTeam(team) {
    const grid = document.getElementById('team-grid');
    if (!grid) return;
    grid.innerHTML = team
        .map((m) => {
            const initials = (m.name || '')
                .split(/\s+/)
                .map((w) => w[0] || '')
                .join('')
                .slice(0, 2)
                .toUpperCase();
            return `
                <div class="team-member-card">
                    <div class="member-avatar">${escapeHtml(initials)}</div>
                    <h3>${escapeHtml(m.name)}</h3>
                    <div class="member-role">${escapeHtml(m.role)}</div>
                    <div class="member-education">${escapeHtml(m.education)}</div>
                    <p class="member-description">${escapeHtml(m.description)}</p>
                    <ul class="contributions-list">
                        ${(m.contributions || []).map((c) => `<li>${escapeHtml(c)}</li>`).join('')}
                    </ul>
                </div>
            `;
        })
        .join('');
}

async function loadMonitoring() {
    try {
        const data = await apiJson('/monitoring');
        document.getElementById('hero-total-analyses').textContent = data.total_analyses;
        document.getElementById('hero-avg-score').textContent = data.total_analyses ? `${data.average_score}` : '—';
        document.getElementById('mon-total').textContent = data.total_analyses;
        document.getElementById('mon-verified').textContent = data.verified_count;
        document.getElementById('mon-mixed').textContent = data.mixed_count;
        document.getElementById('mon-flagged').textContent = data.flagged_count;

        const cacheBadge = document.getElementById('mon-cache-badge');
        if (cacheBadge && data.cache_stats) {
            cacheBadge.textContent = `Cache: ${data.cache_stats.active_entries || 0} active · ${data.cache_stats.total_hits || 0} hits`;
        }

        // 5-tier score distribution bar
        const barEl = document.getElementById('mon-dist-bar');
        const legendEl = document.getElementById('mon-dist-legend');
        const dist = data.score_distribution || {};
        const total = Math.max(1, Number(data.total_analyses) || 0);
        const tiers = [
            { key: 'verified_true', cls: 'verified-true', label: 'Verified True' },
            { key: 'likely_true', cls: 'likely-true', label: 'Likely True' },
            { key: 'mixed', cls: 'mixed', label: 'Mixed' },
            { key: 'likely_false', cls: 'likely-false', label: 'Likely False' },
            { key: 'verified_false', cls: 'verified-false', label: 'Verified False' },
        ];
        if (barEl) {
            barEl.innerHTML = tiers
                .map((t) => {
                    const count = Number(dist[t.key] || 0);
                    const pct = (count / total) * 100;
                    return pct > 0
                        ? `<div class="dist-seg ${t.cls}" style="width:${pct.toFixed(1)}%" title="${escapeHtml(t.label)}: ${count}"></div>`
                        : '';
                })
                .join('');
        }
        if (legendEl) {
            legendEl.innerHTML = tiers
                .map((t) => `<span><strong>${Number(dist[t.key] || 0)}</strong> ${escapeHtml(t.label)}</span>`)
                .join('');
        }

        // Top topics
        const topicsEl = document.getElementById('mon-topics');
        if (topicsEl) {
            const topics = data.top_topics || [];
            topicsEl.innerHTML = topics.length
                ? topics
                      .map((tp) => `<span class="topic-chip">${escapeHtml(tp.topic)} · ${escapeHtml(tp.count)}</span>`)
                      .join('')
                : '<span class="empty-note">Run a few analyses to see trending topics.</span>';
        }
    } catch (_) {
        // Non-fatal
    }
}

async function loadHistory() {
    const list = document.getElementById('history-list');
    if (!list) return;
    if (state.historyAbort) {
        state.historyAbort.abort();
    }
    state.historyAbort = new AbortController();
    try {
        const params = new URLSearchParams({ limit: '15', sort: state.historySort || 'newest' });
        if (state.historyFilter) params.set('type', state.historyFilter);
        if (state.historyQuery) params.set('q', state.historyQuery);
        const items = await apiJson(`/history?${params.toString()}`, { signal: state.historyAbort.signal });
        if (!items.length) {
            list.innerHTML = '<p class="empty-note">No analyses found for this filter yet.</p>';
            return;
        }
        list.innerHTML = items
            .map(
                (item) => `
                <div class="alert-item">
                    <div class="alert-score-pill ${escapeHtml(item.css_class)}">${escapeHtml(item.credibility_score)}/100</div>
                    <div class="alert-content" data-open-id="${escapeHtml(item.id)}" role="button" tabindex="0">
                        <h4>${escapeHtml(item.title)}</h4>
                        <p>${escapeHtml(item.credibility_label)} · ${escapeHtml(modeLabel(item.data_mode))} · ${escapeHtml(formatDate(item.created_at))}</p>
                        ${item.snippet && state.historyQuery ? `<p class="input-help" style="margin:4px 0 0">${escapeHtml(item.snippet)}</p>` : ''}
                    </div>
                    <div class="alert-actions">
                        <button type="button" class="btn btn--outline btn--sm" data-open-id="${escapeHtml(item.id)}">View</button>
                        <button type="button" class="btn btn--danger-outline btn--sm" data-delete-id="${escapeHtml(item.id)}" title="Delete">Delete</button>
                    </div>
                </div>
            `
            )
            .join('');

        list.querySelectorAll('[data-open-id]').forEach((el) => {
            el.addEventListener('click', () => openHistoryRecord(el.dataset.openId));
        });
        list.querySelectorAll('[data-delete-id]').forEach((el) => {
            el.addEventListener('click', () => deleteHistoryRecord(el.dataset.deleteId));
        });
    } catch (err) {
        if (err.name === 'AbortError') return;
        list.innerHTML = `<p class="empty-note">Could not load history: ${escapeHtml(err.message)}</p>`;
    }
}

async function openHistoryRecord(id) {
    try {
        const record = await apiJson(`/history/${encodeURIComponent(id)}`);
        renderResult(record);
        scrollToSection('analysis-results');
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function deleteHistoryRecord(id) {
    try {
        await apiJson(`/history/${encodeURIComponent(id)}`, { method: 'DELETE' });
        showToast('Analysis removed from history.', 'success');
        await Promise.all([loadMonitoring(), loadHistory()]);
    } catch (err) {
        showToast(err.message, 'error');
    }
}

// ---------- Analysis runners ----------

async function runVideoAnalysis() {
    const url = document.getElementById('video-url')?.value.trim() || '';
    if (!url) {
        showToast('Please enter a YouTube video URL.', 'error');
        return;
    }
    showLoading('Analyzing YouTube Video…', 'Fetching video metadata and running checks');
    try {
        const result = await apiJson('/analyze/video', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url }),
        });
        renderResult(result);
        await Promise.all([loadMonitoring(), loadHistory()]);
        showToast('YouTube analysis complete.', 'success');
    } catch (err) {
        showToast(err.message, 'error');
    } finally {
        hideLoading();
    }
}

async function runNewsAnalysis(contentType) {
    const id = contentType === 'url' ? 'news-url' : 'news-text';
    const content = document.getElementById(id)?.value.trim() || '';
    if (!content) {
        showToast(contentType === 'url' ? 'Please enter an article URL.' : 'Please paste article text.', 'error');
        return;
    }
    showLoading(
        contentType === 'url' ? 'Fetching & Analyzing Article…' : 'Analyzing News Text…',
        'Checking source reputation, claims, bias cues, and fact-checkers'
    );
    try {
        const result = await apiJson('/analyze/news', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ content_type: contentType, content }),
        });
        renderResult(result);
        await Promise.all([loadMonitoring(), loadHistory()]);
        showToast('News analysis complete.', 'success');
    } catch (err) {
        showToast(err.message, 'error');
    } finally {
        hideLoading();
    }
}

async function runImageAnalysis() {
    const urlVal = document.getElementById('image-url')?.value.trim() || '';
    const caption = document.getElementById('image-caption')?.value.trim() || '';
    const file = state.selectedFile;

    if (!file && !urlVal) {
        showToast('Please upload an image file or enter an image URL.', 'error');
        return;
    }

    showLoading('Running Image Forensics…', 'Inspecting metadata, ELA compression, hashes, and OCR');
    try {
        let result;
        if (file) {
            const fd = new FormData();
            fd.append('file', file);
            if (caption) fd.append('caption', caption);
            result = await apiJson('/analyze/image/upload', { method: 'POST', body: fd });
        } else {
            result = await apiJson('/analyze/image/url', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url: urlVal, caption: caption || null }),
            });
        }
        renderResult(result);
        await Promise.all([loadMonitoring(), loadHistory()]);
        showToast('Image analysis complete.', 'success');
    } catch (err) {
        showToast(err.message, 'error');
    } finally {
        hideLoading();
    }
}

async function runSocialAnalysis(contentType) {
    const id = contentType === 'whatsapp' ? 'whatsapp-text' : 'social-text';
    const content = document.getElementById(id)?.value.trim() || '';
    if (!content) {
        showToast('Please paste the message or post content first.', 'error');
        return;
    }
    showLoading('Analyzing Social Content…', 'Detecting chain patterns, hoax cues, and link safety');
    try {
        const result = await apiJson('/analyze/social', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ content_type: contentType, content }),
        });
        renderResult(result);
        await Promise.all([loadMonitoring(), loadHistory()]);
        showToast('Social analysis complete.', 'success');
    } catch (err) {
        showToast(err.message, 'error');
    } finally {
        hideLoading();
    }
}

// ---------- Quick Verification Tools ----------

async function runDomainCheck() {
    const input = document.getElementById('domain-check-input')?.value.trim() || '';
    const out = document.getElementById('domain-tool-result');
    if (!input || !out) {
        showToast('Please enter a domain or URL to check.', 'error');
        return;
    }
    try {
        const data = await apiJson(`/domains/check?url=${encodeURIComponent(input)}`);
        const cls =
            data.credibility_rating === 'High'
                ? 'likely-true'
                : data.credibility_rating === 'Low'
                ? 'verified-false'
                : 'mixed';
        out.classList.remove('hidden');
        out.innerHTML = `
            <div class="result-badges">
                <span class="credibility-pill ${escapeHtml(cls)}">${escapeHtml(data.credibility_rating)} Credibility</span>
                <span class="mode-pill">${escapeHtml(data.source_category)}</span>
                ${data.is_punycode ? '<span class="tactic-chip">Punycode / Homograph</span>' : ''}
            </div>
            <p style="margin-top:8px"><strong>${escapeHtml(data.domain)}</strong> — ${escapeHtml(data.verification_status)}</p>
            ${data.lookalike_warning ? `<div class="callout-note warn">${escapeHtml(data.lookalike_warning)}</div>` : ''}
            ${(data.risk_signals || []).length ? `<ul class="clean-list">${data.risk_signals.map((s) => `<li>${escapeHtml(s)}</li>`).join('')}</ul>` : ''}
        `;
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function runSimilarityCheck() {
    const textA = document.getElementById('sim-text-a')?.value.trim() || '';
    const textB = document.getElementById('sim-text-b')?.value.trim() || '';
    const out = document.getElementById('similarity-tool-result');
    if (!textA || !textB || !out) {
        showToast('Please enter both messages or articles to compare.', 'error');
        return;
    }
    try {
        const d = await apiJson('/analyze/similarity', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text_a: textA, text_b: textB }),
        });
        out.classList.remove('hidden');
        out.innerHTML = `
            <div class="result-badges">
                <span class="credibility-pill ${d.combined_score >= 0.5 ? 'mixed' : 'likely-true'}">${escapeHtml(d.verdict)}</span>
                <span class="mode-pill">Score: ${(Number(d.combined_score) * 100).toFixed(1)}%</span>
            </div>
            <div class="tool-result-grid">
                <div class="mini-stat"><div class="mini-stat-label">TF-IDF Cosine</div><div class="mini-stat-value">${(Number(d.cosine_tfidf) * 100).toFixed(1)}%</div></div>
                <div class="mini-stat"><div class="mini-stat-label">Jaccard 3-Gram</div><div class="mini-stat-value">${(Number(d.jaccard_3gram) * 100).toFixed(1)}%</div></div>
                <div class="mini-stat"><div class="mini-stat-label">SimHash Similarity</div><div class="mini-stat-value">${(Number(d.simhash_similarity) * 100).toFixed(1)}%</div></div>
                <div class="mini-stat"><div class="mini-stat-label">Hamming Distance</div><div class="mini-stat-value">${escapeHtml(d.simhash_hamming_distance)} / 64</div></div>
            </div>
        `;
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function runQuickClaimCheck() {
    const claim = document.getElementById('quick-claim-input')?.value.trim() || '';
    const sourceUrl = document.getElementById('quick-claim-source')?.value.trim() || '';
    const out = document.getElementById('claim-tool-result');
    if (!claim || claim.length < 10 || !out) {
        showToast('Please enter at least 10 characters to check.', 'error');
        return;
    }
    try {
        const [claimRes, readRes] = await Promise.all([
            apiJson('/analyze/claim', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ claim, source_url: sourceUrl || null, save: false }),
            }),
            apiJson('/analyze/readability', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ text: claim, max_summary_sentences: 2 }),
            }),
        ]);
        const c = claimRes.credibility || {};
        const tactics = claimRes.nlp?.manipulation_tactics || [];
        out.classList.remove('hidden');
        out.innerHTML = `
            <div class="result-badges">
                <span class="credibility-pill ${escapeHtml(c.css_class || 'mixed')}">${escapeHtml(c.score)}/100 · ${escapeHtml(c.label)}</span>
                <span class="mode-pill">${escapeHtml(readRes.reading_level)}</span>
                <span class="mode-pill">Flesch: ${escapeHtml(readRes.flesch_reading_ease)} · Grade ${escapeHtml(readRes.flesch_kincaid_grade)}</span>
            </div>
            <p style="margin-top:8px">${escapeHtml(c.summary)}</p>
            ${tactics.length ? `<div class="tactic-chips">${tactics.map((t) => `<span class="tactic-chip">${escapeHtml(t.tactic)}</span>`).join('')}</div>` : ''}
            ${(readRes.extractive_summary || []).length ? `<div class="summary-box"><strong>Key Sentence(s):</strong> ${escapeHtml(readRes.extractive_summary.join(' '))}</div>` : ''}
        `;
    } catch (err) {
        showToast(err.message, 'error');
    }
}

// ---------- Rendering analysis results ----------

function renderGaugeSvg(score) {
    const radius = 50;
    const circ = 2 * Math.PI * radius;
    const offset = circ * (1 - Math.max(0, Math.min(100, score)) / 100);
    const color = gaugeColor(score);
    return `
        <div class="score-gauge">
            <svg viewBox="0 0 120 120" aria-hidden="true">
                <circle class="gauge-track" cx="60" cy="60" r="${radius}"></circle>
                <circle class="gauge-fill" cx="60" cy="60" r="${radius}"
                    stroke="${color}"
                    stroke-dasharray="${circ.toFixed(1)}"
                    stroke-dashoffset="${offset.toFixed(1)}"></circle>
            </svg>
            <div class="gauge-label">
                <div class="gauge-value" style="color:${color}">${escapeHtml(score)}</div>
                <div class="gauge-sub">/ 100</div>
            </div>
        </div>
    `;
}

function renderFactors(factors = []) {
    if (!factors.length) return '<p class="empty-note">No specific adjustments recorded.</p>';
    return `
        <div class="factor-list">
            ${factors
                .map((f) => {
                    const cls = f.impact > 0 ? 'pos' : f.impact < 0 ? 'neg' : 'neu';
                    const sign = f.impact > 0 ? `+${f.impact}` : `${f.impact}`;
                    return `
                        <div class="factor-item ${escapeHtml(f.status)}">
                            <span class="factor-name">${escapeHtml(f.name)}</span>
                            <span class="factor-impact ${cls}">${escapeHtml(sign)} pts</span>
                            <div class="factor-desc">${escapeHtml(f.description)}</div>
                        </div>
                    `;
                })
                .join('')}
        </div>
    `;
}

function renderMeter(label, value, invertRisk = false) {
    const v = Math.max(0, Math.min(100, Number(value) || 0));
    let cls = 'good';
    if (invertRisk) {
        cls = v >= 55 ? 'bad' : v >= 25 ? 'warn' : 'good';
    } else {
        cls = v >= 55 ? 'good' : v >= 25 ? 'warn' : 'bad';
    }
    return `
        <div class="meter-row">
            <div class="meter-head"><span>${escapeHtml(label)}</span><span>${v}/100</span></div>
            <div class="meter-bar"><div class="meter-fill ${cls}" style="width:${v}%"></div></div>
        </div>
    `;
}

function renderTypeDetails(result) {
    const d = result.details || {};

    if (result.analysis_type === 'news') {
        const s = d.source || {};
        const meta = d.article_metadata || {};
        const nlp = d.nlp || {};
        return `
            <div class="result-grid">
                <div class="detail-section">
                    <h4>Source &amp; Metadata</h4>
                    <div class="kv-list">
                        <div class="kv-row"><span class="kv-key">Input Type</span><span class="kv-val">${escapeHtml(d.content_type)}</span></div>
                        <div class="kv-row"><span class="kv-key">Domain</span><span class="kv-val">${escapeHtml(s.domain)}</span></div>
                        <div class="kv-row"><span class="kv-key">Reputation</span><span class="kv-val">${escapeHtml(s.credibility_rating)} (${escapeHtml(s.source_category)})</span></div>
                        <div class="kv-row"><span class="kv-key">Status</span><span class="kv-val">${escapeHtml(s.verification_status)}</span></div>
                        ${meta.author ? `<div class="kv-row"><span class="kv-key">Author</span><span class="kv-val">${escapeHtml(meta.author)}</span></div>` : ''}
                        ${meta.published_at ? `<div class="kv-row"><span class="kv-key">Published</span><span class="kv-val">${escapeHtml(formatDate(meta.published_at))}</span></div>` : ''}
                        <div class="kv-row"><span class="kv-key">Word Count</span><span class="kv-val">${escapeHtml(nlp.word_count)}${nlp.read_time_minutes ? ` (~${escapeHtml(nlp.read_time_minutes)} min read)` : ''}</span></div>
                        ${nlp.readability ? `<div class="kv-row"><span class="kv-key">Readability</span><span class="kv-val">Flesch ${escapeHtml(nlp.readability.flesch_reading_ease)} · Grade ${escapeHtml(nlp.readability.flesch_kincaid_grade)}</span></div>` : ''}
                    </div>
                </div>

                <div class="detail-section">
                    <h4>NLP Signal Meters</h4>
                    ${renderMeter('Evidence & Citations', nlp.evidence_score, false)}
                    ${renderMeter('Sensationalism / Clickbait', nlp.sensational_score, true)}
                    ${renderMeter('Loaded Framing / Bias Cues', nlp.bias_score, true)}
                    <p class="input-help"><strong>Tone:</strong> ${escapeHtml(nlp.bias_label)} · <strong>Topics:</strong> ${escapeHtml((nlp.topics || []).join(', '))}</p>
                    ${nlp.headline_gap_warning ? '<div class="callout-note warn">Headline is noticeably more sensational than the article body — read past the title.</div>' : ''}
                    ${(nlp.manipulation_tactics || []).length ? `<div class="tactic-chips">${nlp.manipulation_tactics.map((t) => `<span class="tactic-chip">${escapeHtml(t.tactic)}</span>`).join('')}</div>` : ''}
                </div>

                ${(nlp.extractive_summary || []).length ? `
                <div class="detail-section full-width">
                    <h4>Extractive Summary</h4>
                    <div class="summary-box">${escapeHtml(nlp.extractive_summary.join(' '))}</div>
                </div>` : ''}

                ${(nlp.claims || []).length ? `
                <div class="detail-section full-width">
                    <h4>Extracted Claims Worth Verifying</h4>
                    <ul class="clean-list">${nlp.claims.map((c) => `<li>${escapeHtml(c)}</li>`).join('')}</ul>
                </div>` : ''}
            </div>
        `;
    }

    if (result.analysis_type === 'video') {
        const stats = d.statistics || {};
        const ca = d.content_analysis || {};
        const cm = d.comment_analysis || {};
        const note = d.api_note ? `<div class="callout-note warn">${escapeHtml(d.api_note)}</div>` : '';
        return `
            ${note}
            <div class="video-banner">
                ${safeUrl(d.thumbnail_url) ? `<img src="${escapeHtml(safeUrl(d.thumbnail_url))}" alt="Video thumbnail">` : ''}
                <div>
                    <h4>${escapeHtml(result.title)}</h4>
                    <p style="margin:4px 0;color:var(--primary);font-weight:600">
                        ${safeUrl(d.channel_url) ? `<a href="${escapeHtml(safeUrl(d.channel_url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(d.channel_title)}</a>` : escapeHtml(d.channel_title)}
                    </p>
                    <div class="video-stats-row">
                        ${stats.views !== null && stats.views !== undefined ? `<span>${formatNumber(stats.views)} views</span>` : ''}
                        ${stats.likes !== null && stats.likes !== undefined ? `<span>${formatNumber(stats.likes)} likes</span>` : ''}
                        ${d.channel_subscribers !== null && d.channel_subscribers !== undefined ? `<span>${formatNumber(d.channel_subscribers)} subs</span>` : ''}
                        ${d.duration && d.duration !== 'N/A' ? `<span>${escapeHtml(d.duration)}</span>` : ''}
                        ${d.published_at ? `<span>${escapeHtml(formatDate(d.published_at))}</span>` : ''}
                    </div>
                </div>
            </div>

            <div class="result-grid">
                <div class="detail-section">
                    <h4>Content Signals</h4>
                    ${renderMeter('Sensationalism / Clickbait', ca.sensational_score, true)}
                    <div class="kv-list" style="margin-top:10px">
                        <div class="kv-row"><span class="kv-key">Topics</span><span class="kv-val">${escapeHtml((ca.topics || []).join(', '))}</span></div>
                        <div class="kv-row"><span class="kv-key">Framing</span><span class="kv-val">${escapeHtml(ca.bias_label)}</span></div>
                    </div>
                </div>

                <div class="detail-section">
                    <h4>Comment Sentiment</h4>
                    ${cm.analyzed_count > 0 ? `
                        <p class="input-help" style="margin-top:0">Analyzed ${escapeHtml(cm.analyzed_count)} top comments (${escapeHtml(cm.skepticism_count)} flagged skepticism/accuracy).</p>
                        <div class="sentiment-bar">
                            <div class="seg-pos" style="width:${cm.positive}%"></div>
                            <div class="seg-neu" style="width:${cm.neutral}%"></div>
                            <div class="seg-neg" style="width:${cm.negative}%"></div>
                        </div>
                        <div class="sentiment-legend">
                            <span class="text-success">${cm.positive}% Positive</span>
                            <span>${cm.neutral}% Neutral</span>
                            <span class="text-danger">${cm.negative}% Negative</span>
                        </div>
                    ` : '<p class="empty-note">Comment analysis requires YOUTUBE_API_KEY (or comments are disabled).</p>'}
                </div>

                ${(cm.samples || []).length ? `
                <div class="detail-section full-width">
                    <h4>Sample Comments</h4>
                    ${cm.samples.slice(0, 3).map((c) => `
                        <div class="comment-item">
                            <div class="comment-author">${escapeHtml(c.author)}</div>
                            <div>${escapeHtml(c.text)}</div>
                            <div class="comment-meta"><span>${formatNumber(c.likes)} likes</span><span>${escapeHtml(c.sentiment)}</span></div>
                        </div>
                    `).join('')}
                </div>` : ''}
            </div>
        `;
    }

    if (result.analysis_type === 'image') {
        const fi = d.file_info || {};
        const exif = d.exif_metadata || {};
        const ela = d.ela_forensics || {};
        const ocr = d.ocr || {};
        const rev = d.reverse_search_links || [];
        return `
            <div class="result-grid">
                <div class="detail-section">
                    <h4>File &amp; Integrity Hashes</h4>
                    <div class="kv-list">
                        <div class="kv-row"><span class="kv-key">Format</span><span class="kv-val">${escapeHtml(fi.format)} (${escapeHtml(fi.mode)})</span></div>
                        <div class="kv-row"><span class="kv-key">Dimensions</span><span class="kv-val">${escapeHtml(fi.dimensions)} px</span></div>
                        <div class="kv-row"><span class="kv-key">File Size</span><span class="kv-val">${escapeHtml(fi.size_kb)} KB</span></div>
                        <div class="kv-row"><span class="kv-key">Perceptual dHash</span><span class="kv-val mono-hash">${escapeHtml(fi.perceptual_dhash)}</span></div>
                        <div class="kv-row"><span class="kv-key">SHA-256</span><span class="kv-val mono-hash">${escapeHtml((fi.sha256 || '').slice(0, 20))}…</span></div>
                    </div>
                </div>

                <div class="detail-section">
                    <h4>EXIF &amp; ELA Forensics</h4>
                    <div class="kv-list">
                        <div class="kv-row"><span class="kv-key">Camera EXIF</span><span class="kv-val">${exif.has_exif ? escapeHtml([exif.camera_make, exif.camera_model].filter(Boolean).join(' ') || 'Present') : 'Not present'}</span></div>
                        <div class="kv-row"><span class="kv-key">Software Flags</span><span class="kv-val">${exif.editing_software_detected?.length ? escapeHtml(exif.editing_software_detected.join(', ')) : 'None detected'}</span></div>
                        <div class="kv-row"><span class="kv-key">AI Metadata</span><span class="kv-val">${exif.ai_metadata_detected?.length ? escapeHtml(exif.ai_metadata_detected.join(', ')) : 'None detected'}</span></div>
                        <div class="kv-row"><span class="kv-key">ELA Risk</span><span class="kv-val">${escapeHtml(ela.risk_level)} (mean ${escapeHtml(ela.mean_error)}, σ ${escapeHtml(ela.stddev_error)}${ela.hotspot_ratio ? `, hotspot ${escapeHtml(ela.hotspot_ratio)}×` : ''})</span></div>
                        <div class="kv-row"><span class="kv-key">C2PA Provenance</span><span class="kv-val">${d.provenance?.has_c2pa_credentials ? 'Detected' : 'None found'}</span></div>
                        ${exif.timestamp_modified ? `<div class="kv-row"><span class="kv-key">Timestamp Flag</span><span class="kv-val">Modified after capture</span></div>` : ''}
                    </div>
                    <p class="input-help">${escapeHtml(ela.caveat)}</p>
                    ${(d.similar_matches || []).length ? `<div class="callout-note warn">Matches prior analyzed image #${escapeHtml(d.similar_matches[0].id)} (${escapeHtml(d.similar_matches[0].match_type)}, distance ${escapeHtml(d.similar_matches[0].hamming_distance)}).</div>` : ''}
                </div>

                <div class="detail-section">
                    <h4>OCR Text Extraction</h4>
                    <p class="input-help" style="margin-top:0"><strong>${escapeHtml(ocr.engine)}:</strong> ${escapeHtml(ocr.note)}</p>
                    ${ocr.extracted_text ? `<pre style="white-space:pre-wrap;font-size:0.82rem;background:var(--surface);padding:10px;border-radius:6px;border:1px solid var(--border)">${escapeHtml(ocr.extracted_text)}</pre>` : ''}
                </div>

                <div class="detail-section">
                    <h4>Reverse Image Search</h4>
                    <p class="input-help" style="margin-top:0">Check where and when this image first appeared online:</p>
                    <div class="fact-check-links">
                        ${rev.map((r) => `<a href="${escapeHtml(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">${escapeHtml(r.name)}</a>`).join('')}
                    </div>
                </div>
            </div>
        `;
    }

    if (result.analysis_type === 'social') {
        const pa = d.pattern_analysis || {};
        const ca = d.chain_analysis || {};
        const ls = d.link_safety || {};
        return `
            <div class="result-grid">
                <div class="detail-section">
                    <h4>Chain Message Detection</h4>
                    ${renderMeter('Chain / Hoax Confidence', ca.confidence, true)}
                    <div class="kv-list" style="margin-top:10px">
                        <div class="kv-row"><span class="kv-key">Pattern Type</span><span class="kv-val">${escapeHtml(pa.pattern_type)}</span></div>
                        <div class="kv-row"><span class="kv-key">Risk Level</span><span class="kv-val">${escapeHtml(ca.risk_level)}</span></div>
                        <div class="kv-row"><span class="kv-key">Urgency Cues</span><span class="kv-val">${escapeHtml(pa.urgency_indicators)}</span></div>
                        <div class="kv-row"><span class="kv-key">Share Requests</span><span class="kv-val">${escapeHtml(pa.share_requests)}</span></div>
                        <div class="kv-row"><span class="kv-key">Hoax Phrases</span><span class="kv-val">${escapeHtml(pa.hoax_keywords)}</span></div>
                        <div class="kv-row"><span class="kv-key">KYC / Scam Cues</span><span class="kv-val">${escapeHtml(pa.scam_keywords || 0)}</span></div>
                    </div>
                </div>

                <div class="detail-section">
                    <h4>Link Safety Scan</h4>
                    <div class="kv-list">
                        <div class="kv-row"><span class="kv-key">URLs Found</span><span class="kv-val">${escapeHtml(ls.total_urls)}</span></div>
                        <div class="kv-row"><span class="kv-key">Trusted Domains</span><span class="kv-val">${ls.trusted_domains?.length ? escapeHtml(ls.trusted_domains.join(', ')) : 'None'}</span></div>
                        <div class="kv-row"><span class="kv-key">Shortened URLs</span><span class="kv-val">${ls.shortened_urls?.length || 0}</span></div>
                        <div class="kv-row"><span class="kv-key">Lookalike Links</span><span class="kv-val">${ls.lookalike_links?.length || 0}</span></div>
                        <div class="kv-row"><span class="kv-key">Suspicious Links</span><span class="kv-val">${ls.suspicious_links?.length || 0}</span></div>
                    </div>
                    ${(ls.suspicious_links || []).length ? `
                        <ul class="clean-list" style="margin-top:8px;color:var(--danger)">
                            ${ls.suspicious_links.map((s) => `<li>${escapeHtml(s.url)} — ${escapeHtml(s.reason)}</li>`).join('')}
                        </ul>
                    ` : ''}
                </div>

                ${(ca.characteristics || []).length ? `
                <div class="detail-section full-width">
                    <h4>Detected Misinformation Indicators</h4>
                    <ul class="clean-list">${ca.characteristics.map((c) => `<li>${escapeHtml(c)}</li>`).join('')}</ul>
                </div>` : ''}
            </div>
        `;
    }

    return '';
}

function renderResult(result) {
    state.lastResult = result;
    const container = document.getElementById('analysis-results');
    if (!container) return;

    const cred = result.credibility || { score: 0, label: 'Unknown', css_class: 'mixed', summary: '', factors: [] };
    const fcLinks = result.fact_check_links || [];
    const fcMatches = result.fact_check_matches || [];

    container.classList.remove('hidden');
    container.innerHTML = `
        <div class="result-card">
            <div class="result-top">
                ${renderGaugeSvg(cred.score)}
                <div class="result-title-area">
                    <div class="result-badges">
                        <span class="credibility-pill ${escapeHtml(cred.css_class)}">${escapeHtml(cred.label)}</span>
                        <span class="mode-pill">${escapeHtml(modeLabel(result.data_mode))}</span>
                        ${result.cached ? '<span class="mode-pill">Cached</span>' : ''}
                        <span class="mode-pill">#${escapeHtml(result.id)} · ${escapeHtml(formatDate(result.created_at))}</span>
                    </div>
                    <h3>${escapeHtml(result.title)}</h3>
                    <p class="result-summary">${escapeHtml(cred.summary)}</p>
                    <div class="result-toolbar">
                        <button type="button" class="btn btn--outline btn--sm" id="export-json-btn">Export JSON</button>
                        <a href="/api/history/${encodeURIComponent(result.id)}/report?format=md" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">Markdown Report</a>
                        <a href="/api/history/${encodeURIComponent(result.id)}/report?format=html" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">HTML Report</a>
                        <button type="button" class="btn btn--outline btn--sm" id="print-report-btn">Print</button>
                    </div>
                    <div class="feedback-row">
                        <span class="feedback-label">Was this assessment accurate?</span>
                        <button type="button" class="btn btn--outline btn--sm" data-feedback="accurate">Accurate</button>
                        <button type="button" class="btn btn--outline btn--sm" data-feedback="needs_review">Needs Review</button>
                        <button type="button" class="btn btn--outline btn--sm" data-feedback="inaccurate">Inaccurate</button>
                    </div>
                </div>
            </div>

            ${renderTypeDetails(result)}

            <div class="result-grid">
                <div class="detail-section full-width">
                    <h4>Score Breakdown (Base + Factors)</h4>
                    ${renderFactors(cred.factors)}
                </div>

                ${fcMatches.length ? `
                <div class="detail-section full-width">
                    <h4>Live Google Fact Check Matches</h4>
                    ${fcMatches.map((m) => `
                        <div class="comment-item">
                            <div class="comment-author">${escapeHtml(m.publisher || 'Fact-Checker')} — ${escapeHtml(m.rating || 'Reviewed')}</div>
                            <div>${escapeHtml(m.text)}</div>
                            ${safeUrl(m.url) ? `<a href="${escapeHtml(safeUrl(m.url))}" target="_blank" rel="noopener noreferrer">Read full fact-check</a>` : ''}
                        </div>
                    `).join('')}
                </div>` : ''}

                <div class="detail-section">
                    <h4>Recommended Actions</h4>
                    <ul class="clean-list">${(result.recommendations || []).map((r) => `<li>${escapeHtml(r)}</li>`).join('')}</ul>
                </div>

                <div class="detail-section">
                    <h4>How to Spot This Yourself</h4>
                    <ul class="clean-list">${(result.educational_tips || []).map((t) => `<li>${escapeHtml(t)}</li>`).join('')}</ul>
                </div>

                ${fcLinks.length ? `
                <div class="detail-section full-width">
                    <h4>Search Trusted Fact-Checkers for This Claim</h4>
                    <div class="fact-check-links">
                        ${fcLinks.map((l) => `<a href="${escapeHtml(safeUrl(l.search_url || l.url))}" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">${escapeHtml(l.name)}</a>`).join('')}
                    </div>
                </div>` : ''}
            </div>
        </div>
    `;

    document.getElementById('export-json-btn')?.addEventListener('click', exportCurrentJson);
    document.getElementById('print-report-btn')?.addEventListener('click', () => window.print());
    container.querySelectorAll('[data-feedback]').forEach((btn) => {
        btn.addEventListener('click', async () => {
            const verdict = btn.dataset.feedback;
            try {
                await apiJson(`/history/${encodeURIComponent(result.id)}/feedback`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ verdict }),
                });
                showToast(`Thanks! Feedback recorded: ${verdict}.`, 'success');
                container.querySelectorAll('[data-feedback]').forEach((b) => (b.disabled = true));
            } catch (err) {
                showToast(err.message, 'error');
            }
        });
    });

    container.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function exportCurrentJson() {
    if (!state.lastResult) return;
    const blob = new Blob([JSON.stringify(state.lastResult, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `vero-report-${state.lastResult.id || 'analysis'}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
}
