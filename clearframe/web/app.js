(function () {
  'use strict';

  const THEME_KEY = 'geminiclearframe.theme';
  const IMAGE_EXTS = new Set(['.jpg', '.jpeg', '.png', '.webp', '.bmp']);
  const VIDEO_EXTS = new Set(['.mp4', '.mov', '.mkv']);

  const STATUS_LABELS = {
    queued: 'Waiting',
    running: 'Processing',
    completed: 'Done',
    failed: 'Failed',
    skipped: 'Skipped',
  };

  const state = {
    page: 'overview',
    theme: 'dark',
    selectedFile: null,
    selectedMediaType: 'image',
    enhanceSourceJobId: null,
    enhanceUseOutput: true,
    jobMode: 'watermark',
    editResolution: 'original',
    pendingQuickPreset: null,
    editClarityPreset: 'off',
    compareView: 'slider',
    imageZoom: 'fit',
    activeJobId: null,
    activeJob: null,
    historyPage: 1,
    historyTotal: 0,
    historyPageSize: 12,
    pendingDeleteId: null,
    eventSource: null,
    lastSeq: 0,
    pollTimer: null,
    logEvents: [],
    sliderPct: 50,
  };

  function $(id) {
    return document.getElementById(id);
  }

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (k === 'className') node.className = v;
        else if (k === 'textContent') node.textContent = v;
        else if (k.startsWith('on') && typeof v === 'function') {
          node.addEventListener(k.slice(2).toLowerCase(), v);
        } else if (v !== undefined && v !== null) {
          node.setAttribute(k, String(v));
        }
      }
    }
    if (children !== undefined) {
      const list = Array.isArray(children) ? children : [children];
      for (const c of list) {
        if (c === null || c === undefined) continue;
        node.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
      }
    }
    return node;
  }

  function svgIcon(paths, size = 18) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('width', String(size));
    svg.setAttribute('height', String(size));
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '1.75');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('aria-hidden', 'true');
    svg.innerHTML = paths;
    return svg;
  }

  const ICONS = {
    image: '<rect width="18" height="18" x="3" y="3" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/>',
    video: '<path d="m16 13 5.223 3.482a.5.5 0 0 0 .777-.416V7.87a.5.5 0 0 0-.752-.432L16 10.5"/><rect x="2" y="6" width="14" height="12" rx="2"/>',
    inbox: '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
    loader: '<path d="M21 12a9 9 0 1 1-6.219-8.56"/>',
    alert: '<circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/>',
    sliders: '<path d="m9 18-6-6 6-6"/><path d="m15 6 6 6-6 6"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
    moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  };

  function formatStatus(status) {
    return STATUS_LABELS[status] || (status ? status.charAt(0).toUpperCase() + status.slice(1) : '-');
  }

  function formatMediaType(mediaType) {
    if (mediaType === 'image') return 'Image';
    if (mediaType === 'video') return 'Video';
    return mediaType || '-';
  }

  function formatSentence(text) {
    if (!text) return '';
    const s = String(text).toLowerCase();
    return s.charAt(0).toUpperCase() + s.slice(1);
  }

  function formatBytes(bytes) {
    if (!Number.isFinite(bytes)) return '-';
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
    return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  }

  function formatDate(iso) {
    if (!iso) return '-';
    try {
      return new Date(iso).toLocaleString();
    } catch {
      return iso;
    }
  }

  function renderStateBox(container, kind, message, iconKey) {
    container.innerHTML = '';
    const box = el('div', { className: `state-box ${kind || ''}`.trim() }, [
      svgIcon(ICONS[iconKey] || ICONS.inbox, 24),
      el('p', { style: 'margin:0;', textContent: message }),
    ]);
    container.appendChild(box);
  }

  function showBanner(msg, kind) {
    const box = $('global-banner');
    box.textContent = msg;
    box.className = `banner ${kind || ''}`.trim();
    if (kind === 'success') {
      window.setTimeout(() => box.classList.add('hidden'), 3500);
    }
  }

  function clearBanner() {
    $('global-banner').classList.add('hidden');
  }

  async function apiJson(url, options) {
    const resp = await fetch(url, options);
    let data = null;
    try {
      data = await resp.json();
    } catch {
      data = null;
    }
    if (!resp.ok) {
      const msg = (data && (data.detail || data.error)) || `Request failed (${resp.status})`;
      throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
    }
    return data;
  }

  function initTheme() {
    let saved = 'dark';
    try {
      const raw = window.localStorage.getItem(THEME_KEY);
      if (raw === 'dark' || raw === 'light') saved = raw;
    } catch {
      saved = 'dark';
    }
    applyTheme(saved);
  }

  function applyTheme(mode) {
    state.theme = mode;
    document.documentElement.setAttribute('data-theme', mode);
    try {
      window.localStorage.setItem(THEME_KEY, mode);
    } catch {
      // ignore
    }
    $('theme-label').textContent = mode === 'dark' ? 'Light theme' : 'Dark theme';
    const iconWrap = $('theme-icon-wrap');
    iconWrap.innerHTML = '';
    iconWrap.appendChild(svgIcon(mode === 'dark' ? ICONS.sun : ICONS.moon, 16));
  }

  const PAGE_TITLES = {
    overview: 'Overview',
    workspace: 'Workspace',
    history: 'Queue & history',
    settings: 'Settings',
    help: 'Help',
  };

  function closeMobileSidebar() {
    $('sidebar').classList.remove('open');
    $('sidebar-backdrop').classList.remove('open');
    $('sidebar-toggle').setAttribute('aria-expanded', 'false');
  }

  function toggleMobileSidebar() {
    const isOpen = $('sidebar').classList.toggle('open');
    $('sidebar-backdrop').classList.toggle('open', isOpen);
    $('sidebar-toggle').setAttribute('aria-expanded', isOpen ? 'true' : 'false');
  }

  function navigate(page) {
    state.page = page;
    closeMobileSidebar();
    if (page !== 'workspace') stopWorkspacePoll();
    for (const btn of document.querySelectorAll('#sidebar-nav .nav-link')) {
      btn.classList.toggle('active', btn.dataset.page === page);
    }
    for (const sec of document.querySelectorAll('.page')) {
      sec.classList.toggle('active', sec.id === `page-${page}`);
    }
    $('topbar-title').textContent = PAGE_TITLES[page] || 'GeminiClearFrame';
    if (page === 'overview') refreshOverview();
    if (page === 'workspace') refreshWorkspaceQueue();
    if (page === 'history') refreshHistory();
    if (page === 'settings') refreshSettings();
  }

  async function refreshHealth() {
    try {
      const data = await apiJson('/api/health');
      const imgReady = Boolean(data.engines?.image?.installed);
      const vidReady = Boolean(data.engines?.video?.installed);
      const allReady = imgReady && vidReady;

      const dot = $('sidebar-engine-dot');
      dot.className = `status-dot ${allReady ? 'ok' : 'warn'}`;
      $('sidebar-engine-text').textContent = allReady ? 'All engines ready' : 'Engine missing';
      $('sidebar-engine-sub').textContent = `Img ${data.engines?.image?.version || '-'} · Vid ${data.engines?.video?.version || '-'}`;

      const pill = $('topbar-status-pill');
      pill.querySelector('.status-dot').className = `status-dot ${allReady ? 'ok' : 'warn'}`;
      $('topbar-status-label').textContent = allReady ? 'Offline ready' : 'Setup needed';
    } catch {
      $('sidebar-engine-dot').className = 'status-dot err';
      $('sidebar-engine-text').textContent = 'Backend offline';
    }
  }

  function progressBarClass(status) {
    if (status === 'completed') return 'progress-fill done';
    if (status === 'failed') return 'progress-fill failed';
    if (status === 'skipped') return 'progress-fill skipped';
    return 'progress-fill';
  }

  function renderJobThumb(job) {
    const box = el('div', { className: 'queue-thumb' });
    if (job.media_type === 'image') {
      const src = job.has_output
        ? `/api/jobs/${encodeURIComponent(job.id)}/output?t=${encodeURIComponent(job.finished_at || '')}`
        : `/api/jobs/${encodeURIComponent(job.id)}/input`;
      const img = el('img', { src, alt: '', loading: 'lazy' });
      img.addEventListener('error', () => {
        box.innerHTML = '';
        box.appendChild(svgIcon(ICONS.image, 18));
      });
      box.appendChild(img);
    } else {
      box.appendChild(svgIcon(ICONS.video, 18));
    }
    return box;
  }

  function renderJobTable(items, container, emptyMsg) {
    container.innerHTML = '';
    if (!items || items.length === 0) {
      renderStateBox(container, '', emptyMsg, 'inbox');
      return;
    }

    const tbody = el('tbody');
    for (const job of items) {
      const actions = el('div', { style: 'display:flex;gap:8px;flex-wrap:wrap;' }, [
        el('button', {
          className: 'btn btn-ghost btn-sm',
          type: 'button',
          textContent: 'Preview',
          onClick: () => openJobInWorkspace(job.id),
        }),
        el('button', {
          className: 'btn btn-ghost btn-sm',
          type: 'button',
          textContent: 'Log',
          onClick: () => openLogModal(job.id),
        }),
      ]);

      if (job.has_output) {
        actions.appendChild(
          el('a', {
            className: 'btn btn-ghost btn-sm',
            href: `/api/jobs/${encodeURIComponent(job.id)}/output?download=1`,
            textContent: 'Download',
          })
        );
      }
      if (job.status === 'failed' || job.status === 'skipped') {
        actions.appendChild(
          el('button', {
            className: 'btn btn-ghost btn-sm',
            type: 'button',
            textContent: 'Retry',
            onClick: () => handleRetry(job.id),
          })
        );
      }
      actions.appendChild(
        el('button', {
          className: 'btn btn-danger btn-sm',
          type: 'button',
          textContent: 'Delete',
          onClick: () => askDelete(job.id, job.filename),
        })
      );

      const statusCell = el('div', { style: 'display:flex;flex-direction:column;gap:6px;min-width:110px;' }, [
        el('span', { className: `pill ${job.status}`, style: 'align-self:flex-start;', textContent: formatStatus(job.status) }),
        el('div', { className: 'progress-track' }, el('div', {
          className: progressBarClass(job.status),
          style: `width: ${job.progress ?? 0}%;`,
        })),
      ]);

      const tr = el('tr', null, [
        el('td', null, el('div', { className: 'table-file-cell' }, [
          renderJobThumb(job),
          el('div', { style: 'min-width:0;' }, [
            el('div', { style: 'font-weight:600;', textContent: job.filename }),
            el('div', { className: 'muted', style: 'font-size:12px;', textContent: `${job.sha256.slice(0, 12)}...` }),
          ]),
        ])),
        el('td', { textContent: formatMediaType(job.media_type) }),
        el('td', { textContent: formatBytes(job.size_bytes) }),
        el('td', null, statusCell),
        el('td', { textContent: formatDate(job.created_at) }),
        el('td', null, actions),
      ]);
      tbody.appendChild(tr);
    }

    const table = el('table', null, [
      el('thead', null, el('tr', null, [
        el('th', { textContent: 'File' }),
        el('th', { textContent: 'Type' }),
        el('th', { textContent: 'Size' }),
        el('th', { textContent: 'Status' }),
        el('th', { textContent: 'Date' }),
        el('th', { textContent: 'Actions' }),
      ])),
      tbody,
    ]);
    container.appendChild(el('div', { className: 'table-wrap' }, table));
  }

  async function refreshOverview() {
    const container = $('recent-jobs-container');
    renderStateBox(container, '', 'Loading recent jobs...', 'loader');
    try {
      const data = await apiJson('/api/jobs?page=1&page_size=6');
      const s = data.stats || {};
      $('stat-processed').textContent = String(s.processed ?? 0);
      $('stat-succeeded').textContent = String(s.succeeded ?? 0);
      $('stat-skipped').textContent = String(s.skipped ?? 0);
      $('stat-failed').textContent = String(s.failed ?? 0);
      renderJobTable(
        data.items,
        container,
        'No jobs processed yet. Drop an image or video above to begin.'
      );
    } catch (err) {
      renderStateBox(container, 'error', err.message, 'alert');
      showBanner(err.message, 'error');
    }
  }

  async function refreshWorkspaceQueue() {
    const container = $('ws-queue-container');
    if (!container) return;
    try {
      const data = await apiJson('/api/jobs?page=1&page_size=6');
      container.innerHTML = '';
      if (!data.items || data.items.length === 0) {
        renderStateBox(container, '', 'Queue is empty. Upload an image or video above.', 'inbox');
        return;
      }
      const list = el('div', { className: 'queue-list' });
      for (const job of data.items) {
        const isActive = job.id === state.activeJobId;
        const item = el('div', {
          className: `queue-item ${isActive ? 'active' : ''}`.trim(),
          tabIndex: '0',
          role: 'button',
          onClick: () => openJobInWorkspace(job.id, false),
          onKeydown: (e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              openJobInWorkspace(job.id, false);
            }
          },
        }, [
          el('div', { className: 'queue-item-top' }, [
            el('div', { className: 'queue-item-info' }, [
              renderJobThumb(job),
              el('div', { style: 'min-width:0;' }, [
                el('div', { className: 'queue-item-name', textContent: job.filename }),
                el('div', { className: 'queue-item-meta', textContent: `${formatMediaType(job.media_type)} · ${formatBytes(job.size_bytes)}` }),
              ]),
            ]),
            el('div', { className: 'queue-item-right' }, [
              el('span', { className: 'muted', style: 'font-size:12px;', textContent: `${job.progress ?? 0}%` }),
              el('span', { className: `pill ${job.status}`, textContent: formatStatus(job.status) }),
            ]),
          ]),
          el('div', { className: 'progress-track' }, el('div', {
            className: progressBarClass(job.status),
            style: `width: ${job.progress ?? 0}%;`,
          })),
        ]);
        list.appendChild(item);
      }
      container.appendChild(list);
    } catch (err) {
      renderStateBox(container, 'error', err.message, 'alert');
    }
  }

  async function refreshHistory() {
    const wrap = $('history-table-wrap');
    renderStateBox(wrap, '', 'Loading job history...', 'loader');
    const search = encodeURIComponent($('hist-search').value.trim());
    const status = encodeURIComponent($('hist-status').value);
    const mediaType = encodeURIComponent($('hist-type').value);
    const [sortBy, sortDir] = ($('hist-sort').value || 'created_at:desc').split(':');
    const url = `/api/jobs?search=${search}&status=${status}&media_type=${mediaType}&sort_by=${sortBy}&sort_dir=${sortDir}&page=${state.historyPage}&page_size=${state.historyPageSize}`;
    try {
      const data = await apiJson(url);
      state.historyTotal = data.total;
      renderJobTable(
        data.items,
        wrap,
        'No jobs match the current search or filter.'
      );
      const totalPages = Math.max(1, Math.ceil(data.total / state.historyPageSize));
      $('hist-page-info').textContent = `Page ${state.historyPage} of ${totalPages} (${data.total} total)`;
      $('hist-prev').disabled = state.historyPage <= 1;
      $('hist-next').disabled = state.historyPage >= totalPages;
    } catch (err) {
      renderStateBox(wrap, 'error', err.message, 'alert');
      showBanner(err.message, 'error');
    }
  }

  function inferMediaType(filename) {
    const dot = filename.lastIndexOf('.');
    const ext = dot >= 0 ? filename.slice(dot).toLowerCase() : '';
    if (VIDEO_EXTS.has(ext)) return 'video';
    if (IMAGE_EXTS.has(ext)) return 'image';
    return null;
  }

  const RESOLUTION_OPTIONS = {
    image: [
      ['original', 'Original'],
      ['1k', '1K (1024px)'],
      ['2k', '2K (2048px)'],
      ['4k', '4K (4096px)'],
    ],
    video: [
      ['original', 'Original'],
      ['480p', '480p'],
      ['720p', '720p'],
      ['1080p', '1080p'],
      ['2160p', '2160p 4K'],
    ],
  };

  function renderResolutionPills(mediaType) {
    const label = $('opt-edit-res-label');
    if (label) {
      label.textContent = mediaType === 'video' ? 'Target resolution' : 'Image resolution';
    }
    const group = $('opt-edit-res-group');
    if (!group) return;
    const choices = RESOLUTION_OPTIONS[mediaType] || RESOLUTION_OPTIONS.image;
    if (!choices.some(([val]) => val === state.editResolution)) {
      state.editResolution = 'original';
    }
    group.innerHTML = '';
    for (const [val, text] of choices) {
      const btn = el('button', {
        className: `seg-pill ${state.editResolution === val ? 'active' : ''}`.trim(),
        type: 'button',
        'data-res': val,
        textContent: text,
        onClick: () => setEditResolution(val),
      });
      group.appendChild(btn);
    }
  }

  const CLARITY_PRESET_VALUES = {
    off: { clarity: 0.0, sharpness: 1.0, contrast: 1.0, brightness: 1.0, saturation: 1.0, denoise: 'off', auto_tone: false },
    natural: { clarity: 0.45, sharpness: 1.18, contrast: 1.06, brightness: 1.0, saturation: 1.04, denoise: 'light', auto_tone: false },
    crisp: { clarity: 0.85, sharpness: 1.35, contrast: 1.12, brightness: 1.02, saturation: 1.08, denoise: 'light', auto_tone: true },
    ultra: { clarity: 1.25, sharpness: 1.55, contrast: 1.18, brightness: 1.03, saturation: 1.12, denoise: 'medium', auto_tone: true },
    vivid: { clarity: 0.95, sharpness: 1.32, contrast: 1.16, brightness: 1.02, saturation: 1.24, denoise: 'light', auto_tone: true },
  };

  const FORMAT_OPTIONS = {
    image: [
      ['original', 'Keep original'],
      ['png', 'PNG (lossless)'],
      ['jpg', 'JPG (94% quality)'],
      ['webp', 'WebP'],
      ['bmp', 'BMP'],
    ],
    video: [
      ['original', 'Keep original'],
      ['mp4', 'MP4 (H.264 / AAC)'],
      ['mov', 'MOV'],
      ['mkv', 'MKV'],
    ],
  };

  function syncClarityValueLabels() {
    $('val-edit-clarity').textContent = Number($('opt-edit-clarity').value).toFixed(2);
    $('val-edit-sharpness').textContent = Number($('opt-edit-sharpness').value).toFixed(2);
    $('val-edit-contrast').textContent = Number($('opt-edit-contrast').value).toFixed(2);
    $('val-edit-brightness').textContent = Number($('opt-edit-brightness').value).toFixed(2);
    $('val-edit-saturation').textContent = Number($('opt-edit-saturation').value).toFixed(2);
  }

  function setClarityPreset(preset) {
    state.editClarityPreset = preset;
    for (const btn of document.querySelectorAll('#opt-clarity-preset-group .seg-pill')) {
      btn.classList.toggle('active', btn.dataset.preset === preset);
    }
    const vals = CLARITY_PRESET_VALUES[preset];
    if (vals) {
      $('opt-edit-clarity').value = String(vals.clarity);
      $('opt-edit-sharpness').value = String(vals.sharpness);
      $('opt-edit-contrast').value = String(vals.contrast);
      $('opt-edit-brightness').value = String(vals.brightness);
      $('opt-edit-saturation').value = String(vals.saturation);
      $('opt-edit-denoise').value = vals.denoise;
      $('opt-edit-autotone').checked = Boolean(vals.auto_tone);
    }
    syncClarityValueLabels();
    updatePipelineSummary();
  }

  function onClarityControlInput() {
    syncClarityValueLabels();
    if (state.editClarityPreset !== 'custom') {
      state.editClarityPreset = 'custom';
      for (const btn of document.querySelectorAll('#opt-clarity-preset-group .seg-pill')) {
        btn.classList.toggle('active', btn.dataset.preset === 'custom');
      }
    }
    updatePipelineSummary();
  }

  function renderFormatOptions(mediaType) {
    const sel = $('opt-edit-format');
    if (!sel) return;
    const prev = sel.value;
    const choices = FORMAT_OPTIONS[mediaType] || FORMAT_OPTIONS.image;
    sel.innerHTML = '';
    for (const [val, label] of choices) {
      sel.appendChild(el('option', { value: val, textContent: label }));
    }
    sel.value = choices.some(([val]) => val === prev) ? prev : 'original';
  }

  function updatePipelineSummary() {
    const box = $('ws-pipeline-summary');
    if (!box) return;
    if (state.jobMode === 'watermark') {
      box.textContent = 'Pipeline: Corner watermark removal · Original clarity & resolution';
      return;
    }
    const parts = [state.jobMode === 'watermark_and_edit' ? 'Clean watermark' : 'Enhance only'];
    if (state.editResolution !== 'original') {
      parts.push(state.editResolution.toUpperCase());
    } else {
      parts.push('Original res');
    }
    if (state.editClarityPreset !== 'off') {
      parts.push(`${formatSentence(state.editClarityPreset)} clarity`);
    } else {
      const hasCustom = Number($('opt-edit-clarity').value) > 0
        || Number($('opt-edit-sharpness').value) !== 1
        || Number($('opt-edit-contrast').value) !== 1
        || Number($('opt-edit-brightness').value) !== 1
        || Number($('opt-edit-saturation').value) !== 1
        || $('opt-edit-denoise').value !== 'off'
        || $('opt-edit-autotone').checked;
      if (hasCustom) parts.push('Custom clarity');
    }
    const aspect = $('opt-edit-aspect').value;
    const rot = Number($('opt-edit-rotate').value || 0);
    if (aspect !== 'original') parts.push(aspect);
    if (rot !== 0) parts.push(`${rot} deg`);
    if (state.selectedMediaType === 'video') {
      const speed = Number($('opt-edit-speed').value || 1);
      if (speed !== 1) parts.push(`${speed}x`);
      if ($('opt-edit-trim-start').value.trim() || $('opt-edit-trim-end').value.trim()) {
        parts.push('Trimmed');
      }
    }
    const fmt = $('opt-edit-format').value;
    if (fmt && fmt !== 'original') parts.push(fmt.toUpperCase());
    box.textContent = `Pipeline: ${parts.join(' · ')}`;
  }

  function syncEditMediaUI(mediaType) {
    $('ws-image-opts').classList.toggle('hidden', mediaType !== 'image');
    $('ws-video-opts').classList.toggle('hidden', mediaType !== 'video');
    $('ws-edit-video-clip').classList.toggle('hidden', mediaType !== 'video');
    $('opt-clarity-engine-hint').textContent = mediaType === 'video'
      ? 'Uses FFmpeg CAS adaptive sharpening, hqdn3d pixel denoise, Lanczos scaling & tone tuning.'
      : 'Uses OpenCV LAB CLAHE local contrast, bilateral pixel denoise, detail boost & Pillow Lanczos scaling.';
    renderResolutionPills(mediaType);
    renderFormatOptions(mediaType);
    updatePipelineSummary();
  }

  function setJobMode(mode) {
    if (state.enhanceSourceJobId && mode !== 'edit') {
      mode = 'edit';
    }
    state.jobMode = mode;
    for (const btn of document.querySelectorAll('.mode-tab')) {
      btn.classList.toggle('active', btn.dataset.mode === mode);
      btn.disabled = Boolean(state.enhanceSourceJobId && btn.dataset.mode !== 'edit');
    }
    const hasEdit = mode === 'edit' || mode === 'watermark_and_edit';
    $('ws-edit-panel').open = hasEdit;
    $('ws-clarity-panel').open = hasEdit;
    $('ws-advanced').classList.toggle('hidden', mode === 'edit');
    updatePipelineSummary();
    updateWorkspacePrimaryButtons();
  }

  function updateWorkspacePrimaryButtons() {
    const submitBtn = $('ws-submit-btn');
    const stagedBox = $('ws-staged-actions');
    const canSubmit = Boolean(state.selectedFile || state.enhanceSourceJobId);
    const hasDownloadFocus = Boolean(state.activeJob && state.activeJob.has_output && !canSubmit);
    if (stagedBox) stagedBox.classList.toggle('hidden', !canSubmit);

    if (state.enhanceSourceJobId) {
      submitBtn.textContent = 'Apply enhancements';
      submitBtn.disabled = false;
    } else if (state.jobMode === 'edit') {
      submitBtn.textContent = 'Apply enhancements';
      submitBtn.disabled = !state.selectedFile;
    } else {
      submitBtn.textContent = 'Start processing';
      submitBtn.disabled = !state.selectedFile;
    }
    submitBtn.className = hasDownloadFocus ? 'btn btn-ghost' : 'btn btn-primary';
  }

  function clearWorkspaceSelection() {
    state.selectedFile = null;
    state.enhanceSourceJobId = null;
    $('ws-selected-name').textContent = 'Drop an image or video here, or click to select';
    $('ws-selected-meta').textContent = 'JPG, PNG, WebP, BMP (max 100 MB) · MP4, MOV, MKV (max 2 GB)';
    for (const btn of document.querySelectorAll('.mode-tab')) {
      btn.disabled = false;
    }
    updateWorkspacePrimaryButtons();
    updatePipelineSummary();
  }

  function setEditResolution(res) {
    state.editResolution = res;
    for (const btn of document.querySelectorAll('#opt-edit-res-group .seg-pill')) {
      btn.classList.toggle('active', btn.dataset.res === res);
    }
    updatePipelineSummary();
  }

  function selectFileForWorkspace(file) {
    clearBanner();
    const detected = inferMediaType(file.name);
    if (!detected) {
      showBanner('Unsupported file extension. Use JPG, PNG, WebP, BMP, MP4, MOV, or MKV.', 'error');
      return;
    }
    state.selectedFile = file;
    state.enhanceSourceJobId = null;
    state.selectedMediaType = detected;
    for (const btn of document.querySelectorAll('.mode-tab')) {
      btn.disabled = false;
    }
    $('ws-selected-name').textContent = file.name;
    $('ws-selected-meta').textContent = `${formatMediaType(detected)} · ${formatBytes(file.size)}`;
    if (state.pendingQuickPreset) {
      const q = state.pendingQuickPreset;
      state.pendingQuickPreset = null;
      state.editResolution = detected === 'video' ? q.vidRes : q.imgRes;
      setJobMode(q.mode);
      setClarityPreset(q.clarity);
    }
    syncEditMediaUI(detected);
    updateWorkspacePrimaryButtons();
    navigate('workspace');
  }

  function gatherWorkspaceMetadata() {
    return {
      title: $('opt-meta-title').value.trim(),
      author: $('opt-meta-author').value.trim(),
      copyright: $('opt-meta-copyright').value.trim(),
      comment: $('opt-meta-comment').value.trim(),
    };
  }

  function gatherEditOptions() {
    const isVideo = state.selectedMediaType === 'video';
    const trimStartRaw = $('opt-edit-trim-start').value.trim();
    const trimEndRaw = $('opt-edit-trim-end').value.trim();
    return {
      resolution: state.editResolution,
      clarity_preset: state.editClarityPreset,
      clarity: Number($('opt-edit-clarity').value || 0),
      sharpness: Number($('opt-edit-sharpness').value || 1),
      contrast: Number($('opt-edit-contrast').value || 1),
      brightness: Number($('opt-edit-brightness').value || 1),
      saturation: Number($('opt-edit-saturation').value || 1),
      denoise: $('opt-edit-denoise').value || 'off',
      auto_tone: $('opt-edit-autotone').checked,
      aspect_ratio: $('opt-edit-aspect').value || 'original',
      rotate: Number($('opt-edit-rotate').value || 0),
      flip_h: $('opt-edit-fliph').checked,
      flip_v: $('opt-edit-flipv').checked,
      trim_start: isVideo && trimStartRaw !== '' ? Number(trimStartRaw) : null,
      trim_end: isVideo && trimEndRaw !== '' ? Number(trimEndRaw) : null,
      speed: isVideo ? Number($('opt-edit-speed').value || 1) : 1.0,
      output_format: $('opt-edit-format').value || 'original',
    };
  }

  function applyVideoPreset(preset) {
    $('opt-vid-mark').value = 'auto';
    $('opt-vid-variant').value = 'auto';
    $('opt-vid-legacy').checked = false;
    $('opt-vid-snap').checked = false;
    $('opt-vid-region').value = '';
    if (preset === 'diamond') {
      $('opt-vid-mark').value = 'diamond';
    } else if (preset === '720p-1' || preset === '720p-2') {
      $('opt-vid-variant').value = preset;
    } else if (preset === 'veo') {
      $('opt-vid-mark').value = 'veo';
    } else if (preset === 'legacy') {
      $('opt-vid-legacy').checked = true;
    } else if (preset === 'snap') {
      $('opt-vid-region').value = 'br:auto';
      $('opt-vid-snap').checked = true;
      if (!$('opt-vid-threshold').value) $('opt-vid-threshold').value = '0.15';
    }
  }

  function gatherWorkspaceOptions() {
    const metadata = gatherWorkspaceMetadata();
    const edit = gatherEditOptions();
    if (state.selectedMediaType === 'image') {
      return {
        mode: state.jobMode,
        denoise: $('opt-img-denoise').value,
        sigma: Number($('opt-img-sigma').value || 50),
        strength: Number($('opt-img-strength').value || 120),
        threshold: Number($('opt-img-threshold').value || 0.25),
        force: $('opt-img-force').checked,
        legacy: $('opt-img-legacy').checked,
        edit,
        metadata,
      };
    }
    const alphaRaw = $('opt-vid-alpha').value.trim();
    const threshRaw = $('opt-vid-threshold').value.trim();
    const isSnap = $('opt-vid-snap').checked;
    return {
      mode: state.jobMode,
      mark: $('opt-vid-mark').value,
      legacy: $('opt-vid-legacy').checked,
      ml: $('opt-vid-ml').checked,
      cpu: $('opt-vid-cpu').checked,
      sigma: Number($('opt-vid-sigma').value || 50),
      threshold: threshRaw ? Number(threshRaw) : null,
      variant: $('opt-vid-variant').value,
      region: $('opt-vid-region').value.trim(),
      snap: isSnap,
      snap_threshold: isSnap ? 0.5 : null,
      auto_fallback: $('opt-vid-autofallback').checked,
      veo_alpha: alphaRaw ? Number(alphaRaw) : null,
      edit,
      metadata,
    };
  }

  function validateWorkspaceEditOptions(edit) {
    if (edit.trim_start !== null && (!Number.isFinite(edit.trim_start) || edit.trim_start < 0)) {
      return 'Trim start must be 0 or greater.';
    }
    if (edit.trim_end !== null && (!Number.isFinite(edit.trim_end) || edit.trim_end <= 0)) {
      return 'Trim end must be greater than 0.';
    }
    if (edit.trim_start !== null && edit.trim_end !== null && edit.trim_end <= edit.trim_start) {
      return 'Trim end must be greater than Trim start.';
    }
    return null;
  }

  async function submitWorkspaceJob() {
    clearBanner();
    const editCheckErr = validateWorkspaceEditOptions(gatherEditOptions());
    if (editCheckErr) {
      showBanner(editCheckErr, 'error');
      return;
    }
    const btn = $('ws-submit-btn');
    if (state.enhanceSourceJobId) {
      btn.disabled = true;
      btn.textContent = 'Enhancing...';
      try {
        const job = await apiJson(
          `/api/jobs/${encodeURIComponent(state.enhanceSourceJobId)}/enhance`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              edit: gatherEditOptions(),
              metadata: gatherWorkspaceMetadata(),
              use_source: state.enhanceUseOutput ? 'output' : 'input',
            }),
          }
        );
        clearWorkspaceSelection();
        await openJobInWorkspace(job.id, true);
      } catch (err) {
        updateWorkspacePrimaryButtons();
        showBanner(err.message, 'error');
      }
      return;
    }

    if (!state.selectedFile) return;
    btn.disabled = true;
    btn.textContent = 'Uploading...';
    try {
      const form = new FormData();
      form.append('file', state.selectedFile);
      form.append('options', JSON.stringify(gatherWorkspaceOptions()));
      const job = await apiJson('/api/jobs', { method: 'POST', body: form });
      clearWorkspaceSelection();
      await openJobInWorkspace(job.id, true);
    } catch (err) {
      updateWorkspacePrimaryButtons();
      showBanner(err.message, 'error');
    }
  }

  function stopWorkspacePoll() {
    if (state.pollTimer) {
      window.clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  async function openJobInWorkspace(jobId, showLog) {
    state.activeJobId = jobId;
    navigate('workspace');
    $('ws-open-log-btn').classList.remove('hidden');
    await loadAndRenderJob(jobId);
    refreshWorkspaceQueue();
    if (showLog) openLogModal(jobId);
  }

  async function loadAndRenderJob(jobId) {
    stopWorkspacePoll();
    let consecutiveErrs = 0;
    try {
      const job = await apiJson(`/api/jobs/${encodeURIComponent(jobId)}`);
      if (state.activeJobId !== jobId) return;
      state.activeJob = job;
      renderWorkspaceJob(job);
      updateWorkspacePrimaryButtons();
      loadJobInfo(jobId);
      loadJobMetadata(jobId);
      if (job.status === 'queued' || job.status === 'running') {
        state.pollTimer = window.setInterval(async () => {
          if (state.activeJobId !== jobId) {
            stopWorkspacePoll();
            return;
          }
          try {
            const fresh = await apiJson(`/api/jobs/${encodeURIComponent(jobId)}`);
            if (state.activeJobId !== jobId) return;
            consecutiveErrs = 0;
            state.activeJob = fresh;
            renderWorkspaceJob(fresh);
            updateWorkspacePrimaryButtons();
            refreshWorkspaceQueue();
            if (['completed', 'skipped', 'failed'].includes(fresh.status)) {
              stopWorkspacePoll();
              loadJobInfo(jobId);
              loadJobMetadata(jobId);
              refreshHealth();
            }
          } catch (pollErr) {
            consecutiveErrs += 1;
            if (consecutiveErrs >= 3) {
              stopWorkspacePoll();
              showBanner(`Status polling paused: ${pollErr.message}`, 'error');
            }
          }
        }, 900);
      }
    } catch (err) {
      if (state.activeJobId !== jobId) return;
      renderStateBox($('ws-preview-body'), 'error', err.message, 'alert');
      showBanner(err.message, 'error');
    }
  }

  function renderWorkspaceJob(job) {
    const pill = $('ws-status-pill');
    pill.textContent = `${formatStatus(job.status)} (${job.progress}%)`;
    pill.className = `pill ${job.status}`;
    $('ws-preview-sub').textContent = `${job.filename} · ${formatBytes(job.size_bytes)}`;

    const previewBody = $('ws-preview-body');
    previewBody.innerHTML = '';
    previewBody.className = '';

    const inUrl = `/api/jobs/${encodeURIComponent(job.id)}/input`;
    const outUrl = `/api/jobs/${encodeURIComponent(job.id)}/output?t=${encodeURIComponent(job.finished_at || '')}`;

    if (job.media_type === 'image') {
      if (job.has_output) {
        const toolbar = el('div', { className: 'preview-toolbar' }, [
          el('div', { className: 'preview-toolbar-group' }, [
            el('button', {
              className: `seg-pill ${state.compareView === 'slider' ? 'active' : ''}`.trim(),
              type: 'button',
              textContent: 'Slider',
              onClick: () => {
                state.compareView = 'slider';
                renderWorkspaceJob(job);
              },
            }),
            el('button', {
              className: `seg-pill ${state.compareView === 'side' ? 'active' : ''}`.trim(),
              type: 'button',
              textContent: 'Side by side',
              onClick: () => {
                state.compareView = 'side';
                renderWorkspaceJob(job);
              },
            }),
          ]),
          el('div', { className: 'preview-toolbar-group' }, [
            el('button', {
              className: `seg-pill ${state.imageZoom === 'fit' ? 'active' : ''}`.trim(),
              type: 'button',
              textContent: 'Fit',
              onClick: () => {
                state.imageZoom = 'fit';
                renderWorkspaceJob(job);
              },
            }),
            el('button', {
              className: `seg-pill ${state.imageZoom === 'actual' ? 'active' : ''}`.trim(),
              type: 'button',
              textContent: '100% zoom',
              onClick: () => {
                state.imageZoom = 'actual';
                renderWorkspaceJob(job);
              },
            }),
          ]),
        ]);
        previewBody.appendChild(toolbar);

        if (state.compareView === 'side') {
          const zoomCls = state.imageZoom === 'actual' ? 'compare-pane zoom-actual' : 'compare-pane';
          const sideGrid = el('div', { className: 'compare-side-grid' }, [
            el('div', { className: zoomCls }, [
              el('div', { className: 'compare-pane-label', textContent: 'Before (original)' }),
              el('div', { className: 'compare-pane-scroll' }, el('img', { src: inUrl, alt: 'Original image' })),
            ]),
            el('div', { className: zoomCls }, [
              el('div', { className: 'compare-pane-label', textContent: 'After (enhanced)' }),
              el('div', { className: 'compare-pane-scroll' }, el('img', { src: outUrl, alt: 'Processed output image' })),
            ]),
          ]);
          previewBody.appendChild(sideGrid);
        } else {
          const overlay = el('div', {
            className: 'compare-overlay',
            style: `clip-path: inset(0 ${100 - state.sliderPct}% 0 0);`,
          }, el('img', { src: inUrl, alt: 'Original image' }));
          const divider = el('div', { className: 'compare-divider', style: `left: ${state.sliderPct}%;` }, [
            el('div', { className: 'compare-handle' }, svgIcon(ICONS.sliders, 16)),
          ]);
          const stage = el('div', {
            className: `compare-stage ${state.imageZoom === 'actual' ? 'zoom-actual' : ''}`.trim(),
          }, [
            el('span', { className: 'compare-tag before', textContent: 'Before' }),
            el('span', { className: 'compare-tag after', textContent: 'After' }),
            el('img', { src: outUrl, alt: 'Processed output image' }),
            overlay,
            divider,
          ]);
          const range = el('input', {
            type: 'range',
            min: '0',
            max: '100',
            value: String(state.sliderPct),
            className: 'compare-range',
            'aria-label': 'Before and after comparison slider',
            onInput: (e) => {
              state.sliderPct = Number(e.target.value);
              overlay.style.clipPath = `inset(0 ${100 - state.sliderPct}% 0 0)`;
              divider.style.left = `${state.sliderPct}%`;
            },
          });
          previewBody.appendChild(stage);
          previewBody.appendChild(el('div', { className: 'compare-labels' }, [
            el('span', { textContent: 'Before (original)' }),
            el('span', { textContent: 'After (enhanced)' }),
          ]));
          previewBody.appendChild(range);
        }
      } else {
        const stage = el('div', { className: 'compare-stage' }, el('img', { src: inUrl, alt: 'Original image preview' }));
        previewBody.appendChild(stage);
        previewBody.appendChild(el('p', {
          className: 'muted',
          style: 'margin:12px 0 0;',
          textContent: job.status === 'skipped'
            ? 'No visible watermark detected; original preview shown.'
            : (job.status === 'failed' ? 'Processing failed. Inspect the live log for details.' : 'Processing preview...'),
        }));
      }
    } else {
      const inVid = el('video', { controls: 'true', src: inUrl, preload: 'metadata' });
      const grid = el('div', { className: 'video-compare-grid' }, [
        el('div', null, [
          el('div', { className: 'muted', style: 'font-size:13px;margin-bottom:8px;', textContent: 'Original input' }),
          inVid,
        ]),
      ]);
      if (job.has_output) {
        const outVid = el('video', { controls: 'true', src: outUrl, preload: 'metadata' });
        grid.appendChild(el('div', null, [
          el('div', { className: 'muted', style: 'font-size:13px;margin-bottom:8px;', textContent: 'Enhanced output (audio kept)' }),
          outVid,
        ]));
        const playBtn = el('button', {
          className: 'btn btn-ghost btn-sm',
          type: 'button',
          textContent: 'Sync play both',
          onClick: () => {
            if (inVid.paused || outVid.paused) {
              const t = Math.min(inVid.currentTime || 0, outVid.currentTime || 0);
              inVid.muted = true;
              inVid.currentTime = t;
              outVid.currentTime = t;
              inVid.play().catch(() => {});
              outVid.play().catch(() => {});
              playBtn.textContent = 'Pause both';
            } else {
              inVid.pause();
              outVid.pause();
              playBtn.textContent = 'Sync play both';
            }
          },
        });
        const syncVideoLabel = () => {
          playBtn.textContent = (inVid.paused && outVid.paused) ? 'Sync play both' : 'Pause both';
        };
        inVid.addEventListener('pause', syncVideoLabel);
        outVid.addEventListener('pause', syncVideoLabel);
        inVid.addEventListener('play', syncVideoLabel);
        outVid.addEventListener('play', syncVideoLabel);
        inVid.addEventListener('ended', syncVideoLabel);
        outVid.addEventListener('ended', syncVideoLabel);
        const restartBtn = el('button', {
          className: 'btn btn-ghost btn-sm',
          type: 'button',
          textContent: 'Restart both',
          onClick: () => {
            inVid.muted = true;
            inVid.currentTime = 0;
            outVid.currentTime = 0;
            inVid.play().catch(() => {});
            outVid.play().catch(() => {});
            playBtn.textContent = 'Pause both';
          },
        });
        previewBody.appendChild(el('div', { className: 'preview-toolbar' }, [
          el('div', { className: 'preview-toolbar-group' }, [playBtn, restartBtn]),
          el('span', { className: 'muted', style: 'font-size:12.5px;', textContent: 'Compare input and output frame-by-frame' }),
        ]));
      }
      previewBody.appendChild(grid);
    }

    const details = $('ws-details-body');
    details.innerHTML = '';
    details.className = '';
    details.appendChild(el('dl', { className: 'kv-list' }, [
      el('dt', { textContent: 'Job ID' }),
      el('dd', { textContent: job.id }),
      el('dt', { textContent: 'File' }),
      el('dd', { textContent: `${job.filename} (${formatBytes(job.size_bytes)})` }),
      el('dt', { textContent: 'SHA-256' }),
      el('dd', { textContent: job.sha256 }),
      el('dt', { textContent: 'Status' }),
      el('dd', { textContent: `${formatStatus(job.status)} (${job.progress}%)` }),
      el('dt', { textContent: 'Exit code' }),
      el('dd', { textContent: job.exit_code === null || job.exit_code === undefined ? '-' : String(job.exit_code) }),
      el('dt', { textContent: 'EXIF / XMP' }),
      el('dd', { textContent: job.metadata_preserved ? 'Preserved from source' : 'Kept where supported by format' }),
    ]));

    if (job.error_message) {
      details.appendChild(el('div', {
        className: 'notice-box',
        style: 'margin-top:12px;color:var(--warning);border-color:var(--warning);',
        textContent: job.error_message,
      }));
    }

    const canSubmit = Boolean(state.selectedFile || state.enhanceSourceJobId);
    const dlIsPrimary = job.has_output && !canSubmit;
    const btns = el('div', { className: 'stack-actions' });
    if (job.has_output) {
      btns.appendChild(el('a', {
        className: dlIsPrimary ? 'btn btn-primary' : 'btn btn-ghost',
        href: `/api/jobs/${encodeURIComponent(job.id)}/output?download=1`,
        textContent: 'Download clean file',
      }));
    }
    if (['completed', 'skipped'].includes(job.status)) {
      btns.appendChild(el('button', {
        className: 'btn btn-ghost',
        type: 'button',
        textContent: job.media_type === 'video' ? 'Enhance resolution & clarity (480p–2160p)' : 'Enhance resolution & clarity (1K–4K)',
        onClick: () => startEnhanceFromJob(job),
      }));
    }
    btns.appendChild(el('button', {
      className: 'btn btn-ghost',
      type: 'button',
      textContent: 'Live log',
      onClick: () => openLogModal(job.id),
    }));
    if (job.status === 'failed' || job.status === 'skipped') {
      btns.appendChild(el('button', {
        className: 'btn btn-ghost',
        type: 'button',
        textContent: 'Retry',
        onClick: () => handleRetry(job.id),
      }));
    }
    details.appendChild(btns);
    details.appendChild(el('div', { id: 'ws-media-info', className: 'hidden', style: 'margin-top:16px;' }));
    details.appendChild(el('div', {
      className: 'notice-box',
      textContent: 'Invisible watermarks remain. Source files are never modified.',
    }));
  }

  function startEnhanceFromJob(job) {
    state.selectedFile = null;
    state.enhanceSourceJobId = job.id;
    state.enhanceUseOutput = Boolean(job.has_output);
    state.selectedMediaType = job.media_type;
    $('ws-selected-name').textContent = `Enhancing: ${job.filename}`;
    $('ws-selected-meta').textContent = `${formatMediaType(job.media_type)} · ${job.has_output ? 'Using cleaned output' : 'Using original input'}`;
    syncEditMediaUI(job.media_type);
    setJobMode('edit');
    if (state.editResolution === 'original') {
      setEditResolution(job.media_type === 'video' ? '1080p' : '2k');
    }
    if (state.editClarityPreset === 'off') {
      setClarityPreset('crisp');
    }
    updateWorkspacePrimaryButtons();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  async function loadJobInfo(jobId) {
    const box = $('ws-media-info');
    if (!box) return;
    try {
      const info = await apiJson(`/api/jobs/${encodeURIComponent(jobId)}/info`);
      if (state.activeJobId !== jobId) return;
      const fmtDim = (m) => {
        if (!m || !m.width || !m.height) return '-';
        const parts = [`${m.width}×${m.height}`];
        if (m.format) parts.push(m.format);
        if (m.duration) parts.push(`${m.duration}s`);
        if (m.fps) parts.push(`${m.fps} fps`);
        return parts.join(' · ');
      };
      const inTxt = fmtDim(info.input);
      const outTxt = fmtDim(info.output);
      if (inTxt === '-' && outTxt === '-') return;
      box.classList.remove('hidden');
      box.innerHTML = '';
      const dl = el('dl', { className: 'kv-list' }, [
        el('dt', { textContent: 'Input media' }),
        el('dd', { textContent: inTxt }),
      ]);
      if (outTxt !== '-') {
        dl.appendChild(el('dt', { textContent: 'Output media' }));
        dl.appendChild(el('dd', { textContent: outTxt }));
        const toolbar = document.querySelector('#ws-preview-body .preview-toolbar');
        if (toolbar && !toolbar.querySelector('.compare-info-badge')) {
          const inDims = (info.input && info.input.width) ? `${info.input.width}×${info.input.height}` : '';
          const outDims = (info.output && info.output.width) ? `${info.output.width}×${info.output.height}` : '';
          const badgeTxt = inDims && outDims
            ? `${inDims} -> ${outDims}${info.output.format ? ` · ${info.output.format}` : ''}`
            : outTxt;
          toolbar.appendChild(el('span', { className: 'compare-info-badge', textContent: badgeTxt }));
        }
      }
      box.appendChild(dl);
    } catch {
      // ignore probe errors
    }
  }

  async function loadJobMetadata(jobId) {
    const host = $('ws-metadata-body');
    try {
      const data = await apiJson(`/api/jobs/${encodeURIComponent(jobId)}/metadata`);
      if (state.activeJobId !== jobId) return;
      host.classList.remove('hidden');
      host.innerHTML = '';
      host.appendChild(el('h3', { className: 'card-title', style: 'font-size:14px;margin-bottom:8px;', textContent: 'Embedded metadata' }));

      const tags = (data.output_metadata && Object.keys(data.output_metadata).length > 0)
        ? data.output_metadata
        : (data.input_metadata || {});
      const entries = Object.entries(tags).slice(0, 12);
      if (entries.length === 0) {
        host.appendChild(el('p', {
          className: 'muted',
          style: 'font-size:13px;margin:0 0 12px;',
          textContent: data.exiftool_available ? 'No EXIF/XMP tags detected yet.' : 'Install ExifTool to inspect or edit detailed EXIF/XMP tags.',
        }));
      } else {
        const dl = el('dl', { className: 'kv-list', style: 'margin-bottom:12px;' });
        for (const [k, v] of entries) {
          dl.appendChild(el('dt', { textContent: k }));
          dl.appendChild(el('dd', { textContent: typeof v === 'string' ? v : JSON.stringify(v) }));
        }
        host.appendChild(dl);
      }

      if (state.activeJob && state.activeJob.has_output && data.exiftool_available) {
        const titleIn = el('input', { type: 'text', placeholder: 'Title', value: String(tags['XMP:Title'] || tags['ItemList:Title'] || '') });
        const authorIn = el('input', { type: 'text', placeholder: 'Author / artist', value: String(tags['EXIF:Artist'] || tags['XMP:Creator'] || tags['ItemList:Author'] || '') });
        const copyIn = el('input', { type: 'text', placeholder: 'Copyright', value: String(tags['EXIF:Copyright'] || tags['XMP:Rights'] || tags['ItemList:Copyright'] || '') });
        const commentIn = el('input', { type: 'text', placeholder: 'Comment', value: String(tags['EXIF:UserComment'] || tags['XMP:Description'] || tags['ItemList:Comment'] || '') });

        const formWrap = el('div', { className: 'opts-group' }, [
          el('div', { className: 'field' }, [el('span', { textContent: 'Title' }), titleIn]),
          el('div', { className: 'field' }, [el('span', { textContent: 'Author / artist' }), authorIn]),
          el('div', { className: 'field' }, [el('span', { textContent: 'Copyright' }), copyIn]),
          el('div', { className: 'field' }, [el('span', { textContent: 'Comment' }), commentIn]),
          el('button', {
            className: 'btn btn-ghost btn-sm',
            type: 'button',
            textContent: 'Update output metadata',
            onClick: async () => {
              try {
                await apiJson(`/api/jobs/${encodeURIComponent(jobId)}/metadata`, {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({
                    title: titleIn.value.trim(),
                    author: authorIn.value.trim(),
                    copyright: copyIn.value.trim(),
                    comment: commentIn.value.trim(),
                  }),
                });
                showBanner('Output metadata updated.', 'success');
                loadJobMetadata(jobId);
              } catch (err) {
                showBanner(err.message, 'error');
              }
            },
          }),
        ]);
        host.appendChild(formWrap);
      }
    } catch {
      host.classList.add('hidden');
    }
  }

  async function handleRetry(jobId) {
    try {
      await apiJson(`/api/jobs/${encodeURIComponent(jobId)}/retry`, { method: 'POST' });
      showBanner('Job queued for retry.', 'success');
      if (state.page === 'history') refreshHistory();
      if (state.page === 'workspace') refreshWorkspaceQueue();
      if (state.activeJobId === jobId) loadAndRenderJob(jobId);
      openLogModal(jobId);
    } catch (err) {
      showBanner(err.message, 'error');
    }
  }

  function askDelete(jobId, filename) {
    state.pendingDeleteId = jobId;
    $('delete-modal-text').textContent = `Delete "${filename}" and its local output files permanently?`;
    $('delete-modal').classList.remove('hidden');
  }

  async function confirmDelete() {
    const id = state.pendingDeleteId;
    $('delete-modal').classList.add('hidden');
    if (!id) return;
    try {
      await apiJson(`/api/jobs/${encodeURIComponent(id)}`, { method: 'DELETE' });
      if (state.activeJobId === id) {
        stopWorkspacePoll();
        state.activeJobId = null;
        state.activeJob = null;
        renderStateBox($('ws-preview-body'), '', 'No active job selected. Choose a file above or pick one from the queue.', 'image');
        renderStateBox($('ws-details-body'), '', 'Output details and download controls will appear once a job is queued.', 'inbox');
        $('ws-metadata-body').classList.add('hidden');
        $('ws-status-pill').className = 'pill hidden';
        $('ws-open-log-btn').classList.add('hidden');
        updateWorkspacePrimaryButtons();
      }
      showBanner('Job record deleted.', 'success');
      refreshOverview();
      refreshWorkspaceQueue();
      refreshHistory();
    } catch (err) {
      showBanner(err.message, 'error');
    }
  }

  function closeLogModal() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
    $('log-modal').classList.add('hidden');
  }

  function appendLogLine(ev) {
    state.logEvents.push(ev);
    const term = $('log-terminal');
    const ts = ev.created_at ? new Date(ev.created_at).toLocaleTimeString() : '';
    const line = el('div', {
      className: `log-line ${ev.level || 'info'}`,
      textContent: `[${ts}] [${formatSentence(ev.level || 'info')}] ${ev.message}`,
    });
    term.appendChild(line);
    term.scrollTop = term.scrollHeight;
    $('log-progress-bar').style.width = `${ev.progress ?? 0}%`;
    $('log-modal-sub').textContent = `Progress: ${ev.progress ?? 0}%`;
  }

  function openLogModal(jobId) {
    closeLogModal();
    state.lastSeq = 0;
    state.logEvents = [];
    $('log-terminal').innerHTML = '';
    $('log-progress-bar').style.width = '0%';
    $('log-modal-title').textContent = `Live job log · ${jobId.slice(0, 8)}`;
    $('log-modal').classList.remove('hidden');

    const connect = () => {
      const es = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/events?since_seq=${state.lastSeq}`);
      state.eventSource = es;
      es.addEventListener('job_event', (evt) => {
        const parsed = JSON.parse(evt.data);
        if (parsed.seq > state.lastSeq) {
          state.lastSeq = parsed.seq;
          appendLogLine(parsed);
        }
      });
      es.addEventListener('done', (evt) => {
        const done = JSON.parse(evt.data);
        $('log-modal-sub').textContent = `Finished (${formatStatus(done.status)})`;
        es.close();
        if (state.activeJobId === jobId) loadAndRenderJob(jobId);
        refreshOverview();
        refreshWorkspaceQueue();
        if (state.page === 'history') refreshHistory();
      });
      es.onerror = () => {
        es.close();
      };
    };
    connect();
  }

  async function refreshSettings() {
    try {
      const data = await apiJson('/api/settings');
      if (data.clarity_presets && typeof data.clarity_presets === 'object') {
        Object.assign(CLARITY_PRESET_VALUES, data.clarity_presets);
      }
      const img = data.settings.image || {};
      const vid = data.settings.video || {};

      $('set-img-denoise').value = img.denoise || 'off';
      $('set-img-sigma').value = String(img.sigma ?? 50);
      $('set-img-strength').value = String(img.strength ?? 120);
      $('set-img-threshold').value = String(img.threshold ?? 0.25);

      $('set-vid-variant').value = vid.variant || 'auto';
      $('set-vid-sigma').value = String(vid.sigma ?? 50);
      $('set-vid-cpu').checked = Boolean(vid.cpu);
      $('set-vid-ml').checked = Boolean(vid.ml);

      if (!state.selectedFile) {
        $('opt-img-denoise').value = img.denoise || 'off';
        $('opt-img-sigma').value = String(img.sigma ?? 50);
        $('opt-img-strength').value = String(img.strength ?? 120);
        $('opt-img-threshold').value = String(img.threshold ?? 0.25);
        $('opt-vid-variant').value = vid.variant || 'auto';
        $('opt-vid-preset').value = (vid.variant && vid.variant !== 'auto') ? vid.variant : 'auto';
        $('opt-vid-sigma').value = String(vid.sigma ?? 50);
        $('opt-vid-cpu').checked = Boolean(vid.cpu);
        $('opt-vid-ml').checked = Boolean(vid.ml);
      }

      const dl = $('settings-storage-info');
      dl.innerHTML = '';
      dl.appendChild(el('dt', { textContent: 'Data folder' }));
      dl.appendChild(el('dd', { textContent: data.data_dir }));
      dl.appendChild(el('dt', { textContent: 'Outputs folder' }));
      dl.appendChild(el('dd', { textContent: data.jobs_dir }));

      const engDiv = $('settings-engines-list');
      engDiv.innerHTML = '';
      const addToolRow = (ready, title, detail) => {
        engDiv.appendChild(el('div', { className: 'notice-box engine-status-row', style: 'margin-top:8px;' }, [
          el('span', { className: `status-dot ${ready ? 'ok' : 'warn'}` }),
          el('span', null, [el('strong', { textContent: title }), document.createTextNode(detail)]),
        ]));
      };
      for (const [k, info] of Object.entries(data.engines || {})) {
        addToolRow(
          Boolean(info.installed),
          `${formatSentence(k)} engine: `,
          `${info.version || '-'} (${info.installed ? 'Installed' : 'Missing'}) · ${info.platform}`
        );
      }
      const mt = data.media_tools || {};
      if (mt.opencv) {
        addToolRow(
          Boolean(mt.opencv.available),
          'OpenCV (pixel clarity): ',
          mt.opencv.available ? `v${mt.opencv.version} (LAB CLAHE + bilateral denoise ready)` : 'Not installed (Pillow fallback active)'
        );
      }
      if (mt.numpy) {
        addToolRow(
          Boolean(mt.numpy.available),
          'NumPy (pixel arrays): ',
          mt.numpy.available ? `v${mt.numpy.version} (Ready)` : 'Not installed'
        );
      }
      if (mt.pillow) {
        addToolRow(
          Boolean(mt.pillow.available),
          'Pillow (image scaling): ',
          `v${mt.pillow.version} (Ready)`
        );
      }
      if (mt.ffmpeg) {
        addToolRow(
          Boolean(mt.ffmpeg.available),
          'FFmpeg (video clarity & scaling): ',
          mt.ffmpeg.available ? 'Available (CAS + hqdn3d + unsharp)' : 'Missing (install ffmpeg for video processing)'
        );
      }
    } catch (err) {
      showBanner(err.message, 'error');
    }
  }

  async function saveSettingsForm() {
    try {
      await apiJson('/api/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          image: {
            denoise: $('set-img-denoise').value,
            sigma: Number($('set-img-sigma').value || 50),
            strength: Number($('set-img-strength').value || 120),
            threshold: Number($('set-img-threshold').value || 0.25),
          },
          video: {
            variant: $('set-vid-variant').value,
            sigma: Number($('set-vid-sigma').value || 50),
            cpu: $('set-vid-cpu').checked,
            ml: $('set-vid-ml').checked,
          },
        }),
      });
      showBanner('Settings saved.', 'success');
    } catch (err) {
      showBanner(err.message, 'error');
    }
  }

  async function reinstallEngines() {
    const btn = $('reinstall-engines-btn');
    btn.disabled = true;
    btn.textContent = 'Verifying...';
    try {
      await apiJson('/api/engines/reinstall', { method: 'POST' });
      showBanner('Engines verified and reinstalled.', 'success');
      refreshSettings();
      refreshHealth();
    } catch (err) {
      showBanner(err.message, 'error');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Verify / reinstall engines';
    }
  }

  function wireDropzone(zoneEl, inputEl) {
    zoneEl.addEventListener('click', () => inputEl.click());
    zoneEl.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        inputEl.click();
      }
    });
    inputEl.addEventListener('change', (e) => {
      const f = e.target.files?.[0];
      if (f) selectFileForWorkspace(f);
      inputEl.value = '';
    });
    zoneEl.addEventListener('dragover', (e) => {
      e.preventDefault();
      zoneEl.classList.add('dragover');
    });
    zoneEl.addEventListener('dragleave', () => zoneEl.classList.remove('dragover'));
    zoneEl.addEventListener('drop', (e) => {
      e.preventDefault();
      zoneEl.classList.remove('dragover');
      const f = e.dataTransfer?.files?.[0];
      if (f) selectFileForWorkspace(f);
    });
  }

  function bindEvents() {
    for (const btn of document.querySelectorAll('#sidebar-nav .nav-link')) {
      btn.addEventListener('click', () => navigate(btn.dataset.page));
    }
    $('sidebar-toggle').addEventListener('click', toggleMobileSidebar);
    $('sidebar-backdrop').addEventListener('click', closeMobileSidebar);
    $('theme-toggle').addEventListener('click', () => {
      applyTheme(state.theme === 'dark' ? 'light' : 'dark');
    });
    $('new-job-btn').addEventListener('click', () => navigate('workspace'));
    $('view-all-jobs-btn').addEventListener('click', () => navigate('history'));
    $('ws-refresh-queue-btn').addEventListener('click', refreshWorkspaceQueue);

    wireDropzone($('overview-dropzone'), $('overview-file-input'));
    wireDropzone($('ws-dropzone'), $('ws-file-input'));

    for (const btn of document.querySelectorAll('#overview-preset-bar .seg-pill')) {
      btn.addEventListener('click', () => {
        state.pendingQuickPreset = {
          mode: btn.dataset.quickMode || 'watermark',
          clarity: btn.dataset.quickClarity || 'off',
          imgRes: btn.dataset.quickImgRes || 'original',
          vidRes: btn.dataset.quickVidRes || 'original',
        };
        $('overview-file-input').click();
      });
    }

    $('ws-submit-btn').addEventListener('click', submitWorkspaceJob);
    $('ws-clear-file-btn').addEventListener('click', clearWorkspaceSelection);
    $('ws-open-log-btn').addEventListener('click', () => {
      if (state.activeJobId) openLogModal(state.activeJobId);
    });

    for (const btn of document.querySelectorAll('.mode-tab')) {
      btn.addEventListener('click', () => setJobMode(btn.dataset.mode));
    }
    for (const btn of document.querySelectorAll('#opt-edit-res-group .seg-pill')) {
      btn.addEventListener('click', () => setEditResolution(btn.dataset.res));
    }
    for (const btn of document.querySelectorAll('#opt-clarity-preset-group .seg-pill')) {
      btn.addEventListener('click', () => setClarityPreset(btn.dataset.preset));
    }
    for (const id of ['opt-edit-clarity', 'opt-edit-sharpness', 'opt-edit-contrast', 'opt-edit-brightness', 'opt-edit-saturation']) {
      $(id).addEventListener('input', onClarityControlInput);
    }
    for (const id of ['opt-edit-denoise', 'opt-edit-autotone']) {
      $(id).addEventListener('change', onClarityControlInput);
    }
    for (const id of ['opt-edit-aspect', 'opt-edit-rotate', 'opt-edit-fliph', 'opt-edit-flipv', 'opt-edit-trim-start', 'opt-edit-trim-end', 'opt-edit-speed', 'opt-edit-format']) {
      $(id).addEventListener('change', updatePipelineSummary);
      $(id).addEventListener('input', updatePipelineSummary);
    }
    $('opt-vid-preset').addEventListener('change', (e) => applyVideoPreset(e.target.value));
    syncClarityValueLabels();
    syncEditMediaUI('image');
    updateWorkspacePrimaryButtons();

    $('hist-search').addEventListener('input', () => { state.historyPage = 1; refreshHistory(); });
    $('hist-status').addEventListener('change', () => { state.historyPage = 1; refreshHistory(); });
    $('hist-type').addEventListener('change', () => { state.historyPage = 1; refreshHistory(); });
    $('hist-sort').addEventListener('change', () => { state.historyPage = 1; refreshHistory(); });
    $('hist-prev').addEventListener('click', () => { state.historyPage--; refreshHistory(); });
    $('hist-next').addEventListener('click', () => { state.historyPage++; refreshHistory(); });

    $('save-settings-btn').addEventListener('click', saveSettingsForm);
    $('reinstall-engines-btn').addEventListener('click', reinstallEngines);

    $('close-log-btn').addEventListener('click', closeLogModal);
    $('copy-log-btn').addEventListener('click', async () => {
      const txt = state.logEvents.map((e) => `[${formatSentence(e.level)}] ${e.message}`).join('\n');
      if (navigator.clipboard) await navigator.clipboard.writeText(txt);
    });

    $('cancel-delete-btn').addEventListener('click', () => $('delete-modal').classList.add('hidden'));
    $('confirm-delete-btn').addEventListener('click', confirmDelete);

    $('log-modal').addEventListener('click', (e) => {
      if (e.target === $('log-modal')) closeLogModal();
    });
    $('delete-modal').addEventListener('click', (e) => {
      if (e.target === $('delete-modal')) $('delete-modal').classList.add('hidden');
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        if (!$('log-modal').classList.contains('hidden')) closeLogModal();
        if (!$('delete-modal').classList.contains('hidden')) $('delete-modal').classList.add('hidden');
      }
    });
  }

  initTheme();
  bindEvents();
  refreshHealth();
  refreshSettings();
  refreshOverview();
})();
