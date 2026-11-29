(function () {
  'use strict';

  const CM = window.CampusMind;
  const $ = function (id) { return document.getElementById(id); };

  const state = { all: [], filter: 'all', stats: null };

  function visibleItems() {
    return state.all.filter(function (post) {
      if (state.filter === 'all') return post.risk_level === 'high' || post.risk_level === 'medium';
      return post.risk_level === state.filter;
    });
  }

  function renderStats() {
    if (!state.stats) return;
    $('risk-stat-high').textContent = state.stats.risk_high;
    $('risk-stat-medium').textContent = state.stats.risk_medium;
    $('risk-stat-low').textContent = Math.max(0, state.stats.total - state.stats.risk_high - state.stats.risk_medium);
    CM.setRiskBadge(state.stats.risk_high);
  }

  function item(post) {
    const rm = CM.riskMeta(post.risk_level);
    const sm = CM.sentimentMeta(post.sentiment);
    const initial = (post.author || '匿').slice(0, 1);
    const keywords = (post.keywords || []).map(function (word) {
      return '<span class="rounded-full bg-gray-100 px-2 py-0.5 text-[11px] text-gray-600 dark:bg-white/10 dark:text-gray-300">' + CM.escapeHtml(word) + '</span>';
    }).join('');
    const link = post.url
      ? '<a href="' + CM.escapeHtml(post.url) + '" target="_blank" rel="noopener noreferrer" class="text-xs font-medium text-brand-500 hover:text-brand-600">查看原文</a>'
      : '';
    return (
      '<article class="rounded-2xl border border-gray-200 p-4 dark:border-gray-800" data-id="' + post.id + '">' +
      '<div class="flex flex-wrap items-start justify-between gap-3">' +
      '<div class="flex min-w-0 gap-3">' +
      '<span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-50 text-sm font-semibold text-brand-500 dark:bg-brand-500/15 dark:text-brand-400">' + CM.escapeHtml(initial) + '</span>' +
      '<div class="min-w-0">' +
      '<p class="text-xs text-gray-500 dark:text-gray-400">' + CM.escapeHtml(post.author || '匿名') + ' · ' + CM.fmtTime(post.created_at) + ' · ' + CM.escapeHtml(CM.sourceLabel(post.source)) + '</p>' +
      '<h4 class="mt-1 text-sm font-medium leading-snug text-gray-900 dark:text-white">' + CM.escapeHtml(post.title) + '</h4>' +
      '<p class="mt-1 line-clamp-3 text-xs leading-relaxed text-gray-600 dark:text-gray-300">' + CM.escapeHtml(post.content) + '</p>' +
      (keywords ? '<div class="mt-2 flex flex-wrap gap-1.5">' + keywords + '</div>' : '') +
      '</div></div>' +
      '<div class="flex flex-col items-end gap-1.5">' +
      '<span class="rounded-full px-2 py-0.5 text-[11px] font-medium ' + rm.cls + '">' + rm.label + '</span>' +
      '<span class="rounded-full px-2 py-0.5 text-[11px] ' + sm.cls + '">' + sm.label + '</span>' +
      '</div></div>' +
      '<div class="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-gray-100 pt-3 dark:border-gray-800">' +
      '<span class="text-xs text-gray-400 dark:text-gray-500">' + CM.escapeHtml(post.reason || '未命中词典') + '</span>' +
      '<div class="flex items-center gap-3">' + link +
      '<button type="button" class="handle-btn rounded-lg border border-gray-300 px-2.5 py-1 text-xs font-medium text-gray-600 transition hover:bg-gray-50 dark:border-gray-700 dark:text-gray-300 dark:hover:bg-white/5">标记已处理</button>' +
      '</div></div></article>'
    );
  }

  function renderKeywords() {
    const counter = {};
    state.all.forEach(function (post) {
      if (post.risk_level !== 'high' && post.risk_level !== 'medium') return;
      (post.keywords || []).forEach(function (word) {
        counter[word] = (counter[word] || 0) + 1;
      });
    });
    const entries = Object.keys(counter)
      .map(function (word) { return { word: word, n: counter[word] }; })
      .sort(function (a, b) { return b.n - a.n; })
      .slice(0, 8);
    const box = $('hot-keywords');
    if (!entries.length) {
      box.innerHTML = '<p class="text-sm text-gray-400">暂无统计数据</p>';
      return;
    }
    const max = entries[0].n;
    box.innerHTML = entries.map(function (entry) {
      const width = Math.max(8, Math.round((entry.n / max) * 100));
      return '<div>' +
        '<div class="flex items-center justify-between text-xs text-gray-600 dark:text-gray-300"><span>' + CM.escapeHtml(entry.word) + '</span><span>' + entry.n + '</span></div>' +
        '<div class="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-gray-100 dark:bg-white/10"><div class="h-full rounded-full bg-danger-500" style="width:' + width + '%"></div></div>' +
        '</div>';
    }).join('');
  }

  function render() {
    const items = visibleItems();
    const list = $('risk-list');
    if (!items.length) {
      list.innerHTML = '<p class="py-10 text-center text-sm text-gray-400">当前没有待跟进的风险帖子</p>';
    } else {
      list.innerHTML = items.map(item).join('');
    }
    renderKeywords();
  }

  async function loadStats() {
    try {
      state.stats = await CM.api('/api/stats/sentiment?hours=12');
      renderStats();
    } catch (err) {
      /* 静默失败，列表加载时会提示 */
    }
  }

  async function loadList() {
    try {
      const data = await CM.api('/api/posts?limit=200');
      state.all = data.items.filter(function (post) {
        return post.risk_level === 'high' || post.risk_level === 'medium';
      });
      render();
    } catch (err) {
      $('risk-list').innerHTML = '<p class="py-10 text-center text-sm text-danger-500">加载失败：' + CM.escapeHtml(err.message) + '</p>';
    }
  }

  async function handlePost(button) {
    const card = button.closest('[data-id]');
    if (!card) return;
    const id = card.dataset.id;
    const target = state.all.find(function (post) { return String(post.id) === String(id); });
    button.disabled = true;
    try {
      await CM.api('/api/posts/' + id + '/risk', { method: 'POST', body: { risk_level: 'low' } });
      state.all = state.all.filter(function (post) { return String(post.id) !== String(id); });
      if (state.stats && target) {
        if (target.risk_level === 'high') state.stats.risk_high = Math.max(0, state.stats.risk_high - 1);
        if (target.risk_level === 'medium') state.stats.risk_medium = Math.max(0, state.stats.risk_medium - 1);
      }
      renderStats();
      render();
      CM.toast('已标记为低风险并移出预警列表', 'success');
    } catch (err) {
      button.disabled = false;
      CM.toast('操作失败：' + err.message, 'error');
    }
  }

  $('risk-tabs').addEventListener('click', function (event) {
    const button = event.target.closest('[data-filter]');
    if (!button) return;
    state.filter = button.dataset.filter;
    this.querySelectorAll('.risk-tab').forEach(function (tab) {
      const active = tab === button;
      tab.className = 'risk-tab rounded-md px-3 py-1.5 text-xs font-medium ' + (active
        ? 'bg-white text-gray-900 shadow-sm dark:bg-boxdark dark:text-white'
        : 'text-gray-500 dark:text-gray-400');
    });
    render();
  });

  $('risk-list').addEventListener('click', function (event) {
    const button = event.target.closest('.handle-btn');
    if (button) handlePost(button);
  });

  CM.onFeed(function (message) {
    if (message.type !== 'post' || !message.post) return;
    const post = message.post;
    if (post.risk_level !== 'high' && post.risk_level !== 'medium') return;
    if (state.all.some(function (item) { return item.id === post.id; })) return;
    state.all.unshift(post);
    if (state.stats && post.risk_level === 'high') {
      state.stats.risk_high += 1;
      state.stats.total += 1;
    }
    renderStats();
    render();
  });

  loadStats();
  loadList();
})();
