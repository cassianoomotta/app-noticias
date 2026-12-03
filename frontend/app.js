/* ==================================================
   RADAR GLOBAL — app.js v3.0
   - Hero card (primeiro card de Hoje)
   - Highlight de busca com <mark>
   - Notícias lidas via localStorage
   - Contagem nos filtros
   - Toast de erro visual
   - Animação fade-in no Load More
   - showError() integrado ao fluxo
   ================================================== */

const API_URL = '/api/news';
const REFRESH_INTERVAL_MS = 15 * 60 * 1000;
const STALE_AFTER_MS = 3 * REFRESH_INTERVAL_MS;
const MAX_FIELDS_PER_CLICK = 12;
const INITIAL_CARDS_PER_SECTION = 9;
const READ_KEY = 'rg_read_links';

// Mapeia tags às classes CSS
const TAG_MAP = {
    'urgente': 'tag-urgente',
    'guerra': 'tag-guerra',
    'diplomacia': 'tag-diplomacia',
    'crise': 'tag-crise',
    'mundo': 'tag-mundo',
    'brasil': 'tag-brasil',
    'urgent': 'tag-urgente',
    'war': 'tag-guerra',
    'diplomacy': 'tag-diplomacia',
    'crisis': 'tag-crise',
    'world': 'tag-mundo',
    'br': 'tag-brasil',
};

let allNews = [];
let filteredToday = [];
let filteredWeek = [];
let shownToday = INITIAL_CARDS_PER_SECTION;
let shownWeek = INITIAL_CARDS_PER_SECTION;
let activeFilter = 'focus';
let searchQuery = '';
let nextRefreshAt = null;
let countdownTimer = null;
let autoRefreshTimer = null;   // timer do ciclo automático
let feedMeta = null;
let inFlightLoad = null;
let manualRefresh = false;
const localTranslations = new Map();
let readLinks = new Set(JSON.parse(localStorage.getItem(READ_KEY) || '[]'));

/* ─── DOM Refs ─── */
const todayContainer = document.getElementById('today-news-container');
const weekContainer = document.getElementById('week-news-container');
const todayCount = document.getElementById('today-count');
const weekCount = document.getElementById('week-count');
const todayLoadMoreContainer = document.getElementById('today-load-more-container');
const weekLoadMoreContainer = document.getElementById('week-load-more-container');
const todayLoadMoreBtn = document.getElementById('today-load-more-btn');
const weekLoadMoreBtn = document.getElementById('week-load-more-btn');
const lastUpdateText = document.getElementById('last-update-text');
const statusUpdateText = document.getElementById('status-update-text');
const nextUpdateText = document.getElementById('next-update-text');
const searchInput = document.getElementById('search-input');
const currentDateEl = document.getElementById('current-date');
const footerYear = document.getElementById('footer-year');
const filterBtns = document.querySelectorAll('.filter-btn');
const refreshNowBtn = document.getElementById('refresh-now-btn');
const refreshIndicator = document.getElementById('refresh-indicator');
const radarContext = document.getElementById('radar-context');

/* ─── Init ─── */
document.addEventListener('DOMContentLoaded', () => {
    setCurrentDate();
    if (footerYear) footerYear.textContent = new Date().getFullYear();
    loadNews();

    // Inicia ciclo automático
    startAutoRefresh();

    // Filters
    filterBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            filterBtns.forEach(b => {
                b.classList.toggle('active', b === btn);
                b.setAttribute('aria-pressed', String(b === btn));
            });
            activeFilter = btn.dataset.filter;
            shownToday = INITIAL_CARDS_PER_SECTION;
            shownWeek = INITIAL_CARDS_PER_SECTION;
            applyFiltersAndRender();
        });
    });

    // Search
    searchInput.addEventListener('input', () => {
        searchQuery = searchInput.value.trim().toLowerCase();
        shownToday = INITIAL_CARDS_PER_SECTION;
        shownWeek = INITIAL_CARDS_PER_SECTION;
        applyFiltersAndRender();
    });

    // Load More
    todayLoadMoreBtn.addEventListener('click', () => {
        shownToday += INITIAL_CARDS_PER_SECTION;
        renderSection(filteredToday, todayContainer, shownToday, todayLoadMoreContainer, 'today', true);
    });

    weekLoadMoreBtn.addEventListener('click', () => {
        shownWeek += INITIAL_CARDS_PER_SECTION;
        renderSection(filteredWeek, weekContainer, shownWeek, weekLoadMoreContainer, 'week', true);
    });

    refreshNowBtn.addEventListener('click', refreshNow);
});

/* ─── Auto-refresh control ─── */
function startAutoRefresh() {
    if (autoRefreshTimer) clearInterval(autoRefreshTimer);
    autoRefreshTimer = setInterval(() => {
        if (!manualRefresh) loadNews();
    }, REFRESH_INTERVAL_MS);
}

async function refreshNow() {
    if (manualRefresh) return;
    manualRefresh = true;
    refreshNowBtn.disabled = true;
    refreshNowBtn.classList.add('loading');
    refreshIndicator.textContent = 'Verificando novidades…';
    const previousTime = feedMeta?.generated_at;
    const previousLinks = new Set(allNews.map(article => article.link));
    const translatorController = new AbortController();
    let browserTranslator;

    try {
        // Download de modelo em navegadores compatíveis exige o clique do visitante.
        const translatorReady = hasPendingTranslations() ? getBrowserTranslator(translatorController.signal) : null;
        const loaded = await loadNews();
        if (hasPendingTranslations()) {
            refreshIndicator.textContent = 'Traduzindo títulos e resumos pendentes…';
            browserTranslator = await (translatorReady || getBrowserTranslator(translatorController.signal));
        } else if (translatorReady) {
            translatorController.abort();
            browserTranslator = await translatorReady;
        }
        const translated = await translatePendingArticles(browserTranslator);
        const newCount = allNews.filter(article => !previousLinks.has(article.link)).length;
        const pending = pendingTranslations().length;
        const outcome = !loaded ? 'Consulta indisponível agora.' :
            newCount ? `${newCount} ${newCount === 1 ? 'notícia nova' : 'notícias novas'}.` :
                feedMeta?.generated_at !== previousTime ? 'Última publicação carregada.' : 'Nenhuma notícia nova publicada.';
        const translationStatus = [translated ? `${translated} ${translated === 1 ? 'texto traduzido' : 'textos traduzidos'}.` : '',
            pending ? `${pending} ${pending === 1 ? 'notícia ainda com tradução pendente' : 'notícias ainda com tradução pendente'}.` : ''];
        refreshIndicator.textContent = [outcome, ...translationStatus].filter(Boolean).join(' ');
    } catch (error) {
        console.warn('Falha na verificação manual:', error);
        refreshIndicator.textContent = 'Verificação indisponível agora. Tente novamente em instantes.';
    } finally {
        browserTranslator?.destroy?.();
        translatorController.abort();
        manualRefresh = false;
        refreshNowBtn.disabled = false;
        refreshNowBtn.classList.remove('loading');
        startAutoRefresh();
    }
}

function hasPendingTranslations() {
    return pendingTranslations().length > 0;
}

function pendingTranslations() {
    return allNews.filter(article => article.translation_pending?.length && isThisWeekOrToday(article.published));
}

async function getBrowserTranslator(signal) {
    if (!globalThis.Translator) return null;
    try {
        const languages = { sourceLanguage: 'en', targetLanguage: 'pt' };
        if (await Translator.availability(languages) === 'unavailable') return null;
        return await Translator.create({ ...languages, signal: AbortSignal.any([signal, AbortSignal.timeout(20000)]) });
    } catch (error) {
        return null;
    }
}

async function translateWithMyMemory(original) {
    if (new TextEncoder().encode(original).length > 500) return '';
    const params = new URLSearchParams({ q: original, langpair: 'en|pt-BR' });
    const res = await fetch(`https://api.mymemory.translated.net/get?${params}`, {
        signal: AbortSignal.timeout(5000),
        credentials: 'omit',
    });
    if (!res.ok) throw new Error(`Tradução indisponível (${res.status})`);
    const payload = await res.json();
    const translated = payload.responseData?.translatedText || '';
    if (Number(payload.responseStatus) !== 200 || /MYMEMORY WARNING/i.test(translated)) {
        throw new Error('Tradução temporariamente indisponível');
    }
    return translated;
}

function translationKey(article, field) {
    return JSON.stringify([article.link, field, article.originals?.[field] || article[field]]);
}

function applyLocalTranslations(articles) {
    for (const article of articles) {
        if (!article.translation_pending?.length) continue;
        article.translation_pending = article.translation_pending.filter(field => {
            const translated = localTranslations.get(translationKey(article, field));
            if (translated) article[field] = translated;
            return !translated;
        });
    }
    return articles;
}

async function translatePendingArticles(browserTranslator) {
    const pending = pendingTranslations();
    pending.sort((a, b) => Number(matchesFilter(b)) - Number(matchesFilter(a)) || parseDate(b.published) - parseDate(a.published));
    const fields = pending.flatMap(article => article.translation_pending.map(field => ({ article, field })))
        .slice(0, MAX_FIELDS_PER_CLICK);
    let translatedCount = 0;

    for (const { article, field } of fields) {
        if (field !== 'title' && field !== 'summary') continue;
        const original = article.originals?.[field] || article[field];
        try {
            const result = browserTranslator ?
                await browserTranslator.translate(original, { signal: AbortSignal.timeout(5000) })
                    .catch(() => translateWithMyMemory(original)) : await translateWithMyMemory(original);
            const translated = result.trim();
            if (translated && normalizeSearch(translated) !== normalizeSearch(original)) {
                localTranslations.set(translationKey(article, field), translated);
                applyLocalTranslations([article]);
                translatedCount++;
            }
        } catch (error) {
            console.warn('Tradução pendente permanece no idioma original:', error);
            break;
        }
    }
    if (translatedCount) applyFiltersAndRender();
    return translatedCount;
}



/* ─── Date Setup ─── */
function setCurrentDate() {
    const opts = { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' };
    currentDateEl.textContent = new Date().toLocaleDateString('pt-BR', opts);
}

/* ─── Fetch ─── */
const IS_GITHUB_PAGES = window.location.hostname.endsWith('github.io');

function loadNews() {
    if (!inFlightLoad) {
        inFlightLoad = requestNews().finally(() => { inFlightLoad = null; });
    }
    return inFlightLoad;
}

async function requestNews() {
    if (window.location.protocol === 'file:') {
        return loadFromCache();
    }

    if (IS_GITHUB_PAGES) {
        return loadFromCache();
    }

    try {
        const res = await fetch(API_URL, { cache: 'no-store', signal: AbortSignal.timeout(10000) });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (!Array.isArray(data) || !data.length) throw new Error('empty');
        allNews = applyLocalTranslations(data);
        loadSuccess({ fromStatic: false });
        return true;
    } catch (err) {
        console.warn('API indisponível, carregando cache estático:', err);
        return loadFromCache();
    }
}

async function fetchStaticMeta() {
    try {
        const res = await fetch(`./meta.json?t=${Date.now()}`, { cache: 'no-store', signal: AbortSignal.timeout(10000) });
        if (!res.ok) return null;
        return await res.json();
    } catch {
        return null;
    }
}

async function loadFromCache() {
    if (window.location.protocol !== 'file:') {
        try {
            const [res, meta] = await Promise.all([
                fetch(`./news_cache.json?t=${Date.now()}`, { cache: 'no-store', signal: AbortSignal.timeout(10000) }),
                fetchStaticMeta()
            ]);
            if (res.ok) {
                const data = await res.json();
                if (Array.isArray(data) && data.length > 0) {
                    allNews = applyLocalTranslations(data);
                    loadSuccess({ fromStatic: true, meta });
                    return true;
                }
            }
        } catch { }
    }

    if (allNews.length) {
        statusUpdateText.textContent = 'Consulta indisponível. Exibindo a última versão carregada.';
        return false;
    }

    if (typeof CACHED_NEWS !== 'undefined' && Array.isArray(CACHED_NEWS) && CACHED_NEWS.length > 0) {
        allNews = applyLocalTranslations(CACHED_NEWS);
        loadSuccess({ fromStatic: true });
        return false;
    }

    try {
        const res2 = await fetch('../backend/news_cache.json', { cache: 'no-store', signal: AbortSignal.timeout(10000) });
        const data = res2.ok ? await res2.json() : [];
        if (Array.isArray(data) && data.length) {
            allNews = applyLocalTranslations(data);
            loadSuccess({ fromStatic: true });
            return false;
        }
    } catch { }

    lastUpdateText.textContent = 'Coleta indisponível';
    statusUpdateText.textContent = 'Tente verificar novidades em alguns instantes.';
    showError(todayContainer);
    showError(weekContainer);
    return false;
}

function formatGeneratedAt(isoStr) {
    const d = parseDate(isoStr);
    if (!d) return '';
    const datePart = d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' });
    const timePart = d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
    return `${datePart} às ${timePart}`;
}

function loadSuccess({ fromStatic = false, meta = null } = {}) {
    const now = new Date();
    const generatedAt = parseDate(meta?.generated_at);
    const updateTime = now.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
    feedMeta = meta;

    if (fromStatic && generatedAt) {
        lastUpdateText.textContent = `Última coleta bem-sucedida · ${formatGeneratedAt(generatedAt)}`;
        statusUpdateText.textContent = meta.using_previous_feed ? 'A última tentativa reaproveitou a coleta anterior.' :
            now - generatedAt > STALE_AFTER_MS ? 'A coleta está atrasada. Exibindo a última edição disponível.' :
                'Coleta programada a cada 15 min';
    } else if (fromStatic) {
        lastUpdateText.textContent = 'Horário da coleta indisponível';
        statusUpdateText.textContent = 'Exibindo a última versão disponível.';
    } else {
        lastUpdateText.textContent = `Atualizado às ${updateTime}`;
        statusUpdateText.textContent = 'Status: Conectado e atualizando em tempo real';
    }

    nextRefreshAt = new Date(now.getTime() + REFRESH_INTERVAL_MS);
    startCountdown();
    applyFiltersAndRender();
}

/* ─── Countdown ─── */
function startCountdown() {
    if (countdownTimer) clearInterval(countdownTimer);
    countdownTimer = setInterval(() => {
        if (!nextRefreshAt) return;
        const diff = Math.max(0, nextRefreshAt - new Date());
        const m = Math.floor(diff / 60000);
        const s = Math.floor((diff % 60000) / 1000);
        nextUpdateText.textContent = `Próxima consulta em ${m}m ${String(s).padStart(2, '0')}s`;
        if (diff === 0) clearInterval(countdownTimer);
    }, 1000);
}

/* ─── Date Classification ─── */
function parseDate(dateStr) {
    if (!dateStr) return null;
    try {
        const d = new Date(dateStr);
        return isNaN(d.getTime()) ? null : d;
    } catch { return null; }
}

function isToday(dateStr) {
    const d = parseDate(dateStr);
    if (!d) return false;
    const now = new Date();
    const cutoff = new Date(now.getTime() - 24 * 60 * 60 * 1000);
    return d >= cutoff && d <= now;
}

function isThisWeek(dateStr) {
    const d = parseDate(dateStr);
    if (!d) return false;
    const now = new Date();
    const weekAgo = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
    return d >= weekAgo && d < new Date(now.getTime() - 24 * 60 * 60 * 1000);
}

/* ─── Filtering ─── */
function isThisWeekOrToday(dateStr) {
    return isToday(dateStr) || isThisWeek(dateStr);
}

function matchesFilter(article, filter = activeFilter) {
    const iran = article.iran_conflict === true;
    const brazilImpact = Boolean(article.brazil_impacts?.length);
    if (filter === 'all') return true;
    if (filter === 'focus') return iran || brazilImpact;
    if (filter === 'Iran') return iran;
    if (filter === 'BrazilImpact') return brazilImpact;
    if (filter === 'Guerras') return !iran && article.tags?.includes('guerra');
    return article.category?.includes(filter);
}

function normalizeSearch(value) {
    return value.normalize('NFC').replace(/(?<!\p{L})irã(?!\p{L})/giu, 'iran')
        .normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
}

function matchesSearch(article) {
    if (!searchQuery) return true;
    const haystack = normalizeSearch([article.title, article.summary, article.source,
        article.originals?.title, article.originals?.summary, article.brazil_impacts?.map(impact => impact.topic).join(' '),
    ].join(' '));
    return normalizeSearch(searchQuery).split(/\s+/).every(word => {
        if (/^(ira|iran)$/.test(word)) return /\b(iran|iranian[oa]?s?|tehran|teera|ormuz|hormuz)\b/.test(haystack);
        if (/^(ormuz|hormuz)$/.test(word)) return /\b(ormuz|hormuz)\b/.test(haystack);
        if (/^(teera|tehran)$/.test(word)) return /\b(tehran|teera)\b/.test(haystack);
        return haystack.includes(word);
    });
}

/* ─── Contagens por categoria ─── */
function updateFilterCounts(all) {
    filterBtns.forEach(btn => {
        const f = btn.dataset.filter;
        let badge = btn.querySelector('.filter-count');
        if (!badge) {
            badge = document.createElement('span');
            badge.className = 'filter-count';
            btn.appendChild(badge);
        }
        badge.textContent = all.filter(article => matchesFilter(article, f)).length;
    });
}

function applyFiltersAndRender() {
    const searched = allNews.filter(a => isThisWeekOrToday(a.published) && matchesSearch(a));
    updateFilterCounts(searched);
    radarContext.hidden = !['focus', 'BrazilImpact'].includes(activeFilter);

    const matching = searched.filter(a => matchesFilter(a));
    filteredToday = matching.filter(a => isToday(a.published));
    const weekArticles = matching.filter(a => isThisWeek(a.published) && !isToday(a.published));

    const sortByDate = arr => arr.sort((a, b) => {
        const da = parseDate(a.published);
        const db = parseDate(b.published);
        if (da && db) return db - da;
        if (da) return -1;
        if (db) return 1;
        return 0;
    });

    filteredToday = sortByDate(filteredToday);
    filteredWeek = sortByDate(weekArticles);

    todayCount.textContent = `${filteredToday.length} notícia${filteredToday.length !== 1 ? 's' : ''}`;
    weekCount.textContent = `${filteredWeek.length} notícia${filteredWeek.length !== 1 ? 's' : ''}`;

    renderSection(filteredToday, todayContainer, shownToday, todayLoadMoreContainer, 'today', false);
    renderSection(filteredWeek, weekContainer, shownWeek, weekLoadMoreContainer, 'week', false);
}

/* ─── Render Section ─── */
function renderSection(articles, container, shown, loadMoreContainer, sectionType, animate) {
    const previousCount = container.querySelectorAll('.news-card').length;
    container.innerHTML = '';

    if (articles.length === 0) {
        container.innerHTML = renderEmpty(sectionType);
        loadMoreContainer.style.display = 'none';
        return;
    }

    const slice = articles.slice(0, shown);
    const fragment = document.createDocumentFragment();

    slice.forEach((article, index) => {
        const isHero = (sectionType === 'today' && index === 0);
        const card = createCard(article, isHero);

        // Anima apenas os novos cards (load more)
        if (animate && index >= previousCount) {
            card.classList.add('animate-in');
            card.style.animationDelay = `${(index - previousCount) * 60}ms`;
        }

        fragment.appendChild(card);
    });

    container.appendChild(fragment);

    // Load more
    if (articles.length > shown) {
        const remaining = articles.length - shown;
        loadMoreContainer.style.display = 'flex';
        const btn = loadMoreContainer.querySelector('button');
        const label = sectionType === 'today' ? 'de hoje' : 'da semana';
        btn.textContent = `Ver mais ${remaining} notícia${remaining !== 1 ? 's' : ''} ${label}`;
    } else {
        loadMoreContainer.style.display = 'none';
    }
}

/* ─── Card Creation ─── */
function buildTagHtml(tagName) {
    const cssClass = TAG_MAP[tagName.toLowerCase()] || `tag-${tagName}`;
    const label = tagName.charAt(0).toUpperCase() + tagName.slice(1);
    return `<span class="tag ${cssClass}">${escapeHtml(label)}</span>`;
}

function highlightText(text) {
    if (!searchQuery || !text) return escapeHtml(text || '');
    const escaped = escapeHtml(text);
    const escapedQuery = escapeHtml(searchQuery).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return escaped.replace(new RegExp(`(${escapedQuery})`, 'gi'),
        '<mark class="search-highlight">$1</mark>');
}

function createCard(article, isHero = false) {
    const card = document.createElement('a');
    const hasImage = !!(article.image_url);
    const isRead = readLinks.has(article.link);

    // Classes do card
    let classes = 'news-card';
    if (isHero) classes += ' hero-card';
    if (hasImage) classes += ' has-image';
    if (!hasImage && isHero) classes += ' no-hero-image';
    if (isRead) classes += ' read';

    card.className = classes;
    card.href = article.link || '#';
    card.target = '_blank';
    card.rel = 'noopener noreferrer';

    // Marcar como lido ao clicar
    card.addEventListener('click', () => {
        if (article.link && article.link !== '#') {
            readLinks.add(article.link);
            localStorage.setItem(READ_KEY, JSON.stringify([...readLinks]));
            card.classList.add('read');
        }
    });

    const allTags = article.tags || [];
    const publishedAt = parseDate(article.published);
    const isRecent = publishedAt && Date.now() - publishedAt < 2 * 60 * 60 * 1000;
    const otherTags = allTags.filter(t => t !== 'urgente' && t !== 'urgent');
    const timeLabel = formatRelativeTime(article.published);

    const titleHtml = highlightText(article.title || 'Sem título');
    const summaryHtml = highlightText(article.summary || '');
    const impactNotes = (article.brazil_impacts || []).slice(0, 2).map(impact => {
        const label = impact.status === 'reported' ? 'Efeito relatado pela fonte' : 'Possível efeito no Brasil';
        return `<li><strong>${label}</strong> · ${escapeHtml(impact.topic)}</li>`;
    });
    const pendingTranslation = article.translation_pending?.length ?
        '<p class="card-note">Tradução pendente · texto original disponível</p>' : '';

    const imagePart = hasImage
        ? `<div class="card-image"><img src="${escapeHtml(article.image_url)}" alt="" loading="lazy" onerror="this.parentElement.remove();this.closest('.news-card').classList.remove('has-image','hero-card');"></div>`
        : '';

    const innerContent = `
        <div class="card-top">
            <div class="tag-list">
                ${isRecent ? '<span class="tag tag-recent">Recente</span>' : ''}
                ${otherTags.map(buildTagHtml).join('')}
            </div>
            ${timeLabel ? `<span class="time-pill">${timeLabel}</span>` : ''}
        </div>
        <h3 class="card-title">${titleHtml}</h3>
        ${summaryHtml ? `<p class="card-summary">${summaryHtml}</p>` : ''}
        ${pendingTranslation}
        ${impactNotes.length ? `<ul class="impact-notes">${impactNotes.join('')}</ul>` : ''}
        <div class="card-footer">
            <span class="source-name">${escapeHtml(article.source || 'Desconhecido')}</span>
            ${article.category ? `<span class="category-label">${escapeHtml(article.category)}</span>` : ''}
        </div>
    `;

    if (isHero && hasImage) {
        card.innerHTML = `
            ${imagePart}
            <div class="hero-body">${innerContent}</div>
        `;
    } else {
        card.innerHTML = `${imagePart}${innerContent}`;
    }

    return card;
}

/* ─── Toast ─── */
let toastTimeout = null;
function showToast(message, type = 'info') {
    const existing = document.querySelector('.toast');
    if (existing) existing.remove();
    if (toastTimeout) clearTimeout(toastTimeout);

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            ${type === 'error'
            ? '<circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>'
            : '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>'}
        </svg>
        <span>${escapeHtml(message)}</span>
    `;
    document.body.appendChild(toast);

    toastTimeout = setTimeout(() => {
        toast.classList.add('hiding');
        toast.addEventListener('animationend', () => toast.remove(), { once: true });
    }, 4500);
}

/* ─── Helpers ─── */
function formatRelativeTime(dateStr) {
    const d = parseDate(dateStr);
    if (!d) return '';
    const diff = Math.floor((new Date() - d) / 1000);
    if (diff < 60) return 'agora mesmo';
    if (diff < 3600) return `há ${Math.floor(diff / 60)}min`;
    if (diff < 86400) return `há ${Math.floor(diff / 3600)}h`;
    const days = Math.floor(diff / 86400);
    return `há ${days} dia${days > 1 ? 's' : ''}`;
}

function escapeHtml(str) {
    if (!str) return '';
    return str
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function renderEmpty(sectionType) {
    const isSearchActive = searchQuery.length > 0;
    const clearAction = isSearchActive
        ? `<span class="empty-action" onclick="clearSearch()">Limpar busca</span>`
        : '';

    const msgMap = {
        today: {
            icon: '📰',
            msg: isSearchActive
                ? `Nenhuma notícia de hoje encontrada para "<strong>${escapeHtml(searchQuery)}</strong>".`
                : 'Nenhuma notícia de hoje nesta categoria.'
        },
        week: {
            icon: '🗓️',
            msg: isSearchActive
                ? `Nenhuma notícia desta semana encontrada para "<strong>${escapeHtml(searchQuery)}</strong>".`
                : 'Nenhuma notícia desta semana nesta categoria.'
        }
    };
    const { icon, msg } = msgMap[sectionType] || { icon: '📰', msg: 'Nenhuma notícia encontrada.' };

    return `<div class="empty-state">
        <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 1-2 2Zm0 0a2 2 0 0 1-2-2v-9c0-1.1.9-2 2-2h2"/>
            <path d="M18 14h-8M15 18h-5M10 6h8v4h-8z"/>
        </svg>
        <p>${msg}</p>
        ${clearAction}
    </div>`;
}

function clearSearch() {
    searchInput.value = '';
    searchQuery = '';
    shownToday = INITIAL_CARDS_PER_SECTION;
    shownWeek = INITIAL_CARDS_PER_SECTION;
    applyFiltersAndRender();
}

function showError(container) {
    container.innerHTML = `<div class="empty-state">
        <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>
        </svg>
        <p>Não foi possível conectar ao servidor.<br>Verifique se o backend está ativo.</p>
    </div>`;
}
