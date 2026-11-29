(function () {
  'use strict';

  const CM = window.CampusMind;
  const $ = function (id) { return document.getElementById(id); };

  const STORAGE_KEY = 'cm-chat';
  const WELCOME = '你好，我是心屿的 AI 心理支持助手。这里没有评判，你可以慢慢说。\n最近有什么让你在意的事吗？';

  const state = { messages: [], busy: false };

  function loadMessages() {
    try {
      const saved = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || '[]');
      if (Array.isArray(saved) && saved.length) {
        state.messages = saved.filter(function (m) {
          return m && (m.role === 'user' || m.role === 'assistant') && typeof m.content === 'string';
        });
        return;
      }
    } catch (err) { /* ignore */ }
    state.messages = [{ role: 'assistant', content: WELCOME }];
  }

  function saveMessages() {
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(state.messages.slice(-20)));
    } catch (err) { /* ignore */ }
  }

  function avatar(role) {
    if (role === 'user') {
      return '<span class="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-500 text-xs font-semibold text-white">学</span>';
    }
    return '<span class="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-brand-400 text-xs font-semibold text-white">AI</span>';
  }

  function messageHtml(role, text, id) {
    const isUser = role === 'user';
    const bubble = isUser
      ? 'bg-brand-500 text-white rounded-br-md'
      : 'bg-gray-100 text-gray-800 dark:bg-white/[0.07] dark:text-gray-100 rounded-bl-md';
    const body = text
      ? CM.renderText(text)
      : '<span class="typing-dots"><span></span><span></span><span></span></span>';
    return (
      '<div class="msg flex ' + (isUser ? 'justify-end' : 'justify-start') + ' gap-2.5"' + (id ? ' id="' + id + '"' : '') + '>' +
      (isUser ? '' : avatar('assistant')) +
      '<div class="max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ' + bubble + '">' +
      '<div class="body">' + body + '</div>' +
      '</div>' +
      (isUser ? avatar('user') : '') +
      '</div>'
    );
  }

  function scrollBottom() {
    const box = $('chat-messages');
    box.scrollTop = box.scrollHeight;
  }

  function renderAll() {
    $('chat-messages').innerHTML = state.messages.map(function (message) {
      return messageHtml(message.role, message.content);
    }).join('');
    scrollBottom();
  }

  function pushMessage(role, content) {
    state.messages.push({ role: role, content: content });
    $('chat-messages').insertAdjacentHTML('beforeend', messageHtml(role, content));
    scrollBottom();
    saveMessages();
  }

  function appendTyping(id) {
    $('chat-messages').insertAdjacentHTML('beforeend', messageHtml('assistant', '', id));
    scrollBottom();
  }

  function setBody(id, text) {
    const el = document.querySelector('#' + id + ' .body');
    if (el) el.innerHTML = CM.renderText(text);
  }

  function showError(id, message) {
    const el = document.querySelector('#' + id + ' .body');
    if (el) el.innerHTML = '<p class="text-danger-500">' + CM.escapeHtml(message) + '</p>';
  }

  async function checkRisk(text) {
    try {
      const result = await CM.api('/api/ai/check', { method: 'POST', body: { text: text } });
      if (result.crisis && result.crisis.crisis) {
        $('risk-banner').classList.remove('hidden');
        CM.toast('检测到高风险表达，已展示援助热线', 'error');
      }
    } catch (err) { /* 风险检查失败不影响对话 */ }
  }

  async function send(text) {
    if (state.busy || !text) return;
    state.busy = true;
    $('chat-send').disabled = true;

    pushMessage('user', text);
    checkRisk(text);

    const id = 'assistant-' + Date.now();
    appendTyping(id);

    let content = '';
    let started = false;
    const history = state.messages.slice(-12).map(function (message) {
      return { role: message.role, content: message.content };
    });

    try {
      const response = await fetch('/api/ai/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: history })
      });
      if (!response.ok || !response.body) {
        throw new Error('AI 服务返回 ' + response.status);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';

      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        buffer += decoder.decode(chunk.value, { stream: true });

        let index;
        while ((index = buffer.indexOf('\n\n')) >= 0) {
          const block = buffer.slice(0, index);
          buffer = buffer.slice(index + 2);
          const line = block.split('\n').find(function (item) { return item.indexOf('data:') === 0; });
          if (!line) continue;
          const data = line.slice(5).trim();
          if (!data) continue;
          if (data === '[DONE]') continue;
          let payload;
          try { payload = JSON.parse(data); } catch (err) { continue; }
          if (payload.error) {
            showError(id, '回复生成失败：' + payload.error);
            continue;
          }
          if (payload.delta) {
            content += payload.delta;
            if (!started) {
              started = true;
              setBody(id, content);
            } else {
              setBody(id, content);
            }
            scrollBottom();
          }
        }
      }

      if (!content) {
        content = '抱歉，我这边暂时没有生成内容，可以再试一次吗？';
      }
      setBody(id, content);
      state.messages.push({ role: 'assistant', content: content });
      saveMessages();
    } catch (err) {
      showError(id, '连接失败：' + err.message);
      CM.toast('对话服务异常：' + err.message, 'error');
    } finally {
      state.busy = false;
      $('chat-send').disabled = false;
      $('chat-input').focus();
      scrollBottom();
    }
  }

  function bind() {
    $('chat-send').addEventListener('click', function () {
      const value = $('chat-input').value.trim();
      if (!value) return;
      $('chat-input').value = '';
      send(value);
    });

    $('chat-input').addEventListener('keydown', function (event) {
      if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        const value = this.value.trim();
        if (!value) return;
        this.value = '';
        send(value);
      }
    });

    $('quick-prompts').addEventListener('click', function (event) {
      const button = event.target.closest('[data-prompt]');
      if (!button || state.busy) return;
      send(button.dataset.prompt);
    });

    $('chat-clear').addEventListener('click', function () {
      if (state.busy) return;
      state.messages = [{ role: 'assistant', content: WELCOME }];
      saveMessages();
      $('risk-banner').classList.add('hidden');
      renderAll();
      CM.toast('对话已清空', 'info');
    });
  }

  async function loadHealth() {
    try {
      const health = await CM.api('/api/health');
      $('ai-mode').innerHTML = '<span class="h-1.5 w-1.5 rounded-full bg-success-500"></span>' + (health.ai_enabled ? '大模型已连接' : '本地规则回复模式');
      $('ai-detail').textContent = health.ai_enabled
        ? '当前通过后端 AI 代理连接大模型，密钥不出服务器。'
        : '未配置 AI_API_KEY，正在使用本地规则回复，可在后端 .env 中配置后启用大模型。';
    } catch (err) {
      $('ai-mode').innerHTML = '<span class="h-1.5 w-1.5 rounded-full bg-gray-400"></span>服务未连接';
      $('ai-detail').textContent = '无法连接后端，请确认服务已启动。';
    }
  }

  loadMessages();
  renderAll();
  bind();
  loadHealth();
})();
