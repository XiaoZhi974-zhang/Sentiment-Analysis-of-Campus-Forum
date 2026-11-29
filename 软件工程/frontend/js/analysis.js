/* 心屿 CampusMind —— 深度分析页：任务控制、SSE 进度、Agent 时间线与历史报告 */
(function () {
  'use strict';

  const CM = window.CampusMind;
  const REPORT = window.CampusMindReport;
  const $ = function (id) { return document.getElementById(id); };

  const PHASE_LABEL = {
    queued: '排队中',
    collect: '收集数据',
    plan: '规划章节',
    analyze: '分析生成',
    reflect: '反思补强',
    synthesize: '汇总报告',
    done: '已完成'
  };
  const ACTIVE = { queued: true, running: true };
  const state = { es: null, runId: null, busy: false, fatal: false };

  function parseEvent(event) {
    try {
      return JSON.parse(event.data || '{}');
    } catch (err) {
      return {};
    }
  }

  function setChip(status) {
    const chip = $('run-status');
    if (!status) {
      chip.textContent = '空闲';
      chip.className = 'rounded-full bg-gray-100 px-2.5 py-1 text-xs font-medium text-gray-600 dark:bg-white/10 dark:text-gray-300';
      return;
    }
    const meta = REPORT.statusMeta(status);
    chip.textContent = meta.label;
    chip.className = 'rounded-full px-2.5 py-1 text-xs font-medium ' + meta.cls;
  }

  function setProgress(percent, phase, status) {
    const value = Math.max(0, Math.min(100, Number(percent) || 0));
    $('analysis-bar').style.width = value + '%';
    $('analysis-percent').textContent = value + '%';
    $('analysis-phase').textContent = phase ? (PHASE_LABEL[phase] || '进行中') : '等待开始';
    if (status) setChip(status);
  }

  function setMode(mode, degraded) {
    const el = $('analysis-mode');
    if (!mode) {
      el.textContent = '';
      el.className = 'hidden';
      return;
    }
    el.textContent = REPORT.modeLabel(mode) + (degraded ? ' · 降级' : '');
    el.className = 'rounded-full px-2 py-0.5 text-[11px] font-medium ' + (degraded
      ? 'bg-warning-50 text-warning-700 dark:bg-warning-500/15 dark:text-warning-500'
      : 'bg-success-50 text-success-700 dark:bg-success-500/15 dark:text-success-500');
  }

  function setBusy(running) {
    state.busy = running;
    $('analysis-start').disabled = running;
    $('analysis-cancel').disabled = !running;
    $('analysis-hours').disabled = running;
  }

  function showReportPlaceholder(text) {
    $('report-root').innerHTML =
      '<div class="rounded-2xl border border-dashed border-gray-300 bg-white/60 p-12 text-center dark:border-gray-700 dark:bg-white/[0.02]">' +
      '<p class="text-sm font-medium text-gray-600 dark:text-gray-300">' + CM.escapeHtml(text) + '</p>' +
      '</div>';
  }

  function resetTimeline() {
    $('analysis-timeline').innerHTML = '<p class="timeline-empty py-6 text-center text-sm text-gray-400">等待 Agent 启动…</p>';
  }

  function addTimeline(title, detail, tone) {
    const box = $('analysis-timeline');
    const empty = box.querySelector('.timeline-empty');
    if (empty) empty.remove();
    const dot = tone === 'error' ? 'bg-danger-500' : tone === 'section' ? 'bg-success-500' : 'bg-brand-400';
    const item = document.createElement('div');
    item.className = 'flex gap-2.5';
    item.innerHTML =
      '<span class="mt-1.5 h-2 w-2 shrink-0 rounded-full ' + dot + '"></span>' +
      '<div class="min-w-0">' +
      '<p class="text-xs font-medium text-gray-800 dark:text-gray-100">' + CM.escapeHtml(title) + '</p>' +
      (detail ? '<p class="mt-0.5 break-words text-xs leading-relaxed text-gray-500 dark:text-gray-400">' + CM.escapeHtml(detail) + '</p>' : '') +
      '</div>';
    box.appendChild(item);
    while (box.children.length > 40) box.removeChild(box.firstElementChild);
    box.scrollTop = box.scrollHeight;
  }

  function closeStream() {
    if (state.es) {
      state.es.close();
      state.es = null;
    }
  }

  function subscribe(id) {
    closeStream();
    state.runId = id;
    state.fatal = false;
    setBusy(true);
    const es = new EventSource('/api/analysis/' + id + '/stream');
    state.es = es;

    es.addEventListener('progress', function (event) {
      const data = parseEvent(event);
      if (data.percent != null) setProgress(data.percent, data.phase, 'running');
      if (data.message) $('analysis-message').textContent = data.message;
    });

    es.addEventListener('agent', function (event) {
      const data = parseEvent(event);
      const label = data.status === 'reflected'
        ? '反思补强'
        : (data.round > 1 ? '第 ' + data.round + ' 轮' : '完成');
      addTimeline(REPORT.roleLabel(data.role) + ' · ' + label, data.summary || '');
    });

    es.addEventListener('section', function (event) {
      const data = parseEvent(event);
      addTimeline('章节完成：' + (data.title || ''), data.summary || '', 'section');
    });

    es.addEventListener('done', function (event) {
      const data = parseEvent(event);
      closeStream();
      setBusy(false);
      setChip(data.status || 'done');
      if (data.status === 'done') {
        setProgress(100, 'done', 'done');
        $('analysis-message').textContent = '报告已生成，正在加载…';
      } else {
        $('analysis-message').textContent = data.status === 'cancelled'
          ? '任务已取消，展示已完成部分。'
          : '任务失败，展示已完成部分。';
      }
      setMode(data.mode, data.degraded);
      loadReport(data.run_id || id);
      refreshHistory();
    });

    es.addEventListener('error', function (event) {
      if (!event.data) return;
      const data = parseEvent(event);
      addTimeline('分析出错', data.message || '未知错误', 'error');
      $('analysis-message').textContent = data.message || '分析出错';
    });

    es.onerror = function () {
      if (es.readyState !== EventSource.CLOSED) return;
      closeStream();
      if (state.fatal) return;
      state.fatal = true;
      setBusy(false);
      CM.toast('进度连接已断开，可从历史报告查看结果', 'error');
      refreshHistory();
    };
  }

  async function loadReport(id) {
    try {
      const record = await CM.api('/api/analysis/' + id);
      if (ACTIVE[record.status]) {
        subscribe(record.id);
        return;
      }
      state.runId = record.id;
      setChip(record.status);
      setProgress(record.progress || 0, record.phase, record.status);
      setMode(record.mode, record.degraded);
      if (record.ir) {
        REPORT.render(record.ir, $('report-root'));
      } else {
        showReportPlaceholder(record.error || '该任务没有生成报告内容');
        if (record.error) CM.toast(record.error, 'error');
      }
    } catch (err) {
      CM.toast('报告加载失败：' + err.message, 'error');
    }
  }

  function renderHistory(items) {
    const list = $('analysis-history');
    if (!items.length) {
      list.innerHTML = '<p class="py-6 text-center text-sm text-gray-400">还没有报告，先发起一次分析</p>';
      return;
    }
    list.innerHTML = items.map(function (item) {
      const meta = REPORT.statusMeta(item.status);
      const bits = [CM.fmtTime(item.created_at), REPORT.modeLabel(item.mode), (item.window_hours || 0) + ' 小时窗口'];
      if (ACTIVE[item.status]) bits.push((item.progress || 0) + '%');
      return (
        '<button type="button" data-report-id="' + item.id + '" data-report-status="' + CM.escapeHtml(item.status) + '" class="w-full rounded-xl border border-gray-200 px-3 py-2 text-left transition hover:border-brand-300 hover:bg-gray-50 dark:border-gray-800 dark:hover:border-brand-500/40 dark:hover:bg-white/[0.03]">' +
        '<div class="flex items-center justify-between gap-2">' +
        '<span class="truncate text-sm font-medium text-gray-800 dark:text-gray-100">' + CM.escapeHtml(item.title || '深度分析报告') + '</span>' +
        '<span class="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium ' + meta.cls + '">' + meta.label + '</span>' +
        '</div>' +
        '<p class="mt-1 truncate text-xs text-gray-500 dark:text-gray-400">' + CM.escapeHtml(bits.join(' · ')) + '</p>' +
        '</button>'
      );
    }).join('');
  }

  async function refreshHistory() {
    try {
      const data = await CM.api('/api/analysis?limit=10');
      const items = data.items || [];
      renderHistory(items);
      return items;
    } catch (err) {
      $('analysis-history').innerHTML = '<p class="py-6 text-center text-sm text-gray-400">历史加载失败，请确认后端已启动</p>';
      return [];
    }
  }

  async function startAnalysis() {
    if (state.busy) return;
    const hours = Number($('analysis-hours').value) || 24;
    closeStream();
    resetTimeline();
    setChip('queued');
    setProgress(0, 'queued', 'queued');
    setMode(null, false);
    $('analysis-message').textContent = '正在创建分析任务…';
    showReportPlaceholder('分析任务创建中，进度会显示在上方。');
    setBusy(true);
    try {
      const data = await CM.api('/api/analysis', { method: 'POST', body: { hours: hours } });
      CM.toast('分析任务已创建', 'success');
      subscribe(data.id);
      refreshHistory();
    } catch (err) {
      setBusy(false);
      setChip(null);
      setProgress(0, null, null);
      CM.toast('发起失败：' + err.message, 'error');
      showReportPlaceholder('发起失败：' + err.message);
    }
  }

  async function cancelAnalysis() {
    if (!state.runId) return;
    $('analysis-cancel').disabled = true;
    try {
      await CM.api('/api/analysis/' + state.runId + '/cancel', { method: 'POST' });
      CM.toast('已请求取消分析', 'info');
    } catch (err) {
      CM.toast('取消失败：' + err.message, 'error');
      $('analysis-cancel').disabled = false;
    }
  }

  function openReport(id, status) {
    if (ACTIVE[status]) {
      resetTimeline();
      subscribe(id);
    } else {
      loadReport(id);
    }
  }

  function bind() {
    $('analysis-start').addEventListener('click', startAnalysis);
    $('analysis-cancel').addEventListener('click', cancelAnalysis);
    $('analysis-refresh').addEventListener('click', refreshHistory);
    $('analysis-history').addEventListener('click', function (event) {
      const button = event.target.closest('[data-report-id]');
      if (!button) return;
      openReport(Number(button.getAttribute('data-report-id')), button.getAttribute('data-report-status'));
    });
  }

  async function init() {
    bind();
    setChip(null);
    setProgress(0, null, null);
    const items = await refreshHistory();
    const active = items.find(function (item) { return ACTIVE[item.status]; });
    if (active) {
      setChip(active.status);
      setProgress(active.progress || 0, active.phase, active.status);
      subscribe(active.id);
    }
  }

  init();
})();
