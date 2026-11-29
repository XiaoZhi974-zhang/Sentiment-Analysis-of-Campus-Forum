/* 心屿 CampusMind —— 深度分析报告渲染：报告 IR → DOM，图表走 ECharts */
(function () {
  'use strict';

  const CM = window.CampusMind || {};
  const PALETTE = [getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#536D97', '#12b76a', '#f04438', '#f79009', '#7a5af8', '#0ba5ec', '#ee46bc', '#98a2b3'];
  const NAMED_COLORS = {
    '正向': '#12b76a',
    '中性': '#98a2b3',
    '负向': '#f04438',
    '高风险': '#f04438',
    '中风险': '#f79009',
    '低风险': '#d0d5dd',
    '帖子数': getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#536D97',
    '热度': '#7a5af8'
  };
  const ROLE_LABELS = { emotion: '情绪 Agent', topic: '话题 Agent', action: '行动 Agent', host: '报告主持人' };
  const STATUS = {
    queued: { label: '排队中', cls: 'bg-gray-100 text-gray-600 dark:bg-white/10 dark:text-gray-300' },
    running: { label: '分析中', cls: 'bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-400' },
    done: { label: '已完成', cls: 'bg-success-50 text-success-700 dark:bg-success-500/15 dark:text-success-500' },
    failed: { label: '失败', cls: 'bg-danger-50 text-danger-700 dark:bg-danger-500/15 dark:text-danger-500' },
    cancelled: { label: '已取消', cls: 'bg-warning-50 text-warning-700 dark:bg-warning-500/15 dark:text-warning-500' }
  };
  const MODE = { llm: '大模型模式', hybrid: '混合模式', rule: '规则模式' };

  const instances = new Map();
  let observer = null;

  function esc(value) {
    if (CM.escapeHtml) return CM.escapeHtml(value);
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function fmtTime(iso) {
    return CM.fmtTime ? CM.fmtTime(iso) : String(iso || '');
  }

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

  function statusMeta(status) {
    return STATUS[status] || STATUS.done;
  }

  function modeLabel(mode) {
    return MODE[mode] || mode || '规则模式';
  }

  function roleLabel(role) {
    return ROLE_LABELS[role] || role || 'Agent';
  }

  function colorOf(name, index) {
    return NAMED_COLORS[name] || PALETTE[index % PALETTE.length];
  }

  function buildOption(spec, colors) {
    const type = spec.type === 'pie' ? 'doughnut' : spec.type;
    const seriesList = spec.series || [];

    if (type === 'doughnut') {
      const source = (seriesList[0] && seriesList[0].data) || [];
      const data = (spec.x || []).map(function (name, index) {
        return { name: name, value: Number(source[index]) || 0, itemStyle: { color: colorOf(name, index) } };
      });
      return {
        tooltip: {
          trigger: 'item',
          backgroundColor: colors.bg,
          borderColor: colors.split,
          textStyle: { color: colors.fg, fontSize: 12 }
        },
        legend: {
          bottom: 0,
          itemWidth: 10,
          itemHeight: 10,
          textStyle: { color: colors.axis, fontSize: 11 }
        },
        series: [
          {
            type: 'pie',
            radius: ['48%', '74%'],
            center: ['50%', '44%'],
            label: { show: false },
            labelLine: { show: false },
            itemStyle: { borderColor: colors.border, borderWidth: 2 },
            data: data
          }
        ]
      };
    }

    if (type === 'gauge') {
      const first = (seriesList[0] && seriesList[0].data) || [];
      const value = Number(first[0]) || 0;
      const max = Math.max(100, Math.ceil(value * 1.2));
      return {
        series: [
          {
            type: 'gauge',
            min: 0,
            max: max,
            progress: { show: true, width: 12 },
            axisLine: { lineStyle: { width: 12, color: [[1, colors.split]] } },
            axisTick: { show: false },
            splitLine: { show: false },
            axisLabel: { color: colors.axis, fontSize: 10 },
            pointer: { show: false },
            title: { color: colors.axis, fontSize: 12 },
            detail: {
              valueAnimation: true,
              color: colors.fg,
              fontSize: 26,
              formatter: '{value}' + (spec.unit || '')
            },
            data: [{ value: value, name: spec.title || '' }]
          }
        ]
      };
    }

    const series = seriesList.map(function (item, index) {
      const color = colorOf(item.name, index);
      if (type === 'bar') {
        return {
          name: item.name,
          type: 'bar',
          barMaxWidth: 26,
          data: item.data || [],
          itemStyle: { color: color, borderRadius: [4, 4, 0, 0] }
        };
      }
      const line = {
        name: item.name,
        type: 'line',
        smooth: true,
        symbol: 'circle',
        symbolSize: 5,
        data: item.data || [],
        itemStyle: { color: color },
        lineStyle: { width: 2, color: color }
      };
      if (seriesList.length === 1) {
        line.areaStyle = {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(70,95,255,0.18)' },
            { offset: 1, color: 'rgba(70,95,255,0)' }
          ])
        };
      }
      return line;
    });

    return {
      tooltip: {
        trigger: 'axis',
        backgroundColor: colors.bg,
        borderColor: colors.split,
        textStyle: { color: colors.fg, fontSize: 12 }
      },
      legend: series.length > 1
        ? { top: 0, right: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: colors.axis, fontSize: 11 } }
        : undefined,
      grid: { left: 8, right: 14, top: series.length > 1 ? 34 : 18, bottom: 6, containLabel: true },
      xAxis: {
        type: 'category',
        boundaryGap: type === 'bar',
        data: spec.x || [],
        axisLine: { lineStyle: { color: colors.split } },
        axisTick: { show: false },
        axisLabel: { color: colors.axis, fontSize: 11 }
      },
      yAxis: {
        type: 'value',
        minInterval: 1,
        name: spec.unit || '',
        nameTextStyle: { color: colors.axis, fontSize: 10 },
        splitLine: { lineStyle: { color: colors.split } },
        axisLabel: { color: colors.axis, fontSize: 11 }
      },
      series: series
    };
  }

  function chartCard(spec) {
    return (
      '<div class="rounded-xl border border-gray-200 bg-gray-50/60 p-3 dark:border-gray-800 dark:bg-white/[0.02]">' +
      '<p class="text-xs font-medium text-gray-600 dark:text-gray-300">' + esc(spec.title) + '</p>' +
      '<div class="mt-1 h-[260px] w-full" data-chart="' + esc(spec.id) + '"></div>' +
      '</div>'
    );
  }

  function ensureWatchers() {
    if (observer) return;
    window.addEventListener('resize', function () {
      instances.forEach(function (pair) {
        if (pair.chart) pair.chart.resize();
      });
    });
    observer = new MutationObserver(function () {
      const colors = textColors();
      instances.forEach(function (pair) {
        if (pair.chart && pair.spec) pair.chart.setOption(buildOption(pair.spec, colors), true);
      });
    });
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
  }

  function mountCharts(root, specMap) {
    if (!root || typeof echarts === 'undefined') return;
    const colors = textColors();
    root.querySelectorAll('[data-chart]').forEach(function (el) {
      const spec = specMap[el.getAttribute('data-chart')];
      if (!spec) return;
      let chart = echarts.getInstanceByDom(el);
      if (!chart) chart = echarts.init(el);
      chart.setOption(buildOption(spec, colors), true);
      instances.set(el, { chart: chart, spec: spec });
    });
    ensureWatchers();
  }

  function dispose(root) {
    const scope = root || document;
    scope.querySelectorAll('[data-chart]').forEach(function (el) {
      if (typeof echarts === 'undefined') return;
      const chart = echarts.getInstanceByDom(el);
      if (chart) chart.dispose();
      instances.delete(el);
    });
    if (!root) instances.clear();
  }

  function metric(label, value, sub) {
    return (
      '<div class="rounded-xl bg-gray-50 px-3.5 py-3 dark:bg-white/[0.03]">' +
      '<p class="text-xs text-gray-500 dark:text-gray-400">' + esc(label) + '</p>' +
      '<p class="mt-1 text-2xl font-semibold text-gray-900 dark:text-white">' + esc(value) + '</p>' +
      (sub ? '<p class="mt-0.5 text-[11px] text-gray-400 dark:text-gray-500">' + esc(sub) + '</p>' : '') +
      '</div>'
    );
  }

  function sectionHtml(section, specMap) {
    const paragraphs = (section.paragraphs || []).map(function (text) {
      return '<p class="mt-2 text-sm leading-relaxed text-gray-700 dark:text-gray-300">' + esc(text) + '</p>';
    }).join('');
    const bullets = (section.bullets || []).length
      ? '<ul class="mt-3 space-y-1.5 text-sm text-gray-600 dark:text-gray-300">' +
        section.bullets.map(function (text) {
          return '<li class="flex gap-2"><span class="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-400"></span><span>' + esc(text) + '</span></li>';
        }).join('') + '</ul>'
      : '';
    const evidence = (section.evidence || []).length
      ? '<div class="mt-3 flex flex-wrap gap-2">' +
        section.evidence.map(function (item) {
          return '<span class="rounded-full bg-gray-100 px-2.5 py-1 text-[11px] text-gray-600 dark:bg-white/10 dark:text-gray-300">#' + esc(item.post_id) + ' ' + esc(item.title) + '</span>';
        }).join('') + '</div>'
      : '';
    const charts = (section.charts || []).map(function (id) { return specMap[id]; }).filter(Boolean);
    const chartHtml = charts.length
      ? '<div class="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">' + charts.map(chartCard).join('') + '</div>'
      : '';
    const roles = (section.roles || []).map(function (role) {
      return '<span class="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-600 dark:bg-brand-500/15 dark:text-brand-400">' + esc(roleLabel(role)) + '</span>';
    }).join(' ');

    return (
      '<article class="rounded-2xl border border-gray-200 bg-white p-5 shadow-card dark:border-gray-800 dark:bg-boxdark">' +
      '<div class="flex flex-wrap items-center gap-2">' +
      '<span class="flex h-7 w-7 items-center justify-center rounded-lg bg-brand-500 text-xs font-semibold text-white">' + esc(section.order) + '</span>' +
      '<h3 class="text-base font-semibold text-gray-900 dark:text-white">' + esc(section.title) + '</h3>' +
      roles +
      '</div>' +
      paragraphs + bullets + evidence + chartHtml +
      '</article>'
    );
  }

  function render(ir, root) {
    if (!root || !ir) return;
    dispose();
    const specMap = {};
    (ir.charts || []).forEach(function (spec) {
      if (spec && spec.id) specMap[spec.id] = spec;
    });

    const overview = ir.overview || {};
    const modeBadge = '<span class="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-600 dark:bg-brand-500/15 dark:text-brand-400">' + esc(modeLabel(ir.mode)) + '</span>';
    const degradedBadge = ir.degraded
      ? '<span class="rounded-full bg-warning-50 px-2 py-0.5 text-[11px] font-medium text-warning-700 dark:bg-warning-500/15 dark:text-warning-500">降级输出</span>'
      : '<span class="rounded-full bg-success-50 px-2 py-0.5 text-[11px] font-medium text-success-700 dark:bg-success-500/15 dark:text-success-500">完整输出</span>';

    const header = (
      '<section class="rounded-2xl border border-gray-200 bg-white p-5 shadow-card dark:border-gray-800 dark:bg-boxdark">' +
      '<div class="flex flex-wrap items-start justify-between gap-3">' +
      '<div class="min-w-0">' +
      '<h2 class="text-lg font-semibold text-gray-900 dark:text-white">' + esc(ir.title || '深度分析报告') + '</h2>' +
      '<p class="mt-1 text-xs text-gray-500 dark:text-gray-400">窗口：近 ' + esc(ir.window_hours) + ' 小时 · 生成于 ' + esc(fmtTime(ir.created_at)) + ' · 仅站内数据，非医学诊断</p>' +
      '</div>' +
      '<div class="flex flex-wrap items-center gap-2">' + modeBadge + degradedBadge + '</div>' +
      '</div>' +
      '<div class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">' +
      metric('样本帖子', overview.total == null ? '—' : overview.total, '条') +
      metric('负向占比', (overview.negative_rate || 0) + '%', '正向 ' + (overview.positive_rate || 0) + '%') +
      metric('高风险', overview.risk_high || 0, '中风险 ' + (overview.risk_medium || 0) + ' 条') +
      metric('平均情绪分', overview.avg_score || 0, '区间 -1 ~ 1') +
      '</div>' +
      '</section>'
    );

    const sections = (ir.sections || [])
      .slice()
      .sort(function (a, b) { return (a.order || 0) - (b.order || 0); })
      .map(function (section) { return sectionHtml(section, specMap); })
      .join('');

    const attached = {};
    (ir.sections || []).forEach(function (section) {
      (section.charts || []).forEach(function (id) { attached[id] = true; });
    });
    const extra = (ir.charts || []).filter(function (spec) { return spec && !attached[spec.id]; });
    const extraHtml = extra.length
      ? '<section class="rounded-2xl border border-gray-200 bg-white p-5 shadow-card dark:border-gray-800 dark:bg-boxdark">' +
        '<h3 class="text-base font-semibold text-gray-900 dark:text-white">补充图表</h3>' +
        '<div class="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">' + extra.map(chartCard).join('') + '</div>' +
        '</section>'
      : '';

    root.innerHTML = header + sections + extraHtml +
      '<p class="px-1 text-xs text-gray-400 dark:text-gray-500">报告由 emotion / topic / action 三个分析 Agent 与报告主持人协作生成，图表由结构化 IR 渲染，不执行任何外部脚本。</p>';

    mountCharts(root, specMap);
  }

  window.CampusMindReport = {
    render: render,
    mountCharts: mountCharts,
    dispose: dispose,
    statusMeta: statusMeta,
    modeLabel: modeLabel,
    roleLabel: roleLabel
  };
})();
