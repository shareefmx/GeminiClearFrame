(function () {
  'use strict';

  const THEME_KEY = 'geminiclearframe.theme';
  const IMAGE_EXTS = new Set(['.jpg', '.jpeg', '.png', '.webp', '.bmp']);
  const VIDEO_EXTS = new Set(['.mp4', '.mov', '.mkv']);

  const state = {
    page: 'overview',
    theme: 'light',
    selectedFile: null,
    selectedMediaType: 'image',
    enhanceSourceJobId: null,
    enhanceUseOutput: true,
    jobMode: 'watermark',
    editResolution: 'original',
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
    let saved = 'light';
    try {
      const raw = window.localStorage.getItem(THEME_KEY);
      if (raw === 'dark' || raw === 'light') saved = raw;
    } catch {
      saved = 'light';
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
    $('theme-label').textContent = mode === 'dark' ? 'Light mode' : 'Dark mode';
  }

  const PAGE_TITLES = {
    overview: 'Overview',
    workspace: 'Workspace',
    history: 'Queue & History',
    settings: 'Settings',
    help: 'Help',
  };

  function navigate(page) {
    state.page = page;
    for (const btn of document.querySelectorAll('#sidebar-nav .nav-link')) {
      btn.classList.toggle('active', btn.dataset.page === page);
    }
    for (const sec of document.querySelectorAll('.page')) {
      sec.classList.toggle('active', sec.id === `page-${page}`);
    }
    $('topbar-title').textContent = PAGE_TITLES[page] || 'GeminiClearFrame';
    if (page === 'overview') refreshOverview();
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
      $('topbar-status-label').textContent = allReady ? 'Offline Ready' : 'Setup Needed';
    } catch {
      $('sidebar-engine-dot').className = 'status-dot err';
      $('sidebar-engine-text').textContent = 'Backend offline';
    }
  }

  function renderJobTable(items, container, emptyMsg) {
    container.innerHTML = '';
    if (!items || items.length === 0) {
      container.appendChild(el('div', { className: 'preview-empty', textContent: emptyMsg }));
      return;
    }

    const tbody = el('tbody');
    for (const job of items) {
      const actions = el('div', { style: 'display:flex;gap:6px;flex-wrap:wrap;' }, [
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
          className: 'btn btn-ghost btn-sm',
          type: 'button',
          textContent: 'Delete',
          onClick: () => askDelete(job.id, job.filename),
        })
      );

      const tr = el('tr', null, [
        el('td', null, [
          el('div', { style: 'font-weight:600;', textContent: job.filename }),
          el('div', { className: 'muted', style: 'font-size:11.5px;', textContent: `${job.sha256.slice(0, 12)}...` }),
        ]),
        el('td', { textContent: job.media_type.toUpperCase() }),
        el('td', { textContent: formatBytes(job.size_bytes) }),
        el('td', null, el('span', { className: `pill ${job.status}`, textContent: job.status })),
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
    try {
      const data = await apiJson('/api/jobs?page=1&page_size=6');
      const s = data.stats || {};
      $('stat-processed').textContent = String(s.processed ?? 0);
      $('stat-succeeded').textContent = String(s.succeeded ?? 0);
      $('stat-skipped').textContent = String(s.skipped ?? 0);
      $('stat-failed').textContent = String(s.failed ?? 0);
      renderJobTable(
        data.items,
        $('recent-jobs-container'),
        'No jobs processed yet. Drop an image or video above to begin.'
      );
    } catch (err) {
      showBanner(err.message, 'error');
    }
  }

  async function refreshHistory() {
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
        $('history-table-wrap'),
        'No jobs match the current search or filter.'
      );
      const totalPages = Math.max(1, Math.ceil(data.total / state.historyPageSize));
      $('hist-page-info').textContent = `Page ${state.historyPage} of ${totalPages} (${data.total} total)`;
      $('hist-prev').disabled = state.historyPage <= 1;
      $('hist-next').disabled = state.historyPage >= totalPages;
    } catch (err) {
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

  function syncEditMediaUI(mediaType) {
    $('ws-image-opts').classList.toggle('hidden', mediaType !== 'image');
    $('ws-video-opts').classList.toggle('hidden', mediaType !== 'video');
  }

  function setJobMode(mode) {
    state.jobMode = mode;
    for (const btn of document.querySelectorAll('.mode-tab')) {
      btn.classList.toggle('active', btn.dataset.mode === mode);
    }
    $('ws-edit-panel').open = mode === 'edit' || mode === 'watermark_and_edit';
    $('ws-advanced').classList.toggle('hidden', mode === 'edit');
    updateSubmitLabel();
  }

  function updateSubmitLabel() {
    const btn = $('ws-submit-btn');
    if (state.enhanceSourceJobId) {
      btn.textContent = 'Apply Output Resolution';
      btn.disabled = false;
    } else if (state.jobMode === 'edit') {
      btn.textContent = 'Apply Output Resolution';
      btn.disabled = !state.selectedFile;
    } else {
      btn.textContent = 'Start Processing';
      btn.disabled = !state.selectedFile;
    }
  }

  function setEditResolution(res) {
    state.editResolution = res;
    for (const btn of document.querySelectorAll('#opt-edit-res-group .seg-pill')) {
      btn.classList.toggle('active', btn.dataset.res === res);
    }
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
    $('ws-selected-name').textContent = file.name;
    $('ws-selected-meta').textContent = `${detected.toUpperCase()} · ${formatBytes(file.size)}`;
    syncEditMediaUI(detected);
    updateSubmitLabel();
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
    return {
      resolution: state.editResolution,
    };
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
    return {
      mode: state.jobMode,
      legacy: $('opt-vid-legacy').checked,
      ml: $('opt-vid-ml').checked,
      cpu: $('opt-vid-cpu').checked,
      sigma: Number($('opt-vid-sigma').value || 50),
      variant: $('opt-vid-variant').value,
      region: $('opt-vid-region').value.trim(),
      veo_alpha: alphaRaw ? Number(alphaRaw) : null,
      edit,
      metadata,
    };
  }

  async function submitWorkspaceJob() {
    clearBanner();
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
        state.enhanceSourceJobId = null;
        updateSubmitLabel();
        await openJobInWorkspace(job.id, true);
      } catch (err) {
        updateSubmitLabel();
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
      updateSubmitLabel();
      await openJobInWorkspace(job.id, true);
    } catch (err) {
      updateSubmitLabel();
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
    if (showLog) openLogModal(jobId);
  }

  async function loadAndRenderJob(jobId) {
    stopWorkspacePoll();
    try {
      const job = await apiJson(`/api/jobs/${encodeURIComponent(jobId)}`);
      state.activeJob = job;
      renderWorkspaceJob(job);
      loadJobInfo(jobId);
      loadJobMetadata(jobId);
      if (job.status === 'queued' || job.status === 'running') {
        state.pollTimer = window.setInterval(async () => {
          const fresh = await apiJson(`/api/jobs/${encodeURIComponent(jobId)}`);
          state.activeJob = fresh;
          renderWorkspaceJob(fresh);
          if (['completed', 'skipped', 'failed'].includes(fresh.status)) {
            stopWorkspacePoll();
            loadJobInfo(jobId);
            loadJobMetadata(jobId);
            refreshHealth();
          }
        }, 900);
      }
    } catch (err) {
      showBanner(err.message, 'error');
    }
  }

  function renderWorkspaceJob(job) {
    const pill = $('ws-status-pill');
    pill.textContent = `${job.status} (${job.progress}%)`;
    pill.className = `pill ${job.status}`;
    $('ws-preview-sub').textContent = `${job.filename} · ${formatBytes(job.size_bytes)}`;

    const previewBody = $('ws-preview-body');
    previewBody.innerHTML = '';
    previewBody.className = '';

    const inUrl = `/api/jobs/${encodeURIComponent(job.id)}/input`;
    const outUrl = `/api/jobs/${encodeURIComponent(job.id)}/output?t=${encodeURIComponent(job.finished_at || '')}`;

    if (job.media_type === 'image') {
      if (job.has_output) {
        const overlay = el('div', {
          className: 'compare-overlay',
          style: `clip-path: inset(0 ${100 - state.sliderPct}% 0 0);`,
        }, el('img', { src: inUrl, alt: 'Original image' }));
        const divider = el('div', { className: 'compare-divider', style: `left: ${state.sliderPct}%;` });
        const stage = el('div', { className: 'compare-stage' }, [
          el('img', { src: outUrl, alt: 'Cleaned output image' }),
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
          el('span', { textContent: 'Before (Original)' }),
          el('span', { textContent: 'After (Cleaned)' }),
        ]));
        previewBody.appendChild(range);
      } else {
        const stage = el('div', { className: 'compare-stage' }, el('img', { src: inUrl, alt: 'Original image preview' }));
        previewBody.appendChild(stage);
        previewBody.appendChild(el('p', {
          className: 'muted',
          style: 'margin:8px 0 0;',
          textContent: job.status === 'skipped' ? 'No visible watermark detected; original preview shown.' : 'Processing preview...',
        }));
      }
    } else {
      const grid = el('div', { className: 'video-compare-grid' }, [
        el('div', null, [
          el('div', { className: 'muted', style: 'font-size:12px;margin-bottom:4px;', textContent: 'Original Input' }),
          el('video', { controls: 'true', src: inUrl }),
        ]),
      ]);
      if (job.has_output) {
        grid.appendChild(el('div', null, [
          el('div', { className: 'muted', style: 'font-size:12px;margin-bottom:4px;', textContent: 'Processed Output (Audio Kept)' }),
          el('video', { controls: 'true', src: outUrl }),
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
      el('dd', { textContent: `${job.status} (${job.progress}%)` }),
      el('dt', { textContent: 'Exit Code' }),
      el('dd', { textContent: job.exit_code === null || job.exit_code === undefined ? '-' : String(job.exit_code) }),
      el('dt', { textContent: 'EXIF / XMP' }),
      el('dd', { textContent: job.metadata_preserved ? 'Preserved from source' : 'Kept where supported by format' }),
    ]));

    if (job.error_message) {
      details.appendChild(el('div', {
        className: 'notice-box',
        style: 'margin-top:12px;color:var(--warning);',
        textContent: job.error_message,
      }));
    }

    const btns = el('div', { className: 'stack-actions' });
    if (job.has_output) {
      btns.appendChild(el('a', {
        className: 'btn btn-primary',
        href: `/api/jobs/${encodeURIComponent(job.id)}/output?download=1`,
        textContent: 'Download Clean File',
      }));
    }
    if (['completed', 'skipped'].includes(job.status)) {
      btns.appendChild(el('button', {
        className: 'btn btn-ghost',
        type: 'button',
        textContent: 'Change Resolution (480p–2160p)',
        onClick: () => startEnhanceFromJob(job),
      }));
    }
    btns.appendChild(el('button', {
      className: 'btn btn-ghost',
      type: 'button',
      textContent: 'Live Log',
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
    details.appendChild(el('div', { id: 'ws-media-info', className: 'hidden', style: 'margin-top:12px;' }));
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
    $('ws-selected-name').textContent = `Scaling: ${job.filename}`;
    $('ws-selected-meta').textContent = `${job.media_type.toUpperCase()} · ${job.has_output ? 'Using cleaned output' : 'Using original input'}`;
    syncEditMediaUI(job.media_type);
    setJobMode('edit');
    if (state.editResolution === 'original') setEditResolution('1080p');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  async function loadJobInfo(jobId) {
    const box = $('ws-media-info');
    if (!box) return;
    try {
      const info = await apiJson(`/api/jobs/${encodeURIComponent(jobId)}/info`);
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
        el('dt', { textContent: 'Input Media' }),
        el('dd', { textContent: inTxt }),
      ]);
      if (outTxt !== '-') {
        dl.appendChild(el('dt', { textContent: 'Output Media' }));
        dl.appendChild(el('dd', { textContent: outTxt }));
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
      host.classList.remove('hidden');
      host.innerHTML = '';
      host.appendChild(el('h3', { className: 'card-title', style: 'font-size:14px;margin-bottom:8px;', textContent: 'Embedded Metadata' }));

      const tags = (data.output_metadata && Object.keys(data.output_metadata).length > 0)
        ? data.output_metadata
        : (data.input_metadata || {});
      const entries = Object.entries(tags).slice(0, 12);
      if (entries.length === 0) {
        host.appendChild(el('p', {
          className: 'muted',
          style: 'font-size:12.5px;margin:0 0 10px;',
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
        const authorIn = el('input', { type: 'text', placeholder: 'Author / Artist', value: String(tags['EXIF:Artist'] || tags['XMP:Creator'] || tags['ItemList:Author'] || '') });
        const copyIn = el('input', { type: 'text', placeholder: 'Copyright', value: String(tags['EXIF:Copyright'] || tags['XMP:Rights'] || tags['ItemList:Copyright'] || '') });
        const commentIn = el('input', { type: 'text', placeholder: 'Comment', value: String(tags['EXIF:UserComment'] || tags['XMP:Description'] || tags['ItemList:Comment'] || '') });

        const formWrap = el('div', { className: 'opts-group' }, [
          el('div', { className: 'field' }, [el('span', { textContent: 'Title' }), titleIn]),
          el('div', { className: 'field' }, [el('span', { textContent: 'Author / Artist' }), authorIn]),
          el('div', { className: 'field' }, [el('span', { textContent: 'Copyright' }), copyIn]),
          el('div', { className: 'field' }, [el('span', { textContent: 'Comment' }), commentIn]),
          el('button', {
            className: 'btn btn-ghost btn-sm',
            type: 'button',
            textContent: 'Update Output Metadata',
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
        state.activeJobId = null;
        $('ws-preview-body').innerHTML = '<p>No active job selected.</p>';
        $('ws-preview-body').className = 'preview-empty';
        $('ws-details-body').innerHTML = '<p>Select or upload a file to inspect output.</p>';
        $('ws-details-body').className = 'details-empty';
        $('ws-metadata-body').classList.add('hidden');
      }
      showBanner('Job record deleted.', 'success');
      refreshOverview();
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
      textContent: `[${ts}] [${String(ev.level || 'info').toUpperCase()}] ${ev.message}`,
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
    $('log-modal-title').textContent = `Live Job Log · ${jobId.slice(0, 8)}`;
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
        $('log-modal-sub').textContent = `Finished (${done.status})`;
        es.close();
        if (state.activeJobId === jobId) loadAndRenderJob(jobId);
        refreshOverview();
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

      // Mirror defaults into Workspace inputs if no file is loaded yet
      if (!state.selectedFile) {
        $('opt-img-denoise').value = img.denoise || 'off';
        $('opt-img-sigma').value = String(img.sigma ?? 50);
        $('opt-img-strength').value = String(img.strength ?? 120);
        $('opt-img-threshold').value = String(img.threshold ?? 0.25);
        $('opt-vid-variant').value = vid.variant || 'auto';
        $('opt-vid-sigma').value = String(vid.sigma ?? 50);
        $('opt-vid-cpu').checked = Boolean(vid.cpu);
        $('opt-vid-ml').checked = Boolean(vid.ml);
      }

      const dl = $('settings-storage-info');
      dl.innerHTML = '';
      dl.appendChild(el('dt', { textContent: 'Data Folder' }));
      dl.appendChild(el('dd', { textContent: data.data_dir }));
      dl.appendChild(el('dt', { textContent: 'Outputs Folder' }));
      dl.appendChild(el('dd', { textContent: data.jobs_dir }));

      const engDiv = $('settings-engines-list');
      engDiv.innerHTML = '';
      for (const [k, info] of Object.entries(data.engines || {})) {
        engDiv.appendChild(el('div', { className: 'notice-box', style: 'margin-top:8px;' }, [
          el('strong', { textContent: `${k.toUpperCase()} Engine: ` }),
          document.createTextNode(`${info.version || '-'} (${info.installed ? 'Installed' : 'Missing'}) · ${info.platform}`),
        ]));
      }
      const mt = data.media_tools || {};
      if (mt.pillow) {
        engDiv.appendChild(el('div', { className: 'notice-box', style: 'margin-top:8px;' }, [
          el('strong', { textContent: 'Pillow (Image Editor): ' }),
          document.createTextNode(`v${mt.pillow.version} (Ready)`),
        ]));
      }
      if (mt.ffmpeg) {
        engDiv.appendChild(el('div', { className: 'notice-box', style: 'margin-top:8px;' }, [
          el('strong', { textContent: 'FFmpeg (Video Editor): ' }),
          document.createTextNode(mt.ffmpeg.available ? 'Available' : 'Missing (install ffmpeg for video edit/upscale)'),
        ]));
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
      btn.textContent = 'Verify / Reinstall Engines';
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
    $('theme-toggle').addEventListener('click', () => {
      applyTheme(state.theme === 'dark' ? 'light' : 'dark');
    });
    $('new-job-btn').addEventListener('click', () => navigate('workspace'));
    $('view-all-jobs-btn').addEventListener('click', () => navigate('history'));

    wireDropzone($('overview-dropzone'), $('overview-file-input'));
    wireDropzone($('ws-dropzone'), $('ws-file-input'));

    $('ws-submit-btn').addEventListener('click', submitWorkspaceJob);
    $('ws-open-log-btn').addEventListener('click', () => {
      if (state.activeJobId) openLogModal(state.activeJobId);
    });

    for (const btn of document.querySelectorAll('.mode-tab')) {
      btn.addEventListener('click', () => setJobMode(btn.dataset.mode));
    }
    for (const btn of document.querySelectorAll('#opt-edit-res-group .seg-pill')) {
      btn.addEventListener('click', () => setEditResolution(btn.dataset.res));
    }
    syncEditMediaUI('image');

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
      const txt = state.logEvents.map((e) => `[${e.level}] ${e.message}`).join('\n');
      if (navigator.clipboard) await navigator.clipboard.writeText(txt);
    });

    $('cancel-delete-btn').addEventListener('click', () => $('delete-modal').classList.add('hidden'));
    $('confirm-delete-btn').addEventListener('click', confirmDelete);
  }

  initTheme();
  bindEvents();
  refreshHealth();
  refreshOverview();
})();
