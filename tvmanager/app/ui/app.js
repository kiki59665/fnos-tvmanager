(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  const BASE = (() => {
    let p = new URL(document.baseURI).pathname;
    const idx = p.indexOf('/index.cgi');
    if (idx >= 0) {
      return p.slice(0, idx) + '/index.cgi/';
    }
    if (!p.endsWith('/')) {
      p = p.slice(0, p.lastIndexOf('/') + 1);
    }
    return p;
  })();

  const apiUrl = (path) => BASE + String(path).replace(/^\/+/, '');

  let state = null;
  let scaleDirty = false;
  let logsOpen = false;
  let currentLogType = 'gui';
  let toastTimer = null;
  let actionBusy = false;
  let pollCount = 0;
  let offlineShown = false;

  function showToast(message, kind) {
    const el = $('toast');
    if (!el) return;
    el.textContent = message || '';
    el.className = 'toast show' + (kind ? ' ' + kind : '');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.className = 'toast';
    }, 3600);
  }

  async function fetchJson(url, options) {
    const res = await fetch(url, Object.assign({ cache: 'no-store' }, options || {}));
    let data = {};
    try {
      data = await res.json();
    } catch (e) {
      data = {};
    }
    if (!res.ok || data.ok === false) {
      const msg = data.message || data.error || ('请求失败（' + res.status + '）');
      throw new Error(msg);
    }
    return data;
  }

  function setPill(id, ok, text, warn) {
    const el = $(id);
    if (!el) return;
    el.classList.remove('ok', 'warn', 'off');
    el.classList.add(ok ? 'ok' : (warn ? 'warn' : 'off'));
    const b = el.querySelector('b');
    if (b) b.textContent = text;
  }

  function updateScalePreview(scale) {
    scale = Math.max(90, Math.min(100, Number(scale) || 100));
    $('scaleValue').textContent = scale + '%';
    $('previewScaleText').textContent = scale + '%';
    $('previewPicture').style.transform = 'scale(' + (scale / 100).toFixed(2) + ')';
    const pct = ((scale - 90) / 10) * 100;
    $('scaleSlider').style.setProperty('--range-pct', pct + '%');
    $('scaleBadge').textContent = scale >= 100 ? '100% 原始' : ('缩小 ' + (100 - scale) + '%');
    $('scaleBadge').classList.remove('warn');
    if (scale < 100) $('scaleBadge').classList.add('warn');
  }

  function setScaleUI(scale, rgbFull) {
    $('scaleSlider').value = String(scale);
    $('rgbToggle').checked = !!rgbFull;
    updateScalePreview(scale);
  }

  function renderHealth(checks) {
    const list = $('healthList');
    list.innerHTML = '';
    const arr = Array.isArray(checks) ? checks : [];
    let allOk = arr.length > 0;
    arr.forEach((c) => {
      const row = document.createElement('div');
      row.className = 'health-row' + (c.ok ? '' : ' bad');

      const icon = document.createElement('span');
      icon.className = 'health-icon';
      icon.textContent = c.ok ? '✓' : '!';

      const text = document.createElement('span');
      text.className = 'health-text';
      const b = document.createElement('b');
      b.textContent = c.label || c.key || '项目';
      const small = document.createElement('small');
      const details = {
        script: '/usr/local/bin/tv-gui.sh',
        no_blank: '/etc/X11/xorg.conf.d/10-no-blank.conf',
        watchdog: 'systemd · 每 5 秒巡检'
      };
      small.textContent = c.ok ? (details[c.key] || '运行正常') : '未检测到或未启用';
      text.appendChild(b);
      text.appendChild(small);
      row.appendChild(icon);
      row.appendChild(text);
      list.appendChild(row);
      if (!c.ok) allOk = false;
    });

    if (!arr.length) {
      const row = document.createElement('div');
      row.className = 'health-row bad';
      row.innerHTML = '<span class="health-icon">!</span><span class="health-text"><b>自检项</b><small>暂时无法读取</small></span>';
      list.appendChild(row);
    }

    const badge = $('healthBadge');
    badge.textContent = allOk ? '全部正常' : '需要关注';
    badge.classList.toggle('good', allOk);
    badge.classList.toggle('warn', !allOk);
  }

  function applyState(s) {
    state = s;
    offlineShown = false;
    const tv = s.tv || {};
    const key = tv.status_key || 'standby';

    const badge = $('connBadge');
    badge.className = 'status-badge ' + key;
    const badgeText = { live: '运行中', starting: '正在拉起', standby: '电视待机', not_ready: '环境未就绪' }[key] || '连接中';
    $('connBadgeText').textContent = badgeText;

    const hero = $('heroCard');
    hero.dataset.status = key;
    $('heroTitle').textContent = tv.status_title || '电视输出状态';
    $('heroSub').textContent = tv.status_sub || '';
    $('heroEyebrow').textContent = key === 'live' ? '电视画面正在运行' : (key === 'starting' ? '正在启动画面' : (key === 'not_ready' ? '底层环境未部署' : '电视输出待机'));

    $('tvScreen').className = 'tv-screen';
    $('screenStatus').textContent = key === 'live' ? '画面运行中' : (key === 'starting' ? '正在启动' : (key === 'not_ready' ? '缺少底层环境' : '待机中'));
    $('screenSub').textContent = key === 'live'
      ? ((tv.resolution && tv.resolution !== '--') ? tv.resolution + ' · HDMI' : 'HDMI 直连输出')
      : (key === 'starting' ? '看门狗正在自动拉起' : (key === 'not_ready' ? '请先部署 tv-gui / tv-guard' : '等待电视开机并切到 HDMI'));

    setPill('pillHdmi', !!tv.connected, tv.connected ? '已连接' : '未连接', false);
    setPill('pillXorg', !!tv.xorg, tv.xorg ? '运行中' : '未启动', false);
    setPill('pillKiosk', !!tv.kiosk, tv.kiosk ? '运行中' : '未启动', false);
    const guardOk = !!(s.services && s.services.guard);
    setPill('pillGuard', guardOk, guardOk ? '巡检中' : '已停止', !guardOk);

    $('infoResolution').textContent = tv.resolution || '--';
    $('infoAudio').textContent = tv.audio || '--';
    $('infoConnector').textContent = tv.output || (tv.connector ? String(tv.connector).replace(/^card\d+-/, '') : '--');
    $('infoTime').textContent = s.time || '--';
    $('appVersion').textContent = 'v' + (s.version || '1.0.0');

    renderHealth(s.checks);
    $('lastEvent').textContent = s.last_event || '暂无新动态';

    const settings = s.settings || {};
    if (!scaleDirty) {
      setScaleUI(settings.scale || 100, settings.rgb_full);
    } else {
      // 保持用户正在调整的预览，只同步状态提示
    }
  }

  function applyOfflineState(err) {
    const badge = $('connBadge');
    badge.className = 'status-badge offline';
    $('connBadgeText').textContent = '服务离线';
    const hero = $('heroCard');
    hero.dataset.status = 'standby';
    $('heroTitle').textContent = '无法连接电视管家服务';
    $('heroSub').textContent = '请到飞牛应用中心确认「飞牛电视管家」已启动；电视开关机状态此时无法读取。';
    $('heroEyebrow').textContent = '连接异常';
    $('tvScreen').className = 'tv-screen';
    $('screenStatus').textContent = '服务离线';
    $('screenSub').textContent = '请检查应用是否正在运行';
    ['pillHdmi', 'pillXorg', 'pillKiosk', 'pillGuard'].forEach((id) => {
      const el = $(id);
      if (el) {
        el.classList.remove('ok', 'warn');
        el.classList.add('off');
        const b = el.querySelector('b');
        if (b) b.textContent = '--';
      }
    });
    if (!offlineShown) {
      offlineShown = true;
      if (err) showToast(err.message || '无法连接服务', 'err');
    }
  }

  async function refreshState(options) {
    const opts = options || {};
    const btn = $('refreshBtn');
    if (!opts.silent && btn) btn.classList.add('spinning');
    try {
      const data = await fetchJson(apiUrl('api/state'));
      applyState(data);
    } catch (err) {
      applyOfflineState(err);
    } finally {
      if (btn) btn.classList.remove('spinning');
    }
  }

  async function triggerAction(payload, button, successText) {
    if (actionBusy) return false;
    actionBusy = true;
    if (button) {
      button.disabled = true;
      button.classList.add('busy');
    }
    try {
      const data = await fetchJson(apiUrl('api/action'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      showToast(data.message || successText || '操作成功', 'ok');
      await sleep(1100);
      await refreshState({ silent: true });
      return true;
    } catch (err) {
      showToast(err.message || '操作失败', 'err');
      return false;
    } finally {
      actionBusy = false;
      if (button) {
        button.disabled = false;
        button.classList.remove('busy');
      }
    }
  }

  function setLogsOpen(open) {
    logsOpen = !!open;
    $('logsCard').classList.toggle('open', logsOpen);
    if (logsOpen) {
      loadLogs();
    }
  }

  async function loadLogs() {
    try {
      const data = await fetchJson(apiUrl('api/logs?type=' + encodeURIComponent(currentLogType)));
      $('logsContent').textContent = data.text || '（暂无日志）';
      $('logsUpdated').textContent = '更新于 ' + (data.updated || '--');
      const pre = $('logsContent');
      pre.scrollTop = pre.scrollHeight;
    } catch (err) {
      $('logsContent').textContent = '读取失败：' + (err.message || '无法连接服务');
      $('logsUpdated').textContent = '读取失败';
    }
  }

  // Header refresh
  $('refreshBtn').addEventListener('click', () => refreshState());

  // Quick actions
  $('restartTvBtn').addEventListener('click', async () => {
    await triggerAction({ action: 'restart_tv' }, $('restartTvBtn'), '已发送重建画面指令');
  });

  $('restartGuardBtn').addEventListener('click', async () => {
    await triggerAction({ action: 'restart_guard' }, $('restartGuardBtn'), '看门狗已重启');
  });

  $('openLogsBtn').addEventListener('click', () => {
    setLogsOpen(true);
    setTimeout(() => {
      $('logsCard').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }, 80);
  });

  // Scale slider & rgb toggle
  $('scaleSlider').addEventListener('input', (e) => {
    scaleDirty = true;
    updateScalePreview(e.target.value);
  });
  $('rgbToggle').addEventListener('change', () => {
    scaleDirty = true;
  });

  $('applyScaleBtn').addEventListener('click', async () => {
    const scale = Number($('scaleSlider').value);
    const rgbFull = $('rgbToggle').checked;
    const ok = await triggerAction({
      action: 'apply_display',
      scale: scale,
      rgb_full: rgbFull
    }, $('applyScaleBtn'), '缩放已应用');
    if (ok) {
      scaleDirty = false;
      // 状态接口会带回服务端保存值，这里主动同步一次预览
      updateScalePreview(scale);
    }
  });

  $('resetScaleBtn').addEventListener('click', async () => {
    scaleDirty = true;
    $('scaleSlider').value = '100';
    $('rgbToggle').checked = false;
    updateScalePreview(100);
    const ok = await triggerAction({ action: 'reset_display' }, $('resetScaleBtn'), '已恢复原始画面');
    if (ok) {
      scaleDirty = false;
    } else {
      await refreshState({ silent: true });
      scaleDirty = false;
    }
  });

  // Logs panel
  $('logsToggle').addEventListener('click', (e) => {
    if (e.target.closest('.logs-tabs') || e.target.closest('#reloadLogsBtn')) return;
    setLogsOpen(!logsOpen);
  });

  $('logsTabs').addEventListener('click', (e) => {
    const btn = e.target.closest('.tab');
    if (!btn) return;
    e.stopPropagation();
    currentLogType = btn.dataset.type || 'gui';
    document.querySelectorAll('#logsTabs .tab').forEach((t) => {
      t.classList.toggle('active', t === btn);
    });
    if (!logsOpen) setLogsOpen(true);
    else loadLogs();
  });

  $('reloadLogsBtn').addEventListener('click', (e) => {
    e.stopPropagation();
    loadLogs();
  });

  // Polling
  refreshState();
  setInterval(() => {
    pollCount += 1;
    if (document.hidden) return;
    refreshState({ silent: true });
    if (logsOpen && pollCount % 2 === 0) loadLogs();
  }, 5000);

  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refreshState({ silent: true });
  });
})();
