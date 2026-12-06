/* 心屿 CampusMind —— 公共壳、主题、实时连接与工具函数 */
(function () {
  'use strict';

  const NAV = [
    { key: 'home', href: 'index.html', label: '总览', icon: 'grid' },
    { key: 'feed', href: 'feed.html', label: '校园墙实时流', icon: 'pulse' },
    { key: 'risk', href: 'risk.html', label: '风险预警', icon: 'shield' },
    { key: 'analysis', href: 'analysis.html', label: '深度分析', icon: 'sparkles' },
    { key: 'counsel', href: 'counsel.html', label: 'AI 心理支持', icon: 'chat' },
    { key: 'appointment', href: 'appointment.html', label: '预约心理老师', icon: 'calendar' }
  ];

  const ICONS = {
    grid: '<path stroke-linecap="round" stroke-linejoin="round" d="M3.75 6A2.25 2.25 0 016 3.75h2.25A2.25 2.25 0 0110.5 6v2.25a2.25 2.25 0 01-2.25 2.25H6A2.25 2.25 0 013.75 8.25V6zM3.75 15.75A2.25 2.25 0 016 13.5h2.25a2.25 2.25 0 012.25 2.25V18a2.25 2.25 0 01-2.25 2.25H6A2.25 2.25 0 013.75 18v-2.25zM13.5 6a2.25 2.25 0 012.25-2.25H18A2.25 2.25 0 0120.25 6v2.25A2.25 2.25 0 0118 10.5h-2.25a2.25 2.25 0 01-2.25-2.25V6zM13.5 15.75a2.25 2.25 0 012.25-2.25H18a2.25 2.25 0 012.25 2.25V18A2.25 2.25 0 0118 20.25h-2.25A2.25 2.25 0 0113.5 18v-2.25z"/>',
    pulse: '<path stroke-linecap="round" stroke-linejoin="round" d="M3.75 12h3l2.25-7.5 4.5 15 2.25-7.5h4.5"/>',
    shield: '<path stroke-linecap="round" stroke-linejoin="round" d="M9 12.75L11.25 15 15 9.75m-3-7.036A11.959 11.959 0 013.598 6 11.99 11.99 0 003 9.749c0 5.592 3.824 10.29 9 11.623 5.176-1.332 9-6.03 9-11.622 0-1.31-.21-2.571-.598-3.751h-.152c-3.196 0-6.1-1.248-8.25-3.285z"/>',
    sparkles: '<path stroke-linecap="round" stroke-linejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09zM18.259 8.715L18 9.75l-.259-1.035a3.375 3.375 0 00-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 002.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 002.456 2.456L21.75 6l-1.035.259a3.375 3.375 0 00-2.456 2.456zM16.894 20.567L16.5 21.75l-.394-1.183a2.25 2.25 0 00-1.423-1.423L13.5 18.75l1.183-.394a2.25 2.25 0 001.423-1.423l.394-1.183.394 1.183a2.25 2.25 0 001.423 1.423l1.183.394-1.183.394a2.25 2.25 0 00-1.423 1.423z"/>',
    chat: '<path stroke-linecap="round" stroke-linejoin="round" d="M8.625 12a.375.375 0 11-.75 0 .375.375 0 01.75 0zm3.75 0a.375.375 0 11-.75 0 .375.375 0 01.75 0zm3.75 0a.375.375 0 11-.75 0 .375.375 0 01.75 0z"/><path stroke-linecap="round" stroke-linejoin="round" d="M21 12c0 4.556-4.03 8.25-9 8.25a9.764 9.764 0 01-2.555-.337A5.972 5.972 0 015.41 20.97a5.969 5.969 0 01-.474-.065 4.48 4.48 0 00.978-2.025c.09-.457-.133-.901-.467-1.226C3.93 16.178 3 14.189 3 12c0-4.556 4.03-8.25 9-8.25s9 3.694 9 8.25z"/>',
    calendar: '<path stroke-linecap="round" stroke-linejoin="round" d="M6.75 3v2.25M17.25 3v2.25M3 18.75V7.5a2.25 2.25 0 012.25-2.25h13.5A2.25 2.25 0 0121 7.5v11.25m-18 0A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75m-18 0v-7.5A2.25 2.25 0 015.25 9h13.5A2.25 2.25 0 0121 11.25v7.5"/>',
    menu: '<path stroke-linecap="round" stroke-linejoin="round" d="M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25h16.5"/>',
    close: '<path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/>'
  };

  const SENTIMENT = {
    positive: { label: '正向', cls: 'bg-success-50 text-success-700 dark:bg-success-500/15 dark:text-success-500', color: '#12b76a' },
    neutral: { label: '中性', cls: 'bg-gray-100 text-gray-600 dark:bg-white/10 dark:text-gray-300', color: '#98a2b3' },
    negative: { label: '负向', cls: 'bg-danger-50 text-danger-700 dark:bg-danger-500/15 dark:text-danger-500', color: '#f04438' }
  };

  const RISK = {
    high: { label: '高风险', cls: 'bg-danger-500 text-white', color: '#f04438' },
    medium: { label: '中风险', cls: 'bg-warning-500 text-white', color: '#f79009' },
    low: { label: '低风险', cls: 'bg-gray-100 text-gray-600 dark:bg-white/10 dark:text-gray-300', color: '#98a2b3' }
  };

  const SOURCE = { campus_wall: '校园墙', huyou: '中财论坛', shudong_ui: '中财树洞', seed: '演示数据' };

  function icon(name, cls) {
    return '<svg class="' + (cls || 'h-5 w-5') + '" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7">' + (ICONS[name] || '') + '</svg>';
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function renderText(text) {
    return String(text || '')
      .split(/\n+/)
      .map(function (line) { return '<p>' + escapeHtml(line) + '</p>'; })
      .join('');
  }

  function fmtTime(iso) {
    if (!iso) return '';
    const date = new Date(iso);
    if (isNaN(date.getTime())) return String(iso);
    const now = new Date();
    const pad = function (n) { return String(n).padStart(2, '0'); };
    const hm = pad(date.getHours()) + ':' + pad(date.getMinutes());
    if (date.toDateString() === now.toDateString()) return hm;
    return pad(date.getMonth() + 1) + '-' + pad(date.getDate()) + ' ' + hm;
  }

  function postTime(post) {
    const valid = value => typeof value === 'string' && value.trim() && Number.isFinite(new Date(value).getTime());
    const published = post.source !== 'baidu' && valid(post.published_at) ? post.published_at : null;
    const collected = valid(post.created_at) ? post.created_at : null;
    const iso = published || collected;
    if (!iso) return '时间未知';
    const format = value => new Date(value).toLocaleString('zh-CN', {hour12:false});
    const label = published ? (['mock','seed'].includes(post.source) ? '模拟发布于 ' : '发布于 ') : '采集于 ';
    const title = collected ? '采集时间：' + format(collected) + (published ? '' : '；数据源未提供有效发帖时间') : '采集时间未知';
    return '<time datetime="' + escapeHtml(iso) + '" title="' + escapeHtml(title) + '">' + escapeHtml(label + format(iso)) + '</time>';
  }

  function sentimentMeta(value) {
    return SENTIMENT[value] || SENTIMENT.neutral;
  }

  function riskMeta(value) {
    return RISK[value] || RISK.low;
  }

  function sourceLabel(value) {
    return SOURCE[value] || value || '未知来源';
  }

  async function api(path, options) {
    const opts = Object.assign({ headers: { 'Content-Type': 'application/json' } }, options || {});
    if (opts.body && typeof opts.body !== 'string') {
      opts.body = JSON.stringify(opts.body);
    }
    const response = await fetch(path, opts);
    const data = await response.json().catch(function () { return null; });
    if (!response.ok) {
      const detail = data && data.detail ? data.detail : '请求失败（' + response.status + '）';
      throw new Error(detail);
    }
    return data;
  }

  // ---------- 主题 ----------
  function applyTheme() {
    const saved = localStorage.getItem('cm-theme');
    if (saved === 'dark' || (!saved && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
      document.documentElement.classList.add('dark');
    }
  }

  function toggleTheme() {
    const dark = document.documentElement.classList.toggle('dark');
    localStorage.setItem('cm-theme', dark ? 'dark' : 'light');
  }

  // ---------- Toast ----------
  function ensureToastRoot() {
    let root = document.getElementById('toast-root');
    if (!root) {
      root = document.createElement('div');
      root.id = 'toast-root';
      root.className = 'pointer-events-none fixed right-4 top-20 z-[100] flex w-[calc(100%-2rem)] max-w-sm flex-col gap-2';
      document.body.appendChild(root);
    }
    return root;
  }

  function toast(message, type) {
    const root = ensureToastRoot();
    const palette = {
      success: 'border-success-500 bg-white text-gray-800 dark:bg-boxdark dark:text-gray-100',
      error: 'border-danger-500 bg-white text-gray-800 dark:bg-boxdark dark:text-gray-100',
      info: 'border-brand-500 bg-white text-gray-800 dark:bg-boxdark dark:text-gray-100'
    };
    const el = document.createElement('div');
    el.className = 'pointer-events-auto rounded-xl border-l-4 px-4 py-3 text-sm shadow-theme-md ' + (palette[type] || palette.info);
    el.innerHTML = escapeHtml(message);
    root.appendChild(el);
    setTimeout(function () {
      el.style.transition = 'opacity .3s ease, transform .3s ease';
      el.style.opacity = '0';
      el.style.transform = 'translateY(-6px)';
      setTimeout(function () { el.remove(); }, 320);
    }, 3200);
  }

  // ---------- 实时连接 ----------
  const feed = {
    ws: null,
    handlers: new Set(),
    retries: 0,
    pingTimer: null,
    connected: false
  };

  function setWsState(connected) {
    const dot = document.getElementById('ws-dot');
    const text = document.getElementById('ws-text');
    if (!dot || !text) return;
    dot.className = 'h-2 w-2 rounded-full ' + (connected ? 'bg-success-500 live-dot' : 'bg-gray-300');
    text.textContent = connected ? '实时连接' : '重连中…';
    text.className = connected ? 'text-success-600 dark:text-success-500' : 'text-gray-500 dark:text-gray-400';
  }

  function connectFeed() {
    if (feed.ws && (feed.ws.readyState === WebSocket.OPEN || feed.ws.readyState === WebSocket.CONNECTING)) return;
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    let ws;
    try {
      ws = new WebSocket(proto + '://' + location.host + '/ws/feed');
    } catch (err) {
      return;
    }
    feed.ws = ws;
    ws.onopen = function () {
      feed.connected = true;
      feed.retries = 0;
      setWsState(true);
      clearInterval(feed.pingTimer);
      feed.pingTimer = setInterval(function () {
        try { ws.send('ping'); } catch (err) { /* ignore */ }
      }, 25000);
    };
    ws.onmessage = function (event) {
      let message;
      try { message = JSON.parse(event.data); } catch (err) { return; }
      onFeedMessage(message);
    };
    ws.onclose = function () {
      feed.connected = false;
      setWsState(false);
      clearInterval(feed.pingTimer);
      feed.ws = null;
      const delay = Math.min(15000, 1200 * (feed.retries + 1));
      feed.retries += 1;
      setTimeout(connectFeed, delay);
    };
    ws.onerror = function () {
      try { ws.close(); } catch (err) { /* ignore */ }
    };
  }

  function onFeedMessage(message) {
    if (message.type === 'post' && message.post && message.post.risk_level === 'high') {
      bumpRiskBadge(1);
    }
    if (message.type === 'probe' || message.type === 'status' || message.type === 'error') {
      updateProbeFromEvent(message);
    }
    feed.handlers.forEach(function (handler) {
      try { handler(message); } catch (err) { console.error(err); }
    });
  }

  let riskCount = null;

  function bumpRiskBadge(delta) {
    const badge = document.getElementById('risk-badge');
    if (!badge) return;
    riskCount = Math.max(0, (riskCount || 0) + delta);
    if (riskCount > 0) {
      badge.textContent = riskCount > 99 ? '99+' : String(riskCount);
      badge.classList.remove('hidden');
    }
  }

  function setRiskBadge(count) {
    riskCount = count || 0;
    const badge = document.getElementById('risk-badge');
    if (!badge) return;
    if (riskCount > 0) {
      badge.textContent = riskCount > 99 ? '99+' : String(riskCount);
      badge.classList.remove('hidden');
    } else {
      badge.classList.add('hidden');
    }
  }

  // ---------- 探针状态 ----------
  function setProbeStatus(status) {
    if (!status) return;
    const dot = document.getElementById('probe-dot');
    const state = document.getElementById('probe-state');
    const detail = document.getElementById('probe-detail');
    const running = !!status.running;
    if (dot) dot.className = 'h-2 w-2 rounded-full ' + (running ? 'bg-success-500 live-dot' : 'bg-gray-300');
    if (state) {
      state.textContent = running ? '运行中' : '已停止';
      state.className = running ? 'text-success-600 dark:text-success-500' : 'text-gray-500 dark:text-gray-400';
    }
    if (detail) {
      if (running) {
        const last = status.last_status || {};
        const bits = [sourceLabel(status.source)];
        if (status.interval) bits.push('每 ' + Math.round(status.interval) + 's');
        if (last.latency_ms != null) bits.push('延迟 ' + last.latency_ms + 'ms');
        detail.textContent = bits.join(' · ');
      } else {
        detail.textContent = status.message || '探针未启动';
      }
    }
  }

  function updateProbeFromEvent(message) {
    if (message.type === 'status') {
      setProbeStatus({
        running: true,
        source: message.source,
        interval: 0,
        last_status: message
      });
      return;
    }
    if (message.type === 'probe') {
      if (message.running) {
        setProbeStatus({ running: true, source: message.source, interval: message.interval, last_status: {} });
      } else {
        setProbeStatus({ running: false, message: message.message || '探针已停止' });
      }
      return;
    }
    if (message.type === 'error') {
      const detail = document.getElementById('probe-detail');
      if (detail) detail.textContent = '抓取异常，自动重试中…';
    }
  }

  async function refreshProbeStatus() {
    try {
      const status = await api('/api/probe/status');
      setProbeStatus(status);
    } catch (err) {
      const detail = document.getElementById('probe-detail');
      if (detail) detail.textContent = '后端未连接';
    }
  }

  // ---------- 原帖卡片（树洞截图弹窗 / 狐友帖跳转原帖网页） ----------
  function openCard(post) {
    if (!post || !post.id) return;
    const isHuyou = (post.external_id || '').indexOf('huyou:') === 0;
    if (isHuyou && post.url) {
      // 狐友是网站：点击帖子直接在新标签页打开原帖网页，不再弹窗
      window.open(post.url, '_blank', 'noopener');
      return;
    }
    const overlay = document.createElement('div');
    overlay.className = 'fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-6';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-label', '帖子详情');
    overlay.innerHTML =
      '<div class="relative max-h-[90vh] w-[540px] max-w-full overflow-auto rounded-2xl bg-white shadow-2xl dark:bg-boxdark">' +
      '<div class="card-body px-5 py-4"><p class="text-sm text-gray-400">加载中…</p></div>' +
      '<button type="button" class="absolute right-3 top-3 flex h-8 w-8 items-center justify-center rounded-full bg-black/50 text-base text-white hover:bg-black/70" aria-label="关闭">✕</button>' +
      '</div>';
    function close() {
      overlay.remove();
      document.removeEventListener('keydown', onEsc);
    }
    function onEsc(e) {
      if (e.key === 'Escape') close();
    }
    overlay.addEventListener('click', function (e) {
      if (e.target === overlay) close();
    });
    overlay.querySelector('button').addEventListener('click', close);
    document.addEventListener('keydown', onEsc);
    document.body.appendChild(overlay);
    const body = overlay.querySelector('.card-body');

    if (isHuyou) {
      // 狐友帖：正文用库内全文，评论实时拉取狐友公开接口
      api('/api/posts/' + post.id + '/detail').then(function (data) {
        const p = data.post || post;
        const comments = data.comments;
        const circleUrl = data.circle_url || p.url;
        let chtml;
        if (comments === null) {
          chtml = '<p class="text-xs text-gray-400">评论加载失败</p>';
        } else if (!comments.length) {
          chtml = '<p class="text-xs text-gray-400">暂无评论</p>';
        } else {
          chtml = comments.slice(0, 30).map(function (c) {
            return '<div class="border-t border-gray-100 py-2 dark:border-gray-800">' +
              '<b class="text-xs text-gray-700 dark:text-gray-200">' + escapeHtml(c.author || '匿名') + '</b>' +
              '<p class="mt-0.5 whitespace-pre-line text-xs text-gray-600 dark:text-gray-300">' + escapeHtml(c.content) + '</p></div>';
          }).join('');
        }
        body.innerHTML =
          '<div class="flex items-center justify-between gap-2">' +
          '<p class="text-sm font-semibold text-gray-800 dark:text-gray-100">' + escapeHtml(p.author || '匿名') + '</p>' +
          '<a href="' + escapeHtml(circleUrl) + '" target="_blank" rel="noopener noreferrer" class="text-xs font-medium text-brand-500 hover:text-brand-600">在狐友打开 ↗</a>' +
          '</div>' +
          '<p class="mt-0.5 text-xs text-gray-400">' + escapeHtml((p.published_at || '').slice(0, 19).replace('T', ' ')) + '</p>' +
          '<p class="mt-3 whitespace-pre-line text-sm leading-relaxed text-gray-700 dark:text-gray-200">' + escapeHtml(p.content || '') + '</p>' +
          '<h4 class="mt-4 text-xs font-semibold text-gray-500 dark:text-gray-400">评论</h4>' + chtml;
      }).catch(function () {
        body.innerHTML = '<p class="text-sm text-gray-500">详情加载失败，请稍后重试。</p>' +
          '<a href="' + escapeHtml(post.url) + '" target="_blank" rel="noopener noreferrer" class="text-sm font-medium text-brand-500">在狐友打开 ↗</a>';
      });
      return;
    }

    // 树洞帖：有截图 → 显示原帖截图；无截图（历史帖）→ 渲染文字卡片
    body.innerHTML = post.has_card
      ? '<img src="/api/posts/' + post.id + '/card" alt="树洞原帖截图" class="block w-full" style="margin:0 -20px;width:calc(100% + 40px)">'
      : '<p class="text-sm font-semibold text-gray-800 dark:text-gray-100">' + escapeHtml(post.author || '匿名') + '</p>' +
        '<p class="mt-0.5 text-xs text-gray-400">' + escapeHtml((post.published_at || '').slice(0, 19).replace('T', ' ') || '时间未知') + '</p>' +
        '<h3 class="mt-3 whitespace-pre-line text-base font-medium leading-relaxed text-gray-900 dark:text-gray-50">' + escapeHtml(post.title || '') + '</h3>' +
        '<p class="mt-2 whitespace-pre-line text-sm leading-relaxed text-gray-600 dark:text-gray-300">' + escapeHtml(post.content || '') + '</p>' +
        '<p class="mt-4 border-t border-gray-100 pt-2 text-xs text-gray-400 dark:border-gray-800">该帖暂无原帖截图（截图功能上线前的历史帖），展示为文字内容。</p>';
  }

  // ---------- 页面壳 ----------
  function buildShell() {
    const page = document.body.dataset.page || 'home';
    const title = document.body.dataset.title || '总览';
    const subtitle = document.body.dataset.subtitle || '';
    const layout = document.getElementById('layout');
    const content = document.getElementById('page-content');
    if (!layout || !content) return;

    const navHtml = NAV.map(function (item) {
      const badge = item.key === 'risk'
        ? '<span id="risk-badge" class="ml-auto hidden rounded-full bg-danger-500 px-1.5 py-0.5 text-[10px] font-semibold text-white"></span>'
        : '';
      return '<a href="' + item.href + '" class="nav-item ' + (item.key === page ? 'nav-item-active' : '') + '">'
        + icon(item.icon, 'h-5 w-5 shrink-0')
        + '<span>' + item.label + '</span>' + badge + '</a>';
    }).join('');

    layout.innerHTML = [
      '<div id="sidebar-backdrop" class="fixed inset-0 z-40 hidden bg-gray-900/50 backdrop-blur-sm lg:hidden"></div>',
      '<aside id="sidebar" class="fixed left-0 top-0 z-50 flex h-screen w-[290px] -translate-x-full flex-col border-r border-gray-200 bg-white px-5 transition-transform duration-300 dark:border-gray-800 dark:bg-boxdark lg:translate-x-0">',
      '  <a href="index.html" class="flex items-center gap-3 py-5">',
      '    <span class="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-500 text-white shadow-theme-md">',
      '      <svg class="h-6 w-6" viewBox="0 0 24 24" fill="currentColor"><path d="M11.645 20.91l-.007-.003-.022-.012a15.247 15.247 0 01-.383-.218 25.18 25.18 0 01-4.244-3.17C4.688 15.36 2.25 12.174 2.25 8.25 2.25 5.322 4.714 3 7.688 3A5.5 5.5 0 0112 5.052 5.5 5.5 0 0116.313 3c2.973 0 5.437 2.322 5.437 5.25 0 3.925-2.438 7.111-4.739 9.256a25.175 25.175 0 01-4.244 3.17 15.247 15.247 0 01-.383.219l-.022.012-.007.003a.75.75 0 01-.71 0z"/></svg>',
      '    </span>',
      '    <span class="min-w-0">',
      '      <span class="block truncate text-base font-semibold text-gray-900 dark:text-white">心屿 CampusMind</span>',
      '      <span class="block text-xs text-gray-500 dark:text-gray-400">校园心理支持中台</span>',
      '    </span>',
      '  </a>',
      '  <p class="px-3 pb-2 pt-3 text-xs font-semibold uppercase tracking-wider text-gray-400">平台</p>',
      '  <nav class="space-y-1">' + navHtml + '</nav>',
      '  <div class="mt-auto space-y-3 pb-5 pt-6">',
      '    <div class="rounded-xl border border-gray-200 bg-gray-50 p-3.5 dark:border-gray-800 dark:bg-white/[0.03]">',
      '      <div class="flex items-center justify-between">',
      '        <span class="text-xs font-semibold text-gray-500 dark:text-gray-400">实时探针</span>',
      '        <span class="flex items-center gap-1.5 text-xs font-medium text-gray-500 dark:text-gray-400">',
      '          <span id="probe-dot" class="h-2 w-2 rounded-full bg-gray-300"></span>',
      '          <span id="probe-state">检测中</span>',
      '        </span>',
      '      </div>',
      '      <p id="probe-detail" class="mt-2 truncate text-xs text-gray-500 dark:text-gray-400">正在读取状态…</p>',
      '    </div>',
      '    <div class="flex items-center gap-3 rounded-xl border border-gray-200 px-3.5 py-3 dark:border-gray-800">',
      '      <span class="flex h-9 w-9 items-center justify-center rounded-full bg-brand-50 text-sm font-semibold text-brand-500 dark:bg-brand-500/15 dark:text-brand-400">学</span>',
      '      <div class="min-w-0">',
      '        <p class="truncate text-sm font-medium text-gray-900 dark:text-white">校园用户</p>',
      '        <p class="truncate text-xs text-gray-500 dark:text-gray-400">心理健康中心演示</p>',
      '      </div>',
      '    </div>',
      '  </div>',
      '</aside>',
      '<div class="lg:pl-[290px]">',
      '  <header class="sticky top-0 z-30 flex h-[72px] items-center gap-3 border-b border-gray-200 bg-white/90 px-4 backdrop-blur dark:border-gray-800 dark:bg-boxdark/90 sm:gap-4 sm:px-6">',
      '    <button id="sidebar-open" type="button" class="flex h-10 w-10 items-center justify-center rounded-lg border border-gray-200 text-gray-500 hover:bg-gray-50 dark:border-gray-800 dark:text-gray-400 dark:hover:bg-white/[0.04] lg:hidden" aria-label="打开菜单">' + icon('menu', 'h-5 w-5') + '</button>',
      '    <div class="min-w-0 flex-1">',
      '      <h1 class="truncate text-lg font-semibold text-gray-900 dark:text-white sm:text-xl">' + escapeHtml(title) + '</h1>',
      subtitle ? '      <p class="hidden truncate text-sm text-gray-500 dark:text-gray-400 sm:block">' + escapeHtml(subtitle) + '</p>' : '',
      '    </div>',
      '    <span id="ws-pill" class="hidden items-center gap-2 rounded-full border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-500 dark:border-gray-800 dark:bg-white/[0.03] dark:text-gray-400 sm:flex">',
      '      <span id="ws-dot" class="h-2 w-2 rounded-full bg-gray-300"></span>',
      '      <span id="ws-text">连接中</span>',
      '    </span>',
      '    <button id="theme-toggle" type="button" class="flex h-10 w-10 items-center justify-center rounded-lg border border-gray-200 text-gray-500 hover:bg-gray-50 dark:border-gray-800 dark:text-gray-400 dark:hover:bg-white/[0.04]" aria-label="切换主题">',
      '      <svg class="h-5 w-5 dark:hidden" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M21.752 15.002A9.72 9.72 0 0118 15.75c-5.385 0-9.75-4.365-9.75-9.75 0-1.33.266-2.597.748-3.752A9.753 9.753 0 003 11.25C3 16.635 7.365 21 12.75 21a9.753 9.753 0 009.002-5.998z"/></svg>',
      '      <svg class="hidden h-5 w-5 dark:block" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M12 3v2.25m6.364.386l-1.591 1.591M21 12h-2.25m-.386 6.364l-1.591-1.591M12 18.75V21m-4.773-4.227l-1.591 1.591M5.25 12H3m4.227-4.773L5.636 5.636M15.75 12a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0z"/></svg>',
      '    </button>',
      '    <span class="flex h-10 w-10 items-center justify-center rounded-full bg-brand-500 text-sm font-semibold text-white">学</span>',
      '  </header>',
      '  <main id="page-slot" class="mx-auto w-full max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8"></main>',
      '</div>'
    ].filter(Boolean).join('');

    const slot = document.getElementById('page-slot');
    slot.appendChild(content);
    content.classList.remove('hidden');

    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    function openSidebar() {
      sidebar.classList.remove('-translate-x-full');
      backdrop.classList.remove('hidden');
    }
    function closeSidebar() {
      sidebar.classList.add('-translate-x-full');
      backdrop.classList.add('hidden');
    }
    document.getElementById('sidebar-open').addEventListener('click', openSidebar);
    backdrop.addEventListener('click', closeSidebar);
    document.getElementById('theme-toggle').addEventListener('click', toggleTheme);
  }

  // ---------- 启动 ----------
  applyTheme();
  buildShell();
  ensureToastRoot();
  connectFeed();
  refreshProbeStatus();
  setInterval(refreshProbeStatus, 30000);

  window.CampusMind = {
    api: api,
    toast: toast,
    escapeHtml: escapeHtml,
    renderText: renderText,
    fmtTime: fmtTime,
    postTime: postTime,
    icon: icon,
    sentimentMeta: sentimentMeta,
    riskMeta: riskMeta,
    sourceLabel: sourceLabel,
    setRiskBadge: setRiskBadge,
    setProbeStatus: setProbeStatus,
    refreshProbeStatus: refreshProbeStatus,
    onFeed: function (handler) {
      feed.handlers.add(handler);
      return function () { feed.handlers.delete(handler); };
    },
    isLive: function () { return feed.connected; },
    openCard: openCard
  };
})();
