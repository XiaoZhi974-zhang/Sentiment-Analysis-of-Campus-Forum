(function () {
  'use strict';

  const CM = window.CampusMind;
  const $ = function (id) { return document.getElementById(id); };

  const state = {
    all: [],
    sentiment: 'all',
    risk: 'all',
    source: 'all',
    search: '',
    visible: 30
  };

  // 「校园墙」是合并源：历史数据里的 huyou / shudong_ui 也归入校园墙
  const SOURCE_GROUP = { campus_wall: ['campus_wall', 'huyou', 'shudong_ui'] };

  function matches(post) {
    if (state.sentiment !== 'all' && post.sentiment !== state.sentiment) return false;
    if (state.risk !== 'all' && post.risk_level !== state.risk) return false;
    if (state.source !== 'all') {
      const xid = post.external_id || '';
      if (state.source === 'forum') {
        // 中财论坛：huyou 前缀 id（历史数据 source=huyou 也归入）
        if (xid.indexOf('huyou:') !== 0 && post.source !== 'huyou') return false;
      } else if (state.source === 'shudong') {
        // 中财树洞：ui 前缀 id（历史数据 source=shudong_ui 也归入）
        if (xid.indexOf('ui:') !== 0 && post.source !== 'shudong_ui') return false;
      } else {
        const accepted = SOURCE_GROUP[state.source] || [state.source];
        if (accepted.indexOf(post.source) === -1) return false;
      }
    }
    if (state.search) {
      const haystack = ((post.title || '') + ' ' + (post.content || '') + ' ' + (post.author || '')).toLowerCase();
      if (haystack.indexOf(state.search.toLowerCase()) === -1) return false;
    }
    return true;
  }

  function filtered() {
    return state.all.filter(matches);
  }

  // 帖子来源标签：狐友（中财论坛）用 external_id 前缀区分，树洞用 ui: 前缀
  function srcLabel(post) {
    const xid = post.external_id || '';
    if (xid.indexOf('huyou:') === 0) return '中财论坛';
    if (xid.indexOf('ui:') === 0) return '中财树洞';
    return CM.sourceLabel(post.source);
  }

  function card(post) {
    const sm = CM.sentimentMeta(post.sentiment);
    const rm = CM.riskMeta(post.risk_level);
    const initial = (post.author || '匿').slice(0, 1);
    const keywords = (post.keywords || []).slice(0, 5).map(function (word) {
      return '<span class="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-600 dark:bg-brand-500/15 dark:text-brand-400">' + CM.escapeHtml(word) + '</span>';
    }).join('');
    const link = post.url
      ? '<a href="' + CM.escapeHtml(post.url) + '" target="_blank" rel="noopener noreferrer" class="font-medium text-brand-500 hover:text-brand-600">查看原文</a>'
      : '';
    // 树洞帖：有卡片截图时提供「查看原帖」弹窗（和树洞里看到的一致）
    const xid = post.external_id || '';
    const cardBtn = (xid.indexOf('ui:') === 0 && post.has_card)
      ? '<button type="button" class="font-medium text-brand-500 hover:text-brand-600" data-card-id="' + post.id + '">查看原帖</button>'
      : '';
    return (
      '<article class="post-enter rounded-2xl border border-gray-200 bg-white p-5 shadow-card dark:border-gray-800 dark:bg-boxdark" data-click-post="' + post.id + '" style="cursor:pointer">' +
      '<div class="flex flex-wrap items-start justify-between gap-3">' +
      '<div class="flex min-w-0 items-center gap-3">' +
      '<span class="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-brand-50 text-sm font-semibold text-brand-500 dark:bg-brand-500/15 dark:text-brand-400">' + CM.escapeHtml(initial) + '</span>' +
      '<div class="min-w-0">' +
      '<p class="truncate text-sm font-medium text-gray-900 dark:text-white">' + CM.escapeHtml(post.author || '匿名') + '</p>' +
      '<p class="text-xs text-gray-500 dark:text-gray-400">' + CM.postTime(post) + ' · ' + CM.escapeHtml(srcLabel(post)) + '</p>' +
      '</div></div>' +
      '<div class="flex flex-wrap items-center gap-1.5">' +
      '<span class="rounded-full px-2 py-0.5 text-[11px] font-medium ' + sm.cls + '">' + sm.label + '</span>' +
      '<span class="rounded-full px-2 py-0.5 text-[11px] font-medium ' + rm.cls + '">' + rm.label + '</span>' +
      '</div></div>' +
      '<h3 class="mt-3 text-base font-medium leading-snug text-gray-900 dark:text-white">' + CM.escapeHtml(post.title) + '</h3>' +
      '<p class="mt-1.5 whitespace-pre-line text-sm leading-relaxed text-gray-600 dark:text-gray-300">' + CM.escapeHtml(post.content) + '</p>' +
      (keywords ? '<div class="mt-3 flex flex-wrap items-center gap-1.5">' + keywords + '</div>' : '') +
      '<div class="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-gray-100 pt-3 text-xs dark:border-gray-800">' +
      '<span class="text-gray-400 dark:text-gray-500">分析依据：' + CM.escapeHtml(post.reason || '—') + '</span>' +
      '<div class="flex items-center gap-3">' + cardBtn + link + '</div>' +
      '</div></article>'
    );
  }

  function render() {
    const list = $('feed-list');
    const items = filtered();
    $('feed-count').textContent = items.length + ' 条';
    if (!items.length) {
      list.innerHTML = '<div class="rounded-2xl border border-dashed border-gray-300 bg-white py-16 text-center text-sm text-gray-400 dark:border-gray-700 dark:bg-boxdark">没有符合条件的帖子，试试调整筛选条件</div>';
      $('load-more').classList.add('hidden');
      return;
    }
    list.innerHTML = items.slice(0, state.visible).map(card).join('');
    $('load-more').classList.toggle('hidden', items.length <= state.visible);
  }

  // 展示前按 external_id 去重（同一帖子因 OCR 变体可能重复入库，只显示最新一条）
  function dedupePosts(items) {
    const seen = {};
    return items.filter(function (p) {
      const key = p.external_id || (p.title || '') + '|' + (p.author || '');
      if (seen[key]) return false;
      seen[key] = true;
      return true;
    });
  }

  async function load() {
    try {
      const data = await CM.api('/api/posts?limit=200');
      state.all = dedupePosts(data.items);
      render();
    } catch (err) {
      $('feed-list').innerHTML = '<div class="rounded-2xl border border-danger-200 bg-danger-50 py-10 text-center text-sm text-danger-600 dark:border-danger-500/30 dark:bg-danger-500/10 dark:text-danger-500">加载失败，请确认后端已启动：' + CM.escapeHtml(err.message) + '</div>';
    }
  }

  function bindFilters() {
    // 点帖子卡片：狐友帖 → 新标签页打开原帖网页（openCard 内部跳转）；
    // 树洞帖 → 弹原帖截图（无截图的提示说明）；点「查看原文」链接直接开原帖。
    $('feed-list').addEventListener('click', function (event) {
      const btn = event.target.closest('[data-card-id]');
      if (btn) {
        const p = state.all.find(function (x) { return String(x.id) === String(btn.dataset.cardId); });
        if (p) CM.openCard(p);
        return;
      }
      const art = event.target.closest('article[data-click-post]');
      if (!art || event.target.closest('a')) return;
      const post = state.all.find(function (p) { return String(p.id) === String(art.dataset.clickPost); });
      if (!post) return;
      if (post.url) {
        CM.openCard(post);  // 狐友帖：新标签页打开原帖网页（openCard 内部跳转）
        return;
      }
      if ((post.external_id || '').indexOf('ui:') === 0) {
        CM.openCard(post);  // 有截图显示截图，无截图渲染文字卡片
      }
    });

    $('sentiment-tabs').addEventListener('click', function (event) {
      const button = event.target.closest('[data-sent]');
      if (!button) return;
      state.sentiment = button.dataset.sent;
      state.visible = 30;
      this.querySelectorAll('.filter-tab').forEach(function (tab) {
        const active = tab === button;
        tab.className = 'filter-tab rounded-md px-3 py-1.5 text-xs font-medium ' + (active
          ? 'bg-white text-gray-900 shadow-sm dark:bg-boxdark dark:text-white'
          : 'text-gray-500 dark:text-gray-400');
      });
      render();
    });

    $('filter-risk').addEventListener('change', function () {
      state.risk = this.value;
      state.visible = 30;
      render();
    });

    $('filter-source').addEventListener('change', function () {
      state.source = this.value;
      state.visible = 30;
      render();
    });

    let timer = null;
    $('filter-search').addEventListener('input', function () {
      const value = this.value;
      clearTimeout(timer);
      timer = setTimeout(function () {
        state.search = value.trim();
        state.visible = 30;
        render();
      }, 180);
    });

    $('load-more').addEventListener('click', function () {
      state.visible += 30;
      render();
    });
  }

  CM.onFeed(function (message) {
    if (!message.post) return;
    if (message.type === 'post_update') {
      // 爬虫点进详情补全正文后：原位替换，实时显示完整内容
      const idx = state.all.findIndex(function (item) { return item.id === message.post.id; });
      if (idx === -1) return;
      state.all[idx] = message.post;
      render();
      return;
    }
    if (message.type !== 'post') return;
    const exists = state.all.some(function (item) { return item.id === message.post.id; });
    if (exists) return;
    state.all.unshift(message.post);
    if (state.all.length > 300) state.all.length = 300;
    render();
  });

  bindFilters();
  load();
})();
