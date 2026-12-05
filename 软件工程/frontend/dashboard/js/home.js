(function () {
  'use strict';

  const CM = window.CampusMind;
  const state = { stats: null, trend: null, risk: null, timer: null };
  let recentCache = []; // 最新帖子缓存（「查看原帖」弹窗点击时查找帖子）
  const $ = function (id) { return document.getElementById(id); };

  function textColors() {
    const dark = document.documentElement.classList.contains('dark');
    return {
      axis: dark ? '#98a2b3' : '#667085',
      split: dark ? 'rgba(255,255,255,0.08)' : '#f0f2f5',
      bg: dark ? '#1d2939' : '#ffffff',
      fg: dark ? '#f2f4f7' : '#344054',
      border: dark ? '#24303f' : '#ffffff'
    };
  }

  function renderMetrics(stats) {
    $('metric-total').textContent = stats.total;
    $('metric-pos').textContent = stats.positive_rate.toFixed(1) + '%';
    $('metric-pos-sub').textContent = '共 ' + stats.positive + ' 条正向';
    $('metric-neg').textContent = stats.negative_rate.toFixed(1) + '%';
    $('metric-neg-sub').textContent = '共 ' + stats.negative + ' 条负向';
    $('metric-risk').textContent = stats.risk_high;
    $('metric-risk-sub').textContent = '中风险 ' + stats.risk_medium + ' 条 · 预约 ' + stats.appointments + ' 次';
    $('risk-high').textContent = stats.risk_high;
    $('risk-medium').textContent = stats.risk_medium;
    $('risk-low').textContent = Math.max(0, stats.total - stats.risk_high - stats.risk_medium);
    CM.setRiskBadge(stats.risk_high);
  }

  function renderCharts(stats) {
    if (!stats || typeof echarts === 'undefined') return;
    const colors = textColors();

    if (!state.trend) state.trend = echarts.init($('trend-chart'));
    state.trend.setOption(
      {
        grid: { left: 8, right: 14, top: 18, bottom: 6, containLabel: true },
        tooltip: {
          trigger: 'axis',
          backgroundColor: colors.bg,
          borderColor: colors.split,
          textStyle: { color: colors.fg, fontSize: 12 }
        },
        xAxis: {
          type: 'category',
          boundaryGap: false,
          data: stats.labels,
          axisLine: { lineStyle: { color: colors.split } },
          axisTick: { show: false },
          axisLabel: { color: colors.axis, fontSize: 11 }
        },
        yAxis: {
          type: 'value',
          minInterval: 1,
          splitLine: { lineStyle: { color: colors.split } },
          axisLabel: { color: colors.axis, fontSize: 11 }
        },
        series: [
          {
            name: '正向',
            type: 'line',
            smooth: true,
            symbol: 'circle',
            symbolSize: 5,
            data: stats.series.positive,
            itemStyle: { color: '#12b76a' },
            lineStyle: { width: 2, color: '#12b76a' },
            areaStyle: {
              color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                { offset: 0, color: 'rgba(18,183,106,0.20)' },
                { offset: 1, color: 'rgba(18,183,106,0)' }
              ])
            }
          },
          {
            name: '中性',
            type: 'line',
            smooth: true,
            symbol: 'circle',
            symbolSize: 5,
            data: stats.series.neutral,
            itemStyle: { color: '#98a2b3' },
            lineStyle: { width: 2, color: '#98a2b3' }
          },
          {
            name: '负向',
            type: 'line',
            smooth: true,
            symbol: 'circle',
            symbolSize: 5,
            data: stats.series.negative,
            itemStyle: { color: '#f04438' },
            lineStyle: { width: 2, color: '#f04438' },
            areaStyle: {
              color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                { offset: 0, color: 'rgba(240,68,56,0.18)' },
                { offset: 1, color: 'rgba(240,68,56,0)' }
              ])
            }
          }
        ]
      },
      true
    );

    if (!state.risk) state.risk = echarts.init($('risk-chart'));
    const low = Math.max(0, stats.total - stats.risk_high - stats.risk_medium);
    state.risk.setOption(
      {
        tooltip: {
          trigger: 'item',
          backgroundColor: colors.bg,
          borderColor: colors.split,
          textStyle: { color: colors.fg, fontSize: 12 }
        },
        series: [
          {
            type: 'pie',
            radius: ['58%', '82%'],
            center: ['50%', '50%'],
            avoidLabelOverlap: false,
            label: { show: false },
            labelLine: { show: false },
            itemStyle: { borderColor: colors.border, borderWidth: 4 },
            data: [
              { value: stats.risk_high, name: '高风险', itemStyle: { color: '#f04438' } },
              { value: stats.risk_medium, name: '中风险', itemStyle: { color: '#f79009' } },
              { value: low, name: '低风险', itemStyle: { color: '#d0d5dd' } }
            ]
          }
        ]
      },
      true
    );
  }

  async function loadStats() {
    try {
      const stats = await CM.api('/api/stats/sentiment?hours=12');
      state.stats = stats;
      renderMetrics(stats);
      renderCharts(stats);
    } catch (err) {
      CM.toast('统计数据加载失败：' + err.message, 'error');
    }
  }

  // 帖子来源标签：狐友（中财论坛）用 external_id 前缀区分，树洞用 ui: 前缀
  function postSourceLabel(post) {
    const xid = post.external_id || '';
    if (xid.indexOf('huyou:') === 0) return '中财论坛';
    if (xid.indexOf('ui:') === 0) return '中财树洞';
    return CM.sourceLabel(post.source);
  }

  function postRow(post) {
    const sm = CM.sentimentMeta(post.sentiment);
    const rm = CM.riskMeta(post.risk_level);
    const initial = (post.author || '匿').slice(0, 1);
    const srcLabel = postSourceLabel(post);
    const link = post.url
      ? '<a href="' + CM.escapeHtml(post.url) + '" target="_blank" rel="noopener noreferrer" class="font-medium text-brand-500 hover:text-brand-600">查看原文</a>'
      : '';
    // 树洞帖：有卡片截图时提供「查看原帖」弹窗（和树洞里看到的一致）
    const xid = post.external_id || '';
    const cardBtn = (xid.indexOf('ui:') === 0 && post.has_card)
      ? '<button type="button" class="font-medium text-brand-500 hover:text-brand-600" data-card-id="' + post.id + '">查看原帖</button>'
      : '';
    return (
      '<div class="post-enter flex gap-3 py-4" data-click-post="' + post.id + '" style="cursor:pointer">' +
      '<span class="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-50 text-sm font-semibold text-brand-500 dark:bg-brand-500/15 dark:text-brand-400">' + CM.escapeHtml(initial) + '</span>' +
      '<div class="min-w-0 flex-1">' +
      '<div class="flex flex-wrap items-center gap-2 text-xs text-gray-500 dark:text-gray-400">' +
      '<span class="font-medium text-gray-700 dark:text-gray-200">' + CM.escapeHtml(post.author || '匿名') + '</span>' +
      '<span>' + CM.postTime(post) + '</span>' +
      '<span class="rounded bg-gray-100 px-1.5 py-0.5 text-[11px] text-gray-600 dark:bg-white/10 dark:text-gray-300">' + CM.escapeHtml(srcLabel) + '</span>' +
      '<span class="rounded-full px-2 py-0.5 text-[11px] font-medium ' + sm.cls + '">' + sm.label + '</span>' +
      '<span class="rounded-full px-2 py-0.5 text-[11px] font-medium ' + rm.cls + '">' + rm.label + '</span>' +
      '</div>' +
      '<p class="mt-1.5 truncate text-sm font-medium text-gray-800 dark:text-gray-100">' + CM.escapeHtml(post.title) + '</p>' +
      '<p class="mt-1 line-clamp-2 text-xs leading-relaxed text-gray-500 dark:text-gray-400">' + CM.escapeHtml(post.content) + '</p>' +
      (cardBtn || link ? '<p class="mt-1 flex items-center gap-3">' + cardBtn + link + '</p>' : '') +
      '</div></div>'
    );
  }

  async function loadRecent() {
    try {
      const data = await CM.api('/api/posts?limit=50');
      const box = $('recent-posts');
      if (!data.items.length) {
        box.innerHTML = '<p class="py-10 text-center text-sm text-gray-400">暂无帖子，等待探针采集…</p>';
        return;
      }
      // 最新帖子：中财树洞与中财论坛各取最新 3 条，按时间倒序合并展示；
      // 某一来源无帖时用另一来源补齐，保证两源都能看到。
      const shudong = data.items.filter(function (p) { return (p.external_id || '').indexOf('ui:') === 0; });
      const forum = data.items.filter(function (p) { return (p.external_id || '').indexOf('huyou:') === 0; });
      const picks = shudong.slice(0, 3).concat(forum.slice(0, 3));
      const used = {};
      picks.forEach(function (p) { used[p.id] = true; });
      data.items.forEach(function (p) {
        if (!used[p.id] && picks.length < 6) { used[p.id] = true; picks.push(p); }
      });
      picks.sort(function (a, b) {
        return String(b.created_at || '').localeCompare(String(a.created_at || ''));
      });
      recentCache = picks;
      box.innerHTML = picks.map(postRow).join('');
    } catch (err) {
      $('recent-posts').innerHTML = '<p class="py-10 text-center text-sm text-gray-400">加载失败，请确认后端已启动</p>';
    }
  }

  function applyProbe(status) {
    CM.setProbeStatus(status);
    const chipText = $('probe-chip-text');
    const chipDot = $('probe-chip-dot');
    if (chipText) chipText.textContent = status.running ? '运行中' : '已停止';
    if (chipDot) chipDot.className = 'h-1.5 w-1.5 rounded-full ' + (status.running ? 'bg-success-500' : 'bg-gray-400');
    if (status.interval && $('probe-interval')) $('probe-interval').value = Math.round(status.interval);
    if ($('probe-start')) $('probe-start').disabled = !!status.running;
    if ($('probe-stop')) $('probe-stop').disabled = !status.running;
    if (status.last_status && status.last_status.http) {
      setLiveText(status.last_status);
    }
  }

  function setLiveText(evt) {
    const live = $('probe-live');
    if (!live) return;
    const bits = ['最近事件：HTTP ' + evt.http];
    if (evt.items != null) bits.push('抓取 ' + evt.items + ' 条');
    if (evt.new != null) bits.push('新增 ' + evt.new + ' 条');
    if (evt.latency_ms != null) bits.push(evt.latency_ms + 'ms');
    live.textContent = bits.join(' · ');
  }

  async function loadProbe() {
    try {
      const status = await CM.api('/api/probe/status');
      applyProbe(status);
    } catch (err) {
      /* 后端未启动时由侧边栏提示 */
    }
  }

  function scheduleRefresh() {
    clearTimeout(state.timer);
    state.timer = setTimeout(function () {
      loadStats();
      loadRecent();
    }, 1800);
  }

  function bindProbe() {
    $('probe-start').addEventListener('click', async function () {
      const source = 'campus_wall'; // 唯一数据源：校园墙（狐友中财论坛 + 中财树洞）
      const interval = Math.max(5, Number($('probe-interval').value) || 20);
      this.disabled = true;
      try {
        const status = await CM.api('/api/probe/start', { method: 'POST', body: { source: source, interval: interval } });
        applyProbe(status);
        CM.toast('探针已启动：' + CM.sourceLabel(source), 'success');
      } catch (err) {
        CM.toast('启动失败：' + err.message, 'error');
      } finally {
        this.disabled = false;
      }
    });

    $('probe-stop').addEventListener('click', async function () {
      this.disabled = true;
      try {
        const status = await CM.api('/api/probe/stop', { method: 'POST' });
        applyProbe(status);
        CM.toast('探针已停止', 'info');
      } catch (err) {
        CM.toast('停止失败：' + err.message, 'error');
      } finally {
        this.disabled = false;
      }
    });
  }

  CM.onFeed(function (message) {
    if (message.type === 'post') {
      scheduleRefresh();
    } else if (message.type === 'status') {
      setLiveText(message);
      CM.setProbeStatus({ running: true, source: message.source, interval: 0, last_status: message });
      if ($('probe-chip-text')) $('probe-chip-text').textContent = '运行中';
    } else if (message.type === 'probe') {
      $('probe-chip-text').textContent = message.running ? '运行中' : '已停止';
      $('probe-chip-dot').className = 'h-1.5 w-1.5 rounded-full ' + (message.running ? 'bg-success-500' : 'bg-gray-400');
      CM.setProbeStatus(message.running
        ? { running: true, source: message.source, interval: message.interval, last_status: {} }
        : { running: false, message: message.message || '探针已停止' });
    } else if (message.type === 'error') {
      const live = $('probe-live');
      if (live) live.textContent = '最近事件：抓取异常，' + (message.message || '自动重试中');
    }
  });

  // 最新帖子：点整行 → 狐友帖开原帖链接、树洞帖弹原帖截图（无截图则提示）
  $('recent-posts').addEventListener('click', function (event) {
    const btn = event.target.closest('[data-card-id]');
    if (btn) {
      recentCache.forEach(function (p) {
        if (String(p.id) === String(btn.dataset.cardId)) CM.openCard(p);
      });
      return;
    }
    const row = event.target.closest('[data-click-post]');
    if (!row || event.target.closest('a')) return;
    const postId = row.dataset.clickPost;
    recentCache.forEach(function (post) {
      if (String(post.id) !== String(postId)) return;
      if (post.url) {
        window.open(post.url, '_blank', 'noopener');
      } else if ((post.external_id || '').indexOf('ui:') === 0) {
        if (post.has_card) CM.openCard(post);
        else CM.toast('该帖子暂无原帖截图（仅当前树洞列表可见的帖子有）');
      }
    });
  });

  bindProbe();
  loadStats();
  loadRecent();
  loadProbe();

  window.addEventListener('resize', function () {
    if (state.trend) state.trend.resize();
    if (state.risk) state.risk.resize();
  });

  new MutationObserver(function () {
    if (state.stats) renderCharts(state.stats);
  }).observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
})();
