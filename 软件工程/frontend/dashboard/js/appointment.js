(function () {
  'use strict';

  const CM = window.CampusMind;
  const $ = function (id) { return document.getElementById(id); };

  const state = { doctors: [], taken: new Set(), selected: null, submitting: false };

  function slotKey(doctorId, slot) {
    return doctorId + '|' + slot;
  }

  function renderDoctors() {
    const box = $('doctor-list');
    if (!state.doctors.length) {
      box.innerHTML = '<div class="rounded-2xl border border-dashed border-gray-300 bg-white py-16 text-center text-sm text-gray-400 dark:border-gray-700 dark:bg-boxdark md:col-span-2">暂无心理老师数据</div>';
      return;
    }
    box.innerHTML = state.doctors.map(function (doctor) {
      const tags = (doctor.focus || []).map(function (tag) {
        return '<span class="rounded-full bg-gray-100 px-2 py-0.5 text-[11px] text-gray-600 dark:bg-white/10 dark:text-gray-300">' + CM.escapeHtml(tag) + '</span>';
      }).join('');
      const slots = (doctor.slots || []).map(function (slot) {
        const taken = state.taken.has(slotKey(doctor.id, slot));
        const selected = state.selected && state.selected.doctorId === doctor.id && state.selected.slot === slot;
        const cls = 'slot-btn ' + (taken ? 'taken' : '') + (selected ? ' selected' : '');
        return '<button type="button" class="' + cls + '" data-doctor="' + doctor.id + '" data-slot="' + CM.escapeHtml(slot) + '"' + (taken ? ' disabled' : '') + '>' + CM.escapeHtml(slot) + '</button>';
      }).join('');
      return (
        '<article class="flex flex-col rounded-2xl border border-gray-200 bg-white p-5 shadow-card dark:border-gray-800 dark:bg-boxdark">' +
        '<div class="flex items-start gap-3">' +
        '<span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-brand-400 text-base font-semibold text-white">' + CM.escapeHtml(doctor.avatar || doctor.name.slice(0, 1)) + '</span>' +
        '<div class="min-w-0 flex-1">' +
        '<div class="flex flex-wrap items-center gap-2"><h4 class="text-sm font-semibold text-gray-900 dark:text-white">' + CM.escapeHtml(doctor.name) + '</h4>' +
        '<span class="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-600 dark:bg-brand-500/15 dark:text-brand-400">' + CM.escapeHtml(doctor.title) + '</span></div>' +
        '<p class="mt-0.5 text-xs text-gray-500 dark:text-gray-400">' + CM.escapeHtml(doctor.style) + ' · ' + CM.escapeHtml(doctor.room) + '</p>' +
        '</div></div>' +
        '<p class="mt-3 text-xs leading-relaxed text-gray-600 dark:text-gray-300">' + CM.escapeHtml(doctor.intro) + '</p>' +
        '<div class="mt-2 flex flex-wrap gap-1.5">' + tags + '</div>' +
        '<p class="mt-4 text-xs font-medium text-gray-500 dark:text-gray-400">可预约时段</p>' +
        '<div class="mt-2 flex flex-wrap gap-1.5">' + slots + '</div>' +
        '</article>'
      );
    }).join('');
  }

  function updateSummary() {
    const box = $('booking-summary');
    if (!state.selected) {
      box.className = 'mt-3 rounded-xl border border-dashed border-gray-300 px-3 py-2.5 text-xs text-gray-500 dark:border-gray-700 dark:text-gray-400';
      box.textContent = '尚未选择时段，请先在左侧点击一个时段。';
      return;
    }
    const doctor = state.doctors.find(function (item) { return item.id === state.selected.doctorId; });
    box.className = 'mt-3 rounded-xl border border-brand-200 bg-brand-50 px-3 py-2.5 text-xs text-brand-700 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-300';
    box.innerHTML = '已选择：<span class="font-semibold">' + CM.escapeHtml(doctor ? doctor.name : '') + '</span> · ' + CM.escapeHtml(state.selected.slot);
  }

  function selectSlot(doctorId, slot) {
    if (state.taken.has(slotKey(doctorId, slot))) return;
    state.selected = { doctorId: doctorId, slot: slot };
    document.querySelectorAll('.slot-btn').forEach(function (button) {
      const match = button.dataset.doctor === doctorId && button.dataset.slot === slot;
      button.classList.toggle('selected', match && !button.classList.contains('taken'));
    });
    updateSummary();
    $('booking-name').focus();
  }

  async function loadTaken() {
    try {
      const data = await CM.api('/api/appointments?limit=200');
      state.taken = new Set();
      data.items.forEach(function (item) {
        state.taken.add(slotKey(item.doctor_id, item.slot));
      });
    } catch (err) {
      /* 忽略：提交时服务端仍会校验冲突 */
    }
  }

  async function loadDoctors() {
    try {
      const data = await CM.api('/api/doctors');
      state.doctors = data.items;
      renderDoctors();
    } catch (err) {
      $('doctor-list').innerHTML = '<div class="rounded-2xl border border-danger-200 bg-danger-50 py-10 text-center text-sm text-danger-600 dark:border-danger-500/30 dark:bg-danger-500/10 dark:text-danger-500 md:col-span-2">加载失败：' + CM.escapeHtml(err.message) + '</div>';
    }
  }

  function renderMine(items) {
    const box = $('my-appointments');
    if (!items.length) {
      box.innerHTML = '<p class="text-sm text-gray-400">暂无预约记录。</p>';
      return;
    }
    box.innerHTML = items.map(function (item) {
      return (
        '<div class="rounded-xl border border-gray-200 px-3 py-2.5 dark:border-gray-800">' +
        '<div class="flex items-center justify-between gap-2">' +
        '<p class="text-sm font-medium text-gray-800 dark:text-gray-100">' + CM.escapeHtml(item.doctor_name) + '</p>' +
        '<span class="rounded-full bg-success-50 px-2 py-0.5 text-[11px] font-medium text-success-700 dark:bg-success-500/15 dark:text-success-500">' + CM.escapeHtml(item.status) + '</span>' +
        '</div>' +
        '<p class="mt-1 text-xs text-gray-500 dark:text-gray-400">' + CM.escapeHtml(item.slot) + ' · 提交于 ' + CM.fmtTime(item.created_at) + '</p>' +
        (item.reason ? '<p class="mt-1 truncate text-xs text-gray-400 dark:text-gray-500">' + CM.escapeHtml(item.reason) + '</p>' : '') +
        '</div>'
      );
    }).join('');
  }

  async function loadMine() {
    const name = ($('booking-name').value || localStorage.getItem('cm-student') || '').trim();
    if (!name) {
      $('my-appointments').innerHTML = '<p class="text-sm text-gray-400">填写姓名并预约后，这里会显示记录。</p>';
      return;
    }
    try {
      const data = await CM.api('/api/appointments?student_name=' + encodeURIComponent(name) + '&limit=20');
      renderMine(data.items);
    } catch (err) {
      $('my-appointments').innerHTML = '<p class="text-sm text-danger-500">查询失败：' + CM.escapeHtml(err.message) + '</p>';
    }
  }

  async function submit() {
    if (state.submitting) return;
    const name = $('booking-name').value.trim();
    if (!state.selected) {
      CM.toast('请先选择一个可预约时段', 'error');
      return;
    }
    if (!name) {
      CM.toast('请填写姓名，便于查询预约记录', 'error');
      $('booking-name').focus();
      return;
    }

    const doctor = state.doctors.find(function (item) { return item.id === state.selected.doctorId; });
    state.submitting = true;
    $('booking-submit').disabled = true;
    try {
      const record = await CM.api('/api/appointments', {
        method: 'POST',
        body: {
          doctor_id: state.selected.doctorId,
          student_name: name,
          contact: $('booking-contact').value.trim(),
          slot: state.selected.slot,
          reason: $('booking-reason').value.trim()
        }
      });
      localStorage.setItem('cm-student', name);
      state.taken.add(slotKey(record.doctor_id, record.slot));
      state.selected = null;
      updateSummary();
      await loadDoctors();
      await loadMine();
      CM.toast('预约成功：' + record.doctor_name + ' · ' + record.slot, 'success');
      $('booking-reason').value = '';
    } catch (err) {
      CM.toast('预约失败：' + err.message, 'error');
      if (err.message.indexOf('已被预约') >= 0) {
        await loadTaken();
        renderDoctors();
      }
    } finally {
      state.submitting = false;
      $('booking-submit').disabled = false;
    }
  }

  $('doctor-list').addEventListener('click', function (event) {
    const button = event.target.closest('.slot-btn');
    if (!button || button.disabled) return;
    selectSlot(button.dataset.doctor, button.dataset.slot);
  });

  $('booking-submit').addEventListener('click', submit);
  $('booking-refresh').addEventListener('click', loadMine);

  $('booking-name').addEventListener('change', loadMine);

  (async function boot() {
    const saved = localStorage.getItem('cm-student');
    if (saved) $('booking-name').value = saved;
    await Promise.all([loadTaken(), loadDoctors()]);
    renderDoctors();
    loadMine();
  })();
})();
