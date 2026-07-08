'use strict';

const feedEl = document.getElementById('feed');
const updatedEl = document.getElementById('updatedAt');
const searchEl = document.getElementById('searchBox');
const refreshBtn = document.getElementById('refreshBtn');
const aiFiltersEl = document.getElementById('aiFilters');
const typeFiltersEl = document.getElementById('typeFilters');
const sortSelect = document.getElementById('sortSelect');
const sampleNote = document.getElementById('sampleNote');
const catchupSec = document.getElementById('catchupSec');
const catchupEl = document.getElementById('catchup');
const creditsEl = document.getElementById('credits');
const knownLinksEl = document.getElementById('knownLinks');
const heroStatsEl = document.getElementById('heroStats');
const settingsBtn = document.getElementById('settingsBtn');
const settingsDialog = document.getElementById('settingsDialog');
const blockedListEl = document.getElementById('blockedList');
const clearBlocksBtn = document.getElementById('clearBlocks');
const modelsTableBody = document.querySelector('#modelsTable tbody');
const modelsUpdated = document.getElementById('modelsUpdated');
const productsEl = document.getElementById('products');

const FAV_KEY = 'ai-now-favs';
const BLOCK_KEY = 'ai-now-blocked-sources';

let data = null;
let models = null;
let allItems = [];
let aiList = [];
let currentAI = 'all';
let currentType = 'all';
let currentQuery = '';
let favs = readSet(FAV_KEY);
let blocked = readSet(BLOCK_KEY);

const TYPE_LABEL = {
  release: '新機能',
  tips: 'Tips',
  compare: '比較',
  news: 'ニュース',
  video: '動画'
};

const AI_LABEL_FALLBACK = {
  claude: 'Claude',
  openai: 'OpenAI',
  gemini: 'Gemini',
  manus: 'Manus',
  deepseek: 'DeepSeek',
  grok: 'Grok',
  llama: 'Llama',
  mistral: 'Mistral'
};

function readSet(key) {
  try { return new Set(JSON.parse(localStorage.getItem(key) || '[]')); } catch (e) { return new Set(); }
}

function saveSet(key, set) {
  try { localStorage.setItem(key, JSON.stringify([...set])); } catch (e) {}
}

function escapeHtml(s) {
  return (s || '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function compactNumber(n) {
  if (!n && n !== 0) return '';
  return new Intl.NumberFormat('ja-JP', { notation: 'compact', maximumFractionDigits: 1 }).format(n);
}

function timeAgo(iso) {
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return '';
  const diff = Math.floor((Date.now() - t) / 1000);
  if (diff < 60) return 'たった今';
  if (diff < 3600) return `${Math.floor(diff / 60)}分前`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}時間前`;
  if (diff < 2592000) return `${Math.floor(diff / 86400)}日前`;
  return new Date(iso).toLocaleDateString('ja-JP');
}

function isNew(iso) {
  const t = new Date(iso).getTime();
  return !Number.isNaN(t) && Date.now() - t < 24 * 3600 * 1000;
}

function aiLabel(id) {
  const ai = aiList.find((x) => x.id === id);
  return ai ? ai.name.replace(' / Claude Code', '').replace(' / GPT / Codex', '') : (AI_LABEL_FALLBACK[id] || id);
}

function sourceKey(item) {
  return item.sourceId || item.sourceUrl || item.source || item.url;
}

function matchesFilters(item) {
  if (blocked.has(sourceKey(item))) return false;
  if (currentAI !== 'all' && !(item.aiTags || []).includes(currentAI)) return false;
  if (currentType === 'official' && item.credibility?.tier !== 'official') return false;
  if (currentType === 'fav' && !favs.has(item.id)) return false;
  if (!['all', 'official', 'fav'].includes(currentType) && item.type !== currentType) return false;
  if (currentQuery) {
    const hay = `${item.title || ''} ${item.summary || ''} ${item.source || ''} ${(item.aiTags || []).join(' ')}`.toLowerCase();
    if (!currentQuery.toLowerCase().split(/\s+/).every((w) => !w || hay.includes(w))) return false;
  }
  return true;
}

function sortedItems(items) {
  const list = [...items];
  if (sortSelect.value === 'score') {
    list.sort((a, b) => (b.credibility?.score || 0) - (a.credibility?.score || 0));
  } else if (sortSelect.value === 'engagement') {
    list.sort((a, b) => (b.engagementScore || 0) - (a.engagementScore || 0));
  } else {
    list.sort((a, b) => new Date(b.publishedAt) - new Date(a.publishedAt));
  }
  return list;
}

function renderAiFilters() {
  const counts = {};
  allItems.forEach((item) => (item.aiTags || []).forEach((id) => { counts[id] = (counts[id] || 0) + 1; }));
  const buttons = [`<button class="chip ${currentAI === 'all' ? 'is-active' : ''}" data-ai="all">All</button>`];
  aiList.forEach((ai) => {
    buttons.push(`<button class="chip ${currentAI === ai.id ? 'is-active' : ''}" data-ai="${escapeHtml(ai.id)}">${escapeHtml(aiLabel(ai.id))} <span>${counts[ai.id] || 0}</span></button>`);
  });
  aiFiltersEl.innerHTML = buttons.join('');
}

function renderStats() {
  const official = allItems.filter((x) => x.credibility?.tier === 'official').length;
  const creators = (data?.creators || []).length;
  heroStatsEl.innerHTML = `
    <div class="stat"><b>${allItems.length}</b><span>items</span></div>
    <div class="stat"><b>${official}</b><span>official</span></div>
    <div class="stat"><b>${creators}</b><span>creators</span></div>`;
}

function cardHTML(item) {
  const c = item.credibility || { tier: 'unknown', tierLabel: '未確認', score: 0 };
  const tags = (item.aiTags || []).map((id) => `<span class="tag">${escapeHtml(aiLabel(id))}</span>`).join('');
  const newBadge = isNew(item.publishedAt) ? '<span class="new-badge">NEW</span>' : '';
  const thumb = item.thumbnail ? `<img class="thumb" src="${escapeHtml(item.thumbnail)}" alt="" loading="lazy" onerror="this.remove()" />` : '';
  const summary = item.summary ? `<p class="summary">${escapeHtml(item.summary)}</p>` : '';
  const warn = c.warning ? `<div class="warn">${escapeHtml(c.warning)}</div>` : '';
  const favOn = favs.has(item.id);
  const metrics = item.metrics
    ? `<div class="metrics">再生 ${compactNumber(item.metrics.views)} ・ 登録 ${compactNumber(item.metrics.subscriberCount)} ・ 話題度 ${item.engagementScore || 0}</div>`
    : '';
  const region = item.sourceRegion === 'jp' ? '<span class="tag">JP</span>' : '<span class="tag">海外</span>';
  const translated = item.translated ? '<span class="tag">翻訳済み</span>' : '';
  const related = item.duplicateCount ? `<span class="tag">関連${item.duplicateCount}件</span>` : '';
  return `
    <a class="card" href="${escapeHtml(item.url)}" rel="noopener">
      ${thumb}
      <div class="card-body">
        <div class="card-top">
          <span class="badge ${escapeHtml(c.tier)}">${escapeHtml(c.tierLabel || c.tier)}</span>
          <span class="tag">${escapeHtml(TYPE_LABEL[item.type] || item.type || '情報')}</span>
          ${region}
          ${translated}
          ${related}
          <span class="tag">${escapeHtml(item.difficulty || 'general')}</span>
          ${newBadge}
        </div>
        <h2>${escapeHtml(item.title)}</h2>
        <div class="card-top">${tags}</div>
        ${summary}
        ${metrics}
        ${warn}
        <div class="card-meta">
          <span class="source">${escapeHtml(item.source || '')} ・ ${timeAgo(item.publishedAt)}</span>
          <span class="card-actions">
            <button class="mini-btn ${favOn ? 'is-on' : ''}" data-act="fav" data-id="${escapeHtml(item.id)}" title="お気に入り" aria-label="お気に入り">${favOn ? '♥' : '♡'}</button>
            <button class="mini-btn" data-act="share" data-id="${escapeHtml(item.id)}" title="共有" aria-label="共有">↗</button>
            <button class="mini-btn" data-act="block" data-id="${escapeHtml(item.id)}" title="このソースを隠す" aria-label="このソースを隠す">⊘</button>
          </span>
        </div>
      </div>
    </a>`;
}

function renderFeed() {
  renderAiFilters();
  const items = sortedItems(allItems.filter(matchesFilters));
  if (!items.length) {
    feedEl.innerHTML = '<div class="state">該当する情報がありません</div>';
    return;
  }
  feedEl.innerHTML = items.map(cardHTML).join('');
}

function renderCatchup() {
  const weekAgo = Date.now() - 7 * 86400000;
  const items = allItems
    .filter((it) => new Date(it.publishedAt).getTime() >= weekAgo)
    .sort((a, b) => ((b.engagementScore || b.credibility?.score || 0) - (a.engagementScore || a.credibility?.score || 0)))
    .slice(0, 3);
  if (!items.length) {
    catchupSec.style.display = 'none';
    return;
  }
  catchupSec.style.display = '';
  catchupEl.innerHTML = items.map((it) => `<a class="catch-card" href="${escapeHtml(it.url)}" rel="noopener"><strong>${escapeHtml(it.title)}</strong><span>${escapeHtml(it.source || '')} ・ ${escapeHtml(aiLabel((it.aiTags || [])[0] || ''))}</span></a>`).join('');
}

function renderCredits() {
  const creators = data?.creators || [];
  if (!creators.length) {
    creditsEl.innerHTML = '<div class="state">YouTube Data APIキーを設定すると、基準通過の発信者がここに表示されます。</div>';
    return;
  }
  creditsEl.innerHTML = creators.map((c) => `<a class="credit" href="${escapeHtml(c.url)}" rel="noopener">${escapeHtml(c.name)}<small>登録 ${compactNumber(c.subscriberCount)} ・ 動画 ${compactNumber(c.videoCount)}</small></a>`).join('');
}

function renderKnownLinks() {
  const links = [];
  Object.entries(data?.knownLinks || {}).forEach(([kind, rows]) => {
    rows.forEach((row) => links.push(`<a class="known-link" href="${escapeHtml(row.url)}" rel="noopener">${escapeHtml(row.label)}<small>${escapeHtml(kind)} ・ ${escapeHtml(row.tier)}</small></a>`));
  });
  knownLinksEl.innerHTML = links.join('') || '<div class="state">既知リンクは未設定です</div>';
}

function renderModels() {
  if (!models) return;
  modelsUpdated.textContent = models.updatedAt ? `検証: ${models.updatedAt}` : '';
  modelsTableBody.innerHTML = (models.models || []).map((m) => {
    const cls = m.status === 'needs_review' ? ' class="needs-review"' : '';
    return `<tr${cls}>
      <td>${escapeHtml(m.provider)}</td>
      <td><b>${escapeHtml(m.model)}</b></td>
      <td>${escapeHtml(m.context)}</td>
      <td>${escapeHtml(m.features)}</td>
      <td>${escapeHtml(m.pricing?.input || '')} / ${escapeHtml(m.pricing?.output || '')}</td>
      <td>${escapeHtml(m.release || '')}</td>
    </tr>`;
  }).join('');
  productsEl.innerHTML = (models.products || []).map((p) => `<div class="product"><h3>${escapeHtml(p.product)} <span class="tag">${escapeHtml(p.category)}</span></h3><p>${escapeHtml(p.features)} 料金: ${escapeHtml(p.pricing)} / リリース: ${escapeHtml(p.release)}</p></div>`).join('');
}

function renderBlockedList() {
  if (!blocked.size) {
    blockedListEl.innerHTML = '<div class="state">非表示のソースはありません</div>';
    return;
  }
  blockedListEl.innerHTML = [...blocked].map((key) => `<div class="blocked-item"><span>${escapeHtml(key)}</span><button class="mini-btn" data-unblock="${escapeHtml(key)}" type="button">×</button></div>`).join('');
}

async function load() {
  feedEl.innerHTML = '<div class="state">読み込み中...</div>';
  try {
    const res = await fetch('data/feed.json?_=' + Date.now());
    data = await res.json();
    allItems = data.items || [];
    aiList = data.ais || [];
    if (data.sample) sampleNote.style.display = ''; else sampleNote.style.display = 'none';
    if (data.updatedAt) updatedEl.textContent = '最終更新: ' + new Date(data.updatedAt).toLocaleString('ja-JP');
    renderStats();
    renderCatchup();
    renderCredits();
    renderKnownLinks();
    renderFeed();
  } catch (e) {
    feedEl.innerHTML = '<div class="state">feed.json の読み込みに失敗しました</div>';
  }
  try {
    const res = await fetch('data/models.json?_=' + Date.now());
    models = await res.json();
    renderModels();
  } catch (e) {
    modelsTableBody.innerHTML = '<tr><td colspan="6">models.json の読み込みに失敗しました</td></tr>';
  }
}

aiFiltersEl.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-ai]');
  if (!btn) return;
  currentAI = btn.dataset.ai;
  location.hash = currentAI === 'all' ? '#all' : `#${currentAI}`;
  renderFeed();
});

typeFiltersEl.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-type]');
  if (!btn) return;
  currentType = btn.dataset.type;
  typeFiltersEl.querySelectorAll('.chip').forEach((c) => c.classList.toggle('is-active', c === btn));
  renderFeed();
});

feedEl.addEventListener('click', async (e) => {
  const btn = e.target.closest('.mini-btn');
  if (!btn) return;
  e.preventDefault();
  e.stopPropagation();
  const item = allItems.find((it) => it.id === btn.dataset.id);
  if (!item) return;
  if (btn.dataset.act === 'fav') {
    if (favs.has(item.id)) favs.delete(item.id); else favs.add(item.id);
    saveSet(FAV_KEY, favs);
    renderFeed();
  }
  if (btn.dataset.act === 'share') {
    const payload = { title: item.title, text: `${item.title} | AI NOW`, url: item.url };
    if (navigator.share) {
      navigator.share(payload).catch(() => {});
    } else if (navigator.clipboard) {
      await navigator.clipboard.writeText(item.url).catch(() => {});
      btn.textContent = '✓';
      setTimeout(() => { btn.textContent = '↗'; }, 1000);
    }
  }
  if (btn.dataset.act === 'block') {
    blocked.add(sourceKey(item));
    saveSet(BLOCK_KEY, blocked);
    renderFeed();
  }
});

blockedListEl.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-unblock]');
  if (!btn) return;
  blocked.delete(btn.dataset.unblock);
  saveSet(BLOCK_KEY, blocked);
  renderBlockedList();
  renderFeed();
});

clearBlocksBtn.addEventListener('click', () => {
  blocked.clear();
  saveSet(BLOCK_KEY, blocked);
  renderBlockedList();
  renderFeed();
});

searchEl.addEventListener('input', () => {
  currentQuery = searchEl.value.trim();
  renderFeed();
});
sortSelect.addEventListener('change', renderFeed);
refreshBtn.addEventListener('click', load);
settingsBtn.addEventListener('click', () => {
  renderBlockedList();
  settingsDialog.showModal();
});

window.addEventListener('hashchange', () => {
  const hash = decodeURIComponent(location.hash.replace('#', '')) || 'all';
  currentAI = hash;
  renderFeed();
});

const initialHash = decodeURIComponent(location.hash.replace('#', ''));
if (initialHash) currentAI = initialHash;
load();

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('sw.js').catch(() => {});
  });
}
