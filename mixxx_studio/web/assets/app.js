/* Toolbox4Mixxx — frontend controller. No external dependencies. */
(() => {
  'use strict';

  const ROUTES = ['dashboard', 'insights', 'live', 'export', 'library', 'genres', 'sync', 'settings'];
  const ROUTE_META = {
    dashboard: {
      eyebrow: 'Übersicht',
      title: 'Deine Bibliothek auf einen Blick',
      subtitle:
        'Alles, was du für deine nächste Session wissen musst – direkt aus deiner Mixxx-Datenbank gelesen.',
      short: 'Übersicht',
    },
    insights: {
      eyebrow: 'Library Insights',
      title: 'Deine Sets in Zahlen.',
      subtitle:
        'Aktivität, Genres und Wiedergabezeit aus deiner Mixxx-History – direkt aus der Datenbank gelesen.',
      short: 'Insights',
    },
    live: {
      eyebrow: 'Live',
      title: 'Was läuft. Was passt als Nächstes?',
      subtitle:
        'Aktueller Track aus Mixxx und Vorschläge aus History und [Setlist]-Playlists – nur während diese Seite geöffnet ist.',
      short: 'Live',
    },
    export: {
      eyebrow: 'Rekordbox',
      title: 'Deine Bibliothek. Booth-fertig.',
      subtitle:
        'Exportiere Tracks, Beatgrids, Hotcues, Playlists und Crates – oder übernimm Änderungen aus Rekordbox.',
      short: 'Rekordbox',
    },
    library: {
      eyebrow: 'Bibliothek',
      title: 'Ordnung, die bleibt.',
      subtitle:
        'Jahr, Recently Added und Genre-Schreibweisen pflegen – mit Vorschau, Bestätigung und Backup.',
      short: 'Bibliothek',
    },
    genres: {
      eyebrow: 'Genres',
      title: 'Deine Genres. Deine Crates.',
      subtitle:
        'Haupt- und Subgenres aus der Datenbank – Zuordnungen steuerst du direkt über die Genre-Crates.',
      short: 'Genres',
    },
    sync: {
      eyebrow: 'Sync',
      title: 'Ein Stand. Alle Geräte.',
      subtitle:
        'Sichere Datenbank, Waveform-Analyse, Einstellungen und Sampler in einen Sync-Ordner und stelle sie auf einem anderen Rechner wieder her.',
      short: 'Sync',
    },
    settings: {
      eyebrow: 'Konfiguration',
      title: 'Alles an seinem Platz',
      subtitle:
        'Datenbank, Exportpfad und Darstellung – automatisch lokal gespeichert.',
      short: 'Einstellungen',
    },
  };

  const SYNC_COMPONENT_FALLBACK = {
    database: {
      label: 'Datenbank',
      description: 'Tracks, Cues, Beatgrids, Playlists und History.',
      icon: 'database',
    },
    analysis: {
      label: 'Waveform-Analyse',
      description: 'analysis/ mit Waveform-Übersichten und Detail-Waveforms; kann sehr groß sein.',
      icon: 'wave',
    },
    settings: {
      label: 'Mixxx-Einstellungen',
      description: 'mixxx.cfg mit allgemeinen Mixxx-Einstellungen.',
      icon: 'settings',
    },
    studioSettings: {
      label: 'Toolbox4Mixxx-Einstellungen',
      description: 'Sprache, Theme, Funktionen, Hauptgenres, Startup-Auswahl und Exportoptionen. Lokale Pfade bleiben gerätespezifisch.',
      icon: 'settings',
    },
    audio: {
      label: 'Soundkarten-Konfiguration',
      description: 'soundconfig.xml mit den Audio-Geräten.',
      icon: 'headphones',
    },
    samplers: {
      label: 'Sampler + WAVs',
      description: 'samplers.xml und die darin referenzierten WAV-Dateien.',
      icon: 'wave',
    },
    controllers: {
      label: 'Controller-Mappings',
      description: 'controllers/ mit eigenen Presets und Skripten.',
      icon: 'shuffle',
    },
    effects: {
      label: 'Effekt-Presets',
      description: 'effects/ und effects.xml.',
      icon: 'sparkles',
    },
  };

  const SYNC_COMPONENT_ORDER = [
    'database',
    'analysis',
    'settings',
    'studioSettings',
    'audio',
    'samplers',
    'controllers',
    'effects',
  ];

  const STARTUP_TASK_ORDER = ['nextcloudLoad', 'm3uSync', 'genreApply'];
  const STARTUP_TASK_META = {
    nextcloudLoad: {
      label: 'Sync-Paket laden',
      description: 'Wiederherstellen aus dem Sync-Ordner mit der Auswahl im Sync-Bereich.',
      icon: 'sync',
    },
    m3uSync: {
      label: 'M3U-Playlists synchronisieren',
      description: 'Aktualisiert die gemerkten Mixxx-Playlists aus dem M3U-Ordner.',
      icon: 'playlist',
    },
    genreApply: {
      label: 'Genre-Crates synchronisieren',
      description: 'Baut Genre-Crates und den Auffang-Crate „Genre Zuordnen“ aus der Datenbank auf.',
      icon: 'tag',
    },
  };

  const AVATAR_PIGMENTS = [
    '#7A4718',
    '#2B4C65',
    '#4A6B53',
    '#A6442E',
    '#6B5A48',
    '#8A3B2B',
    '#3F4A2E',
    '#5B3C2A',
  ];

  const THEME_OPTIONS = [
    { id: 'dark', label: 'Karoo Night', hint: 'Dunkel · erdige Infrastruktur' },
    { id: 'light', label: 'Umkhanya Limewash', hint: 'Hell · Kalk und Pigment' },
  ];

  const LANGUAGE_OPTIONS = [
    { id: 'auto', label: 'Automatisch' },
    { id: 'de', label: 'Deutsch' },
    { id: 'en', label: 'English' },
  ];

  const I18N_SKIP_SELECTOR = [
    'script',
    'style',
    'noscript',
    'code',
    'pre',
    'textarea',
    'tbody',
    '.track-copy',
    '.track-title',
    '.track-artist',
    '.artist-copy strong',
    '.insight-rank-copy strong',
    '.live-current-title',
    '.live-history-copy',
    '.suggestion-card',
    '.diff-track',
    '.song-title',
    '.genre-name',
    '.db-copy strong',
    '.brand-copy strong',
    '.cover-art',
  ].join(',');

  const MONTH_LABELS = [
    'Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun',
    'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez',
  ];

  const FEATURE_ROUTES = {
    library: 'library',
    genres: 'genres',
  };

  const FEATURE_OPTIONS = [
    {
      id: 'library',
      label: 'Bibliothekspflege',
      description: 'Jahr bereinigen, Recently Added und Genre-Schreibweisen pflegen.',
      icon: 'bookmark',
    },
    {
      id: 'genres',
      label: 'Genre-Crates',
      description: 'Haupt- und Subgenres verwalten und Genre-Crates synchronisieren.',
      icon: 'tag',
    },
  ];



  const state = {
    token: null,
    app: null,
    settings: null,
    database: null,
    route: 'dashboard',
    insightNavOpen: false,
    pendingInsightSection: null,
    dashboard: null,
    dashboardError: null,
    dashboardLoading: false,
    summary: null,
    summaryError: null,
    summaryLoading: false,
    insights: null,
    insightsError: null,
    insightsLoading: false,
    saveStatus: 'saved',
    exportTab: 'export',
    exportForm: {
      path: '',
      options: { beatgrid: true, hotcues: true, playlists: true },
    },
    live: null,
    liveError: null,
    liveLoading: false,
    liveSignature: '',
    syncForm: {
      folder: '',
      components: {
        database: true,
        settings: true,
        studioSettings: true,
        audio: true,
        samplers: true,
        controllers: true,
        effects: true,
      },
    },
    syncView: {
      status: null,
      statusLoading: false,
      statusError: null,
      folderBusy: false,
      preview: null,
      pendingAction: null,
      previewContext: null,
      previewLoading: null,
      previewError: null,
      job: null,
      actionError: null,
    },
    maintenance: {
      preview: null,
      loading: false,
      error: null,
      busyAction: null,
      actionError: null,
      result: null,
    },
    genreView: {
      data: null,
      loading: false,
      error: null,
      preview: null,
      previewBusy: false,
      previewError: null,
      applyBusy: false,
      applyError: null,
      result: null,
      rename: null,
      refreshConfirm: false,
      refreshBusy: false,
      actionBusy: null,
    },
    startupView: {
      preview: null,
      previewLoading: false,
      previewError: null,
      taskBusy: null,
      runBusy: false,
      runError: null,
      result: null,
    },
    m3uView: {
      preview: null,
      loading: false,
      error: null,
      folderBusy: false,
      confirmOpen: false,
      applyBusy: false,
      applyError: null,
    },
    songView: {
      open: false,
      loading: false,
      error: null,
      scope: 'all',
      genre: null,
      label: '',
      songs: [],
      total: 0,
      query: '',
    },
    importView: {
      path: '',
      preview: null,
      previewBusy: false,
      applyBusy: false,
      error: null,
      applied: null,
    },
    view: {
      search: '',
      dbDraft: '',
      dbBusy: null,
      dbError: null,
      dbNotice: '',
      exportBusy: false,
      exportPathBusy: false,
      exportResult: null,
      exportError: null,
      refreshBusy: false,
    },
    requestIds: { summary: 0, dashboard: 0, insights: 0, export: 0, live: 0, sync: 0, maintenance: 0, genres: 0, m3u: 0, startup: 0, songs: 0 },
  };

  let summaryPromise = null;
  let dashboardPromise = null;
  let insightsPromise = null;
  let dashboardPollTimer = null;
  let settingsQueue = Promise.resolve();
  let livePollTimer = null;
  let livePollActive = false;
  let liveRequestId = 0;
  let syncJobTimer = null;
  let syncJobPollActive = false;
  let syncPreviewRequestId = 0;

  function uiLocale() {
    return currentUiLanguage() === 'en' ? 'en-GB' : 'de-DE';
  }

  function $(selector, root = document) {
    return root.querySelector(selector);
  }

  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (character) => {
      switch (character) {
        case '&':
          return '&amp;';
        case '<':
          return '&lt;';
        case '>':
          return '&gt;';
        case '"':
          return '&quot;';
        case "'":
          return '&#39;';
        default:
          return character;
      }
    });
  }

  function icon(name) {
    return `<svg class="icon" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
  }

  function fmtNumber(value) {
    const number = Number(value);
    return new Intl.NumberFormat(uiLocale()).format(
      Number.isFinite(number) ? number : 0
    );
  }

  function fmtBpm(value) {
    const number = Number(value);
    if (!Number.isFinite(number) || number <= 0) return '';
    return new Intl.NumberFormat(uiLocale(), {
      maximumFractionDigits: 2,
    }).format(number);
  }

  function fmtBytes(value) {
    const bytes = Number(value);
    if (!Number.isFinite(bytes) || bytes <= 0) return '';
    if (bytes < 1024) return `${fmtNumber(bytes)} B`;
    const formatter = new Intl.NumberFormat(uiLocale(), {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    });
    if (bytes < 1024 * 1024) return `${formatter.format(bytes / 1024)} KB`;
    return `${formatter.format(bytes / (1024 * 1024))} MB`;
  }

  function fmtDuration(seconds) {
    const totalMinutes = Math.round((Number(seconds) || 0) / 60);
    if (totalMinutes <= 0) return '0 min';
    const hours = Math.floor(totalMinutes / 60);
    const minutes = totalMinutes % 60;
    return hours > 0 ? `${fmtNumber(hours)} h ${minutes} min` : `${fmtNumber(minutes)} min`;
  }

  function fmtDateTime(value) {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return '–';
    return date.toLocaleString(uiLocale(), {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  }

  function fmtCueTime(value) {
    const seconds = Number(value);
    if (!Number.isFinite(seconds)) return '–';
    const negative = seconds < 0;
    const absolute = Math.abs(seconds);
    const minutes = Math.floor(absolute / 60);
    const rest = absolute - minutes * 60;
    const restText = rest.toFixed(1).padStart(4, '0').replace(
      '.',
      uiLocale() === 'en-GB' ? '.' : ','
    );
    return `${negative ? '-' : ''}${minutes}:${restText}`;
  }

  function colorHex(value) {
    const number = Number(value);
    if (!Number.isFinite(number)) return '#000000';
    return `#${(Math.max(0, Math.trunc(number)) & 0xffffff).toString(16).padStart(6, '0').toUpperCase()}`;
  }

  function colorSwatch(value) {
    return `<span class="color-dot" style="background:${esc(colorHex(value))}" aria-hidden="true"></span>`;
  }

  function renderMessageList(items, options = {}) {
    const { tone = 'warning', title = '' } = options;
    const values = (items || []).filter(Boolean);
    if (!values.length) return '';
    const iconName = tone === 'danger' ? 'alert' : tone === 'info' ? 'info' : 'alert';
    return `
      <div class="notice notice-${esc(tone)}">
        ${icon(iconName)}
        <div>
          ${title ? `<strong>${esc(title)}</strong><br>` : ''}
          ${values.map((item) => esc(item)).join('<br>')}
        </div>
      </div>
    `;
  }

  function pathButton(label, path, iconName = 'folder-open') {
    if (!path) return '';
    return `
      <button class="btn btn-secondary btn-sm" type="button" data-action="reveal-path" data-path="${esc(path)}">
        ${icon(iconName)}<span>${esc(label)}</span>
      </button>
    `;
  }

  function componentLabels(ids) {
    return (ids || []).map((id) => {
      const meta = (state.syncView.status && state.syncView.status.components || [])
        .find((item) => item.id === id) || SYNC_COMPONENT_FALLBACK[id];
      return meta ? meta.label : id;
    });
  }

  function displaySong(value) {
    const text = String(value ?? '').trim();
    return text || 'Unbenannter Track';
  }

  function displayArtist(value) {
    return String(value ?? '').trim() || 'Unbekannter Künstler';
  }

  function displayTitle(value) {
    return String(value ?? '').trim() || 'Ohne Titel';
  }

  function avatarData(name) {
    const text = displaySong(name);
    const artistPart = text.includes(' - ') ? text.split(' - ')[0] : text;
    let hash = 0;
    for (const character of text) {
      hash = (hash * 31 + character.codePointAt(0)) >>> 0;
    }
    const background = AVATAR_PIGMENTS[hash % AVATAR_PIGMENTS.length];
    const words = artistPart
      .replace(/[^\p{L}\p{N}\s&.-]/gu, ' ')
      .split(/\s+/)
      .filter((word) => /[\p{L}\p{N}]/u.test(word));
    let initials = '';
    if (words.length >= 2) {
      initials = `${words[0][0] || ''}${words[1][0] || ''}`;
    } else {
      initials = (words[0] || '?').slice(0, 2);
    }
    return {
      initials: initials.toLocaleUpperCase('de-DE') || '?',
      style: `background:${background}`,
    };
  }

  function avatarHtml(name, extraClass = '') {
    const avatar = avatarData(name);
    return `<span class="avatar${extraClass ? ` ${extraClass}` : ''}" style="${esc(avatar.style)}" aria-hidden="true">${esc(avatar.initials)}</span>`;
  }

  function coverUrl(trackId) {
    if (!trackId) return '';
    return `/api/cover?id=${encodeURIComponent(trackId)}&token=${encodeURIComponent(state.token || '')}`;
  }

  function coverHtml(trackId, fallbackName, extraClass = '', fallbackAvatarClass = '') {
    if (!trackId) {
      return avatarHtml(fallbackName || '', fallbackAvatarClass);
    }
    return `<span class="cover-art${extraClass ? ` ${extraClass}` : ''}" aria-hidden="true"><img src="${esc(coverUrl(trackId))}" alt="" loading="lazy" decoding="async"></span>`;
  }

  function buttonHtml(label, iconName = '', options = {}) {
    const {
      action = '',
      nav = '',
      variant = 'secondary',
      busy = false,
      busyLabel = '',
      size = '',
      block = false,
      disabled = false,
      title = '',
      ariaLabel = '',
      extraAttributes = '',
    } = options;
    const classes = ['btn', `btn-${variant}`];
    if (size) classes.push(`btn-${size}`);
    if (block) classes.push('btn-block');
    const attributes = [];
    if (action) attributes.push(`data-action="${esc(action)}"`);
    if (nav) attributes.push(`data-nav="${esc(nav)}"`);
    if (title) attributes.push(`title="${esc(title)}"`);
    if (ariaLabel) attributes.push(`aria-label="${esc(ariaLabel)}"`);
    const isDisabled = disabled || busy;
    const content = busy
      ? `<span class="spinner" aria-hidden="true"></span>${esc(busyLabel || label)}`
      : `${iconName ? icon(iconName) : ''}${label ? `<span>${esc(label)}</span>` : ''}`;
    if (extraAttributes) attributes.push(extraAttributes);
    return `<button type="button" class="${classes.join(' ')}"${isDisabled ? ' disabled' : ''}${busy ? ' data-loading="true" aria-busy="true"' : ''}${attributes.length ? ` ${attributes.join(' ')}` : ''}>${content}</button>`;
  }

  function pageHead(meta, actions = '') {
    return `
      <header class="page-head">
        <div>
          <span class="page-eyebrow">${esc(meta.eyebrow)}</span>
          <h1>${esc(meta.title)}</h1>
          <p class="page-sub">${esc(meta.subtitle)}</p>
        </div>
        ${actions ? `<div class="head-actions">${actions}</div>` : ''}
      </header>
    `;
  }

  function refreshButton(busy = false) {
    return buttonHtml('Aktualisieren', 'refresh', {
      action: 'refresh',
      variant: 'secondary',
      busy,
      busyLabel: 'Aktualisiere …',
    });
  }

  function errorBlock(message) {
    if (!message) return '';
    return `<div class="field-error">${icon('alert')}<span>${esc(message)}</span></div>`;
  }

  function emptyPanel({ iconName = 'info', title, text, actions = '' }) {
    return `
      <div class="empty-panel">
        <span class="empty-icon">${icon(iconName)}</span>
        <h3>${esc(title)}</h3>
        <p>${esc(text)}</p>
        ${actions ? `<div class="empty-actions">${actions}</div>` : ''}
      </div>
    `;
  }

  // API and tokens --------------------------------------------------------

  function readToken() {
    const url = new URL(window.location.href);
    const fromUrl = url.searchParams.get('token');
    let token = fromUrl || sessionStorage.getItem('mixxx-studio-token');
    if (fromUrl) {
      sessionStorage.setItem('mixxx-studio-token', fromUrl);
      url.searchParams.delete('token');
      window.history.replaceState(
        window.history.state,
        '',
        url.pathname + (url.search ? url.search : '') + url.hash
      );
    }
    return token || null;
  }

  function apiFailure(message, code = 'REQUEST_FAILED', status = 0) {
    const error = new Error(message);
    error.code = code;
    error.status = status;
    return error;
  }

  function showConnectionLost(message) {
    const overlay = $('#connection-overlay');
    const copy = $('#connection-message');
    if (copy) copy.textContent = message;
    if (overlay) overlay.hidden = false;
    if (overlay) applyI18n(overlay);
  }

  function hideConnectionLost() {
    const overlay = $('#connection-overlay');
    if (overlay) overlay.hidden = true;
  }

  async function api(path, options = {}) {
    const method = options.method || 'GET';
    const headers = { 'X-Mixxx-Studio-Token': state.token || '' };
    let body;
    if (options.body !== undefined && options.body !== null) {
      headers['Content-Type'] = 'application/json';
      body = JSON.stringify(options.body);
    }

    let response;
    try {
      response = await fetch(path, {
        method,
        headers,
        body,
        cache: 'no-store',
      });
    } catch (networkError) {
      showConnectionLost(
        'Toolbox4Mixxx läuft nicht mehr. Bitte starte die App über die Verknüpfung erneut.'
      );
      const error = apiFailure(
        'Der lokale Dienst ist nicht erreichbar.',
        'CONNECTION_LOST'
      );
      error.isConnectionError = true;
      throw error;
    }

    let data = null;
    try {
      data = await response.json();
    } catch (parseError) {
      data = null;
    }

    if (response.status === 401) {
      showConnectionLost(
        'Die lokale Sitzung ist abgelaufen. Bitte starte Toolbox4Mixxx über die Verknüpfung erneut.'
      );
      const error = apiFailure(
        'Die lokale Sitzung ist abgelaufen.',
        'UNAUTHORIZED',
        response.status
      );
      error.isConnectionError = true;
      throw error;
    }

    if (!response.ok) {
      const error = apiFailure(
        (data && data.error) || `Anfrage fehlgeschlagen (${response.status}).`,
        (data && data.code) || 'REQUEST_FAILED',
        response.status
      );
      throw error;
    }

    hideConnectionLost();
    return data;
  }

  function setRouteHash(route, replace) {
    const target = `#${route}`;
    if (window.location.hash === target) return;
    const url = `${window.location.pathname}${window.location.search}${target}`;
    if (replace) {
      window.history.replaceState({ route }, '', url);
    } else {
      window.history.pushState({ route }, '', url);
    }
  }

  function featureEnabled(feature) {
    const features = state.settings && state.settings.features;
    return Boolean(features && features[feature]);
  }

  function routeEnabled(route) {
    const feature = FEATURE_ROUTES[route];
    return !feature || featureEnabled(feature);
  }

  function visibleStartupTasks() {
    return STARTUP_TASK_ORDER.filter(
      (task) => task !== 'genreApply' || featureEnabled('genres')
    );
  }

  function parseHashRoute() {
    const route = window.location.hash.replace(/^#\/?/, '');
    return ROUTES.includes(route) && routeEnabled(route) ? route : null;
  }

  function navigate(route, options = {}) {
    const { replace = false, persist = true, load = true } = options;
    const requested = ROUTES.includes(route) ? route : 'dashboard';
    const target = routeEnabled(requested) ? requested : 'dashboard';
    setRouteHash(target, replace);
    state.route = target;
    if (target === 'insights') state.insightNavOpen = true;
    if (target !== 'live') stopLivePolling();
    if (target !== 'sync') stopSyncJobPolling();
    if (target !== 'dashboard') stopDashboardPolling();
    document.title = `${translateUiText(ROUTE_META[target].short)} · Toolbox4Mixxx`;
    updateSidebar();
    renderPage();
    const main = $('#main');
    if (main) main.scrollTop = 0;
    if (window.innerWidth <= 740) window.scrollTo({ top: 0, behavior: 'auto' });

    if (persist && state.settings && state.settings.lastRoute !== target) {
      state.settings.lastRoute = target;
      api('/api/settings', {
        method: 'PATCH',
        body: { lastRoute: target },
      })
        .then((result) => {
          if (state.settings) state.settings.lastRoute = result.settings.lastRoute;
        })
        .catch(() => {});
    }

    if (load) void loadRouteData(target);
  }

  // Sidebar ---------------------------------------------------------------

  function updateSidebar() {
    document.querySelectorAll('.nav-item').forEach((item) => {
      const feature = item.dataset.feature;
      const visible = !feature || featureEnabled(feature);
      item.hidden = !visible;
      const active = visible && item.dataset.nav === state.route;
      item.classList.toggle('active', active);
      if (active) item.setAttribute('aria-current', 'page');
      else item.removeAttribute('aria-current');
    });
    const parent = $('[data-insight-toggle="insights"]');
    if (parent) parent.setAttribute('aria-expanded', state.insightNavOpen ? 'true' : 'false');
    const submenu = $('[data-submenu="insights"]');
    if (submenu) submenu.hidden = !state.insightNavOpen;

    const db = state.database;
    const title = $('#sidebar-db-title');
    const meta = $('#sidebar-db-meta');
    const dot = $('#sidebar-db-dot');
    const card = $('#sidebar-db-card');

    if (title && meta && dot) {
      if (db && db.connected) {
        title.textContent = db.name || 'mixxxdb.sqlite';
        const parts = [`${fmtNumber(db.trackCount)} Tracks`];
        if (db.schemaVersion) parts.push(`Schema ${db.schemaVersion}`);
        meta.textContent = parts.join(' · ');
        dot.className = 'status-dot connected';
      } else {
        title.textContent = 'Nicht verbunden';
        meta.textContent = 'Jetzt verbinden';
        dot.className = 'status-dot';
      }
    }

    if (card) {
      card.setAttribute(
        'aria-label',
        db && db.connected
          ? `Datenbank ${db.name || 'Mixxx'}, ${fmtNumber(db.trackCount)} Tracks. Datenbank-Einstellungen öffnen.`
          : 'Keine Datenbank verbunden. Datenbank-Einstellungen öffnen.'
      );
    }

    const version = $('#sidebar-version');
    if (version && state.app && state.app.version) {
      version.textContent = `v${state.app.version}`;
    }
    applyI18n(document.querySelector('.sidebar') || document.body);
  }

  // Settings persistence --------------------------------------------------

  function applyTheme(theme) {
    const value = theme === 'light' ? 'light' : 'dark';
    document.documentElement.dataset.theme = value;
    document.documentElement.style.colorScheme = value;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', value === 'light' ? '#F4F0E8' : '#161514');
  }

  function currentUiLanguage() {
    const configured =
      state.settings && state.settings.language ? state.settings.language : 'auto';
    if (configured === 'de' || configured === 'en') return configured;
    const browser =
      (navigator.languages && navigator.languages[0]) ||
      navigator.language ||
      'de';
    return String(browser).toLowerCase().startsWith('de') ? 'de' : 'en';
  }

  let i18nCompiled = null;
  let i18nFragmentsCache = null;

  function i18nDictionary() {
    return window.TOOLBOX_I18N || { exact: {}, patterns: [], fragments: {} };
  }

  function i18nFragments() {
    if (i18nFragmentsCache === null) {
      i18nFragmentsCache = Object.entries(
        i18nDictionary().fragments || {}
      ).sort((left, right) => right[0].length - left[0].length);
    }
    return i18nFragmentsCache;
  }

  function i18nPatterns() {
    if (i18nCompiled === null) {
      const dictionary = i18nDictionary();
      i18nCompiled = (dictionary.patterns || [])
        .map((item) => ({
          re: new RegExp(item.re, 's'),
          to: String(item.to || ''),
        }))
        .filter((item) => item.re);
    }
    return i18nCompiled;
  }

  function translateUiText(value) {
    if (value === null || value === undefined) return value;
    const text = String(value);
    if (!text.trim()) return text;
    const match = text.match(/^(\s*)([\s\S]*?)(\s*)$/);
    if (!match) return text;
    const lead = match[1];
    const core = match[2];
    const trail = match[3];
    if (!core) return text;
    const dictionary = i18nDictionary();
    const exact = dictionary.exact && dictionary.exact[core];
    if (exact !== undefined) return `${lead}${exact}${trail}`;
    for (const item of i18nPatterns()) {
      const found = core.match(item.re);
      if (!found) continue;
      const values = found.slice(1);
      const translated = item.to.replace(/@@(\d+)@@/g, (_, group) => {
        const index = Number(group);
        return values[index] !== undefined ? values[index] : '';
      });
      return `${lead}${translated}${trail}`;
    }
    let fragmentText = core;
    for (const [source, target] of i18nFragments()) {
      if (fragmentText.includes(source)) {
        fragmentText = fragmentText.split(source).join(target);
      }
    }
    if (fragmentText !== core) return `${lead}${fragmentText}${trail}`;
    return text;
  }

  function shouldSkipI18nNode(node) {
    const element =
      node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
    if (!element) return true;
    if (element.closest(I18N_SKIP_SELECTOR)) return true;
    if (element.closest('[data-i18n="off"]')) return true;
    return false;
  }

  function applyI18n(root = document.body) {
    if (!root) return;
    const language = currentUiLanguage();
    document.documentElement.lang = language;
    if (language !== 'en') return;
    if (document.title) document.title = translateUiText(document.title);
    const start =
      root.nodeType === Node.DOCUMENT_NODE ? root.body : root;
    if (!start) return;
    if (document.body && start === document.body) {
      document.title = translateUiText(document.title);
    }
    const walker = document.createTreeWalker(start, NodeFilter.SHOW_TEXT);
    let node = walker.nextNode();
    while (node) {
      if (!shouldSkipI18nNode(node) && node.nodeValue) {
        const next = translateUiText(node.nodeValue);
        if (next !== node.nodeValue) node.nodeValue = next;
      }
      node = walker.nextNode();
    }
    const attributes = start.querySelectorAll(
      '[placeholder],[title],[aria-label]'
    );
    for (const element of attributes) {
      if (shouldSkipI18nNode(element)) continue;
      for (const name of ['placeholder', 'title', 'aria-label']) {
        if (!element.hasAttribute(name)) continue;
        const value = element.getAttribute(name);
        const next = translateUiText(value);
        if (next !== value) element.setAttribute(name, next);
      }
    }
    document.title = translateUiText(document.title);
  }

  function applyConfiguredLanguage() {
    const language = currentUiLanguage();
    document.documentElement.lang = language;
    if (language === 'en') applyI18n(document.body);
  }

  async function chooseLanguage(language) {
    if (!state.settings || state.settings.language === language) return;
    const allowed = ['auto', 'de', 'en'];
    if (!allowed.includes(language)) return;
    const previous = state.settings.language;
    state.settings.language = language;
    try {
      await queueSettingsPatch({ language });
      window.location.reload();
    } catch (error) {
      state.settings.language = previous;
      if (!error.isConnectionError) {
        showToast(error.message, 'error');
      }
    }
  }

  function adoptSettings(settings) {
    if (!settings) return;
    state.settings = settings;
    applyTheme(settings.theme);
    if (!routeEnabled(state.route)) {
      navigate('dashboard', { replace: true, persist: false });
    } else {
      updateSidebar();
    }
  }

  function resetExportFormFromSettings() {
    if (!state.settings) return;
    state.exportForm = {
      path: state.settings.exportPath || '',
      options: { ...state.settings.exportOptions },
    };
  }

  function defaultSyncComponents() {
    return {
      database: true,
      analysis: true,
      settings: true,
      studioSettings: true,
      audio: true,
      samplers: true,
      controllers: true,
      effects: true,
    };
  }

  function resetSyncFormFromSettings() {
    if (!state.settings) return;
    const components = defaultSyncComponents();
    const saved = state.settings.syncComponents;
    if (saved && typeof saved === 'object') {
      SYNC_COMPONENT_ORDER.forEach((component) => {
        if (typeof saved[component] === 'boolean') components[component] = saved[component];
      });
    }
    state.syncForm = {
      folder: state.settings.syncFolder || '',
      components,
    };
  }

  function startupTasksFromSettings() {
    const tasks = Object.fromEntries(STARTUP_TASK_ORDER.map((task) => [task, true]));
    const saved = state.settings && state.settings.startupTasks;
    if (saved && typeof saved === 'object') {
      STARTUP_TASK_ORDER.forEach((task) => {
        if (typeof saved[task] === 'boolean') tasks[task] = saved[task];
      });
    }
    return tasks;
  }

  function syncComponentMeta(component) {
    const fromStatus = state.syncView.status
      ? (state.syncView.status.components || []).find((item) => item.id === component)
      : null;
    return fromStatus || SYNC_COMPONENT_FALLBACK[component] || { label: component, description: '', icon: 'folder' };
  }

  function syncSelectionCount() {
    return SYNC_COMPONENT_ORDER.filter((component) => state.syncForm.components[component]).length;
  }

  function renderSyncComponentRow(component, disabled = false) {
    const meta = syncComponentMeta(component);
    return `
      <label class="option-row" for="sync-component-${esc(component)}">
        <input
          class="switch-input"
          id="sync-component-${esc(component)}"
          type="checkbox"
          data-sync-component="${esc(component)}"
          ${state.syncForm.components[component] ? 'checked' : ''}
          ${disabled ? 'disabled' : ''}
        >
        <span class="switch" aria-hidden="true"></span>
        <span class="option-icon">${icon(meta.icon || 'folder')}</span>
        <span class="option-copy">
          <strong>${esc(meta.label || component)}</strong>
          <span>${esc(meta.description || '')}</span>
        </span>
      </label>
    `;
  }

  function syncSaveIndicator() {
    const indicator = $('#save-indicator');
    if (!indicator) return;
    const status = state.saveStatus;
    indicator.className = 'save-indicator';
    if (status === 'saving') {
      indicator.classList.add('is-saving');
      indicator.innerHTML = `<span class="spinner" aria-hidden="true"></span><span>Speichert …</span>`;
    } else if (status === 'error') {
      indicator.classList.add('is-error');
      indicator.innerHTML = `${icon('alert')}<span>Nicht gespeichert</span>`;
    } else {
      indicator.innerHTML = `${icon('check')}<span>Automatisch gespeichert</span>`;
    }
    applyI18n(indicator);
  }

  function setSaveStatus(status) {
    state.saveStatus = status;
    syncSaveIndicator();
  }

  async function performSettingsPatch(patch) {
    setSaveStatus('saving');
    try {
      const result = await api('/api/settings', {
        method: 'PATCH',
        body: patch,
      });
      adoptSettings(result.settings);
      setSaveStatus('saved');
      return result.settings;
    } catch (error) {
      setSaveStatus('error');
      throw error;
    }
  }

  function queueSettingsPatch(patch) {
    const run = settingsQueue.then(() => performSettingsPatch(patch));
    settingsQueue = run.catch(() => undefined);
    return run;
  }

  // Data loading ----------------------------------------------------------

  function invalidateLibraryCaches() {
    state.requestIds.summary += 1;
    state.requestIds.insights += 1;
    state.requestIds.live += 1;
    summaryPromise = null;
    dashboardPromise = null;
    insightsPromise = null;
    state.summary = null;
    state.summaryError = null;
    state.summaryLoading = false;
    state.dashboard = null;
    state.dashboardError = null;
    state.dashboardLoading = false;
    state.insights = null;
    state.insightsError = null;
    state.insightsLoading = false;
    state.live = null;
    state.liveError = null;
    state.liveLoading = false;
    state.liveSignature = '';
    stopLivePolling();
  }

  function resetGenreView() {
    state.requestIds.genres += 1;
    state.genreView = {
      data: null,
      loading: false,
      error: null,
      preview: null,
      previewBusy: false,
      previewError: null,
      applyBusy: false,
      applyError: null,
      result: null,
      rename: null,
      refreshConfirm: false,
      refreshBusy: false,
      actionBusy: null,
    };
  }

  function resetStartupView() {
    state.requestIds.startup += 1;
    state.startupView = {
      preview: null,
      previewLoading: false,
      previewError: null,
      taskBusy: null,
      runBusy: false,
      runError: null,
      result: null,
    };
  }

  function resetM3uView() {
    state.requestIds.m3u += 1;
    state.m3uView = {
      preview: null,
      loading: false,
      error: null,
      folderBusy: false,
      confirmOpen: false,
      applyBusy: false,
      applyError: null,
    };
  }

  function resetSongView() {
    state.requestIds.songs += 1;
    state.songView = {
      open: false,
      loading: false,
      error: null,
      scope: 'all',
      genre: null,
      label: '',
      songs: [],
      total: 0,
      query: '',
    };
    renderSongLayer();
  }

  function resetLibraryData() {
    invalidateLibraryCaches();
    resetGenreView();
    resetStartupView();
    resetM3uView();
    resetSongView();
    state.requestIds.export += 1;
    state.view.search = '';
    state.view.exportResult = null;
    state.view.exportError = null;
    state.view.exportBusy = false;
    state.view.refreshBusy = false;
    state.maintenance.preview = null;
    state.maintenance.error = null;
    state.maintenance.loading = false;
    state.maintenance.busyAction = null;
    state.maintenance.actionError = null;
    state.maintenance.result = null;
    state.importView.preview = null;
    state.importView.applied = null;
    state.importView.error = null;
    state.importView.previewBusy = false;
    state.importView.applyBusy = false;
  }

  function loadSummaryData() {
    const requestId = ++state.requestIds.summary;
    state.summaryLoading = true;
    state.summaryError = null;
    const request = api('/api/library/summary')
      .then((result) => {
        if (requestId !== state.requestIds.summary) return;
        state.summary = result.summary;
        state.summaryError = null;
      })
      .catch((error) => {
        if (requestId !== state.requestIds.summary) return;
        state.summaryError = error.message;
      })
      .finally(() => {
        if (requestId !== state.requestIds.summary) return;
        state.summaryLoading = false;
        summaryPromise = null;
      });
    summaryPromise = request;
    return request;
  }

  function loadDashboardData() {
    const requestId = ++state.requestIds.dashboard;
    state.dashboardLoading = true;
    const request = api('/api/dashboard')
      .then((result) => {
        if (requestId !== state.requestIds.dashboard) return;
        state.dashboard = result;
        state.dashboardError = null;
      })
      .catch((error) => {
        if (requestId !== state.requestIds.dashboard) return;
        state.dashboardError = error.message;
      })
      .finally(() => {
        if (requestId !== state.requestIds.dashboard) return;
        state.dashboardLoading = false;
        dashboardPromise = null;
      });
    dashboardPromise = request;
    return request;
  }

  function stopDashboardPolling() {
    if (dashboardPollTimer) {
      window.clearTimeout(dashboardPollTimer);
      dashboardPollTimer = null;
    }
  }

  function scheduleDashboardPoll() {
    stopDashboardPolling();
    if (
      state.route !== 'dashboard' ||
      !state.database ||
      !state.database.connected ||
      document.hidden
    ) {
      return;
    }
    dashboardPollTimer = window.setTimeout(async () => {
      dashboardPollTimer = null;
      if (
        state.route !== 'dashboard' ||
        !state.database ||
        !state.database.connected ||
        document.hidden
      ) {
        return;
      }
      await loadDashboardData();
      if (state.route === 'dashboard') renderPage();
      scheduleDashboardPoll();
    }, 10000);
  }

  function loadInsightsData() {
    const requestId = ++state.requestIds.insights;
    state.insightsLoading = true;
    state.insightsError = null;
    const request = api('/api/insights')
      .then((result) => {
        if (requestId !== state.requestIds.insights) return;
        state.insights = result;
        state.insightsError = null;
      })
      .catch((error) => {
        if (requestId !== state.requestIds.insights) return;
        state.insightsError = error.message;
      })
      .finally(() => {
        if (requestId !== state.requestIds.insights) return;
        state.insightsLoading = false;
        insightsPromise = null;
      });
    insightsPromise = request;
    return request;
  }

  async function loadSyncStatus() {
    const requestId = ++state.requestIds.sync;
    state.syncView.statusLoading = true;
    state.syncView.statusError = null;
    try {
      const result = await api('/api/sync/status');
      if (requestId !== state.requestIds.sync) return;
      state.syncView.status = result;
    } catch (error) {
      if (requestId !== state.requestIds.sync) return;
      if (!error.isConnectionError) state.syncView.statusError = error.message;
    } finally {
      if (requestId === state.requestIds.sync) {
        state.syncView.statusLoading = false;
        if (state.route === 'sync') renderPage();
      }
    }
  }

  async function loadMaintenance(options = {}) {
    const requestId = ++state.requestIds.maintenance;
    state.maintenance.loading = true;
    state.maintenance.error = null;
    try {
      const result = await api('/api/maintenance');
      if (requestId !== state.requestIds.maintenance) return;
      state.maintenance.preview = result;
    } catch (error) {
      if (requestId !== state.requestIds.maintenance) return;
      if (!error.isConnectionError) state.maintenance.error = error.message;
    } finally {
      if (requestId === state.requestIds.maintenance) {
        state.maintenance.loading = false;
        if (state.route === 'library') renderPage();
      }
    }
  }

  async function loadGenresData() {
    const requestId = ++state.requestIds.genres;
    state.genreView.loading = true;
    state.genreView.error = null;
    try {
      const result = await api('/api/genres');
      if (requestId !== state.requestIds.genres) return;
      state.genreView.data = result;
      state.genreView.preview = null;
      state.genreView.previewError = null;
      state.genreView.applyError = null;
      state.genreView.result = null;
      state.genreView.error = null;
    } catch (error) {
      if (requestId !== state.requestIds.genres) return;
      if (!error.isConnectionError) state.genreView.error = error.message;
    } finally {
      if (requestId === state.requestIds.genres) {
        state.genreView.loading = false;
        if (state.route === 'genres') renderPage();
      }
    }
  }

  async function loadM3uStatus() {
    if (!state.database || !state.database.connected) {
      state.m3uView.preview = null;
      return;
    }
    const requestId = ++state.requestIds.m3u;
    state.m3uView.loading = true;
    state.m3uView.error = null;
    try {
      const result = await api('/api/m3u');
      if (requestId !== state.requestIds.m3u) return;
      state.m3uView.preview = result;
    } catch (error) {
      if (requestId !== state.requestIds.m3u) return;
      if (!error.isConnectionError) state.m3uView.error = error.message;
    } finally {
      if (requestId === state.requestIds.m3u) {
        state.m3uView.loading = false;
        if (state.route === 'sync') renderPage();
      }
    }
  }

  async function loadStartupPreview() {
    if (!state.database || !state.database.connected) return;
    if (state.startupView.previewLoading || state.startupView.runBusy) return;
    const requestId = ++state.requestIds.startup;
    state.startupView.previewLoading = true;
    state.startupView.previewError = null;
    state.startupView.preview = null;
    state.startupView.runError = null;
    state.startupView.result = null;
    renderPage();
    try {
      const result = await api('/api/startup/preview', {
        method: 'POST',
        body: {},
      });
      if (requestId !== state.requestIds.startup) return;
      state.startupView.preview = result;
    } catch (error) {
      if (requestId !== state.requestIds.startup) return;
      if (!error.isConnectionError) state.startupView.previewError = error.message;
    } finally {
      if (requestId === state.requestIds.startup) {
        state.startupView.previewLoading = false;
        if (state.route === 'dashboard') renderPage();
      }
    }
  }

  async function refreshServerMeta() {
    try {
      const bootstrap = await api('/api/bootstrap');
      state.app = bootstrap.app;
      state.database = bootstrap.database;
      adoptSettings(bootstrap.settings);
      if (bootstrap.settings.rekordboxImportPath) {
        state.importView.path = bootstrap.settings.rekordboxImportPath;
      }
    } catch (error) {
      if (!error.isConnectionError) showToast(error.message, 'error');
      return;
    }
    invalidateLibraryCaches();
  }

  function stopLivePolling() {
    livePollActive = false;
    liveRequestId += 1;
    if (livePollTimer) {
      window.clearTimeout(livePollTimer);
      livePollTimer = null;
    }
  }

  function startLivePolling() {
    if (state.route !== 'live') return;
    if (!state.database || !state.database.connected) return;
    livePollActive = true;
    if (livePollTimer) {
      window.clearTimeout(livePollTimer);
      livePollTimer = null;
    }
    void pollLive();
  }

  function scheduleLivePoll() {
    if (!livePollActive || state.route !== 'live' || document.hidden) return;
    if (livePollTimer) window.clearTimeout(livePollTimer);
    livePollTimer = window.setTimeout(() => {
      livePollTimer = null;
      void pollLive();
    }, 5000);
  }

  async function pollLive() {
    if (!livePollActive || state.route !== 'live' || document.hidden) return;
    const requestId = ++liveRequestId;
    if (!state.live) {
      state.liveLoading = true;
      if (state.route === 'live') renderPage();
    }
    try {
      const payload = await api('/api/live');
      if (requestId !== liveRequestId || !livePollActive || state.route !== 'live') return;
      state.live = payload;
      state.liveError = null;
      state.liveLoading = false;
      const signature = JSON.stringify({
        status: payload.status,
        current: payload.current,
        history: payload.history,
        suggestions: payload.suggestions,
        mixxxRunning: payload.mixxxRunning,
        message: payload.message,
      });
      if (signature !== state.liveSignature) {
        state.liveSignature = signature;
        renderPage();
      }
    } catch (error) {
      if (requestId !== liveRequestId) return;
      state.liveLoading = false;
      if (!error.isConnectionError) {
        state.liveError = error.message;
        if (state.route === 'live') renderPage();
      }
    } finally {
      scheduleLivePoll();
    }
  }

  function stopSyncJobPolling() {
    syncJobPollActive = false;
    if (syncJobTimer) {
      window.clearTimeout(syncJobTimer);
      syncJobTimer = null;
    }
  }

  function startSyncJobPolling() {
    if (state.route !== 'sync') return;
    syncJobPollActive = true;
    if (syncJobTimer) {
      window.clearTimeout(syncJobTimer);
      syncJobTimer = null;
    }
    void pollSyncJob();
  }

  async function pollSyncJob() {
    if (!syncJobPollActive || state.route !== 'sync') return;
    try {
      const result = await api('/api/sync/job');
      if (!syncJobPollActive || state.route !== 'sync') return;
      const job = result.job;
      if (!job) {
        state.syncView.job = null;
        syncJobPollActive = false;
        renderPage();
        return;
      }
      state.syncView.job = job;
      renderPage();
      if (job.state === 'running') {
        syncJobTimer = window.setTimeout(() => {
          syncJobTimer = null;
          void pollSyncJob();
        }, 350);
        return;
      }
      syncJobPollActive = false;
      if (job.state === 'done') {
        await loadSyncStatus();
        if (job.result && job.kind === 'restore') {
          await refreshServerMeta();
        }
        if (state.route === 'sync') renderPage();
      }
    } catch (error) {
      if (!syncJobPollActive) return;
      syncJobPollActive = false;
      if (!error.isConnectionError) {
        state.syncView.actionError = error.message;
        if (state.route === 'sync') renderPage();
      }
    }
  }

  async function resumeSyncJobMonitoring() {
    if (syncJobPollActive) return;
    try {
      const result = await api('/api/sync/job');
      const job = result.job;
      if (!job) return;
      if (job.state === 'running') {
        state.syncView.job = job;
        startSyncJobPolling();
        if (state.route === 'sync') renderPage();
      } else if (state.syncView.job && state.syncView.job.id === job.id) {
        state.syncView.job = job;
        if (state.route === 'sync') renderPage();
      }
    } catch (error) {
      if (!error.isConnectionError) {
        state.syncView.statusError = error.message;
      }
    }
  }

  async function loadRouteData(route, options = {}) {
    const { force = false } = options;
    const connected = Boolean(state.database && state.database.connected);

    if (route === 'sync') {
      await loadSyncStatus();
      if (connected) await loadM3uStatus();
      if (state.route === 'sync') {
        renderPage();
        resumeSyncJobMonitoring();
      }
      return;
    }

    if (route === 'live') {
      if (!connected) return;
      if (state.route === 'live') startLivePolling();
      return;
    }

    if (!connected) return;

    if (route === 'dashboard') {
      if (!force && state.dashboard) {
        scheduleDashboardPoll();
        return;
      }
      if (dashboardPromise) {
        if (state.route === route) renderPage();
        await dashboardPromise;
        if (state.route === route) renderPage();
        scheduleDashboardPoll();
        return;
      }
      const request = loadDashboardData();
      if (state.route === route) renderPage();
      await request;
      if (state.route === route) renderPage();
      scheduleDashboardPoll();
      return;
    }

    if (route === 'export') {
      if (!force && state.summary) return;
      if (summaryPromise) {
        if (state.route === route) renderPage();
        await summaryPromise;
        if (state.route === route) renderPage();
        return;
      }
      const request = loadSummaryData();
      if (state.route === route) renderPage();
      await request;
      if (state.route === route) renderPage();
      return;
    }

    if (route === 'insights') {
      if (!force && state.insights) return;
      if (insightsPromise) {
        if (state.route === route) renderPage();
        await insightsPromise;
        if (state.route === route) renderPage();
        return;
      }
      const request = loadInsightsData();
      if (state.route === route) renderPage();
      await request;
      if (state.route === route) renderPage();
      return;
    }

    if (route === 'library') {
      if (!force && state.maintenance.preview && !state.maintenance.error) return;
      if (state.route === route) renderPage();
      await loadMaintenance({ force });
      if (state.route === route) renderPage();
      return;
    }

    if (route === 'genres') {
      if (!force && state.genreView.data && !state.genreView.error) return;
      if (state.route === route) renderPage();
      await loadGenresData();
      if (state.route === route) renderPage();
    }
  }

  async function refreshCurrent() {
    if (state.view.refreshBusy) return;
    if (state.route === 'sync') {
      state.view.refreshBusy = true;
      renderPage();
      await loadSyncStatus();
      if (state.database && state.database.connected) await loadM3uStatus();
      state.view.refreshBusy = false;
      if (state.syncView.statusError) showToast(state.syncView.statusError, 'error');
      renderPage();
      return;
    }
    if (!state.database || !state.database.connected) {
      showToast('Es ist keine Datenbank verbunden.', 'info');
      return;
    }
    if (state.route === 'live') {
      state.view.refreshBusy = true;
      renderPage();
      stopLivePolling();
      startLivePolling();
      state.view.refreshBusy = false;
      return;
    }
    if (state.route === 'library') {
      state.view.refreshBusy = true;
      renderPage();
      await loadMaintenance({ force: true });
      state.view.refreshBusy = false;
      if (state.maintenance.error) showToast(state.maintenance.error, 'error');
      renderPage();
      return;
    }
    if (state.route === 'genres') {
      state.view.refreshBusy = true;
      renderPage();
      await loadGenresData();
      state.view.refreshBusy = false;
      if (state.genreView.error) showToast(state.genreView.error, 'error');
      renderPage();
      return;
    }
    if (state.route === 'export' && state.exportTab === 'import') {
      state.view.refreshBusy = true;
      renderPage();
      if (state.importView.path.trim()) await previewImport(state.importView.path);
      state.view.refreshBusy = false;
      renderPage();
      return;
    }
    state.view.refreshBusy = true;
    renderPage();
    await loadRouteData(state.route, { force: true });
    state.view.refreshBusy = false;
    renderPage();

    if (state.route === 'insights' && state.insightsError) {
      showToast(state.insightsError, 'error');
    } else if (state.route !== 'insights' && state.summaryError) {
      showToast(state.summaryError, 'error');
    }
  }

  // Database actions ------------------------------------------------------

  function afterDatabaseChange(database, settings) {
    resetLibraryData();
    state.database = database;
    if (settings) adoptSettings(settings);
    state.view.dbBusy = null;
    state.view.dbDraft = database.path || '';
    state.view.dbError = database.connected
      ? null
      : database.error || 'Es ist keine Mixxx-Datenbank verbunden.';
    state.view.dbNotice = '';
    renderPage();
    if (database.connected) {
      showToast('Mixxx-Datenbank verbunden.', 'success');
      void loadRouteData(state.route);
    }
  }

  async function connectDatabase(rawPath) {
    if (state.view.dbBusy) return;
    const path = String(rawPath ?? state.view.dbDraft ?? '').trim();
    if (!path) {
      state.view.dbError = 'Bitte einen Pfad zur Mixxx-Datenbank angeben.';
      renderPage();
      return;
    }
    state.view.dbDraft = path;
    state.view.dbBusy = 'select';
    state.view.dbError = null;
    state.view.dbNotice = '';
    renderPage();
    try {
      const result = await api('/api/database/select', {
        method: 'POST',
        body: { path },
      });
      afterDatabaseChange(result.database, result.settings);
    } catch (error) {
      state.view.dbBusy = null;
      if (!error.isConnectionError) {
        state.view.dbError = error.message;
        renderPage();
      }
    }
  }

  async function detectDatabase() {
    if (state.view.dbBusy) return;
    state.view.dbBusy = 'detect';
    state.view.dbError = null;
    state.view.dbNotice = '';
    renderPage();
    try {
      const result = await api('/api/database/detect', { method: 'POST' });
      if (result.database.connected) {
        afterDatabaseChange(result.database, result.settings);
      } else {
        state.database = result.database;
        if (result.settings) adoptSettings(result.settings);
        state.view.dbBusy = null;
        state.view.dbDraft = result.database.path || state.view.dbDraft;
        state.view.dbError = null;
        state.view.dbNotice =
          result.database.error ||
          'Keine Mixxx-Datenbank gefunden. Bitte wähle die Datei manuell aus.';
        resetLibraryData();
        renderPage();
        showToast('Keine Mixxx-Datenbank gefunden.', 'info');
      }
    } catch (error) {
      state.view.dbBusy = null;
      if (!error.isConnectionError) {
        state.view.dbError = error.message;
        renderPage();
      }
    }
  }

  async function browseDatabase() {
    if (state.view.dbBusy) return;
    state.view.dbBusy = 'browse';
    state.view.dbError = null;
    state.view.dbNotice = '';
    renderPage();
    try {
      const result = await api('/api/database/browse', { method: 'POST' });
      if (result.cancelled) {
        state.view.dbBusy = null;
        renderPage();
        return;
      }
      afterDatabaseChange(result.database, result.settings);
    } catch (error) {
      state.view.dbBusy = null;
      if (!error.isConnectionError) {
        state.view.dbError = error.message;
        renderPage();
      }
    }
  }

  // Export actions --------------------------------------------------------

  async function persistExportPath(value) {
    state.exportForm.path = value;
    state.view.exportResult = null;
    state.view.exportError = null;
    try {
      const settings = await queueSettingsPatch({ exportPath: value });
      if (state.exportForm.path === value) {
        state.exportForm.path = settings.exportPath;
      }
    } catch (error) {
      if (!error.isConnectionError) showToast(error.message, 'error');
    }
    renderPage();
  }

  async function chooseExportPath() {
    if (state.view.exportPathBusy || state.view.exportBusy) return;
    state.view.exportPathBusy = true;
    renderPage();
    try {
      const result = await api('/api/dialogs/export-path', {
        method: 'POST',
        body: { path: state.exportForm.path },
      });
      if (!result.cancelled) {
        state.exportForm.path = result.path;
        state.view.exportResult = null;
        state.view.exportError = null;
        try {
          const settings = await queueSettingsPatch({ exportPath: result.path });
          if (state.exportForm.path === result.path) {
            state.exportForm.path = settings.exportPath;
          }
        } catch (error) {
          if (!error.isConnectionError) showToast(error.message, 'error');
        }
      }
    } catch (error) {
      if (!error.isConnectionError) showToast(error.message, 'error');
    } finally {
      state.view.exportPathBusy = false;
      renderPage();
    }
  }

  async function updateExportOption(key, checked) {
    if (!(key in state.exportForm.options)) return;
    const previous = { ...state.exportForm.options };
    state.exportForm.options[key] = checked;
    state.view.exportResult = null;
    state.view.exportError = null;
    renderPage();
    try {
      await queueSettingsPatch({
        exportOptions: state.exportForm.options,
      });
    } catch (error) {
      if (state.exportForm.options[key] === checked) {
        state.exportForm.options[key] = previous[key];
      }
      if (!error.isConnectionError) showToast(error.message, 'error');
      renderPage();
    }
  }

  async function updateOpenFolder(checked) {
    const previous = state.settings.openFolderAfterExport;
    state.settings.openFolderAfterExport = checked;
    renderPage();
    try {
      await queueSettingsPatch({ openFolderAfterExport: checked });
    } catch (error) {
      if (state.settings.openFolderAfterExport === checked) {
        state.settings.openFolderAfterExport = previous;
      }
      if (!error.isConnectionError) showToast(error.message, 'error');
      renderPage();
    }
  }

  async function updateFeature(feature, checked) {
    if (!FEATURE_ROUTES[feature] || !state.settings) return;
    const previous = featureEnabled(feature);
    state.settings.features = {
      ...(state.settings.features || {}),
      [feature]: checked,
    };
    state.dashboard = null;
    renderPage();
    try {
      await queueSettingsPatch({ features: { [feature]: checked } });
    } catch (error) {
      if (state.settings.features && state.settings.features[feature] === checked) {
        state.settings.features[feature] = previous;
      }
      if (!error.isConnectionError) showToast(error.message, 'error');
      renderPage();
    }
  }

  async function runExport() {
    if (state.view.exportBusy) return;
    const input = $('#export-path');
    if (input) state.exportForm.path = input.value.trim();
    const path = state.exportForm.path.trim();
    if (!path) {
      state.view.exportError = 'Bitte einen Zielpfad für die XML-Datei angeben.';
      renderPage();
      return;
    }
    const options = { ...state.exportForm.options };
    const requestId = ++state.requestIds.export;
    state.view.exportBusy = true;
    state.view.exportResult = null;
    state.view.exportError = null;
    renderPage();
    try {
      const result = await api('/api/export', {
        method: 'POST',
        body: { path, options },
      });
      if (requestId !== state.requestIds.export) return;
      state.exportForm.path = result.export.path;
      state.settings.exportPath = result.export.path;
      state.settings.exportOptions = { ...options };
      state.view.exportResult = result.export;
      state.view.exportBusy = false;
      renderPage();
      showToast('Rekordbox-XML wurde erfolgreich exportiert.', 'success');
      if (state.settings.openFolderAfterExport) {
        api('/api/path/reveal', {
          method: 'POST',
          body: { path: result.export.path },
        }).catch(() => {});
      }
    } catch (error) {
      if (requestId !== state.requestIds.export) return;
      state.view.exportBusy = false;
      if (!error.isConnectionError) {
        state.view.exportError = error.message;
        renderPage();
        showToast('Export fehlgeschlagen.', 'error');
      }
    }
  }

  async function revealPath(rawPath) {
    const path = String(rawPath || '').trim();
    if (!path) return;
    try {
      await api('/api/path/reveal', {
        method: 'POST',
        body: { path },
      });
    } catch (error) {
      if (!error.isConnectionError) showToast(error.message, 'error');
    }
  }

  async function revealExport() {
    if (!state.view.exportResult) return;
    await revealPath(state.view.exportResult.path);
  }

  // Live, sync, library maintenance and Rekordbox import actions ---------

  function clearSyncPreview() {
    syncPreviewRequestId += 1;
    state.syncView.preview = null;
    state.syncView.pendingAction = null;
    state.syncView.previewContext = null;
    state.syncView.previewError = null;
    state.syncView.previewLoading = null;
  }

  async function persistSyncFolder(value) {
    state.syncForm.folder = value;
    clearSyncPreview();
    renderPage();
    const normalized = String(value || '').trim();
    try {
      const settings = await queueSettingsPatch({ syncFolder: normalized });
      if (state.syncForm.folder.trim() === normalized) {
        state.syncForm.folder = settings.syncFolder || '';
      }
      await loadSyncStatus();
    } catch (error) {
      if (!error.isConnectionError) showToast(error.message, 'error');
    }
    renderPage();
  }

  async function chooseSyncFolder() {
    if (state.syncView.folderBusy) return;
    state.syncView.folderBusy = true;
    renderPage();
    try {
      const result = await api('/api/dialogs/sync-folder', {
        method: 'POST',
        body: { path: state.syncForm.folder },
      });
      if (!result.cancelled) {
        state.syncForm.folder = result.path;
        clearSyncPreview();
        try {
          const settings = await queueSettingsPatch({ syncFolder: result.path });
          if (state.syncForm.folder === result.path) {
            state.syncForm.folder = settings.syncFolder || result.path;
          }
        } catch (error) {
          if (!error.isConnectionError) showToast(error.message, 'error');
        }
        await loadSyncStatus();
      }
    } catch (error) {
      if (!error.isConnectionError) showToast(error.message, 'error');
    } finally {
      state.syncView.folderBusy = false;
      renderPage();
    }
  }

  async function updateSyncComponent(component, checked) {
    if (!SYNC_COMPONENT_ORDER.includes(component)) return;
    const previous = { ...state.syncForm.components };
    state.syncForm.components[component] = checked;
    clearSyncPreview();
    renderPage();
    try {
      await queueSettingsPatch({
        syncComponents: { ...state.syncForm.components },
      });
      await loadSyncStatus();
    } catch (error) {
      state.syncForm.components = previous;
      if (!error.isConnectionError) showToast(error.message, 'error');
      renderPage();
    }
  }

  async function previewSync(action) {
    if (state.syncView.previewLoading) return;
    if (state.syncView.job && state.syncView.job.state === 'running') return;
    const folder = state.syncForm.folder.trim();
    if (!folder) {
      state.syncView.previewError = 'Bitte zuerst einen Sync-Ordner auswählen.';
      clearSyncPreview();
      state.syncView.previewError = 'Bitte zuerst einen Sync-Ordner auswählen.';
      renderPage();
      return;
    }
    const requestId = ++syncPreviewRequestId;
    state.syncView.previewLoading = action;
    state.syncView.preview = null;
    state.syncView.pendingAction = null;
    state.syncView.previewContext = null;
    state.syncView.previewError = null;
    state.syncView.actionError = null;
    state.syncView.job = null;
    renderPage();
    try {
      const components = { ...state.syncForm.components };
      const result = await api('/api/sync/preview', {
        method: 'POST',
        body: { action, folder, components },
      });
      if (requestId !== syncPreviewRequestId) return;
      state.syncView.preview = result;
      state.syncView.previewContext = { action, folder, components };
      state.syncView.pendingAction = result.canProceed ? action : null;
    } catch (error) {
      if (requestId !== syncPreviewRequestId) return;
      if (!error.isConnectionError) {
        state.syncView.previewError = error.message;
      }
    } finally {
      if (requestId === syncPreviewRequestId) {
        state.syncView.previewLoading = null;
        if (state.route === 'sync') renderPage();
      }
    }
  }

  function cancelSyncPreview() {
    clearSyncPreview();
    state.syncView.job = null;
    state.syncView.actionError = null;
    renderPage();
  }

  async function startSyncPending() {
    const action = state.syncView.pendingAction;
    const context = state.syncView.previewContext;
    if (!action || !context || !state.syncView.preview || !state.syncView.preview.canProceed) {
      return;
    }
    if (state.syncView.job && state.syncView.job.state === 'running') return;
    state.syncView.preview = null;
    state.syncView.pendingAction = null;
    state.syncView.previewContext = null;
    state.syncView.previewError = null;
    state.syncView.actionError = null;
    state.syncView.job = {
      id: 'starting',
      kind: action,
      state: 'running',
      message: 'Sync-Vorgang wird gestartet …',
      progress: [],
    };
    renderPage();
    try {
      const result = await api('/api/sync/start', {
        method: 'POST',
        body: {
          action: context.action,
          folder: context.folder,
          components: context.components,
          confirm: true,
        },
      });
      state.syncView.job = {
        ...(state.syncView.job || {}),
        ...(result.job || {}),
        kind: action,
        state: 'running',
      };
      if (state.route === 'sync') renderPage();
      startSyncJobPolling();
    } catch (error) {
      state.syncView.job = null;
      if (!error.isConnectionError) {
        state.syncView.actionError = error.message;
      }
      if (state.route === 'sync') renderPage();
    }
  }

  async function previewImport(rawPath) {
    const value = String(rawPath ?? state.importView.path ?? '').trim();
    if (!value) {
      state.importView.error = 'Bitte eine Rekordbox-XML auswählen.';
      state.importView.preview = null;
      renderPage();
      return;
    }
    state.importView.path = value;
    state.importView.previewBusy = true;
    state.importView.preview = null;
    state.importView.error = null;
    state.importView.applied = null;
    renderPage();
    try {
      const result = await api('/api/rekordbox/preview', {
        method: 'POST',
        body: { path: value },
      });
      state.importView.preview = result;
      state.importView.error = null;
      if (state.settings) state.settings.rekordboxImportPath = value;
    } catch (error) {
      if (!error.isConnectionError) {
        state.importView.error = error.message;
        state.importView.preview = null;
      }
    } finally {
      state.importView.previewBusy = false;
      if (state.route === 'export') renderPage();
    }
  }

  async function chooseImportXml() {
    if (state.importView.previewBusy || state.importView.applyBusy) return;
    try {
      const result = await api('/api/dialogs/rekordbox-xml', {
        method: 'POST',
        body: { path: state.importView.path },
      });
      if (result.cancelled) return;
      state.importView.path = result.path;
      state.importView.preview = null;
      state.importView.applied = null;
      state.importView.error = null;
      if (state.settings) state.settings.rekordboxImportPath = result.path;
      renderPage();
      await previewImport(result.path);
    } catch (error) {
      if (!error.isConnectionError) {
        state.importView.error = error.message;
        renderPage();
      }
    }
  }

  async function applyRekordboxImport() {
    const path = state.importView.path.trim();
    if (!path || !state.importView.preview || !state.importView.preview.hasChanges) return;
    if (state.importView.applyBusy) return;
    state.importView.applyBusy = true;
    state.importView.error = null;
    renderPage();
    try {
      const result = await api('/api/rekordbox/apply', {
        method: 'POST',
        body: { path, confirm: true },
      });
      state.importView.applied = result;
      state.importView.preview = null;
      await refreshServerMeta();
      showToast(
        result.applied
          ? 'Änderungen aus Rekordbox wurden übernommen.'
          : 'Es gab keine Änderungen zu übernehmen.',
        result.applied ? 'success' : 'info'
      );
    } catch (error) {
      if (!error.isConnectionError) state.importView.error = error.message;
    } finally {
      state.importView.applyBusy = false;
      if (state.route === 'export') renderPage();
    }
  }

  async function applyMaintenanceAction(action) {
    if (state.maintenance.busyAction) return;
    state.maintenance.busyAction = action;
    state.maintenance.actionError = null;
    state.maintenance.result = null;
    renderPage();
    try {
      const result = await api('/api/maintenance/apply', {
        method: 'POST',
        body: { actions: [action], confirm: true },
      });
      state.maintenance.result = result;
      await refreshServerMeta();
      await loadMaintenance({ force: true });
      showToast(
        result.applied ? 'Pflegeaktion wurde angewendet.' : result.message || 'Es gab nichts zu ändern.',
        result.applied ? 'success' : 'info'
      );
    } catch (error) {
      if (!error.isConnectionError) state.maintenance.actionError = error.message;
    } finally {
      state.maintenance.busyAction = null;
      if (state.route === 'library') renderPage();
    }
  }

  function currentGenreConfig() {
    const config =
      (state.genreView.data && state.genreView.data.genreSettings) || {};
    return {
      initialized: true,
      mainGenres: Array.isArray(config.mainGenres)
        ? [...config.mainGenres]
        : [],
      parents:
        config.parents && typeof config.parents === 'object'
          ? { ...config.parents }
          : {},
    };
  }

  async function applyGenreConfig(config, busyKey) {
    if (state.genreView.actionBusy) return;
    const previous = state.genreView.data;
    state.genreView.actionBusy = busyKey;
    if (previous) {
      state.genreView.data = {
        ...previous,
        genreSettings: config,
      };
    }
    renderPage();
    try {
      await queueSettingsPatch({
        genreSettings: {
          initialized: true,
          mainGenres: config.mainGenres,
          parents: config.parents,
        },
      });
      await loadGenresData();
      if (!state.genreView.error) {
        showToast('Genre-Einstellungen gespeichert.', 'success');
      }
    } catch (error) {
      if (!error.isConnectionError) showToast(error.message, 'error');
      await loadGenresData();
    } finally {
      state.genreView.actionBusy = null;
      if (state.route === 'genres') renderPage();
    }
  }

  function updateGenreMain(name, checked) {
    const config = currentGenreConfig();
    const key = String(name).toLowerCase();
    const matches = (value) => String(value).toLowerCase() === key;
    if (checked) {
      if (!config.mainGenres.some(matches)) config.mainGenres.push(name);
    } else {
      config.mainGenres = config.mainGenres.filter((value) => !matches(value));
      for (const [child, parent] of Object.entries(config.parents)) {
        if (matches(parent)) delete config.parents[child];
      }
    }
    void applyGenreConfig(config, `main:${name}`);
  }

  function updateGenreParent(name, parent) {
    const config = currentGenreConfig();
    const childKey = String(name).toLowerCase();
    const parentKey = String(parent || '').trim().toLowerCase();
    if (!parentKey) {
      for (const child of Object.keys(config.parents)) {
        if (String(child).toLowerCase() === childKey) delete config.parents[child];
      }
    } else {
      const parentName = config.mainGenres.find(
        (value) => String(value).toLowerCase() === parentKey
      );
      if (!parentName) return;
      const parentEntry = (value) => {
        const key = String(value).toLowerCase();
        const entry = Object.entries(config.parents).find(
          ([child]) => String(child).toLowerCase() === key
        );
        return entry ? String(entry[1]) : '';
      };
      const visited = new Set();
      let ancestor = parentName;
      while (ancestor) {
        const key = ancestor.toLowerCase();
        if (key === childKey || visited.has(key)) return;
        visited.add(key);
        ancestor = parentEntry(ancestor);
      }
      for (const child of Object.keys(config.parents)) {
        if (String(child).toLowerCase() === childKey) delete config.parents[child];
      }
      config.parents[name] = parentName;
    }
    void applyGenreConfig(config, `parent:${name}`);
  }

  function openGenreRename(name) {
    state.genreView.rename = {
      name,
      value: name,
      busy: false,
      error: null,
    };
    renderPage();
  }

  function closeGenreRename() {
    if (state.genreView.rename && state.genreView.rename.busy) return;
    state.genreView.rename = null;
    renderPage();
  }

  async function submitGenreRename(form) {
    const rename = state.genreView.rename;
    if (!rename || rename.busy) return;
    const input = form.querySelector('[data-field="genre-rename"]');
    const value = String(input ? input.value : '').trim();
    rename.value = value;
    if (!value) {
      rename.error = 'Bitte einen Genre-Namen angeben.';
      renderPage();
      return;
    }
    rename.busy = true;
    rename.error = null;
    renderPage();
    try {
      await api('/api/genres/rename', {
        method: 'POST',
        body: { old: rename.name, new: value, confirm: true },
      });
      state.genreView.rename = null;
      showToast(`Genre „${rename.name}“ wurde in „${value}“ umbenannt.`, 'success');
      invalidateLibraryCaches();
      resetGenreView();
      await loadGenresData();
    } catch (error) {
      rename.busy = false;
      if (!error.isConnectionError) rename.error = error.message;
      renderPage();
    }
  }

  function openGenreRefreshConfirm() {
    state.genreView.refreshConfirm = true;
    renderPage();
  }

  function closeGenreRefreshConfirm() {
    if (state.genreView.refreshBusy) return;
    state.genreView.refreshConfirm = false;
    renderPage();
  }

  async function confirmGenreRefresh() {
    if (state.genreView.refreshBusy) return;
    state.genreView.refreshBusy = true;
    renderPage();
    try {
      await api('/api/genres/refresh-main', { method: 'POST' });
      state.genreView.refreshConfirm = false;
      showToast('Hauptgenres wurden neu ermittelt.', 'success');
      invalidateLibraryCaches();
      resetGenreView();
      await loadGenresData();
    } catch (error) {
      if (!error.isConnectionError) {
        showToast(error.message, 'error');
        state.genreView.previewError = error.message;
      }
    } finally {
      state.genreView.refreshBusy = false;
      if (state.route === 'genres') renderPage();
    }
  }

  async function previewGenreApply() {
    if (state.genreView.previewBusy || state.genreView.applyBusy) return;
    state.genreView.previewBusy = true;
    state.genreView.preview = null;
    state.genreView.previewError = null;
    state.genreView.applyError = null;
    state.genreView.result = null;
    renderPage();
    try {
      const result = await api('/api/genres/apply', {
        method: 'POST',
        body: { confirm: false },
      });
      state.genreView.preview = result.preview;
    } catch (error) {
      if (!error.isConnectionError) state.genreView.previewError = error.message;
    } finally {
      state.genreView.previewBusy = false;
      if (state.route === 'genres') renderPage();
    }
  }

  async function confirmGenreApply() {
    const preview = state.genreView.preview;
    if (!preview || !preview.canProceed || state.genreView.applyBusy) return;
    state.genreView.applyBusy = true;
    state.genreView.applyError = null;
    renderPage();
    try {
      const result = await api('/api/genres/apply', {
        method: 'POST',
        body: { confirm: true },
      });
      state.genreView.data = result.genres;
      state.genreView.preview = null;
      state.genreView.result = result.result;
      invalidateLibraryCaches();
    } catch (error) {
      if (!error.isConnectionError) state.genreView.applyError = error.message;
    } finally {
      state.genreView.applyBusy = false;
      if (state.route === 'genres') renderPage();
    }
  }

  function cancelGenreApply() {
    if (state.genreView.applyBusy) return;
    state.genreView.preview = null;
    state.genreView.previewError = null;
    state.genreView.applyError = null;
    renderPage();
  }

  async function openSongList(scope, genre = null) {
    const requestId = ++state.requestIds.songs;
    const fallbackLabel =
      scope === 'assign'
        ? 'Crate „Genre Zuordnen“'
        : scope === 'genre'
          ? genre || 'Ohne Genre'
          : 'Alle Songs';
    state.songView = {
      open: true,
      loading: true,
      error: null,
      scope,
      genre,
      label: fallbackLabel,
      songs: [],
      total: 0,
      query: '',
    };
    renderSongLayer();
    try {
      let url = '/api/genres/songs';
      if (scope === 'assign') {
        url += '?scope=assign';
      } else if (scope === 'genre') {
        url += `?genre=${encodeURIComponent(genre ?? '')}`;
      }
      const result = await api(url);
      if (requestId !== state.requestIds.songs) return;
      state.songView = {
        ...state.songView,
        loading: false,
        error: null,
        label: result.label || fallbackLabel,
        songs: Array.isArray(result.songs) ? result.songs : [],
        total: Number(result.total) || 0,
      };
    } catch (error) {
      if (requestId !== state.requestIds.songs) return;
      if (!error.isConnectionError) state.songView.error = error.message;
    } finally {
      if (requestId === state.requestIds.songs) {
        state.songView.loading = false;
        renderSongLayer();
      }
    }
  }

  function closeSongList() {
    state.songView.open = false;
    renderSongLayer();
  }

  function updateSongResults() {
    const body = $('#song-panel-body');
    const count = $('#song-result-count');
    if (!body) return;
    const songs = filteredSongEntries();
    if (count) {
      count.textContent = `${fmtNumber(songs.length)} von ${fmtNumber(state.songView.songs.length)} Songs`;
    }
    body.innerHTML = renderSongRowsHtml(songs);
    applyI18n(body);
  }

  async function updateStartupTask(task, checked) {
    if (!STARTUP_TASK_ORDER.includes(task) || state.startupView.taskBusy) return;
    if (task === 'genreApply' && !featureEnabled('genres')) return;
    const previous = startupTasksFromSettings();
    const next = { ...previous, [task]: checked };
    state.requestIds.startup += 1;
    state.startupView.taskBusy = task;
    state.startupView.preview = null;
    state.startupView.previewLoading = false;
    state.startupView.previewError = null;
    state.startupView.result = null;
    state.startupView.runError = null;
    if (state.settings) state.settings.startupTasks = { ...next };
    renderPage();
    try {
      await queueSettingsPatch({ startupTasks: { ...next } });
    } catch (error) {
      if (state.settings) state.settings.startupTasks = previous;
      if (!error.isConnectionError) showToast(error.message, 'error');
    } finally {
      state.startupView.taskBusy = null;
      if (state.route === 'dashboard') renderPage();
    }
  }

  async function runStartup() {
    const preview = state.startupView.preview;
    if (!preview || !preview.canProceed || state.startupView.runBusy) return;
    if (preview.mixxxRunning === true) {
      showToast('Mixxx läuft. Schließe Mixxx und aktualisiere die Startup-Vorschau.', 'error');
      return;
    }
    state.startupView.runBusy = true;
    state.startupView.runError = null;
    renderPage();
    try {
      const response = await api('/api/startup/run', {
        method: 'POST',
        body: { confirm: true },
      });
      state.startupView.result = response.result;
      state.startupView.preview = null;
      await refreshServerMeta();
      resetGenreView();
      resetM3uView();
      await loadRouteData('dashboard', { force: true });
      showToast(
        response.result.ok
          ? 'Startup-Sync abgeschlossen.'
          : 'Startup-Sync wurde mit einem Fehler beendet.',
        response.result.ok ? 'success' : 'error'
      );
    } catch (error) {
      if (!error.isConnectionError) state.startupView.runError = error.message;
    } finally {
      state.startupView.runBusy = false;
      if (state.route === 'dashboard') renderPage();
    }
  }

  function cancelStartupPreview() {
    if (state.startupView.runBusy) return;
    state.requestIds.startup += 1;
    state.startupView.preview = null;
    state.startupView.previewLoading = false;
    state.startupView.previewError = null;
    renderPage();
  }

  async function persistM3uFolder(value) {
    const normalized = String(value || '').trim();
    const previous = state.settings ? state.settings.m3uSyncFolder || '' : '';
    if (state.settings) state.settings.m3uSyncFolder = normalized;
    state.m3uView.preview = null;
    state.m3uView.confirmOpen = false;
    state.m3uView.applyError = null;
    renderPage();
    try {
      await queueSettingsPatch({ m3uSyncFolder: normalized });
      await loadM3uStatus();
    } catch (error) {
      if (state.settings) state.settings.m3uSyncFolder = previous;
      if (!error.isConnectionError) showToast(error.message, 'error');
      renderPage();
    }
  }

  async function chooseM3uFolder() {
    if (state.m3uView.folderBusy) return;
    state.m3uView.folderBusy = true;
    renderPage();
    try {
      const result = await api('/api/dialogs/m3u-folder', {
        method: 'POST',
        body: { path: (state.settings && state.settings.m3uSyncFolder) || '' },
      });
      if (!result.cancelled) {
        if (state.settings) state.settings.m3uSyncFolder = result.path;
        state.m3uView.preview = null;
        state.m3uView.confirmOpen = false;
        try {
          await queueSettingsPatch({ m3uSyncFolder: result.path });
        } catch (error) {
          if (!error.isConnectionError) showToast(error.message, 'error');
        }
        await loadM3uStatus();
      }
    } catch (error) {
      if (!error.isConnectionError) showToast(error.message, 'error');
    } finally {
      state.m3uView.folderBusy = false;
      if (state.route === 'sync') renderPage();
    }
  }

  function openM3uConfirm() {
    const preview = state.m3uView.preview;
    if (!preview || !preview.canProceed || !preview.hasChanges) return;
    state.m3uView.confirmOpen = true;
    state.m3uView.applyError = null;
    renderPage();
  }

  function cancelM3uConfirm() {
    if (state.m3uView.applyBusy) return;
    state.m3uView.confirmOpen = false;
    state.m3uView.applyError = null;
    renderPage();
  }

  async function applyM3uSync() {
    if (state.m3uView.applyBusy || !state.m3uView.confirmOpen) return;
    state.m3uView.applyBusy = true;
    state.m3uView.applyError = null;
    renderPage();
    try {
      const result = await api('/api/m3u/apply', {
        method: 'POST',
        body: { confirm: true },
      });
      state.m3uView.preview = result.m3u;
      state.m3uView.confirmOpen = false;
      await refreshServerMeta();
      showToast(
        result.result.applied
          ? (result.result.summary || 'M3U-Playlists wurden aktualisiert.')
          : 'Die M3U-Playlists sind bereits aktuell.',
        result.result.applied ? 'success' : 'info'
      );
    } catch (error) {
      if (!error.isConnectionError) state.m3uView.applyError = error.message;
    } finally {
      state.m3uView.applyBusy = false;
      if (state.route === 'sync') renderPage();
    }
  }

  function setExportTab(tab) {
    if (!['export', 'import'].includes(tab) || state.exportTab === tab) return;
    state.exportTab = tab;
    state.view.exportError = null;
    renderPage();
  }

  async function chooseTheme(theme) {
    if (!state.settings || state.settings.theme === theme) return;
    const previous = state.settings.theme;
    state.settings.theme = theme;
    applyTheme(theme);
    renderPage();
    try {
      await queueSettingsPatch({ theme });
    } catch (error) {
      if (!error.isConnectionError) {
        state.settings.theme = previous;
        applyTheme(previous);
        showToast(error.message, 'error');
        renderPage();
      }
    }
  }

  // Toasts ----------------------------------------------------------------

  function showToast(message, type = 'info') {
    const stack = $('#toast-stack');
    if (!stack) return;
    const icons = { success: 'check', error: 'alert', info: 'info' };
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.setAttribute('role', type === 'error' ? 'alert' : 'status');
    toast.innerHTML = `
      ${icon(icons[type] || 'info')}
      <div class="toast-body">${esc(message)}</div>
      <button type="button" class="toast-close" aria-label="Meldung schließen">${icon('x')}</button>
    `;
    const remove = () => {
      if (!toast.isConnected) return;
      toast.classList.add('leaving');
      window.setTimeout(() => toast.remove(), 220);
    };
    toast.querySelector('.toast-close').addEventListener('click', remove);
    stack.appendChild(toast);
    applyI18n(toast);
    while (stack.children.length > 4) stack.firstElementChild.remove();
    window.setTimeout(remove, type === 'error' ? 6500 : 4200);
  }

  // Rendering helpers -----------------------------------------------------

  function onboardingArt() {
    return `
      <div class="onboarding-art" aria-hidden="true">
        <svg viewBox="0 0 360 280" fill="none">
          <g class="geo-frame">
            <path class="geo-field geo-ochre geo-line" d="M180 18 326 140 180 262 34 140Z"></path>
            <path class="geo-field geo-dark geo-line" d="M180 62 270 140 180 218 90 140Z"></path>
            <path class="geo-field geo-indigo geo-line" d="M180 102 220 140 180 178 140 140Z"></path>
          </g>
          <path class="geo-line" d="M34 272h292"></path>
        </svg>
      </div>
    `;
  }

  function skeletonInsights() {
    return `
      <div class="insight-stats">
        <div class="skeleton" style="height:70px;border-radius:0"></div>
        <div class="skeleton" style="height:70px;border-radius:0"></div>
        <div class="skeleton" style="height:70px;border-radius:0"></div>
        <div class="skeleton" style="height:70px;border-radius:0"></div>
      </div>
      <div class="skeleton" style="height:370px;margin-bottom:18px;border-radius:0"></div>
      <div class="insights-grid">
        <div class="skeleton" style="height:270px;border-radius:0"></div>
        <div class="skeleton" style="height:270px;border-radius:0"></div>
        <div class="skeleton" style="height:250px;border-radius:0"></div>
        <div class="skeleton" style="height:250px;border-radius:0"></div>
      </div>
    `;
  }

  function renderGenreChart(genres) {
    if (!genres || !genres.length) {
      return emptyPanel({
        iconName: 'playlist',
        title: 'Noch keine Genres',
        text: 'Sobald deine Tracks Genres haben, siehst du hier die Verteilung deiner Bibliothek.',
      });
    }
    const max = Math.max(...genres.map((genre) => Number(genre.count) || 0), 1);
    return `
      <div class="chart-list">
        ${genres
          .map((genre, index) => {
            const count = Number(genre.count) || 0;
            const width = Math.max(3, Math.round((count / max) * 100));
            return `
              <div class="chart-row">
                <div class="chart-row-head">
                  <span class="chart-label" title="${esc(genre.name)}">${esc(genre.name)}</span>
                  <span class="chart-value"><strong>${fmtNumber(count)}</strong> Tracks</span>
                </div>
                <div class="chart-track">
                  <div class="chart-fill${index > 0 ? ' soft' : ''}" style="--w:${width}%;animation-delay:${index * 45}ms"></div>
                </div>
              </div>
            `;
          })
          .join('')}
      </div>
    `;
  }

  function renderBpmChart(buckets) {
    const rows = buckets || [];
    const total = rows.reduce((sum, row) => sum + (Number(row.count) || 0), 0);
    if (!rows.length || total === 0) {
      return `
        <div class="bpm-empty">
          ${icon('wave')}
          <span>Noch keine BPM-Daten in der Bibliothek.</span>
        </div>
      `;
    }
    const max = Math.max(...rows.map((row) => Number(row.count) || 0), 1);
    return `
      <div class="bpm-chart">
        ${rows
          .map((row, index) => {
            const count = Number(row.count) || 0;
            const height = count > 0 ? Math.max(5, Math.round((count / max) * 100)) : 0;
            return `
              <div class="bpm-col" title="${esc(row.label)} BPM: ${fmtNumber(count)} Tracks">
                <span class="bpm-count${count === 0 ? ' is-zero' : ''}">${fmtNumber(count)}</span>
                <div class="bpm-track">
                  <div class="bpm-bar" style="--h:${height}%;--bar-opacity:${count === 0 ? 0.25 : 1};animation-delay:${index * 45}ms"></div>
                </div>
                <span class="bpm-label">${esc(row.label)}</span>
              </div>
            `;
          })
          .join('')}
      </div>
    `;
  }

  function renderArtistList(artists) {
    if (!artists || !artists.length) {
      return `
        <div class="empty-panel" style="padding:30px 18px">
          <span class="empty-icon">${icon('headphones')}</span>
          <h3>Noch keine Künstler</h3>
          <p>Tracks mit Künstler-Tags werden hier nach Häufigkeit sortiert.</p>
        </div>
      `;
    }
    return `
      <div class="list-rows">
        ${artists
          .map((artist) => {
            const name = displayArtist(artist.name);
            return `
              <div class="artist-row">
                ${avatarHtml(name)}
                <div class="artist-copy">
                  <strong title="${esc(name)}">${esc(name)}</strong>
                  <span>${fmtNumber(artist.count)} Tracks · ${fmtNumber(artist.plays)} Wiedergaben</span>
                </div>
                <span class="artist-count"><strong>${fmtNumber(artist.count)}</strong> Tracks</span>
              </div>
            `;
          })
          .join('')}
      </div>
    `;
  }

  function renderTopTracks(tracks) {
    if (!tracks || !tracks.length) {
      return emptyPanel({
        iconName: 'disc',
        title: 'Noch keine Tracks',
        text: 'Importiere Musik in Mixxx, damit hier deine meistgespielten Tracks erscheinen.',
      });
    }
    return `
      <div class="list-rows">
        ${tracks
          .map((track, index) => {
            const title = displayTitle(track.title);
            const artist = displayArtist(track.artist);
            const bpm = fmtBpm(track.bpm);
            const key = String(track.key || '').trim();
            const plays = Number(track.plays) || 0;
            return `
              <div class="track-row">
                <span class="track-rank">${String(index + 1).padStart(2, '0')}</span>
                ${coverHtml(track.id, `${track.artist} - ${track.title}`, 'track-cover')}
                <div class="track-copy">
                  <span class="track-title" title="${esc(title)}">${esc(title)}</span>
                  <span class="track-artist" title="${esc(artist)}">${esc(artist)}</span>
                </div>
                <div class="track-meta">
                  <span class="track-plays">${plays > 0 ? `${fmtNumber(plays)}× gespielt` : 'noch nicht gespielt'}</span>
                  <span class="pill-row">
                    ${bpm ? `<span class="pill accent">${esc(bpm)} BPM</span>` : ''}
                    ${key ? `<span class="pill">${esc(key)}</span>` : ''}
                  </span>
                </div>
              </div>
            `;
          })
          .join('')}
      </div>
    `;
  }

  // Dashboard -------------------------------------------------------------

  function renderOnboarding() {
    const error = state.view.dbError || '';
    const notice = state.view.dbNotice || '';
    const busy = state.view.dbBusy;
    const detectBusy = busy === 'detect';
    const browseBusy = busy === 'browse';
    const selectBusy = busy === 'select';
    const anyBusy = busy !== null;

    return `
      ${pageHead({
        eyebrow: 'Willkommen',
        title: 'Deine Booth beginnt hier.',
        subtitle:
          'Verbinde deine Mixxx-Datenbank und bringe Tracks, Cues und Beatgrids in einem Schritt nach Rekordbox.',
      })}
      <section class="onboarding">
        <div class="onboarding-copy">
          <span class="hero-kicker">${icon('shield')} Lokal, privat, offline</span>
          <h2>Deine Mixxx-Bibliothek, bereit für Rekordbox.</h2>
          <p>
            Toolbox4Mixxx findet deine <strong>mixxxdb.sqlite</strong> automatisch oder du wählst sie
            manuell aus. Die Datei wird ausschließlich gelesen – deine Bibliothek bleibt unangetastet.
          </p>
          <div class="onboarding-actions">
            ${buttonHtml('Automatisch suchen', 'search', {
              action: 'detect-db',
              variant: 'primary',
              busy: detectBusy,
              busyLabel: 'Suche …',
              disabled: anyBusy && !detectBusy,
            })}
            ${buttonHtml('Datei auswählen', 'folder-open', {
              action: 'browse-db',
              variant: 'secondary',
              busy: browseBusy,
              busyLabel: 'Dialog geöffnet …',
              disabled: anyBusy && !browseBusy,
            })}
          </div>
          <form class="manual-form" data-form="db" autocomplete="off">
            <input
              class="path-input"
              data-field="db-path"
              type="text"
              value="${esc(state.view.dbDraft)}"
              placeholder="oder Pfad eingeben, z. B. C:\\Users\\…\\Mixxx\\mixxxdb.sqlite"
              aria-label="Pfad zur Mixxx-Datenbank"
              spellcheck="false"
              ${anyBusy ? 'disabled' : ''}
            >
            <button
              class="btn btn-secondary"
              type="submit"
              ${selectBusy ? 'disabled data-loading="true" aria-busy="true"' : ''}
            >${selectBusy ? '<span class="spinner" aria-hidden="true"></span><span>Verbinde …</span>' : '<span>Verbinden</span>'}</button>
          </form>
          ${errorBlock(error)}
          ${notice && notice !== error ? `<div class="settings-note">${icon('info')}<span>${esc(notice)}</span></div>` : ''}
          <p class="field-hint">
            Toolbox4Mixxx durchsucht die üblichen Mixxx-Ordner auf Windows, macOS und Linux.
            Die Datenbank heißt normalerweise <strong>mixxxdb.sqlite</strong>.
          </p>
          <p class="onboarding-disclaimer">
            Vibecoding-Projekt: überwiegend KI-generierter Code, ohne Garantie oder Gewährleistung.
            Nutzung auf eigenes Risiko – vorher Backups deiner Datenbanken anlegen.
          </p>
        </div>
        ${onboardingArt()}
      </section>
    `;
  }

  function renderDashboardTile({
    route,
    iconName,
    kicker,
    value,
    detail,
    tone = '',
    valueIsUserData = false,
  }) {
    return `
      <button
        class="dash-tile ${tone ? `dash-tile-${esc(tone)}` : ''}"
        type="button"
        data-nav="${esc(route)}"
      >
        <span class="dash-tile-head">
          <span class="dash-tile-icon">${icon(iconName)}</span>
          <span class="card-kicker">${esc(kicker)}</span>
        </span>
        <span class="dash-tile-value"${valueIsUserData ? ' data-i18n="off"' : ''}>${esc(value)}</span>
        <span class="dash-tile-detail">${detail}</span>
      </button>
    `;
  }

  function renderDashboard() {
    const db = state.database;
    if (!db || !db.connected) {
      return renderOnboarding();
    }

    const meta = ROUTE_META.dashboard;
    const actions = refreshButton(state.dashboardLoading || state.view.refreshBusy);

    if (state.dashboardLoading && !state.dashboard) {
      return `
        ${pageHead(meta, actions)}
        <div class="dash-grid">
          ${Array.from({ length: 8 }).map(() => '<div class="dash-tile dash-tile-skeleton"></div>').join('')}
        </div>
      `;
    }

    if (state.dashboardError && !state.dashboard) {
      return `
        ${pageHead(meta, actions)}
        ${emptyPanel({
          iconName: 'alert',
          title: 'Übersicht konnte nicht geladen werden',
          text: state.dashboardError,
          actions: buttonHtml('Erneut versuchen', 'refresh', {
            action: 'refresh',
            variant: 'primary',
            busy: state.view.refreshBusy,
            busyLabel: 'Versuche …',
          }),
        })}
      `;
    }

    const data = state.dashboard || {};
    const library = data.library || {};
    const playcount = (data.playcount && data.playcount.summary) || {};
    const live = data.live || {};
    const sync = data.sync || {};
    const genreData = data.genres;
    const maintenance = data.maintenance;
    const startupTasks = startupTasksFromSettings();
    const startupOrder = visibleStartupTasks();
    const startupSelected = startupOrder.filter((task) => startupTasks[task]).length;

    const current = live.current || null;
    const liveStatus = live.status || 'idle';
    const liveValue = current
      ? current.title || 'Ohne Titel'
      : liveStatus === 'mixxx_closed'
        ? 'Mixxx geschlossen'
        : 'Kein laufender Track';
    const liveDetail = current
      ? `<span data-i18n="off">${esc(current.artist || 'Unbekannter Künstler')}</span> · ${fmtNumber((live.suggestions || []).length)} Vorschläge`
      : liveStatus === 'mixxx_closed'
        ? 'Öffne Mixxx, um den laufenden Track zu sehen.'
        : 'Sobald ein Track läuft, erscheinen hier Vorschläge.';

    const topGenre = (library.genres || [])[0];
    const tracks = Number(library.trackCount) || 0;
    const genreSummary = genreData && genreData.summary ? genreData.summary : null;
    const maintenanceActions = maintenance && Array.isArray(maintenance.actions)
      ? maintenance.actions
      : [];
    const maintenancePending = maintenanceActions.filter((action) => action.hasChanges).length;
    const bundle = sync.bundle || null;
    const syncValue = bundle
      ? `${fmtNumber(bundle.trackCount || 0)} Tracks`
      : sync.folder
        ? 'Noch kein Paket'
        : 'Ordner fehlt';
    const syncDetail = bundle
      ? `${esc(bundle.fileName || '')} · ${esc(fmtDateTime(bundle.createdAt))}`
      : 'Sync-Ordner in den Einstellungen verbinden.';

    const tiles = [
      renderDashboardTile({
        route: 'live',
        iconName: 'radio',
        kicker: 'Live',
        value: liveValue,
        detail: liveDetail,
        valueIsUserData: Boolean(current),
      }),
      renderDashboardTile({
        route: 'insights',
        iconName: 'wave',
        kicker: 'Library Insights',
        value: `${fmtNumber(tracks)} Tracks`,
        detail: `${fmtNumber(library.artistCount || 0)} Artists · ${fmtNumber(library.albumCount || 0)} Alben${topGenre ? ` · ${esc(topGenre.name)}` : ''}`,
      }),
      renderDashboardTile({
        route: 'insights',
        iconName: 'clock',
        kicker: 'Playcount Insights',
        value: fmtDuration(playcount.durationSeconds || 0),
        detail: `${fmtNumber(playcount.historySessions || 0)} Sessions · ${fmtNumber(Math.round(playcount.coveragePercent || 0))} % Abdeckung`,
      }),
      renderDashboardTile({
        route: 'export',
        iconName: 'export',
        kicker: 'Rekordbox',
        value: `${fmtNumber(tracks)} Tracks`,
        detail: `${fmtNumber(library.hotcueCount || 0)} Hotcues · ${fmtNumber(library.playlistCount || 0)} Playlists`,
      }),
      renderDashboardTile({
        route: 'sync',
        iconName: 'sync',
        kicker: 'Sync & Backup',
        value: syncValue,
        detail: syncDetail,
      }),
      renderDashboardTile({
        route: 'sync',
        iconName: 'sparkles',
        kicker: 'Startup-Sync',
        value: `${fmtNumber(startupSelected)} / ${fmtNumber(startupOrder.length)} Schritte`,
        detail: 'Beim Start automatisch ausführen.',
      }),
    ];

    if (featureEnabled('genres') && genreSummary) {
      tiles.push(
        renderDashboardTile({
          route: 'genres',
          iconName: 'tag',
          kicker: 'Genres',
          value: `${fmtNumber(genreSummary.main || 0)} Hauptgenres`,
          detail: `${fmtNumber(genreSummary.crates || 0)} Crates · ${fmtNumber(genreSummary.catchAllTracks || 0)} in Genre Zuordnen`,
        })
      );
    }

    if (featureEnabled('library') && maintenance) {
      tiles.push(
        renderDashboardTile({
          route: 'library',
          iconName: 'bookmark',
          kicker: 'Bibliothekspflege',
          value: maintenancePending ? `${fmtNumber(maintenancePending)} offene Aktionen` : 'Alles sauber',
          detail: 'Jahr, Titel, Genre-Schreibweisen und Recently Added pflegen.',
        })
      );
    }

    return `
      ${pageHead(meta, actions)}
      ${state.dashboardError ? renderMessageList([state.dashboardError], { tone: 'danger', title: 'Übersicht' }) : ''}
      <div class="dash-grid">${tiles.join('')}</div>
      <p class="dash-updated">${icon('clock')} Wird automatisch aktualisiert, solange diese Seite sichtbar ist.</p>
    `;
  }

  // Insights --------------------------------------------------------------

  const ACTIVITY_GENRE_COLORS = [
    '#7A4718',
    '#2B4C65',
    '#4A6B53',
    '#A6442E',
    '#6B5A48',
    '#8A3B2B',
    '#3F4A2E',
    '#5B3C2A',
    '#B07A2A',
    '#394C5A',
  ];
  const ACTIVITY_OTHER_COLOR = 'var(--panel-3)';

  function fmtMonth(month) {
    if (!month || month === 'unbekannt') return 'Unbekannt';
    const [year, monthNumber] = String(month).split('-').map(Number);
    if (!Number.isFinite(year) || !Number.isFinite(monthNumber)) return String(month);
    const label = MONTH_LABELS[monthNumber - 1];
    if (!label) return String(month);
    return `${label} ${year}`;
  }

  function fmtHoursCompact(seconds) {
    const hours = (Number(seconds) || 0) / 3600;
    if (hours <= 0) return '0 h';
    if (hours >= 10) return `${fmtNumber(Math.round(hours))} h`;
    return `${hours.toFixed(1).replace('.', ',')} h`;
  }

  function activityGenreColors(activity) {
    const colors = {};
    (activity.topGenres || []).forEach((genre, index) => {
      colors[genre.name] = genre.isOther
        ? ACTIVITY_OTHER_COLOR
        : ACTIVITY_GENRE_COLORS[index % ACTIVITY_GENRE_COLORS.length];
    });
    return colors;
  }

  function renderActivityTimeline(activity) {
    const months = activity.months || [];
    if (!months.length) return '';
    const maxDuration = Math.max(
      ...months.map((month) => Number(month.durationSeconds) || 0),
      1
    );
    const colors = activityGenreColors(activity);
    const legendItems = (activity.topGenres || []).map((genre) => ({
      name: genre.name,
      color: colors[genre.name],
    }));
    const legend = legendItems
      .map(
        (item) => `
          <span class="activity-legend-item">
            <span class="activity-legend-swatch" style="background:${item.color}"></span>
            ${esc(item.name)}
          </span>
        `
      )
      .join('');
    const columns = months
      .map((month) => {
        const duration = Number(month.durationSeconds) || 0;
        const height = Math.max(3, (duration / maxDuration) * 100);
        const segments = (month.genres || [])
          .map((genre) => {
            const share = Math.max(0, Math.min(1, Number(genre.share) || 0));
            const color = colors[genre.name] || ACTIVITY_OTHER_COLOR;
            return `<span class="activity-segment" style="height:${(share * 100).toFixed(2)}%;background:${color}"></span>`;
          })
          .join('');
        const title = `${fmtMonth(month.month)}: ${fmtNumber(month.trackCount)} Tracks · ${fmtDuration(duration)} Wiedergabezeit · ${fmtNumber(month.sessionCount)} Sessions`;
        return `
          <div class="activity-column" title="${esc(title)}">
            <div class="activity-track">
              <div class="activity-bar" style="height:${height.toFixed(2)}%">${segments}</div>
            </div>
            <span class="activity-month-label">${esc(fmtMonth(month.month))}</span>
            <span class="activity-meta">${fmtNumber(month.trackCount)} · ${esc(fmtHoursCompact(duration))}</span>
          </div>
        `;
      })
      .join('');

    return `
      <section class="card insight-timeline-card">
        <div class="card-head">
          <div class="card-heading">
            <span class="card-icon">${icon('clock')}</span>
            <div>
              <span class="card-kicker">Timeline</span>
              <h3 class="card-title">Aktivität nach Monat</h3>
              <p class="card-subtitle">Balkenhöhe: Wiedergabezeit · Farben: Genres</p>
            </div>
          </div>
        </div>
        <div class="activity-legend">${legend}</div>
        <div class="activity-scroll" tabindex="0" aria-label="Monatliche Aktivität, horizontal scrollbar">
          <div class="activity-chart" role="img" aria-label="Monatliche Wiedergabezeit und Top-Genres">${columns}</div>
        </div>
      </section>
    `;
  }

  function renderActivityGenreList(activity) {
    const colors = activityGenreColors(activity);
    const rows = (activity.topGenres || [])
      .map((genre, index) => {
        const share = Math.max(0, Number(genre.share) || 0);
        const color = colors[genre.name] || ACTIVITY_OTHER_COLOR;
        return `
          <div class="insight-rank">
            <span class="insight-rank-index">${String(index + 1).padStart(2, '0')}</span>
            <div class="insight-rank-copy">
              <strong>${esc(genre.name)}</strong>
              <span>${fmtNumber(genre.trackCount)} Tracks · ${esc(fmtDuration(genre.durationSeconds))}</span>
            </div>
            <span class="insight-rank-value">${fmtNumber(Math.round(share * 100))} %</span>
          </div>
          <div class="insight-meter"><span style="width:${Math.max(2, share * 100).toFixed(2)}%;background:${color}"></span></div>
        `;
      })
      .join('');

    return `
      <article class="card insight-rank-card">
        <div class="card-head">
          <div class="card-heading">
            <span class="card-icon">${icon('tag')}</span>
            <div>
              <span class="card-kicker">Top-Genres</span>
              <h3 class="card-title">Was du am häufigsten auflegst</h3>
              <p class="card-subtitle">Nach Wiedergabezeit in der History</p>
            </div>
          </div>
        </div>
        <div class="insight-rank-list">${rows || '<p class="field-hint">Noch keine Genres in der History.</p>'}</div>
      </article>
    `;
  }

  function renderActivityArtistList(activity) {
    const artists = activity.topArtists || [];
    const maxCount = Math.max(...artists.map((artist) => artist.trackCount), 1);
    const rows = artists
      .map((artist, index) => {
        const share = Math.max(0, Number(artist.trackCount) || 0) / maxCount;
        return `
          <div class="insight-rank">
            <span class="insight-rank-index">${String(index + 1).padStart(2, '0')}</span>
            <div class="insight-rank-copy">
              <strong>${esc(artist.artist)}</strong>
              <span>${fmtNumber(artist.trackCount)} Tracks · ${esc(fmtDuration(artist.durationSeconds))}</span>
            </div>
            <span class="insight-rank-value">${fmtNumber(artist.trackCount)}×</span>
          </div>
          <div class="insight-meter"><span style="width:${Math.max(2, share * 100).toFixed(2)}%"></span></div>
        `;
      })
      .join('');

    return `
      <article class="card insight-rank-card">
        <div class="card-head">
          <div class="card-heading">
            <span class="card-icon">${icon('headphones')}</span>
            <div>
              <span class="card-kicker">Top-Artists</span>
              <h3 class="card-title">Wen du am häufigsten spielst</h3>
              <p class="card-subtitle">Nach History-Einträgen</p>
            </div>
          </div>
        </div>
        <div class="insight-rank-list">${rows || '<p class="field-hint">Noch keine Artists in der History.</p>'}</div>
      </article>
    `;
  }

  function renderActivityTrackList(activity) {
    const rows = (activity.topTracks || [])
      .map(
        (track, index) => `
          <div class="insight-track-row">
            <span class="insight-rank-index">${String(index + 1).padStart(2, '0')}</span>
            ${coverHtml(track.trackId, `${track.artist} - ${track.title}`, 'track-cover')}
            <div class="insight-rank-copy">
              <strong title="${esc(track.title)}">${esc(displayTitle(track.title))}</strong>
              <span>${esc(displayArtist(track.artist))}</span>
            </div>
            <span class="insight-track-stat">${fmtNumber(track.trackCount)}×</span>
          </div>
        `
      )
      .join('');

    return `
      <article class="card insight-rank-card">
        <div class="card-head">
          <div class="card-heading">
            <span class="card-icon">${icon('disc')}</span>
            <div>
              <span class="card-kicker">Top-Tracks</span>
              <h3 class="card-title">Deine Dauerbrenner</h3>
              <p class="card-subtitle">Nach gespielten Einträgen in der History</p>
            </div>
          </div>
        </div>
        <div class="insight-track-list">${rows || '<p class="field-hint">Noch keine Tracks in der History.</p>'}</div>
      </article>
    `;
  }

  function renderActivityWeekdays(activity) {
    const weekdays = activity.weekdays || [];
    const summary = activity.summary || {};
    const longest = summary.longestSession;
    const maxSessions = Math.max(
      ...weekdays.map((day) => Number(day.sessionCount) || 0),
      1
    );
    const rows = weekdays
      .map((day) => {
        const sessions = Number(day.sessionCount) || 0;
        const width = Math.max(0, Math.min(100, (sessions / maxSessions) * 100));
        const title = `${day.label}: ${fmtNumber(sessions)} Sessions · ${fmtNumber(day.trackCount)} Tracks · ${fmtDuration(day.durationSeconds)}`;
        return `
          <div class="weekday-row" title="${esc(title)}">
            <span class="weekday-label">${esc(day.short)}</span>
            <div class="weekday-track"><span style="width:${width.toFixed(2)}%"></span></div>
            <strong class="weekday-value">${fmtNumber(sessions)}</strong>
          </div>
        `;
      })
      .join('');

    return `
      <article class="card insight-weekday-card">
        <div class="card-head">
          <div class="card-heading">
            <span class="card-icon">${icon('wave')}</span>
            <div>
              <span class="card-kicker">Session-Rhythmus</span>
              <h3 class="card-title">An welchen Tagen du auflegst</h3>
              <p class="card-subtitle">Sessions nach Wochentag</p>
            </div>
          </div>
        </div>
        <div class="weekday-chart">${rows}</div>
        <div class="insight-split-stats">
          <div>
            <span>Ø Session</span>
            <strong>${esc(fmtDuration(summary.averageSessionDuration))}</strong>
          </div>
          <div>
            <span>Längste Session</span>
            <strong>${esc(longest ? fmtDuration(longest.durationSeconds) : '–')}</strong>
            <small>${esc(longest ? (longest.name || fmtMonth(longest.month)) : 'Keine History')}</small>
          </div>
        </div>
      </article>
    `;
  }

  function renderInsightSummary(activity) {
    const summary = activity.summary || {};
    const coverage = Math.max(0, Number(summary.coveragePercent) || 0);
    return `
      <section class="insight-stats">
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('playlist')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.historySessions)}</strong>
            <span>History-Sessions</span>
          </div>
        </div>
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('clock')}</span>
          <div class="mini-stat-copy">
            <strong>${esc(fmtDuration(summary.durationSeconds))}</strong>
            <span>Gesamtzeit gespielt</span>
          </div>
        </div>
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('dashboard')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.activeMonths)}</strong>
            <span>Aktive Monate · ${esc(fmtMonth(summary.firstMonth))} – ${esc(fmtMonth(summary.lastMonth))}</span>
          </div>
        </div>
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('disc')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.uniqueTracks)}</strong>
            <span>von ${fmtNumber(summary.libraryTracks)} Tracks · ${fmtNumber(Math.round(coverage))} %</span>
          </div>
        </div>
      </section>
    `;
  }

  function renderLibrarySummary(library) {
    const summary = library || {};
    return `
      <section class="insight-stats">
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('disc')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.trackCount || 0)}</strong>
            <span>Tracks</span>
          </div>
        </div>
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('headphones')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.artistCount || 0)}</strong>
            <span>Artists</span>
          </div>
        </div>
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('file-music')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.albumCount || 0)}</strong>
            <span>Alben</span>
          </div>
        </div>
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('playlist')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.playlistCount || 0)}</strong>
            <span>Playlists · ${fmtNumber(summary.crateCount || 0)} Crates</span>
          </div>
        </div>
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('bookmark')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.hotcueCount || 0)}</strong>
            <span>Hotcues</span>
          </div>
        </div>
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('wave')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.tracksWithBpm || 0)}</strong>
            <span>mit BPM-Tag</span>
          </div>
        </div>
      </section>
    `;
  }

  function renderInsights() {
    const meta = ROUTE_META.insights;
    const db = state.database;
    if (!db || !db.connected) {
      return `
        ${pageHead(meta)}
        ${emptyPanel({
          iconName: 'database',
          title: 'Noch keine Bibliothek verbunden',
          text: 'Verbinde zuerst deine Mixxx-Datenbank, um Bestand und Wiedergaben auszuwerten.',
          actions: buttonHtml('Datenbank verbinden', 'database', {
            nav: 'settings',
            variant: 'primary',
          }),
        })}
      `;
    }

    const actions = refreshButton(state.insightsLoading || state.view.refreshBusy);

    if (state.insightsLoading && !state.insights) {
      return `${pageHead(meta, actions)}${skeletonInsights()}`;
    }

    if (state.insightsError && !state.insights) {
      return `${pageHead(meta, actions)}${emptyPanel({
        iconName: 'alert',
        title: 'Insights konnten nicht geladen werden',
        text: state.insightsError,
        actions: buttonHtml('Erneut versuchen', 'refresh', {
          action: 'refresh',
          variant: 'primary',
          busy: state.view.refreshBusy,
          busyLabel: 'Versuche …',
        }),
      })}`;
    }

    if (!state.insights) {
      return `${pageHead(meta, actions)}${skeletonInsights()}`;
    }

    const library = state.insights.library || {};
    const activity = state.insights.playcount || {};
    const hasHistory = Boolean(activity.months && activity.months.length);

    return `
      ${pageHead(meta, actions)}
      <details class="insight-section" id="insight-library" open>
        <summary class="insight-section-head">
          <span class="insight-section-icon">${icon('wave')}</span>
          <span class="insight-section-copy">
            <span class="card-kicker">Library</span>
            <strong>Library Insights</strong>
            <span>Bestand, Genres, BPM und Künstler.</span>
          </span>
          <span class="insight-section-toggle">${icon('chevron-right')}</span>
        </summary>
        <div class="insight-section-body">
          ${renderLibrarySummary(library)}
          <div class="insights-grid">
            <article class="card">
              <div class="card-head">
                <div class="card-heading">
                  <span class="card-icon">${icon('tag')}</span>
                  <div>
                    <span class="card-kicker">Genres</span>
                    <h3 class="card-title">Genres im Überblick</h3>
                    <p class="card-subtitle">Hauptgenres und „Sonstige“ aus deiner Bibliothek.</p>
                  </div>
                </div>
              </div>
              ${renderGenreChart(library.genres || [])}
            </article>
            <article class="card">
              <div class="card-head">
                <div class="card-heading">
                  <span class="card-icon">${icon('wave')}</span>
                  <div>
                    <span class="card-kicker">BPM</span>
                    <h3 class="card-title">BPM-Verteilung</h3>
                    <p class="card-subtitle">Wie schnell deine Bibliothek unterwegs ist.</p>
                  </div>
                </div>
              </div>
              ${renderBpmChart(library.bpmBuckets || [])}
            </article>
          </div>
          <article class="card">
            <div class="card-head">
              <div class="card-heading">
                <span class="card-icon">${icon('headphones')}</span>
                <div>
                  <span class="card-kicker">Artists</span>
                  <h3 class="card-title">Top-Künstler</h3>
                  <p class="card-subtitle">Nach Anzahl der Tracks in deiner Bibliothek.</p>
                </div>
              </div>
            </div>
            ${renderArtistList(library.topArtists || [])}
          </article>
        </div>
      </details>

      <details class="insight-section" id="insight-playcount" open>
        <summary class="insight-section-head">
          <span class="insight-section-icon">${icon('clock')}</span>
          <span class="insight-section-copy">
            <span class="card-kicker">Playcount</span>
            <strong>Playcount Insights</strong>
            <span>History, Wiedergabezeit und meistgespielte Tracks.</span>
          </span>
          <span class="insight-section-toggle">${icon('chevron-right')}</span>
        </summary>
        <div class="insight-section-body">
          ${
            hasHistory
              ? `
                ${renderInsightSummary(activity)}
                ${renderActivityTimeline(activity)}
                <div class="insights-grid">
                  ${renderActivityGenreList(activity)}
                  ${renderActivityArtistList(activity)}
                </div>
                <div class="insights-grid">
                  ${renderActivityTrackList(activity)}
                  ${renderActivityWeekdays(activity)}
                </div>
              `
              : emptyPanel({
                  iconName: 'clock',
                  title: 'Noch keine History-Sessions',
                  text:
                    'Mixxx legt History-Playlists automatisch an, sobald du Tracks auflegst. ' +
                    'Die Timeline nutzt versteckte History-Playlists und Jahres-History, aber keine [Setlist]-Playlists.',
                })
          }
          <article class="card">
            <div class="card-head">
              <div class="card-heading">
                <span class="card-icon">${icon('disc')}</span>
                <div>
                  <span class="card-kicker">Playcount</span>
                  <h3 class="card-title">Meistgespielte Tracks</h3>
                  <p class="card-subtitle">Nach dem Mixxx-PlayCount in deiner Bibliothek.</p>
                </div>
              </div>
            </div>
            ${renderTopTracks(library.topTracks || [])}
          </article>
        </div>
      </details>
      <div class="insight-note">
        ${icon('info')}
        <div>
          <strong>So funktioniert's:</strong> Library Insights zeigt den Bestand, Playcount Insights
          alle Wiedergaben. Die Timeline liest echte History-Playlists aus Mixxx (versteckte History und
          Jahres-Playlists); <strong>[Setlist]</strong>-Playlists zählen nicht als Wiedergabezeit. Die
          Next-Track-Analyse bleibt ausschließlich für den Live-Modus erhalten.
        </div>
      </div>
    `;
  }

  // Live ------------------------------------------------------------------

  function renderLiveSkeleton() {
    return `
      <div class="live-skeleton">
        <div class="skeleton skeleton-live-current"></div>
        <div class="skeleton skeleton-live-row"></div>
        <div class="skeleton skeleton-live-row"></div>
        <div class="skeleton skeleton-live-row"></div>
      </div>
    `;
  }

  function matchClass(score) {
    const value = Number(score);
    if (!Number.isFinite(value) || value <= 0) return 'match-none';
    if (value >= 0.995) return 'match-perfect';
    if (value >= 0.75) return 'match-good';
    if (value >= 0.5) return 'match-ok';
    if (value >= 0.25) return 'match-weak';
    return 'match-none';
  }

  function bpmArrow(delta) {
    const value = Number(delta) || 0;
    if (Math.abs(value) < 0.05) return '';
    const direction = value > 0 ? 'up' : 'down';
    return `<span class="bpm-arrow ${direction}" aria-hidden="true">${icon('arrow-right')}</span>`;
  }

  function renderLive() {
    const meta = ROUTE_META.live;
    const live = state.live;
    const pill = `
      <span class="live-pill${live && live.status === 'playing' ? ' is-live' : ''}">
        <span class="live-dot" aria-hidden="true"></span>
        ${live && live.status === 'playing' ? 'Live' : 'Alle 5 s'}
      </span>
    `;
    const actions = `${pill}${refreshButton(state.view.refreshBusy)}`;
    const db = state.database;
    if (!db || !db.connected) {
      return `
        ${pageHead(meta, actions)}
        ${emptyPanel({
          iconName: 'database',
          title: 'Noch keine Bibliothek verbunden',
          text: 'Verbinde zuerst deine Mixxx-Datenbank. Danach kannst du hier den aktuellen Track und passende Vorschläge sehen.',
          actions: buttonHtml('Datenbank verbinden', 'database', {
            nav: 'settings',
            variant: 'primary',
          }),
        })}
      `;
    }
    if (!live) {
      if (state.liveError) {
        return `
          ${pageHead(meta, actions)}
          ${emptyPanel({
            iconName: 'alert',
            title: 'Live-Daten konnten nicht geladen werden',
            text: state.liveError,
            actions: buttonHtml('Erneut versuchen', 'refresh', {
              action: 'refresh',
              variant: 'primary',
              busy: state.view.refreshBusy,
              busyLabel: 'Versuche …',
            }),
          })}
        `;
      }
      return `${pageHead(meta, actions)}${renderLiveSkeleton()}`;
    }

    if (live.status === 'mixxx_closed') {
      return `
        ${pageHead(meta, actions)}
        ${emptyPanel({
          iconName: 'radio',
          title: 'Mixxx ist nicht geöffnet.',
          text: 'Öffne Mixxx und starte einen Track. Sobald Mixxx den Track als laufend erkennt, erscheint er hier – die Abfrage läuft nur alle 5 Sekunden und nur auf dieser Seite.',
          actions: buttonHtml('Jetzt prüfen', 'refresh', {
            action: 'refresh',
            variant: 'secondary',
            busy: state.view.refreshBusy,
            busyLabel: 'Prüfe …',
          }),
        })}
      `;
    }

    if (live.status !== 'playing' || !live.current) {
      return `
        ${pageHead(meta, actions)}
        ${emptyPanel({
          iconName: 'radio',
          title: 'Noch kein laufender Track.',
          text: 'Sobald du in Mixxx einen Track startest, erscheint er hier. Die Abfrage läuft alle 5 Sekunden und nur, solange diese Seite geöffnet ist.',
        })}
      `;
    }

    const current = live.current;
    const history = live.history || [];
    const suggestions = live.suggestions || [];
    const currentKey = keyDisplayLabel(current.key, current.camelot);
    const currentTags = [
      current.genre ? `<span class="tag">${esc(current.genre)}</span>` : '',
      current.bpm > 0 ? `<span class="tag">${esc(fmtBpm(current.bpm))} BPM</span>` : '',
      currentKey ? `<span class="tag" title="Camelot-Tonart">${esc(currentKey)}</span>` : '',
    ].filter(Boolean).join('');

    const historyHtml = history.length
      ? history
          .map(
            (item, index) => `
              <article class="live-history-card">
                <span class="live-history-rank">#${index + 1}</span>
                ${coverHtml(item.id, `${item.artist} - ${item.title}`, 'history-cover')}
                <div class="live-history-copy">
                  <strong title="${esc(displayTitle(item.title))}">${esc(displayTitle(item.title))}</strong>
                  <span title="${esc(displayArtist(item.artist))}">${esc(displayArtist(item.artist))}</span>
                </div>
                <span class="live-history-count">${fmtNumber(item.count)}×</span>
              </article>
            `
          )
          .join('')
      : `<div class="live-empty-inline">Noch keine auswertbaren Übergänge für diesen Track.</div>`;

    const suggestionHtml = suggestions.length
      ? suggestions
          .map((item, index) => {
            const candidateKey = keyDisplayLabel(item.key, item.camelot);
            const bpmDelta =
              item.bpmDelta != null
                ? Number(item.bpmDelta)
                : Number(item.bpm) - Number(current.bpm);
            const tags = [
              item.genre
                ? `<span class="tag ${matchClass(item.genreScore)}">${esc(item.genre)}</span>`
                : '',
              item.bpm > 0
                ? `<span class="tag ${matchClass(item.bpmScore)}">${esc(fmtBpm(item.bpm))} BPM${bpmArrow(bpmDelta)}</span>`
                : '',
              candidateKey
                ? `<span class="tag ${matchClass(item.keyScore)}" title="Camelot-Tonart">${esc(candidateKey)}</span>`
                : '',
            ].filter(Boolean).join('');
            const reasons = (item.reasons || [])
              .map((reason) => `<span class="reason-chip">${esc(reason)}</span>`)
              .join('');
            const score = Math.max(0, Math.min(100, Math.round((Number(item.score) || 0) * 100)));
            return `
              <article class="suggestion-card">
                <span class="suggestion-rank">${index + 1}</span>
                ${coverHtml(item.id, `${item.artist} - ${item.title}`, 'suggestion-cover')}
                <div class="suggestion-copy">
                  <div class="suggestion-title">
                    <strong title="${esc(displayTitle(item.title))}">${esc(displayTitle(item.title))}</strong>
                    <span title="${esc(displayArtist(item.artist))}">${esc(displayArtist(item.artist))}</span>
                  </div>
                  ${tags ? `<div class="tag-list suggestion-tags">${tags}</div>` : ''}
                  <div class="reason-list">${reasons}</div>
                </div>
                <div class="suggestion-score" title="Lokaler Passungswert">
                  <span>${score}%</span>
                  <span class="suggestion-score-track"><span style="width:${score}%"></span></span>
                </div>
              </article>
            `;
          })
          .join('')
      : `<div class="live-empty-inline">Noch zu wenig Daten für Smart-Vorschläge.</div>`;

    return `
      ${pageHead(meta, actions)}
      ${state.liveError ? renderMessageList([state.liveError], { tone: 'warning' }) : ''}
      <section class="live-current">
        <div class="live-current-art">
          ${coverHtml(current.id, `${current.artist} - ${current.title}`, 'live-cover', 'live-avatar')}
          <span class="live-current-pulse" aria-hidden="true"></span>
        </div>
        <div class="live-current-copy">
          <span class="page-eyebrow">Aktuell in Mixxx</span>
          <h2>${esc(displayTitle(current.title))}</h2>
          <p>${esc(displayArtist(current.artist))}${current.album ? ` <span>· ${esc(current.album)}</span>` : ''}</p>
          ${currentTags ? `<div class="tag-list live-current-tags">${currentTags}</div>` : ''}
        </div>
        <div class="live-current-side">
          <span class="live-side-label">History</span>
          <strong>${esc(current.historyPlaylist || 'Session')}</strong>
          <span>${live.mixxxRunning === false ? 'Mixxx geschlossen' : live.mixxxRunning === null ? 'Status nicht prüfbar' : 'Mixxx verbunden'}</span>
        </div>
      </section>

      <div class="live-sections">
        <section class="card live-section">
          <div class="section-head">
            <div>
              <span class="section-kicker">Aus History &amp; Setlists</span>
              <h3 class="section-title">Schon einmal gemixt</h3>
            </div>
            <span class="section-meta">Top-Übergänge</span>
          </div>
          <div class="live-history-list">${historyHtml}</div>
        </section>

        <section class="card live-section">
          <div class="section-head">
            <div>
              <span class="section-kicker">Smart-Vorschläge</span>
              <h3 class="section-title">Passt als Nächstes</h3>
            </div>
            <span class="section-meta">Lokal berechnet</span>
          </div>
          <div class="suggestion-list">${suggestionHtml}</div>
        </section>
      </div>

      <div class="insight-note">
        ${icon('info')}
        <div>
          <strong>So liest Toolbox4Mixxx mit:</strong> Die App liest die aktuelle Mixxx-History alle
          <strong>5 Sekunden</strong> – nur solange die Live-Seite geöffnet ist. Der neueste Eintrag
          kann bei Crossfade oder Pause ein paar Sekunden hinterherhängen. Die fünf Smart-Vorschläge
          werden lokal aus Genre, BPM, Camelot-Tonart und deinen Übergängen aus History und
          [Setlist]-Playlists berechnet; es werden keine Daten in die Cloud geschickt.
        </div>
      </div>
    `;
  }

  // Sync ------------------------------------------------------------------

  function renderSyncPreviewPanel() {
    const { preview, pendingAction, previewContext } = state.syncView;
    if (!preview) return '';
    const action = pendingAction || preview.action || 'save';
    const labels = componentLabels(
      SYNC_COMPONENT_ORDER.filter(
        (component) => (previewContext ? previewContext.components : state.syncForm.components)[component]
      )
    );
    const canConfirm = Boolean(preview.canProceed && pendingAction);
    const blocking = preview.blocking || [];
    const warnings = preview.warnings || [];
    const title = action === 'save' ? 'Paket sichern' : 'Paket wiederherstellen';
    const bundle = preview.bundle;
    const details = action === 'save'
      ? `
        <div class="sync-confirm-row"><span>Zielordner</span><code title="${esc(previewContext ? previewContext.folder : preview.folder)}">${esc(previewContext ? previewContext.folder : preview.folder)}</code></div>
        <div class="sync-confirm-row"><span>Enthalten</span><span>${esc(labels.join(', ') || '–')}</span></div>
      `
      : `
        <div class="sync-confirm-row"><span>Paket</span><span>${bundle ? esc(`${bundle.fileName} · ${fmtDateTime(bundle.createdAt)} · ${bundle.device || 'unbekannt'}`) : '–'}</span></div>
        <div class="sync-confirm-row"><span>Wird ersetzt</span><span>${esc(labels.join(', ') || '–')}</span></div>
      `;
    return `
      <section class="card sync-decision">
        <div class="card-head">
          <div class="card-heading">
            <span class="card-icon">${icon(action === 'save' ? 'save' : 'sync')}</span>
            <div>
              <h3 class="card-title">${esc(title)}</h3>
              <p class="card-subtitle">${canConfirm ? 'Bitte prüfe die Angaben und bestätige den Vorgang.' : 'Der Vorgang kann so nicht ausgeführt werden.'}</p>
            </div>
          </div>
          <span class="status-pill ${canConfirm ? 'connected' : 'error'}">${canConfirm ? 'Bereit' : 'Blockiert'}</span>
        </div>
        ${renderMessageList(blocking, { tone: 'danger', title: 'Nicht möglich' })}
        ${renderMessageList(warnings, { tone: 'warning', title: 'Hinweise' })}
        <div class="sync-confirm-grid">${details}</div>
        <div class="button-row">
          ${buttonHtml('Abbrechen', 'x', { action: 'cancel-sync-preview', variant: 'secondary' })}
          ${
            canConfirm
              ? buttonHtml(action === 'save' ? 'Jetzt sichern' : 'Jetzt wiederherstellen', action === 'save' ? 'save' : 'sync', {
                  action: 'confirm-sync',
                  variant: action === 'save' ? 'primary' : 'danger',
                  size: 'lg',
                })
              : ''
          }
        </div>
        ${
          canConfirm && action === 'restore'
            ? '<p class="hint">Vor dem Ersetzen wird dein aktueller lokaler Stand automatisch gesichert.</p>'
            : ''
        }
      </section>
    `;
  }

  function renderSyncJobPanel() {
    const job = state.syncView.job;
    if (!job) return '';
    if (job.state === 'running') {
      return `
        <section class="card sync-progress-card">
          <div class="sync-progress-head">
            <span class="spinner" aria-hidden="true"></span>
            <div>
              <h3 class="card-title">${esc(job.kind === 'restore' ? 'Wird wiederhergestellt' : 'Wird gesichert')}</h3>
              <p class="card-subtitle">${esc(job.message || 'Bitte warten …')}</p>
            </div>
          </div>
        </section>
      `;
    }
    if (job.state === 'error') {
      return `
        <section class="card sync-decision">
          <div class="card-head">
            <div class="card-heading">
              <span class="card-icon">${icon('alert')}</span>
              <div>
                <h3 class="card-title">Sync-Vorgang fehlgeschlagen</h3>
                <p class="card-subtitle">Der lokale Stand wurde nicht weiter verändert.</p>
              </div>
            </div>
          </div>
          ${renderMessageList([job.error || job.message || 'Unbekannter Fehler.'], { tone: 'danger' })}
        </section>
      `;
    }
    if (!job.result) return '';
    const result = job.result;
    const warnings = result.warnings || [];
    if (job.kind === 'save') {
      const bundle = result.bundle || {};
      const components = componentLabels(result.components || bundle.components || []);
      return `
        <section class="card sync-result">
          <div class="result-head">
            ${icon('check')}
            <div>
              <strong>Paket gesichert</strong>
              <span>${esc(bundle.fileName || 'MixxxSync.zip')} · ${fmtDateTime(bundle.createdAt)} · ${esc(bundle.device || 'unbekannt')}</span>
            </div>
          </div>
          <div class="result-path" title="${esc(result.path)}">${esc(result.path)}</div>
          <div class="tag-list">${components.map((label) => `<span class="tag">${esc(label)}</span>`).join('')}</div>
          ${renderMessageList(warnings, { tone: 'warning', title: 'Hinweise' })}
          <div class="button-row">${pathButton('Ordner öffnen', result.path)}</div>
        </section>
      `;
    }
    const restored = componentLabels(result.restoredComponents || []);
    return `
      <section class="card sync-result">
        <div class="result-head">
          ${icon('check')}
          <div>
            <strong>Wiederherstellung abgeschlossen</strong>
            <span>${result.bundle ? esc(`${result.bundle.fileName} · ${fmtDateTime(result.bundle.createdAt)}`) : 'Lokaler Stand wurde ersetzt.'}</span>
          </div>
        </div>
        <div class="tag-list">${restored.map((label) => `<span class="tag">${esc(label)}</span>`).join('')}</div>
        ${result.backupPath ? `<div class="result-path" title="${esc(result.backupPath)}">Sicherung: ${esc(result.backupPath)}</div>` : ''}
        ${renderMessageList(warnings, { tone: 'warning', title: 'Hinweise' })}
        <div class="button-row">${result.backupPath ? pathButton('Sicherung öffnen', result.backupPath) : ''}</div>
      </section>
    `;
  }

  function renderSync() {
    const meta = ROUTE_META.sync;
    const status = state.syncView.status;
    const statusLoading = state.syncView.statusLoading;
    const job = state.syncView.job;
    const jobRunning = Boolean(job && job.state === 'running');
    const preview = state.syncView.preview;
    const previewLoading = state.syncView.previewLoading;
    const running = status ? status.mixxxRunning : null;
    const runningBlocked = running === true;
    const folder = state.syncForm.folder || '';
    const selectedCount = syncSelectionCount();
    const statusMissing = !status;
    const previewOpen = Boolean(preview);
    const busyForActions = jobRunning || Boolean(previewLoading) || previewOpen;
    const formLocked = busyForActions || state.syncView.folderBusy;
    const saveDisabled =
      !folder.trim() ||
      selectedCount === 0 ||
      busyForActions ||
      statusMissing ||
      runningBlocked;
    const restoreDisabled =
      !status ||
      !status.bundleExists ||
      selectedCount === 0 ||
      busyForActions ||
      runningBlocked;
    const refresh = refreshButton(state.view.refreshBusy || statusLoading);
    const local = status && status.local;
    const bundle = status && status.bundle;
    const bundleLabels = bundle ? componentLabels(bundle.components || []) : [];
    let summaryHtml = '';
    if (!status) {
      summaryHtml = statusLoading
        ? `<div class="sync-status-placeholder"><span class="spinner" aria-hidden="true"></span><span>Status wird geladen …</span></div>`
        : state.syncView.statusError
          ? renderMessageList([state.syncView.statusError], { tone: 'danger' })
          : '';
    } else {
      summaryHtml = `
        <div class="sync-info-block">
          <span class="sync-info-label">Lokal</span>
          <strong>${local && local.mixxxVersion ? `Mixxx ${esc(local.mixxxVersion)}` : 'Mixxx-Version unbekannt'}</strong>
          <span>${local && local.dbSchemaVersion ? `Datenbank-Schema ${esc(local.dbSchemaVersion)}` : 'Kein Schema erkannt'}${local && Number.isFinite(local.trackCount) ? ` · ${fmtNumber(local.trackCount)} Tracks` : ''}</span>
        </div>
        <div class="sync-info-block">
          <span class="sync-info-label">Im Sync-Ordner</span>
          ${
            bundle
              ? `<strong>${esc(bundle.fileName || 'MixxxSync.zip')} · ${fmtDateTime(bundle.createdAt)}</strong>
                 <span>${esc(bundle.device || 'unbekannt')} · Mixxx ${esc(bundle.mixxxVersion || '–')} · Schema ${esc(bundle.dbSchemaVersion || '–')}</span>
                 <span>${bundle.trackCount != null ? `${fmtNumber(bundle.trackCount)} Tracks` : 'Trackzahl unbekannt'} · ${fmtBytes(bundle.sizeBytes)}</span>
                 <div class="tag-list sync-bundle-tags">${bundleLabels.map((label) => `<span class="tag">${esc(label)}</span>`).join('')}</div>`
              : `<strong>Noch kein Paket</strong><span>In diesem Ordner liegt noch keine MixxxSync.zip.</span>`
          }
        </div>
        ${renderMessageList(status.blocking, { tone: 'danger' })}
        ${renderMessageList(status.warnings, { tone: 'warning' })}
      `;
    }
    const statusError =
      state.syncView.statusError && state.syncView.status
        ? renderMessageList([state.syncView.statusError], { tone: 'warning' })
        : '';
    const actionError = state.syncView.actionError
      ? renderMessageList([state.syncView.actionError], { tone: 'danger', title: 'Sync-Vorgang' })
      : '';
    const previewError = state.syncView.previewError
      ? renderMessageList([state.syncView.previewError], { tone: 'danger', title: 'Vorschau' })
      : '';

    return `
      ${pageHead(meta, refresh)}
      <div class="notice notice-info">
        ${icon('shield')}
        <div>
          <strong>Ein Paket für alle Geräte.</strong> Toolbox4Mixxx legt eine einzelne
          <code>MixxxSync.zip</code> in deinen Sync-Ordner – Datenbank, Waveform-Analyse,
          Einstellungen, Sampler inklusive WAVs, Controller und Effekte, soweit ausgewählt. Musikdateien
          werden nicht mitgesichert. Versionen, Prüfsummen und Abweichungen werden vor
          jedem Vorgang geprüft.
        </div>
      </div>

      <div class="sync-layout">
        <section class="card sync-form-card">
          <div class="card-head">
            <div class="card-heading">
              <span class="card-icon">${icon('sync')}</span>
              <div>
                <h3 class="card-title">Sync-Ordner &amp; Inhalt</h3>
                <p class="card-subtitle">Die Auswahl gilt für Sichern und Wiederherstellen.</p>
              </div>
            </div>
            <span class="status-pill">${selectedCount} von ${SYNC_COMPONENT_ORDER.length}</span>
          </div>

          <div class="form-group">
            <label class="field-label" for="sync-folder">Sync-Ordner</label>
            <div class="path-row">
              <input
                class="path-input"
                id="sync-folder"
                data-field="sync-folder"
                type="text"
                value="${esc(folder)}"
                placeholder="z. B. …\\Sync\\Toolbox4Mixxx Sync"
                spellcheck="false"
                ${formLocked ? 'disabled' : ''}
              >
              ${buttonHtml('Ordner wählen', 'folder-open', {
                action: 'choose-sync-folder',
                variant: 'secondary',
                busy: state.syncView.folderBusy,
                busyLabel: 'Dialog …',
                disabled: formLocked && !state.syncView.folderBusy,
              })}
            </div>
            <p class="field-hint">Dort entsteht die Datei <code>MixxxSync.zip</code>. Der Ordner kann in einem Cloud- oder anderen Dateisync liegen.</p>
          </div>

          <div class="form-group">
            <span class="field-label">Was soll mit?</span>
            <div class="option-list">
              ${SYNC_COMPONENT_ORDER.map((component) => renderSyncComponentRow(component, formLocked)).join('')}
            </div>
            <p class="field-hint">Nicht Ausgewähltes bleibt beim Wiederherstellen unangetastet.</p>
          </div>
        </section>

        <aside class="export-summary sync-aside">
          <span class="summary-orb">${icon('sync')}</span>
          <h3>${bundle ? 'Paket im Ordner' : 'Noch kein Paket'}</h3>
          <p>
            ${bundle
              ? 'Das vorhandene Paket wird beim Sichern ersetzt. Beim Wiederherstellen wird nur die aktuelle Auswahl übernommen.'
              : 'Sichere zuerst deinen aktuellen Mixxx-Stand, damit du ihn auf einem anderen Rechner wiederherstellen kannst.'}
          </p>
          ${summaryHtml}
          ${statusError}
          ${actionError}
          ${previewError}
          <div class="export-action sync-actions">
            ${buttonHtml('In Sync-Ordner sichern', 'save', {
              action: 'preview-sync-save',
              variant: 'primary',
              size: 'lg',
              block: true,
              busy: previewLoading === 'save',
              busyLabel: 'Prüfe …',
              disabled: saveDisabled,
            })}
            ${buttonHtml('Aus Sync-Ordner wiederherstellen', 'sync', {
              action: 'preview-sync-restore',
              variant: 'secondary',
              size: 'lg',
              block: true,
              busy: previewLoading === 'restore',
              busyLabel: 'Prüfe …',
              disabled: restoreDisabled,
            })}
            <p class="hint">${
              runningBlocked
                ? 'Mixxx läuft. Schließe Mixxx und aktualisiere danach den Status.'
                : 'Mixxx muss geschlossen sein. Vor dem Wiederherstellen wird automatisch eine lokale Sicherung erstellt.'
            }</p>
          </div>
        </aside>
      </div>

      ${previewLoading ? `<section class="card sync-progress-card"><div class="sync-progress-head"><span class="spinner" aria-hidden="true"></span><div><h3 class="card-title">Vorschau wird geprüft</h3><p class="card-subtitle">Dateien, Versionen und Abweichungen werden verglichen …</p></div></div></section>` : ''}
      ${renderSyncPreviewPanel()}
      ${renderSyncJobPanel()}
      ${renderStartupCard()}
      ${renderStartupPreviewPanel()}
      ${renderStartupResultPanel()}
      ${renderM3uSection()}
    `;
  }

  // Library maintenance ----------------------------------------------------

  function renderMaintenanceDetails(action) {
    const details = action.details || {};
    if (action.id === 'genre_crates') {
      const crates = details.crates || [];
      return `
        <div class="maintenance-detail-list">
          ${crates
            .map((crate) => {
              const songs = crate.songs || [];
              const songList = songs.length
                ? `
                  <details class="maintenance-songs">
                    <summary>${fmtNumber(songs.length)} Song(s) anzeigen</summary>
                    <ul>
                      ${songs
                        .map(
                          (song) => `<li>${esc(displayArtist(song.artist))} – ${esc(displayTitle(song.title))}</li>`
                        )
                        .join('')}
                    </ul>
                  </details>
                `
                : '';
              return `
                <div class="maintenance-crate-block">
                  <div class="maintenance-detail-row">
                    <span class="maintenance-detail-name">${esc(crate.crate)}${crate.missing ? ' <span class="tag">wird angelegt</span>' : ''}</span>
                    <span>${crate.tracks ? `${fmtNumber(crate.tracks)} neue Zuordnung(en)` : 'keine Änderung'}</span>
                  </div>
                  ${songList}
                </div>
              `;
            })
            .join('')}
        </div>
      `;
    }
    if (action.id === 'recently_added') {
      const days = details.days || [];
      return `
        <div class="maintenance-detail-list">
          <div class="maintenance-detail-row"><span>Gewählte Tage</span><span>${days.length ? days.map((day) => `<span class="tag">${esc(day)}</span>`).join(' ') : '–'}</span></div>
          <div class="maintenance-detail-row"><span>Danach im Crate</span><span>${fmtNumber(details.tracks || 0)} Tracks</span></div>
          ${details.missingCrate ? '<div class="maintenance-detail-row"><span>Crate</span><span>wird neu angelegt</span></div>' : ''}
        </div>
      `;
    }
    if (action.id === 'normalize_genres') {
      const changes = details.changes || [];
      if (!changes.length) return '';
      return `
        <div class="maintenance-detail-list">
          ${changes
            .map(
              (change) => `
                <div class="maintenance-detail-row">
                  <span class="maintenance-detail-name">${esc(change.from)} → ${esc(change.to)}</span>
                  <span>${fmtNumber(change.tracks)} Tracks</span>
                </div>
              `
            )
            .join('')}
        </div>
      `;
    }
    if (action.id === 'genre_playlists') {
      const playlists = details.playlists || [];
      if (!playlists.length) return '';
      return `
        <div class="maintenance-detail-list">
          ${playlists
            .map(
              (playlist) => `
                <div class="maintenance-detail-row">
                  <span class="maintenance-detail-name">${esc(playlist.name)}</span>
                  <span>${fmtNumber(playlist.tracks)} Tracks${playlist.playlistId ? ' · aktualisieren' : ' · neu'}</span>
                </div>
              `
            )
            .join('')}
        </div>
      `;
    }
    return '';
  }

  function renderMaintenance() {
    const meta = ROUTE_META.library;
    const db = state.database;
    const preview = state.maintenance.preview;
    const loading = state.maintenance.loading;
    const actions = refreshButton(state.view.refreshBusy || loading);
    if (!db || !db.connected) {
      return `
        ${pageHead(meta, actions)}
        ${emptyPanel({
          iconName: 'database',
          title: 'Noch keine Bibliothek verbunden',
          text: 'Verbinde zuerst deine Mixxx-Datenbank. Danach kannst du Jahre, Recently Added und Genre-Schreibweisen pflegen. Genres und Crates verwaltest du auf der Seite Genres.',
          actions: buttonHtml('Datenbank verbinden', 'database', {
            nav: 'settings',
            variant: 'primary',
          }),
        })}
      `;
    }
    if (!preview) {
      if (state.maintenance.error) {
        return `
          ${pageHead(meta, actions)}
          ${emptyPanel({
            iconName: 'alert',
            title: 'Pflegevorschau konnte nicht geladen werden',
            text: state.maintenance.error,
            actions: buttonHtml('Erneut versuchen', 'refresh', {
              action: 'refresh',
              variant: 'primary',
              busy: state.view.refreshBusy,
              busyLabel: 'Versuche …',
            }),
          })}
        `;
      }
      return `
        ${pageHead(meta, actions)}
        <div class="skeleton" style="height:150px;margin-bottom:14px;border-radius:0"></div>
        <div class="skeleton" style="height:150px;margin-bottom:14px;border-radius:0"></div>
        <div class="skeleton" style="height:150px;border-radius:0"></div>
      `;
    }
    const runningBlocked = preview.mixxxRunning !== false;
    const busy = state.maintenance.busyAction;
    const actionCards = (preview.actions || [])
      .map((action) => {
        const canApply = Boolean(action.hasChanges) && !runningBlocked && !busy;
        const isBusy = busy === action.id;
        let buttonLabel = 'Jetzt anwenden';
        if (!action.hasChanges) buttonLabel = 'Alles aktuell';
        else if (runningBlocked) buttonLabel = 'Mixxx schließen';
        return `
          <article class="card maintenance-card">
            <div class="maintenance-card-head">
              <div class="card-heading">
                <span class="card-icon">${icon(action.icon || 'sparkles')}</span>
                <div>
                  <h3 class="card-title">${esc(action.label)}</h3>
                  <p class="card-subtitle">${esc(action.description || '')}</p>
                </div>
              </div>
              <span class="status-pill ${action.hasChanges ? 'connected' : ''}">${action.hasChanges ? 'Vorschau' : 'Aktuell'}</span>
            </div>
            <p class="maintenance-summary">${esc(action.summary || '')}</p>
            ${renderMaintenanceDetails(action)}
            <div class="maintenance-action-row">
              <span class="hint">${
                runningBlocked
                  ? 'Mixxx muss geschlossen sein. Schließe Mixxx und aktualisiere die Vorschau.'
                  : action.hasChanges
                    ? 'Vor dem Anwenden wird automatisch ein Backup der Datenbank erstellt.'
                    : 'Für diese Aktion gibt es nichts zu tun.'
              }</span>
              ${buttonHtml(buttonLabel, 'check', {
                action: 'apply-maintenance',
                variant: action.hasChanges ? 'primary' : 'secondary',
                busy: isBusy,
                busyLabel: 'Wird angewendet …',
                disabled: !canApply || (!isBusy && Boolean(busy)),
                extraAttributes: `data-maintenance-action="${esc(action.id)}"`,
              })}
            </div>
          </article>
        `;
      })
      .join('');

    return `
      ${pageHead(meta, actions)}
      <div class="notice notice-warning">
        ${icon('alert')}
        <div>
          <strong>Schreibende Aktion.</strong> Die Pflege verändert deine Mixxx-Datenbank. Mixxx muss
          geschlossen sein; vor jedem Klick wird ein Backup erstellt. Die Vorschau zeigt dir vorher,
          was passieren würde.
        </div>
      </div>
      ${runningBlocked ? renderMessageList([preview.mixxxRunning === true ? 'Mixxx läuft. Schließe Mixxx, bevor du eine Aktion anwendest.' : 'Der Mixxx-Prozess konnte nicht geprüft werden. Schließe Mixxx und aktualisiere die Vorschau.'], { tone: 'warning' }) : ''}
      ${state.maintenance.result ? renderMessageList(
        [state.maintenance.result.applied
          ? `Angewendet: ${(state.maintenance.result.processed || []).map((item) => item.label).join(', ') || 'Pflege'}.`
          : (state.maintenance.result.message || 'Es gab nichts zu ändern.')],
        { tone: 'info', title: state.maintenance.result.applied ? 'Pflege abgeschlossen' : 'Hinweis' }
      ) : ''}
      ${state.maintenance.actionError ? renderMessageList([state.maintenance.actionError], { tone: 'danger', title: 'Pflegeaktion fehlgeschlagen' }) : ''}
      <div class="maintenance-list">${actionCards}</div>
    `;
  }

  // Song list --------------------------------------------------------------

  function filteredSongEntries() {
    const needle = String(state.songView.query || '').trim().toLocaleLowerCase('de-DE');
    if (!needle) return state.songView.songs || [];
    return (state.songView.songs || []).filter(
      (song) =>
        String(song.artist || '').toLocaleLowerCase('de-DE').includes(needle) ||
        String(song.title || '').toLocaleLowerCase('de-DE').includes(needle) ||
        String(song.genre || '').toLocaleLowerCase('de-DE').includes(needle)
    );
  }

  function renderSongRowsHtml(songs) {
    if (!songs.length) {
      return `
        <div class="song-panel-empty">
          ${icon('search')}
          <span>Keine Songs in dieser Auswahl.</span>
        </div>
      `;
    }
    return `
      <div class="song-table-wrap">
        <table class="song-table">
          <thead>
            <tr>
              <th scope="col">#</th>
              <th scope="col" aria-label="Cover"></th>
              <th scope="col">Artist</th>
              <th scope="col">Titel</th>
              <th scope="col">Genre</th>
              <th scope="col">BPM</th>
              <th scope="col">Key</th>
              <th scope="col">Dauer</th>
            </tr>
          </thead>
          <tbody>
            ${songs
              .map(
                (song, index) => `
                  <tr>
                    <td class="song-index">${index + 1}</td>
                    <td class="song-cover-cell">${coverHtml(song.id, `${song.artist} - ${song.title}`, 'song-cover')}</td>
                    <td>${esc(displayArtist(song.artist))}</td>
                    <td class="song-title">${esc(displayTitle(song.title))}</td>
                    <td>${song.genre ? `<span class="tag">${esc(song.genre)}</span>` : '<span class="song-empty-genre">Ohne Genre</span>'}</td>
                    <td>${song.bpm > 0 ? esc(fmtBpm(song.bpm)) : '–'}</td>
                    <td>${esc(song.key || '–')}</td>
                    <td>${song.duration > 0 ? esc(fmtDuration(song.duration)) : '–'}</td>
                  </tr>
                `
              )
              .join('')}
          </tbody>
        </table>
      </div>
    `;
  }

  function renderSongLayer() {
    const layer = $('#song-layer');
    if (!layer) return;
    if (!state.songView.open) {
      layer.hidden = true;
      layer.innerHTML = '';
      return;
    }
    const view = state.songView;
    const songs = view.loading || view.error ? [] : filteredSongEntries();
    let body = '';
    if (view.loading) {
      body = `<div class="song-panel-loading"><span class="spinner" aria-hidden="true"></span><span>Songs werden geladen …</span></div>`;
    } else if (view.error) {
      body = renderMessageList([view.error], { tone: 'danger', title: 'Songliste' });
    } else {
      body = renderSongRowsHtml(songs);
    }
    const count = view.loading || view.error
      ? '–'
      : `${fmtNumber(songs.length)} von ${fmtNumber((view.songs || []).length)} Songs`;
    layer.hidden = false;
    layer.innerHTML = `
      <div class="song-panel" role="dialog" aria-modal="true" aria-labelledby="song-panel-title">
        <div class="song-panel-head">
          <div class="song-panel-copy">
            <span class="page-eyebrow">Songs</span>
            <h2 id="song-panel-title">${esc(view.label || 'Songs')}</h2>
            <p id="song-panel-meta">${fmtNumber(view.total || 0)} ${(view.total || 0) === 1 ? 'Track' : 'Tracks'} in dieser Auswahl</p>
          </div>
          <button class="btn btn-ghost btn-sm" type="button" data-action="close-songs" aria-label="Songliste schließen">
            ${icon('x')}
          </button>
        </div>
        <div class="song-panel-tools">
          <input
            class="path-input song-search-input"
            id="song-search"
            data-field="song-search"
            type="search"
            placeholder="Artist, Titel oder Genre suchen …"
            value="${esc(view.query || '')}"
            autocomplete="off"
            ${view.loading || view.error ? 'disabled' : ''}
          >
          <span class="song-panel-count" id="song-result-count">${count}</span>
        </div>
        <div class="song-panel-body" id="song-panel-body">${body}</div>
      </div>
    `;
    applyI18n(layer);
  }

  // Startup sync -----------------------------------------------------------

  function renderStartupCard() {
    const tasks = startupTasksFromSettings();
    const taskOrder = visibleStartupTasks();
    const selectedCount = taskOrder.filter((task) => tasks[task]).length;
    const busy = Boolean(
      state.startupView.taskBusy ||
        state.startupView.previewLoading ||
        state.startupView.runBusy
    );
    const rows = taskOrder.map((task) => {
      const meta = STARTUP_TASK_META[task];
      return `
        <label class="startup-task">
          <input
            type="checkbox"
            data-startup-task="${task}"
            ${tasks[task] ? 'checked' : ''}
            ${busy ? 'disabled' : ''}
          >
          <span class="startup-task-copy">
            <strong>${esc(meta.label)}</strong>
            <span>${esc(meta.description)}</span>
          </span>
        </label>
      `;
    }).join('');
    return `
      <section class="card startup-card">
        <div class="startup-card-head">
          <div class="card-heading">
            <span class="card-icon">${icon('sync')}</span>
            <div>
              <span class="card-kicker">Startup</span>
              <h3 class="card-title">Einmal alles vorbereiten</h3>
              <p class="card-subtitle">Wähle die Schritte, die beim Start in einem Durchgang laufen sollen.</p>
            </div>
          </div>
          <span class="status-pill">${selectedCount} von ${taskOrder.length}</span>
        </div>
        <div class="startup-task-list">${rows}</div>
        <div class="startup-card-foot">
          <p class="hint">
            Der Startup-Sync prüft zuerst alle ausgewählten Schritte und führt sie nach deiner
            Bestätigung aus. Sync- und M3U-Ordner richtest du im Sync-Bereich ein.
          </p>
          ${buttonHtml('Startup-Sync prüfen', 'arrow-right', {
            action: 'startup-preview',
            variant: 'primary',
            busy: state.startupView.previewLoading,
            busyLabel: 'Prüfe …',
            disabled:
              selectedCount === 0 ||
              Boolean(state.startupView.taskBusy) ||
              state.startupView.runBusy,
          })}
        </div>
      </section>
    `;
  }

  function startupStepBlockingHtml(step) {
    if (!step.blocking || !step.blocking.length) return '';
    return renderMessageList(step.blocking, { tone: 'danger' });
  }

  function renderStartupPreviewPanel() {
    const view = state.startupView;
    let html = '';
    if (view.previewLoading) {
      html += `
        <section class="card startup-progress-card">
          <span class="spinner" aria-hidden="true"></span>
          <div>
            <h3 class="card-title">Startup wird geprüft</h3>
            <p class="card-subtitle">Ordner, Paket und M3U-Playlists werden abgeglichen …</p>
          </div>
        </section>
      `;
    }
    if (view.previewError) {
      html += renderMessageList([view.previewError], {
        tone: 'danger',
        title: 'Startup-Vorschau',
      });
    }
    if (view.runError) {
      html += renderMessageList([view.runError], {
        tone: 'danger',
        title: 'Startup-Sync',
      });
    }
    if (view.preview) {
      const preview = view.preview;
      const steps = (preview.steps || []).filter((step) => step.selected);
      const stepBlockers = new Set(steps.flatMap((step) => step.blocking || []));
      const otherBlockers = (preview.blocking || []).filter(
        (message) => !stepBlockers.has(message)
      );
      const running = preview.mixxxRunning === true;
      const disabled =
        !preview.canProceed ||
        running ||
        view.runBusy ||
        Boolean(view.taskBusy);
      html += `
        <section class="card startup-preview-card">
          <div class="startup-card-head">
            <div class="card-heading">
              <span class="card-icon">${icon('check')}</span>
              <div>
                <span class="card-kicker">Startup-Vorschau</span>
                <h3 class="card-title">Bereit für den Start?</h3>
                <p class="card-subtitle">${steps.length} ${steps.length === 1 ? 'Schritt' : 'Schritte'} ausgewählt.</p>
              </div>
            </div>
            <span class="status-pill ${preview.canProceed ? 'connected' : 'error'}">${preview.canProceed ? 'Bereit' : 'Blockiert'}</span>
          </div>
          ${renderMessageList(otherBlockers, { tone: 'danger', title: 'Noch nicht möglich' })}
          ${renderMessageList(preview.warnings, { tone: 'warning', title: 'Hinweise' })}
          <div class="startup-step-list">
            ${steps
              .map((step) => {
                const meta = STARTUP_TASK_META[step.id] || {};
                const blocked = (step.blocking || []).length > 0;
                return `
                  <div class="startup-step">
                    <div class="startup-step-head">
                      <span class="startup-step-icon">${icon(meta.icon || 'check')}</span>
                      <strong>${esc(step.label)}</strong>
                      <span class="status-pill ${blocked ? 'error' : 'connected'}">${blocked ? 'blockiert' : 'bereit'}</span>
                    </div>
                    <p>${esc(step.summary || '')}</p>
                    ${startupStepBlockingHtml(step)}
                  </div>
                `;
              })
              .join('')}
          </div>
          <p class="hint">Vorher wird automatisch ein Backup angelegt. Mixxx muss geschlossen sein.</p>
          <div class="startup-preview-actions">
            ${buttonHtml('Startup-Sync jetzt ausführen', 'check', {
              action: 'startup-run',
              variant: 'primary',
              busy: view.runBusy,
              busyLabel: 'Läuft …',
              disabled,
            })}
            ${buttonHtml('Abbrechen', 'x', {
              action: 'startup-cancel',
              disabled: view.runBusy,
            })}
          </div>
        </section>
      `;
    }
    return html;
  }

  function renderStartupResultPanel() {
    const result = state.startupView.result;
    if (!result) return '';
    const steps = result.steps || [];
    return `
      <section class="card startup-result-card">
        <div class="startup-card-head">
          <div class="card-heading">
            <span class="card-icon">${icon(result.ok ? 'check' : 'alert')}</span>
            <div>
              <span class="card-kicker">Startup-Ergebnis</span>
              <h3 class="card-title">${result.ok ? 'Startup-Sync abgeschlossen' : 'Startup-Sync abgebrochen'}</h3>
              <p class="card-subtitle">${esc(result.message || '')}</p>
            </div>
          </div>
          <span class="status-pill ${result.ok ? 'connected' : 'error'}">${result.ok ? 'Fertig' : 'Fehler'}</span>
        </div>
        <div class="startup-step-list">
          ${steps
            .map((step) => {
              const stateName = step.state || 'skipped';
              const failed = stateName === 'error';
              return `
                <div class="startup-step ${failed ? 'is-error' : ''}">
                  <div class="startup-step-head">
                    <span class="startup-step-icon">${icon(failed ? 'alert' : stateName === 'skipped' ? 'info' : 'check')}</span>
                    <strong>${esc(step.label)}</strong>
                    <span class="status-pill ${failed ? 'error' : stateName === 'done' ? 'connected' : ''}">${failed ? 'Fehler' : stateName === 'skipped' ? 'nicht ausgewählt' : 'erledigt'}</span>
                  </div>
                  <p>${esc(step.error || step.summary || '')}</p>
                </div>
              `;
            })
            .join('')}
        </div>
        <div class="startup-preview-actions">
          ${buttonHtml('Ausblenden', 'x', {
            action: 'startup-dismiss-result',
            variant: 'secondary',
          })}
        </div>
      </section>
    `;
  }

  // Assignment crate -------------------------------------------------------

  function m3uActionLabel(action) {
    switch (action) {
      case 'create':
        return 'neu anlegen';
      case 'adopt':
        return 'übernehmen';
      case 'update':
        return 'aktualisieren';
      case 'unchanged':
        return 'aktuell';
      case 'skipped':
        return 'übersprungen';
      case 'blocked':
        return 'blockiert';
      default:
        return action || '–';
    }
  }

  function renderM3uSection() {
    const connected = Boolean(state.database && state.database.connected);
    const view = state.m3uView;
    const preview = view.preview;
    const folder = (state.settings && state.settings.m3uSyncFolder) || '';
    const locked = view.applyBusy || view.folderBusy;
    const cardHead = `
      <div class="card-head">
        <div class="card-heading">
          <span class="card-icon">${icon('playlist')}</span>
          <div>
            <span class="card-kicker">M3U-Sync</span>
            <h3 class="card-title">Playlists aus einem Ordner</h3>
            <p class="card-subtitle">Toolbox4Mixxx merkt sich die Playlist-IDs und aktualisiert nur diese Playlists.</p>
          </div>
        </div>
        <span class="status-pill ${preview && preview.hasChanges ? '' : 'connected'}">${view.loading ? 'Prüft …' : preview ? (preview.hasChanges ? 'Änderungen' : 'Aktuell') : '–'}</span>
      </div>
    `;
    if (!connected) {
      return `
        <section class="card m3u-card">
          ${cardHead}
          <p class="field-hint">Verbinde zuerst eine Mixxx-Datenbank, um M3U-Playlists abzugleichen.</p>
        </section>
      `;
    }
    let statusHtml = '';
    if (view.error) {
      statusHtml = renderMessageList([view.error], { tone: 'danger', title: 'M3U-Status' });
    }
    if (view.loading && !preview) {
      statusHtml = `<div class="m3u-loading"><span class="spinner" aria-hidden="true"></span><span>M3U-Ordner wird geprüft …</span></div>`;
    }
    if (view.confirmOpen && preview) {
      const running = preview.mixxxRunning === true;
      statusHtml += `
        <div class="m3u-confirm-card">
          <div class="m3u-confirm-head">
            <strong>M3U-Playlists jetzt aktualisieren?</strong>
            <span class="status-pill">${preview.hasChanges ? 'Änderungen' : 'Aktuell'}</span>
          </div>
          <p class="hint">${esc(preview.summary || '')} Mixxx muss geschlossen sein; vorher wird ein Backup erstellt.</p>
          ${renderMessageList(preview.blocking, { tone: 'danger' })}
          ${view.applyError ? renderMessageList([view.applyError], { tone: 'danger', title: 'M3U-Sync' }) : ''}
          ${running ? renderMessageList(['Mixxx läuft. Schließe Mixxx, bevor du die Playlists aktualisierst.'], { tone: 'warning' }) : ''}
          <div class="m3u-confirm-actions">
            ${buttonHtml('Jetzt synchronisieren', 'save', {
              action: 'm3u-confirm',
              variant: 'primary',
              busy: view.applyBusy,
              busyLabel: 'Synchronisiere …',
              disabled: running || !preview.canProceed,
            })}
            ${buttonHtml('Abbrechen', 'x', {
              action: 'm3u-cancel',
              disabled: view.applyBusy,
            })}
          </div>
        </div>
      `;
    }
    if (preview) {
      const files = preview.files || [];
      const mappings = preview.storedMappings || [];
      const fileRows = files
        .map((file) => {
          const messages = [...(file.blocking || []), ...(file.warnings || [])];
          return `
            <div class="m3u-file-row">
              <span class="m3u-file-name">${esc(file.fileName)}</span>
              <span class="m3u-file-target">${file.playlistId ? `#${file.playlistId} · ${esc(file.playlistName || '')}` : (file.playlistName ? `${esc(file.playlistName)} · neu` : '–')}</span>
              <span class="m3u-file-action">${esc(m3uActionLabel(file.playlistAction))}</span>
              <span class="m3u-file-count">${fmtNumber(file.trackCount || 0)} ${file.trackCount === 1 ? 'Track' : 'Tracks'}</span>
              <span class="m3u-file-missing">${file.missingCount ? `${fmtNumber(file.missingCount)} ${file.missingCount === 1 ? 'fehlt' : 'fehlen'}` : 'vollständig'}</span>
              ${messages.length ? `<div class="m3u-file-messages">${messages.map((message) => esc(message)).join('<br>')}</div>` : ''}
            </div>
          `;
        })
        .join('');
      const mappingRows = mappings.length
        ? `
          <details class="m3u-mappings">
            <summary>Gemerkte Playlist-IDs (${fmtNumber(mappings.length)})</summary>
            <div class="m3u-mapping-list">
              ${mappings
                .map(
                  (item) => `
                    <div class="m3u-mapping-row">
                      <span>${esc(item.fileName)}</span>
                      <span>${item.playlistId ? `#${item.playlistId}` : '–'}${item.playlistName ? ` · ${esc(item.playlistName)}` : ''}${!item.filePresent ? ' · Datei fehlt' : ''}${!item.playlistExists ? ' · Playlist fehlt' : ''}</span>
                    </div>
                  `
                )
                .join('')}
            </div>
          </details>
        `
        : '';
      statusHtml += `
        ${renderMessageList(preview.blocking, { tone: 'danger', title: 'M3U-Ordner' })}
        ${renderMessageList(preview.warnings, { tone: 'warning' })}
        <p class="maintenance-summary">${esc(preview.summary || '')}</p>
        ${files.length ? `<div class="m3u-file-list"><div class="m3u-file-row m3u-file-head"><span>Datei</span><span>Playlist</span><span>Status</span><span>Tracks</span><span>Fehlt</span></div>${fileRows}</div>` : '<p class="field-hint">Keine M3U-Dateien im Ordner gefunden.</p>'}
        ${mappingRows}
        <div class="m3u-actions">
          ${buttonHtml(
            preview.hasChanges ? 'M3U-Playlists synchronisieren' : 'Alles aktuell',
            'save',
            {
              action: 'm3u-start',
              variant: preview.hasChanges ? 'primary' : 'secondary',
              disabled:
                !preview.canProceed ||
                !preview.hasChanges ||
                view.loading ||
                locked ||
                view.confirmOpen,
            }
          )}
          <span class="hint">Nur M3U-Dateien direkt im Ordner; Änderungen werden nicht in die M3U-Dateien zurückgeschrieben.</span>
        </div>
      `;
    }
    return `
      <section class="card m3u-card">
        ${cardHead}
        <p class="field-hint">Studio aktualisiert ausschließlich die hier gemerkten Mixxx-Playlists. Nicht vorhandene Songs werden übersprungen; die M3U-Datei bleibt unverändert.</p>
        <div class="form-group">
          <label class="field-label" for="m3u-folder">M3U-Ordner</label>
          <div class="path-row">
            <input
              class="path-input"
              id="m3u-folder"
              data-field="m3u-folder"
              type="text"
              value="${esc(folder)}"
              placeholder="z. B. …\\Playlists"
              spellcheck="false"
              ${locked ? 'disabled' : ''}
            >
            ${buttonHtml('Ordner wählen', 'folder-open', {
              action: 'choose-m3u-folder',
              variant: 'secondary',
              busy: view.folderBusy,
              busyLabel: 'Dialog …',
              disabled: view.applyBusy && !view.folderBusy,
            })}
          </div>
          <p class="field-hint">Geprüft werden <code>.m3u</code> und <code>.m3u8</code>. Die Dateinamen werden als Playlist-Namen verwendet, sofern keine Zuordnung gespeichert ist.</p>
        </div>
        ${statusHtml}
      </section>
    `;
  }

  // Genres -----------------------------------------------------------------

  function keyDisplayLabel(rawKey, camelot) {
    const raw = String(rawKey || '').trim();
    const wheel = String(camelot || '').trim();
    if (!raw && !wheel) return '';
    if (wheel && raw && raw.toLocaleUpperCase('en-US') !== wheel) {
      return `${wheel} (${raw})`;
    }
    return wheel || raw;
  }

  function songListButton(scope, genre = null, label = 'Songs') {
    let extraAttributes = `data-song-scope="${esc(scope)}"`;
    if (scope === 'genre') {
      extraAttributes += ` data-song-genre="${esc(genre ?? '')}"`;
    }
    return buttonHtml(label, 'playlist', {
      action: 'open-songs',
      size: 'sm',
      extraAttributes,
    });
  }

  function genreRoleLabel(role) {
    if (role === 'main') return 'Hauptgenre';
    if (role === 'sub') return 'Subgenre';
    return 'Ohne Zuordnung';
  }

  function renderGenreCatchAllCard(data) {
    const crate = data.assignCrate || {};
    const statusClass = crate.upToDate ? 'connected' : '';
    const statusLabel = crate.exists
      ? (crate.upToDate ? 'Aktuell' : 'Sync nötig')
      : 'Wird angelegt';
    return `
      <section class="card genre-assign-card">
        <div class="card-head">
          <div class="card-heading">
            <span class="card-icon">${icon('bookmark')}</span>
            <div>
              <span class="card-kicker">Sammel-Crate</span>
              <h3 class="card-title">Genre Zuordnen</h3>
              <p class="card-subtitle">Alle Songs, die in keinem Genre-Crate liegen – dort bearbeitest du sie in Mixxx.</p>
            </div>
          </div>
          <span class="status-pill ${statusClass}">${statusLabel}</span>
        </div>
        <p class="maintenance-summary">${esc(crate.summary || '')}</p>
        <div class="genre-assign-actions">
          ${buttonHtml('Songs im Crate', 'playlist', {
            action: 'open-songs',
            size: 'sm',
            extraAttributes: 'data-song-scope="assign"',
          })}
          ${buttonHtml('Ohne Genre', 'tag', {
            action: 'open-songs',
            size: 'sm',
            extraAttributes: 'data-song-scope="genre" data-song-genre=""',
          })}
        </div>
      </section>
    `;
  }

  function renderGenreSyncPreview() {
    const preview = state.genreView.preview;
    if (!preview) return '';
    const running = preview.mixxxRunning === true;
    const changes = [];
    for (const item of preview.createdCrates || []) {
      changes.push({
        label: `Neu: ${item.crate}`,
        value: `${fmtNumber(item.tracks || 0)} Tracks`,
      });
    }
    for (const item of preview.deletedCrates || []) {
      changes.push({
        label: `Gelöscht: ${item.crate}`,
        value: `${fmtNumber(item.tracks || 0)} Tracks`,
      });
    }
    for (const item of preview.updatedCrates || []) {
      changes.push({
        label: item.crate,
        value: `+${fmtNumber(item.added || 0)} / -${fmtNumber(item.removed || 0)}`,
      });
    }
    return `
      <section class="card genre-confirm-card">
        <div class="card-head">
          <div class="card-heading">
            <span class="card-icon">${icon('check')}</span>
            <div>
              <h3 class="card-title">Genre-Crates synchronisieren?</h3>
              <p class="card-subtitle">Die Crates werden aus den Genre-Zuordnungen neu aufgebaut.</p>
            </div>
          </div>
          <span class="status-pill">Vorschau</span>
        </div>
        <p class="maintenance-summary">${esc(preview.summary || '')}</p>
        ${changes.length
          ? `<div class="genre-preview-list">${changes
              .map(
                (change) => `
                  <div class="genre-preview-row">
                    <span>${esc(change.label)}</span>
                    <span>${esc(change.value)}</span>
                  </div>
                `
              )
              .join('')}</div>`
          : ''}
        ${renderMessageList(preview.warnings || [], { tone: 'warning' })}
        ${running ? renderMessageList(['Mixxx läuft. Schließe Mixxx, bevor du die Crates synchronisierst.'], { tone: 'warning' }) : ''}
        ${state.genreView.applyError ? renderMessageList([state.genreView.applyError], { tone: 'danger', title: 'Genre-Crates' }) : ''}
        <div class="genre-confirm-actions">
          ${buttonHtml('Jetzt ausführen', 'check', {
            action: 'confirm-genre-apply',
            variant: 'primary',
            busy: state.genreView.applyBusy,
            busyLabel: 'Wird ausgeführt …',
            disabled: running || !preview.canProceed || !preview.hasChanges,
          })}
          ${buttonHtml('Abbrechen', 'x', {
            action: 'cancel-genre-apply',
            disabled: state.genreView.applyBusy,
          })}
        </div>
        <p class="hint">Vorher wird ein Backup erstellt. Mixxx muss geschlossen sein.</p>
      </section>
    `;
  }

  function renderGenreRow(row, busy) {
    const config = currentGenreConfig();
    const name = row.name;
    const isMain = Boolean(row.ownCrate);
    const parent = (row.parents || [])[0] || '';
    const children = row.children || [];
    const mainOptions = (config.mainGenres || []).filter(
      (value) => value.toLowerCase() !== String(name).toLowerCase()
    );
    const parentControl = `
        <label class="genre-parent-control">
          <span>Subsumiert unter</span>
          <select data-genre-parent-for="${esc(name)}" ${busy ? 'disabled' : ''}>
            <option value="">Keinem Hauptgenre zugeordnet</option>
            ${mainOptions
              .map(
                (option) => `
                  <option value="${esc(option)}" data-i18n="off" ${option === parent ? 'selected' : ''}>${esc(option)}</option>
                `
              )
              .join('')}
          </select>
        </label>
      `;
    const childrenHtml = children.length
      ? `<div class="genre-children"><span>Enthält:</span>${children
          .map((child) => `<span class="genre-child-tag genre-name" data-i18n="off">${esc(child)}</span>`)
          .join('')}</div>`
      : '';
    return `
      <div class="genre-row genre-assignment-row">
        <div class="genre-row-main">
          <label class="genre-main-toggle">
            <input
              type="checkbox"
              data-genre-main="${esc(name)}"
              ${isMain ? 'checked' : ''}
              ${busy ? 'disabled' : ''}
            >
            <span>Hauptgenre</span>
          </label>
          <strong class="genre-name" data-i18n="off">${esc(name)}</strong>
          <span class="genre-row-count">${fmtNumber(row.count)} ${row.count === 1 ? 'Track' : 'Tracks'}</span>
          <span class="genre-role-pill">${esc(genreRoleLabel(row.role))}</span>
        </div>
        <div class="genre-row-meta">
          ${childrenHtml}
          ${parent ? `<span class="genre-parent-note">Subsumiert unter <strong class="genre-name" data-i18n="off">${esc(parent)}</strong></span>` : ''}
          ${parentControl}
        </div>
        <div class="genre-row-actions">
          ${songListButton('genre', name)}
          ${buttonHtml('Umbenennen', 'save', {
            action: 'open-genre-rename',
            size: 'sm',
            disabled: busy,
            extraAttributes: `data-genre-name="${esc(name)}"`,
          })}
        </div>
      </div>
    `;
  }

  function renderGenreRenameModal() {
    const rename = state.genreView.rename;
    if (!rename) return '';
    const busy = rename.busy;
    return `
      <div class="song-layer genre-modal-layer" id="genre-rename-layer">
        <div class="song-panel genre-rename-panel" role="dialog" aria-modal="true" aria-labelledby="genre-rename-title">
          <div class="song-panel-head">
            <div class="song-panel-copy">
              <span class="page-eyebrow">Genres</span>
              <h2 id="genre-rename-title">Genre umbenennen</h2>
              <p><span class="genre-name" data-i18n="off">${esc(rename.name)}</span> wird in der Mixxx-Datenbank umbenannt.</p>
            </div>
            <button class="btn btn-ghost btn-sm" type="button" data-action="close-genre-rename" aria-label="Umbenennen schließen" ${busy ? 'disabled' : ''}>
              ${icon('x')}
            </button>
          </div>
          <form class="genre-rename-form" data-form="genre-rename" autocomplete="off">
            <div class="genre-rename-warning">
              ${icon('alert')}
              <div>
                <strong>Achtung – Genre vollständig umbenennen?</strong>
                <p>Alle Tracks dieses Genres werden in der Mixxx-Datenbank umbenannt. Die Audio-Tags selbst bleiben unverändert. Mixxx muss geschlossen sein, und vorher wird ein Backup angelegt. Hauptgenre, Zuordnungen und Crates werden mit angepasst; die Crates werden beim nächsten Synchronisieren neu aufgebaut.</p>
              </div>
            </div>
            <label class="field-label" for="genre-rename-input">Neuer Genre-Name</label>
            <input
              class="path-input"
              id="genre-rename-input"
              data-field="genre-rename"
              type="text"
              value="${esc(rename.value || '')}"
              maxlength="512"
              autocomplete="off"
              ${busy ? 'disabled' : ''}
            >
            ${rename.error ? renderMessageList([rename.error], { tone: 'danger', title: 'Umbenennen' }) : ''}
            <p class="hint">Ein bereits vorhandener Genre-Name wird nicht automatisch zusammengeführt.</p>
            <div class="genre-rename-actions">
              ${buttonHtml('Abbrechen', 'x', {
                action: 'close-genre-rename',
                disabled: busy,
              })}
              <button class="btn btn-primary" type="submit" ${busy ? 'disabled' : ''}>
                ${busy ? '<span class="spinner" aria-hidden="true"></span><span>Wird umbenannt …</span>' : `<span>${icon('save')}</span><span>Umbenennen</span>`}
              </button>
            </div>
          </form>
        </div>
      </div>
    `;
  }

  function renderGenreRefreshConfirm() {
    if (!state.genreView.refreshConfirm) return '';
    const busy = state.genreView.refreshBusy;
    return `
      <section class="card genre-refresh-confirm">
        <div class="card-head">
          <div class="card-heading">
            <span class="card-icon">${icon('refresh')}</span>
            <div>
              <h3 class="card-title">Hauptgenres neu ermitteln?</h3>
              <p class="card-subtitle">Die 10 häufigsten Genres ersetzen die aktuelle Hauptgenre-Auswahl.</p>
            </div>
          </div>
        </div>
        <p class="field-hint">Bestehende Zuordnungen bleiben erhalten, wenn ihr Hauptgenre weiterhin zu den neuen Hauptgenres gehört. Andere Zuordnungen werden entfernt.</p>
        <div class="genre-refresh-actions">
          ${buttonHtml('Neu ermitteln', 'refresh', {
            action: 'confirm-genre-refresh',
            variant: 'primary',
            busy,
            busyLabel: 'Ermittle …',
            disabled: busy,
          })}
          ${buttonHtml('Abbrechen', 'x', {
            action: 'cancel-genre-refresh',
            disabled: busy,
          })}
        </div>
      </section>
    `;
  }

  function renderGenres() {
    const meta = ROUTE_META.genres;
    const data = state.genreView.data;
    const loading = state.genreView.loading;
    const baseActions = refreshButton(state.view.refreshBusy || loading);
    const actions = data
      ? `${buttonHtml('Alle Songs', 'playlist', {
          action: 'open-songs',
          extraAttributes: 'data-song-scope="all"',
        })} ${buttonHtml('Crates synchronisieren', 'sync', {
          action: 'preview-genre-apply',
          variant: 'primary',
          busy: state.genreView.previewBusy,
          busyLabel: 'Prüfe …',
          disabled:
            state.genreView.actionBusy ||
            state.genreView.applyBusy ||
            state.genreView.previewBusy,
        })} ${baseActions}`
      : baseActions;

    if (!state.database || !state.database.connected) {
      return `
        ${pageHead(meta, actions)}
        ${emptyPanel({
          iconName: 'database',
          title: 'Noch keine Bibliothek verbunden',
          text: 'Verbinde zuerst deine Mixxx-Datenbank. Danach kannst du Hauptgenres markieren und Genre-Crates synchronisieren.',
          actions: buttonHtml('Datenbank verbinden', 'database', { nav: 'settings', variant: 'primary' }),
        })}
      `;
    }
    if (!data) {
      if (state.genreView.error) {
        return `
          ${pageHead(meta, actions)}
          ${emptyPanel({
            iconName: 'alert',
            title: 'Genres konnten nicht geladen werden',
            text: state.genreView.error,
            actions: buttonHtml('Erneut versuchen', 'refresh', {
              action: 'refresh',
              variant: 'primary',
              busy: state.view.refreshBusy,
              busyLabel: 'Versuche …',
            }),
          })}
        `;
      }
      return `
        ${pageHead(meta, actions)}
        <div class="skeleton" style="height:140px;margin-bottom:14px;border-radius:0"></div>
        <div class="skeleton" style="height:220px;margin-bottom:14px;border-radius:0"></div>
        <div class="skeleton" style="height:220px;border-radius:0"></div>
      `;
    }

    const running = data.mixxxRunning === true;
    const busy = Boolean(
      state.genreView.actionBusy ||
        state.genreView.previewBusy ||
        state.genreView.applyBusy ||
        state.genreView.refreshBusy
    );
    const summary = data.summary || {};
    const rows = data.genres || [];
    const resultMessage = state.genreView.result
      ? renderMessageList(
          [state.genreView.result.message || 'Genre-Crates wurden aktualisiert.'],
          {
            tone: 'info',
            title: state.genreView.result.applied
              ? 'Genre-Crates aktualisiert'
              : 'Hinweis',
          }
        )
      : '';

    return `
      ${pageHead(meta, actions)}
      <div class="notice notice-info">
        ${icon('info')}
        <div>
          <strong>Hauptgenres kommen aus den Toolbox-Einstellungen.</strong>
          Jedes Hauptgenre bekommt einen Crate. Erst wenn du ein Genre einem Hauptgenre subsumierst,
          wandern dessen Songs zusätzlich in den Haupt-Crate. <strong>Genre Zuordnen</strong> sammelt
          weiterhin alle Songs, die in keinem Genre-Crate liegen. Mixxx-Crates werden zum Zuordnen
          nicht mehr ausgelesen.
        </div>
      </div>
      ${running ? renderMessageList(['Mixxx läuft. Schließe Mixxx, bevor du Genre-Crates synchronisierst.'], { tone: 'warning' }) : ''}
      ${state.genreView.previewError ? renderMessageList([state.genreView.previewError], { tone: 'danger', title: 'Vorschau' }) : ''}
      ${state.genreView.applyError ? renderMessageList([state.genreView.applyError], { tone: 'danger', title: 'Genre-Crates' }) : ''}
      ${resultMessage}
      ${renderGenreRefreshConfirm()}
      <section class="insight-stats genre-stats">
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('tag')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.main || 0)}</strong>
            <span>Hauptgenres</span>
          </div>
        </div>
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('bookmark')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.sub || 0)}</strong>
            <span>Subsumiert</span>
          </div>
        </div>
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('playlist')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.crates || 0)}</strong>
            <span>Genre-Crates</span>
          </div>
        </div>
        <div class="mini-stat">
          <span class="mini-stat-icon">${icon('bookmark')}</span>
          <div class="mini-stat-copy">
            <strong>${fmtNumber(summary.catchAllTracks || 0)}</strong>
            <span>in Genre Zuordnen</span>
          </div>
        </div>
      </section>
      ${state.genreView.preview ? renderGenreSyncPreview() : ''}
      <section class="card genre-list-card">
        <div class="card-head">
          <div class="card-heading">
            <span class="card-icon">${icon('tag')}</span>
            <div>
              <span class="card-kicker">Hauptgenres &amp; Zuordnung</span>
              <h3 class="card-title">Genres</h3>
              <p class="card-subtitle">Häufigste Genres zuerst. Markierte und subsumierte Genres stehen vor unzugeordneten.</p>
            </div>
          </div>
          ${buttonHtml('Top 10 neu ermitteln', 'refresh', {
            action: 'open-genre-refresh',
            variant: 'secondary',
            disabled: busy,
          })}
        </div>
        <div class="genre-list">${rows.map((row) => renderGenreRow(row, busy)).join('')}</div>
      </section>
      ${renderGenreCatchAllCard(data)}
      ${renderGenreRenameModal()}
    `;
  }

  function renderRekordboxTabs() {
    const tab = state.exportTab;
    return `
      <div class="tool-tabs" role="tablist" aria-label="Rekordbox-Aktionen">
        <button class="tool-tab${tab === 'export' ? ' active' : ''}" type="button" role="tab" aria-selected="${tab === 'export'}" data-action="set-export-tab" data-tab="export">
          ${icon('export')}<span>Export</span>
        </button>
        <button class="tool-tab${tab === 'import' ? ' active' : ''}" type="button" role="tab" aria-selected="${tab === 'import'}" data-action="set-export-tab" data-tab="import">
          ${icon('sync')}<span>Rückimport</span>
        </button>
      </div>
    `;
  }

  function renderHotcueDiffItem(item) {
    const number = item.number;
    if (item.action === 'add') {
      const added = item.new || {};
      const label = added.label ? ` · ${esc(added.label)}` : '';
      return `
        <li class="diff-item">
          <span class="diff-badge add">Neu</span>
          <span class="diff-copy">Hotcue ${esc(number)} · ${esc(fmtCueTime(added.seconds))}${label} ${colorSwatch(added.color)}</span>
        </li>
      `;
    }
    const old = item.old || {};
    const next = item.new || {};
    const fields = item.changedFields || [];
    const parts = [];
    if (fields.includes('position')) {
      const oldTime = item.oldValid === false ? 'leer' : fmtCueTime(old.seconds);
      parts.push(`${esc(oldTime)} → ${esc(fmtCueTime(next.seconds))}`);
    }
    if (fields.includes('label')) {
      parts.push(`Label „${esc(old.label || 'leer')}“ → „${esc(next.label || 'leer')}“`);
    }
    if (fields.includes('color')) {
      parts.push(`Farbe ${colorSwatch(old.color)} → ${colorSwatch(next.color)}`);
    }
    if (!parts.length) parts.push('aktualisiert');
    return `
      <li class="diff-item">
        <span class="diff-badge">Hotcue ${esc(number)}</span>
        <span class="diff-copy">${parts.join(' · ')}</span>
      </li>
    `;
  }

  function renderDiffItem(item) {
    if (item.kind === 'hotcue') return renderHotcueDiffItem(item);
    if (item.kind === 'rating') {
      return `
        <li class="diff-item">
          <span class="diff-badge">Rating</span>
          <span class="diff-copy">${fmtNumber(item.old)} → ${fmtNumber(item.new)} ★</span>
        </li>
      `;
    }
    if (item.kind === 'color') {
      return `
        <li class="diff-item">
          <span class="diff-badge">Farbe</span>
          <span class="diff-copy">${colorSwatch(item.old)} ${esc(item.oldHex || colorHex(item.old))} → ${colorSwatch(item.new)} ${esc(item.newHex || colorHex(item.new))}</span>
        </li>
      `;
    }
    if (item.kind === 'playcount') {
      return `
        <li class="diff-item">
          <span class="diff-badge add">PlayCount</span>
          <span class="diff-copy">${fmtNumber(item.old)} → ${fmtNumber(item.new)} <strong>+${fmtNumber(item.delta)}</strong></span>
        </li>
      `;
    }
    return '';
  }

  function renderImportPreview(preview) {
    const summary = preview.summary || {};
    const changes = preview.changes || [];
    const xml = preview.xml || {};
    const hotcueChanges = (Number(summary.hotcuesAdded) || 0) + (Number(summary.hotcuesUpdated) || 0);
    const stat = (label, value, foot) => `
      <div class="mini-stat import-stat">
        <div class="mini-stat-copy">
          <strong>${value}</strong>
          <span>${esc(label)}</span>
          ${foot ? `<small>${esc(foot)}</small>` : ''}
        </div>
      </div>
    `;
    const unmatched = preview.unmatched || [];
    const unmatchedHtml = unmatched.length
      ? `
        <details class="import-unmatched">
          <summary>${fmtNumber(preview.summary.unmatchedTracks)} Track(s) nicht anhand des Dateipfads zugeordnet</summary>
          <ul>
            ${unmatched
              .map(
                (item) => `<li><span>${esc(displayArtist(item.artist))} – ${esc(displayTitle(item.title))}</span><code title="${esc(item.location)}">${esc(item.location)}</code></li>`
              )
              .join('')}
          </ul>
        </details>
      `
      : '';
    const diffHtml = changes.length
      ? `
        <div class="import-diff">
          ${changes
            .map(
              (track) => `
                <article class="diff-track">
                  <div class="diff-track-head">
                    ${coverHtml(track.trackId, `${track.artist} - ${track.title}`, 'diff-cover')}
                    <div class="diff-track-copy">
                      <strong>${esc(displayTitle(track.title))}</strong>
                      <span>${esc(displayArtist(track.artist))}</span>
                    </div>
                    <span class="diff-track-count">${fmtNumber((track.items || []).length)} Änderung(en)</span>
                  </div>
                  <ul class="diff-items">${(track.items || []).map(renderDiffItem).join('')}</ul>
                </article>
              `
            )
            .join('')}
        </div>
      `
      : `
        <div class="import-nochanges">
          ${icon('check')}
          <div>
            <strong>Keine offenen Änderungen.</strong>
            <span>Die XML enthält für die gefundenen Tracks keine abweichenden Hotcues, Ratings, Farben oder neuen PlayCounts.</span>
          </div>
        </div>
      `;
    return `
      <section class="card import-preview-card">
        <div class="card-head">
          <div class="card-heading">
            <span class="card-icon">${icon('sync')}</span>
            <div>
              <h3 class="card-title">Änderungen in Rekordbox</h3>
              <p class="card-subtitle">${esc(xml.productName || 'Rekordbox')} ${esc(xml.productVersion || '')} · ${fmtNumber(xml.trackCount || 0)} Tracks in der XML</p>
            </div>
          </div>
          <span class="status-pill ${changes.length ? 'connected' : ''}">${changes.length ? 'Diff bereit' : 'Keine Änderungen'}</span>
        </div>
        ${renderMessageList(preview.warnings, { tone: 'warning', title: 'Hinweise' })}
        <div class="import-stats">
          ${stat('Tracks in XML', fmtNumber(summary.xmlTracks || 0))}
          ${stat('Gefunden', fmtNumber(summary.matchedTracks || 0))}
          ${stat('Mit Änderungen', fmtNumber(summary.changedTracks || 0))}
          ${stat('Hotcues', fmtNumber(hotcueChanges), `+${fmtNumber(summary.hotcuesAdded || 0)} / ~${fmtNumber(summary.hotcuesUpdated || 0)}`)}
          ${stat('PlayCounts', `+${fmtNumber(summary.playcountAdded || 0)}`)}
          ${stat('Nicht zugeordnet', fmtNumber(summary.unmatchedTracks || 0))}
        </div>
        ${unmatchedHtml}
        ${diffHtml}
        ${
          changes.length
            ? `
              <div class="import-apply-row">
                <span class="hint">Hotcues werden aktualisiert oder ergänzt, Ratings und Farben übernommen. PlayCounts werden addiert, nie überschrieben. Vorher wird ein Backup angelegt.</span>
                ${buttonHtml(state.importView.applyBusy ? 'Änderungen werden übernommen …' : 'Änderungen übernehmen', 'sync', {
                  action: 'apply-import',
                  variant: 'primary',
                  size: 'lg',
                  busy: state.importView.applyBusy,
                  busyLabel: 'Übernehme …',
                })}
              </div>
            `
            : ''
        }
      </section>
    `;
  }

  function renderImportApplied(result, path) {
    const summary = result.summary || {};
    return `
      <section class="card import-applied">
        <div class="result-head">
          ${icon(result.applied ? 'check' : 'info')}
          <div>
            <strong>${result.applied ? 'Änderungen wurden übernommen' : 'Keine Änderungen übernommen'}</strong>
            <span>${result.applied
              ? `${fmtNumber(summary.changedTracks || 0)} Track(s) geändert · Hotcues +${fmtNumber(summary.hotcuesAdded || 0)}/~${fmtNumber(summary.hotcuesUpdated || 0)} · PlayCounts +${fmtNumber(summary.playcountAdded || 0)}`
              : 'Die XML enthielt keine offenen Änderungen.'}</span>
          </div>
        </div>
        ${result.backupPath ? `<div class="result-path" title="${esc(result.backupPath)}">Sicherung: ${esc(result.backupPath)}</div>` : ''}
        ${renderMessageList(result.warnings, { tone: 'warning', title: 'Hinweise' })}
        <div class="button-row">
          ${result.backupPath ? pathButton('Sicherung öffnen', result.backupPath) : ''}
        </div>
      </section>
    `;
  }

  function renderRekordboxImport() {
    const view = state.importView;
    const busy = view.previewBusy || view.applyBusy;
    const error = view.error
      ? renderMessageList([view.error], { tone: 'danger', title: 'Rekordbox-Rückimport' })
      : '';
    const loading = view.previewBusy
      ? `<section class="card import-loading"><span class="spinner" aria-hidden="true"></span><div><strong>XML wird geprüft …</strong><span>Dateien und Hotcues werden verglichen.</span></div></section>`
      : '';
    return `
      <div class="notice notice-warning">
        ${icon('alert')}
        <div>
          <strong>Diff statt Blindimport.</strong> Jede Änderung wird vor dem Übernehmen angezeigt.
          PlayCounts werden addiert, nie überschrieben. Beim Anwenden muss Mixxx geschlossen sein;
          vorher wird automatisch ein Backup der Mixxx-Datenbank angelegt.
        </div>
      </div>
      <div class="import-top">
        <section class="card import-pick-card">
          <div class="card-head">
            <div class="card-heading">
              <span class="card-icon">${icon('sync')}</span>
              <div>
                <h3 class="card-title">Rekordbox-XML auswählen</h3>
                <p class="card-subtitle">Die XML wird nur gelesen. Änderungen siehst du zuerst als Diff.</p>
              </div>
            </div>
          </div>
          <div class="form-group">
            <label class="field-label" for="import-path">Rekordbox-XML</label>
            <div class="path-row">
              <input
                class="path-input"
                id="import-path"
                data-field="import-path"
                type="text"
                value="${esc(view.path)}"
                placeholder="z. B. …\\rekordbox.xml"
                spellcheck="false"
                ${busy ? 'disabled' : ''}
              >
              ${buttonHtml('Datei wählen', 'folder-open', {
                action: 'choose-import-xml',
                variant: 'secondary',
                disabled: busy,
              })}
            </div>
            <div class="button-row">
              ${buttonHtml('Änderungen prüfen', 'search', {
                action: 'preview-import',
                variant: 'secondary',
                busy: view.previewBusy,
                busyLabel: 'Prüfe …',
                disabled: busy,
              })}
              ${buttonHtml('Ordner öffnen', 'folder-open', {
                action: 'reveal-import-folder',
                variant: 'ghost',
                disabled: busy || !view.path.trim(),
              })}
            </div>
          </div>
        </section>
      </div>
      ${error}
      ${loading}
      ${view.preview ? renderImportPreview(view.preview) : ''}
      ${view.applied ? renderImportApplied(view.applied, view.path) : ''}
    `;
  }

  // Export ----------------------------------------------------------------

  function renderExportCountTiles(summary, options, result) {
    const tracks = result ? result.tracks : summary ? summary.trackCount : null;
    const hotcues = result ? result.hotcues : summary ? summary.hotcueCount : null;
    const playlists = result ? result.playlists : summary ? summary.playlistCount : null;
    const crates = result ? result.crates : summary ? summary.crateCount : null;
    const tile = (label, value, disabled = false) => `
      <div class="count-tile${disabled ? ' disabled' : ''}">
        <dt>${esc(label)}</dt>
        <dd>${value === null || value === undefined ? '–' : fmtNumber(value)}</dd>
      </div>
    `;
    return `
      <dl class="export-counts">
        ${tile('Tracks', tracks)}
        ${tile('Hotcues', hotcues, !options.hotcues)}
        ${tile('Playlists', playlists, !options.playlists)}
        ${tile('Crates', crates, !options.playlists)}
      </dl>
    `;
  }

  function renderOptionRow({ key, label, description, iconName, checked, disabled, countLabel }) {
    return `
      <label class="option-row" for="export-opt-${key}">
        <input
          class="switch-input"
          id="export-opt-${key}"
          type="checkbox"
          data-option="${key}"
          ${checked ? 'checked' : ''}
          ${disabled ? 'disabled' : ''}
        >
        <span class="switch" aria-hidden="true"></span>
        <span class="option-icon">${icon(iconName)}</span>
        <span class="option-copy">
          <strong>${esc(label)}</strong>
          <span>${esc(description)}</span>
        </span>
        ${countLabel ? `<span class="option-count">${esc(countLabel)}</span>` : ''}
      </label>
    `;
  }

  function renderExport() {
    const meta = state.exportTab === 'import'
      ? {
          ...ROUTE_META.export,
          title: 'Was hat sich in Rekordbox geändert?',
          subtitle:
            'Hotcues, Ratings, Farben und neue PlayCounts aus einer Rekordbox-XML als Diff prüfen und sicher in Mixxx übernehmen.',
        }
      : ROUTE_META.export;
    const tabs = renderRekordboxTabs();
    const db = state.database;
    if (!db || !db.connected) {
      return `
        ${pageHead(meta)}
        ${tabs}
        ${emptyPanel({
          iconName: 'export',
          title: 'Noch keine Bibliothek verbunden',
          text: 'Verbinde zuerst deine Mixxx-Datenbank. Danach kannst du hier XML exportieren oder Änderungen aus Rekordbox übernehmen.',
          actions: buttonHtml('Datenbank verbinden', 'database', {
            nav: 'settings',
            variant: 'primary',
          }),
        })}
      `;
    }

    if (state.exportTab === 'import') {
      return `
        ${pageHead(meta)}
        ${tabs}
        ${renderRekordboxImport()}
      `;
    }

    const summary = state.summary;
    const options = state.exportForm.options;
    const result = state.view.exportResult;
    const busy = state.view.exportBusy;
    const pathBusy = state.view.exportPathBusy;
    const anyBusy = busy || pathBusy;
    const countLabel = summary
      ? `${fmtNumber(summary.hotcueCount)} Hotcues`
      : '';

    const counts = renderExportCountTiles(summary, options, result);
    const resultHtml = result
      ? `
        <div class="export-result">
          <div class="result-head">
            ${icon('check')}
            <div>
              <strong>XML erfolgreich geschrieben</strong>
              <span>${fmtNumber(result.tracks)} Tracks · ${fmtNumber(result.hotcues)} Hotcues · ${fmtNumber(result.beatgrids)} Beatgrids · ${fmtBytes(result.sizeBytes)}</span>
            </div>
          </div>
          <div class="result-path" title="${esc(result.path)}">${esc(result.path)}</div>
          <div class="button-row">
            ${buttonHtml('Ordner öffnen', 'folder-open', {
              action: 'reveal-export',
              variant: 'secondary',
            })}
          </div>
        </div>
      `
      : '';

    return `
      ${pageHead(meta)}
      ${tabs}
      <div class="notice notice-warning">
        ${icon('alert')}
        <div>
          <strong>Vor dem Import in Rekordbox ein Backup anlegen.</strong> Dieser Exportvorgang
          liest die Mixxx-Datenbank nur und schreibt ausschließlich die XML-Datei. Der Rückimport
          aus Rekordbox ist eine separate Aktion mit Diff-Vorschau und eigenem Backup.
        </div>
      </div>

      <div class="export-grid">
        <section class="card export-card">
          <div class="card-head">
            <div class="card-heading">
              <span class="card-icon">${icon('settings')}</span>
              <div>
                <h3 class="card-title">Ziel &amp; Inhalt</h3>
                <p class="card-subtitle">Was soll in deiner Rekordbox-XML landen?</p>
              </div>
            </div>
          </div>

          <div class="form-group">
            <label class="field-label" for="export-path">Ziel-Datei</label>
            <div class="path-row">
              <input
                class="path-input"
                id="export-path"
                data-field="export-path"
                type="text"
                value="${esc(state.exportForm.path)}"
                placeholder="Pfad zur XML-Datei, z. B. …\\Toolbox4Mixxx\\rekordbox.xml"
                spellcheck="false"
                ${anyBusy ? 'disabled' : ''}
              >
              ${buttonHtml('Ändern', 'folder-open', {
                action: 'choose-export-path',
                variant: 'secondary',
                busy: pathBusy,
                busyLabel: 'Dialog …',
                disabled: busy,
              })}
            </div>
            <p class="field-hint">Die XML wird lokal gespeichert. Ein bereits vorhandener Export wird erst ersetzt, wenn der neue erfolgreich geschrieben wurde.</p>
          </div>

          <div class="form-group">
            <span class="field-label">Optionale Inhalte</span>
            <div class="option-list">
              ${renderOptionRow({
                key: 'beatgrid',
                label: 'Beatgrid',
                description: 'TEMPO-Einträge mit erstem Beat, BPM und 4/4-Takt.',
                iconName: 'wave',
                checked: options.beatgrid,
                disabled: busy,
              })}
              ${renderOptionRow({
                key: 'hotcues',
                label: 'Hotcues',
                description: 'POSITION_MARK-Einträge mit Farbe, Nummer und Startzeit.',
                iconName: 'bookmark',
                checked: options.hotcues,
                disabled: busy,
                countLabel,
              })}
              ${renderOptionRow({
                key: 'playlists',
                label: 'Playlists & Crates',
                description: 'Sichtbare Playlists und Crates als NODE-Bäume in der XML.',
                iconName: 'playlist',
                checked: options.playlists,
                disabled: busy,
              })}
            </div>
          </div>

          <div class="form-group">
            <span class="field-label">Immer enthalten</span>
            <div class="tag-list">
              <span class="tag">Titel</span>
              <span class="tag">Artist</span>
              <span class="tag">Album</span>
              <span class="tag">Genre</span>
              <span class="tag">BPM</span>
              <span class="tag">Tonality</span>
              <span class="tag">Rating</span>
              <span class="tag">Farbe</span>
              <span class="tag">PlayCount</span>
              <span class="tag">Pfad</span>
            </div>
          </div>

          <p class="hint" style="margin-top:18px">
            Der Export gleicht unter anderem die Verknüpfung zwischen Tracks und Dateipfaden ab.
          </p>
        </section>

        <aside class="export-summary">
          <span class="summary-orb">${icon('export')}</span>
          <h3>${result ? 'Export abgeschlossen' : 'Export bereit'}</h3>
          <p>
            ${result
              ? 'Deine Rekordbox-XML liegt bereit. Importiere sie in Rekordbox über „Datei → Importieren → XML“.'
              : 'Erzeuge eine XML-Datei, die du in Rekordbox über „Datei → Importieren → XML“ einlesen kannst.'}
          </p>
          ${counts}
          ${resultHtml}
          ${state.view.exportError ? `<div class="field-error export-error">${icon('alert')}<span>${esc(state.view.exportError)}</span></div>` : ''}
          <div class="export-action">
            ${buttonHtml(busy ? 'XML wird geschrieben …' : result ? 'Erneut exportieren' : 'Rekordbox-XML exportieren', 'export', {
              action: 'export',
              variant: 'primary',
              size: 'lg',
              block: true,
              busy,
              busyLabel: 'XML wird geschrieben …',
              disabled: pathBusy,
            })}
            <p class="hint">Toolbox4Mixxx schreibt die XML atomar – ein Fehler hinterlässt keine halbe Datei.</p>
          </div>
          ${state.summaryLoading && !summary ? '<p class="hint" style="margin-top:8px">Bibliothekszahlen werden geladen …</p>' : ''}
          ${state.summaryError && !summary ? `<p class="hint" style="margin-top:8px;color:var(--danger)">${esc(state.summaryError)}</p>` : ''}
        </aside>
      </div>
    `;
  }

  // Settings --------------------------------------------------------------

  function renderSettings() {
    const meta = ROUTE_META.settings;
    const db = state.database || {};
    const connected = Boolean(db.connected);
    const busy = state.view.dbBusy;
    const selectBusy = busy === 'select';
    const detectBusy = busy === 'detect';
    const browseBusy = busy === 'browse';
    const anyDbBusy = busy !== null;
    const dbError = state.view.dbError || '';
    const dbNotice = state.view.dbNotice || '';
    const statusClass = connected ? 'connected' : dbError ? 'error' : '';
    const statusLabel = connected ? 'Verbunden' : 'Nicht verbunden';
    const enabledFeatures = FEATURE_OPTIONS.filter((option) => featureEnabled(option.id));
    const saveIndicator = `<span id="save-indicator" class="save-indicator"></span>`;

    return `
      ${pageHead(meta, saveIndicator)}
      <div class="settings-stack">
        <section class="card">
          <div class="card-head">
            <div class="card-heading">
              <span class="card-icon">${icon('database')}</span>
              <div>
                <h3 class="card-title">Mixxx-Datenbank</h3>
                <p class="card-subtitle">Übersicht, Insights, Export und Live lesen; Import, Pflege und Sync-Restore schreiben nach Bestätigung und legen vorher ein Backup an.</p>
              </div>
            </div>
            <span class="status-pill ${statusClass}">${statusLabel}</span>
          </div>

          <div class="form-group">
            <label class="field-label" for="db-path-input">Pfad zur Datenbank</label>
            <form class="path-row" data-form="db" autocomplete="off">
              <input
                class="path-input"
                id="db-path-input"
                data-field="db-path"
                type="text"
                value="${esc(state.view.dbDraft)}"
                placeholder="C:\\Users\\…\\AppData\\Local\\Mixxx\\mixxxdb.sqlite"
                spellcheck="false"
                ${anyDbBusy ? 'disabled' : ''}
              >
              <button class="btn btn-${connected ? 'secondary' : 'primary'}" type="submit" ${anyDbBusy ? 'disabled' : ''} ${selectBusy ? 'data-loading="true" aria-busy="true"' : ''}>
                ${selectBusy ? '<span class="spinner" aria-hidden="true"></span><span>Verbinde …</span>' : '<span>Verbinden</span>'}
              </button>
            </form>
            <div class="button-row" style="margin-top:9px">
              ${buttonHtml('Automatisch suchen', 'search', {
                action: 'detect-db',
                variant: 'secondary',
                busy: detectBusy,
                busyLabel: 'Suche …',
                disabled: anyDbBusy && !detectBusy,
              })}
              ${buttonHtml('Datei wählen', 'folder-open', {
                action: 'browse-db',
                variant: 'secondary',
                busy: browseBusy,
                busyLabel: 'Dialog geöffnet …',
                disabled: anyDbBusy && !browseBusy,
              })}
            </div>
            ${errorBlock(dbError)}
            ${
              connected
                ? `<div class="settings-note">${icon('shield')}<span>Verbunden mit ${fmtNumber(db.trackCount)} Tracks${db.schemaVersion ? ` · Schema ${db.schemaVersion}` : ''}. Schreibende Funktionen verlangen ein geschlossenes Mixxx und legen automatisch ein Backup an.</span></div>`
                : dbNotice
                  ? `<div class="settings-note">${icon('info')}<span>${esc(dbNotice)}</span></div>`
                  : `<p class="field-hint">Gesucht wird standardmäßig in den Mixxx-Ordnern deines Benutzerprofils. Du kannst die Datei auch direkt auswählen oder den Pfad eingeben.</p>`
            }
          </div>
        </section>

        <section class="card">
          <div class="card-head">
            <div class="card-heading">
              <span class="card-icon">${icon('export')}</span>
              <div>
                <h3 class="card-title">Rekordbox-Export</h3>
                <p class="card-subtitle">Standardziel und Verhalten nach dem Export</p>
              </div>
            </div>
          </div>

          <div class="form-group">
            <label class="field-label" for="settings-export-path">Standard-Zieldatei</label>
            <div class="path-row">
              <input
                class="path-input"
                id="settings-export-path"
                data-field="export-path"
                type="text"
                value="${esc(state.exportForm.path)}"
                placeholder="Pfad zur XML-Datei"
                spellcheck="false"
              >
              ${buttonHtml('Speichern unter …', 'save', {
                action: 'choose-export-path',
                variant: 'secondary',
                busy: state.view.exportPathBusy,
                busyLabel: 'Dialog …',
              })}
            </div>
            <p class="field-hint">Der Pfad wird beim Export automatisch verwendet und bleibt für den nächsten Start gespeichert.</p>
          </div>

          <label class="switch-row" for="open-folder-toggle">
            <span class="switch-row-copy">
              <strong>Ordner nach Export öffnen</strong>
              <span>Nach erfolgreichem Schreiben wird der Zielordner im Dateimanager angezeigt.</span>
            </span>
            <span>
              <input
                class="switch-input"
                id="open-folder-toggle"
                type="checkbox"
                data-field="open-folder-toggle"
                ${state.settings.openFolderAfterExport ? 'checked' : ''}
              >
              <span class="switch" aria-hidden="true"></span>
            </span>
          </label>
        </section>

        <section class="card">
          <div class="card-head">
            <div class="card-heading">
              <span class="card-icon">${icon('sparkles')}</span>
              <div>
                <h3 class="card-title">Darstellung</h3>
                <p class="card-subtitle">Dunkles Karoo Night oder helles Umkhanya Limewash</p>
              </div>
            </div>
          </div>
          <div class="theme-grid" role="group" aria-label="Darstellung wählen">
            ${THEME_OPTIONS.map((option) => {
              const active = state.settings.theme === option.id;
              return `
                <button
                  type="button"
                  class="theme-option${active ? ' active' : ''}"
                  data-action="set-theme"
                  data-theme-choice="${esc(option.id)}"
                  aria-pressed="${active ? 'true' : 'false'}"
                >
                  <span class="theme-swatch theme-swatch-${esc(option.id)}" aria-hidden="true"></span>
                  <span class="theme-option-copy">
                    <strong>${esc(option.label)}</strong>
                    <small>${esc(option.hint)}</small>
                  </span>
                </button>
              `;
            }).join('')}
          </div>
          <p class="field-hint" style="margin-top:13px">Die Auswahl wird sofort übernommen und automatisch gespeichert.</p>
          <div class="form-group" style="margin-top:18px">
            <span class="field-label">Sprache</span>
            <div class="theme-grid" role="group" aria-label="Sprache wählen">
              ${LANGUAGE_OPTIONS.map((option) => {
                const active =
                  (state.settings.language || 'auto') === option.id;
                return `
                  <button
                    type="button"
                    class="theme-option${active ? ' active' : ''}"
                    data-action="set-language"
                    data-language-choice="${esc(option.id)}"
                    aria-pressed="${active ? 'true' : 'false'}"
                  >
                    <span class="theme-option-copy">
                      <strong>${esc(option.label)}</strong>
                    </span>
                  </button>
                `;
              }).join('')}
            </div>
            <p class="field-hint">Automatisch folgt der Browser- bzw. Systemsprache (Deutsch oder Englisch). Die Auswahl wird sofort übernommen.</p>
          </div>
        </section>

        <section class="card">
          <div class="card-head">
            <div class="card-heading">
              <span class="card-icon">${icon('settings')}</span>
              <div>
                <h3 class="card-title">Spezialfunktionen</h3>
                <p class="card-subtitle">Nur für private Bibliothekspflege – standardmäßig ausgeblendet</p>
              </div>
            </div>
            <span class="status-pill">${enabledFeatures.length ? `${enabledFeatures.length} aktiv` : 'Standard'}</span>
          </div>
          ${FEATURE_OPTIONS.map((option) => `
            <label class="switch-row" for="feature-${esc(option.id)}-toggle">
              <span class="switch-row-copy">
                <strong>${esc(option.label)}</strong>
                <span>${esc(option.description)}</span>
              </span>
              <span>
                <input
                  class="switch-input"
                  id="feature-${esc(option.id)}-toggle"
                  type="checkbox"
                  data-feature-toggle="${esc(option.id)}"
                  ${featureEnabled(option.id) ? 'checked' : ''}
                >
                <span class="switch" aria-hidden="true"></span>
              </span>
            </label>
          `).join('')}
          <p class="field-hint" style="margin-top:13px">
            Die Reiter „Bibliothek“ und „Genres“ erscheinen nur, wenn die jeweilige Funktion aktiviert ist.
            Für eine öffentliche Installation bleiben beide standardmäßig aus.
          </p>
        </section>

        <section class="card">
          <div class="card-head">
            <div class="card-heading">
              <span class="card-icon">${icon('info')}</span>
              <div>
                <h3 class="card-title">Über Toolbox4Mixxx</h3>
                <p class="card-subtitle">Ein lokales Community-Tool für Bibliothek, Live, Rekordbox und Sync</p>
              </div>
            </div>
            <div class="about-brand">
              <span class="brand-mark" aria-hidden="true">
                <svg viewBox="0 0 64 64" fill="none">
                  <path class="mark-field" d="M32 5 59 32 32 59 5 32Z"></path>
                  <path class="mark-core" d="M32 18 46 43H18Z"></path>
                </svg>
              </span>
              <div>
                <strong>Toolbox4Mixxx</strong>
                <span>Version ${esc(state.app ? state.app.version : '1.0.0')} · Schema ${esc(state.settings.version || '–')}</span>
              </div>
            </div>
          </div>

          <div class="about">
            <div class="about-copy">
              <p>
                Toolbox4Mixxx bündelt Bibliothekspflege, Rekordbox-Export und -Rückimport, Live-Vorschläge
                sowie den Sync über einen selbst gewählten Ordner. Es gibt keine Cloud-Anmeldung und
                keine Telemetrie. Die App selbst nutzt keine Cloud-API; nur der von dir gewählte
                Sync-Ordner kann von deinem Cloud- oder Dateisync übertragen werden.
              </p>
            </div>
          </div>

          <div class="legal-note">
            <strong>Vibecoding-Projekt:</strong> Dieser Code ist überwiegend KI-generiert und wird
            ohne Garantie oder Gewährleistung bereitgestellt. Nutzung auf eigenes Risiko; lege vor
            Änderungen an Mixxx- oder Rekordbox-Daten immer Backups an.
            Inoffizielles Community-Tool. Nicht mit Mixxx, AlphaTheta oder Rekordbox verbunden.
            Rekordbox ist ein Produkt von AlphaTheta Corporation. Toolbox4Mixxx steht unter der
            GPL-3.0-Lizenz.
          </div>

          <div class="about-meta">
            Einstellungen werden lokal gespeichert unter
            <code>${esc(state.app ? state.app.settingsFile : 'settings.json')}</code>
            (Schema v${esc(state.settings.version || '–')}).
            Keine Cloud-API, keine Telemetrie. Nur der von dir ausgewählte Sync-Ordner wird
            durch deinen Dateisync bereitgestellt.
          </div>
        </section>
      </div>
    `;
  }

  // Main render -----------------------------------------------------------

  function renderPage() {
    if (!state.settings) return;
    if (!routeEnabled(state.route)) {
      navigate('dashboard', { replace: true, persist: false });
      return;
    }
    const page = $('#page');
    if (!page) return;

    if (state.route === 'dashboard') {
      page.innerHTML = renderDashboard();
    } else if (state.route === 'insights') {
      page.innerHTML = renderInsights();
    } else if (state.route === 'live') {
      page.innerHTML = renderLive();
    } else if (state.route === 'export') {
      page.innerHTML = renderExport();
    } else if (state.route === 'library') {
      page.innerHTML = renderMaintenance();
    } else if (state.route === 'genres') {
      page.innerHTML = renderGenres();
    } else if (state.route === 'sync') {
      page.innerHTML = renderSync();
    } else if (state.route === 'settings') {
      page.innerHTML = renderSettings();
    }

    updateSidebar();
    syncSaveIndicator();
    renderSongLayer();
    applyI18n(page);
    window.requestAnimationFrame(focusPendingInsightSection);
  }

  function focusPendingInsightSection() {
    const id = state.pendingInsightSection;
    if (!id) return;
    const element = document.getElementById(id);
    if (!element) return;
    state.pendingInsightSection = null;
    if (element.tagName === 'DETAILS') element.open = true;
    element.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  // Initialization and events --------------------------------------------

  async function init() {
    bindEvents();
    state.token = readToken();
    if (!state.token) {
      showConnectionLost(
        'Bitte starte Toolbox4Mixxx über die Verknüpfung. Die lokale Sitzung konnte nicht gefunden werden.'
      );
      return;
    }

    try {
      const bootstrap = await api('/api/bootstrap');
      state.app = bootstrap.app;
      state.settings = bootstrap.settings;
      state.database = bootstrap.database;
      resetExportFormFromSettings();
      resetSyncFormFromSettings();
      applyConfiguredLanguage();
      state.importView.path = bootstrap.settings.rekordboxImportPath || '';
      state.view.dbDraft = bootstrap.database.path || bootstrap.settings.dbPath || '';
      if (!bootstrap.database.connected) {
        if (bootstrap.settings.dbPath) {
          state.view.dbError = bootstrap.database.error || '';
        } else {
          state.view.dbNotice = bootstrap.database.error || '';
        }
      }
      applyTheme(bootstrap.settings.theme);

      const hashRoute = parseHashRoute();
      const savedRoute = ROUTES.includes(bootstrap.settings.lastRoute)
        ? bootstrap.settings.lastRoute
        : 'dashboard';
      const initial = hashRoute || (routeEnabled(savedRoute) ? savedRoute : 'dashboard');
      navigate(initial, { replace: true, persist: false });
      window.setInterval(() => {
        api('/api/heartbeat', { method: 'POST' }).catch(() => {});
      }, 15000);
    } catch (error) {
      if (error.isConnectionError) return;
      showConnectionLost(error.message || 'Toolbox4Mixxx konnte nicht gestartet werden.');
    }
  }

  function handleNavClick(event) {
    if (event.target && event.target.id === 'song-layer') {
      closeSongList();
      return;
    }
    if (event.target && event.target.id === 'genre-rename-layer') {
      closeGenreRename();
      return;
    }

    const insightToggle = event.target.closest('[data-insight-toggle]');
    if (insightToggle) {
      event.preventDefault();
      if (state.route === 'insights') {
        state.insightNavOpen = !state.insightNavOpen;
        updateSidebar();
      } else {
        state.insightNavOpen = true;
        navigate('insights');
      }
      return;
    }

    const navTarget = event.target.closest('[data-nav]');
    if (navTarget) {
      event.preventDefault();
      const route = navTarget.dataset.nav;
      if (ROUTES.includes(route) && routeEnabled(route)) {
        if (navTarget.dataset.insightSection) {
          state.pendingInsightSection = navTarget.dataset.insightSection;
        }
        navigate(route);
      }
      return;
    }

    const actionTarget = event.target.closest('[data-action]');
    if (!actionTarget || actionTarget.disabled) return;
    const action = actionTarget.dataset.action;

    switch (action) {
      case 'refresh':
        void refreshCurrent();
        break;
      case 'detect-db':
        void detectDatabase();
        break;
      case 'browse-db':
        void browseDatabase();
        break;
      case 'choose-export-path':
        void chooseExportPath();
        break;
      case 'export':
        void runExport();
        break;
      case 'reveal-export':
        void revealExport();
        break;
      case 'reveal-path':
        void revealPath(actionTarget.dataset.path || '');
        break;
      case 'set-export-tab':
        setExportTab(actionTarget.dataset.tab || 'export');
        break;
      case 'choose-sync-folder':
        void chooseSyncFolder();
        break;
      case 'preview-sync-save':
        void previewSync('save');
        break;
      case 'preview-sync-restore':
        void previewSync('restore');
        break;
      case 'confirm-sync':
        void startSyncPending();
        break;
      case 'cancel-sync-preview':
        cancelSyncPreview();
        break;
      case 'choose-import-xml':
        void chooseImportXml();
        break;
      case 'open-songs':
        void openSongList(
          actionTarget.dataset.songScope || 'all',
          actionTarget.dataset.songScope === 'genre'
            ? (actionTarget.dataset.songGenre ?? '')
            : null
        );
        break;
      case 'close-songs':
        closeSongList();
        break;
      case 'choose-m3u-folder':
        void chooseM3uFolder();
        break;
      case 'm3u-start':
        openM3uConfirm();
        break;
      case 'm3u-confirm':
        void applyM3uSync();
        break;
      case 'm3u-cancel':
        cancelM3uConfirm();
        break;
      case 'startup-preview':
        void loadStartupPreview();
        break;
      case 'startup-run':
        void runStartup();
        break;
      case 'startup-cancel':
        cancelStartupPreview();
        break;
      case 'startup-dismiss-result':
        state.startupView.result = null;
        renderPage();
        break;
      case 'open-genre-rename':
        openGenreRename(actionTarget.dataset.genreName || '');
        break;
      case 'close-genre-rename':
        closeGenreRename();
        break;
      case 'open-genre-refresh':
        openGenreRefreshConfirm();
        break;
      case 'cancel-genre-refresh':
        closeGenreRefreshConfirm();
        break;
      case 'confirm-genre-refresh':
        void confirmGenreRefresh();
        break;
      case 'preview-import':
        void previewImport(state.importView.path);
        break;
      case 'apply-import':
        void applyRekordboxImport();
        break;
      case 'reveal-import-folder':
        void revealPath(state.importView.path);
        break;
      case 'apply-maintenance':
        if (actionTarget.dataset.maintenanceAction) {
          void applyMaintenanceAction(actionTarget.dataset.maintenanceAction);
        }
        break;
      case 'preview-genre-apply':
        void previewGenreApply();
        break;
      case 'confirm-genre-apply':
        void confirmGenreApply();
        break;
      case 'cancel-genre-apply':
        cancelGenreApply();
        break;
      case 'set-theme':
        void chooseTheme(actionTarget.dataset.themeChoice || 'dark');
        break;
      case 'set-language':
        void chooseLanguage(actionTarget.dataset.languageChoice || 'auto');
        break;
      default:
        break;
    }
  }

  function handleInput(event) {
    const target = event.target;
    if (!target || !target.dataset) return;
    const field = target.dataset.field;

    if (field === 'export-path') {
      state.exportForm.path = target.value;
    } else if (field === 'db-path') {
      state.view.dbDraft = target.value;
    } else if (field === 'sync-folder') {
      state.syncForm.folder = target.value;
    } else if (field === 'import-path') {
      state.importView.path = target.value;
      if (state.importView.preview || state.importView.applied) {
        state.importView.preview = null;
        state.importView.applied = null;
        state.importView.error = null;
      }
    } else if (field === 'song-search') {
      state.songView.query = target.value;
      updateSongResults();
    }
  }

  function handleChange(event) {
    const target = event.target;
    if (!target || !target.dataset) return;
    const field = target.dataset.field;

    if (target.dataset.featureToggle) {
      void updateFeature(target.dataset.featureToggle, target.checked);
    } else if (target.dataset.genreMain) {
      updateGenreMain(target.dataset.genreMain, target.checked);
    } else if (target.dataset.genreParentFor) {
      updateGenreParent(target.dataset.genreParentFor, target.value);
    } else if (target.dataset.syncComponent) {
      void updateSyncComponent(target.dataset.syncComponent, target.checked);
    } else if (target.dataset.startupTask) {
      void updateStartupTask(target.dataset.startupTask, target.checked);
    } else if (field === 'export-path') {
      void persistExportPath(target.value);
    } else if (field === 'sync-folder') {
      void persistSyncFolder(target.value);
    } else if (field === 'm3u-folder') {
      void persistM3uFolder(target.value);
    } else if (field === 'import-path') {
      state.importView.path = target.value;
      state.importView.preview = null;
      state.importView.applied = null;
      state.importView.error = null;
      renderPage();
    } else if (target.dataset.option) {
      void updateExportOption(target.dataset.option, target.checked);
    } else if (field === 'open-folder-toggle') {
      void updateOpenFolder(target.checked);
    }
  }

  function handleSubmit(event) {
    const renameForm = event.target.closest('form[data-form="genre-rename"]');
    if (renameForm) {
      event.preventDefault();
      void submitGenreRename(renameForm);
      return;
    }
    const form = event.target.closest('form[data-form="db"]');
    if (!form) return;
    event.preventDefault();
    const input = form.querySelector('[data-field="db-path"]');
    void connectDatabase(input ? input.value : state.view.dbDraft);
  }

  function handleKeydown(event) {
    if (event.key === 'Escape' && state.songView.open) {
      event.preventDefault();
      closeSongList();
      return;
    }
    if (event.key === 'Escape' && state.genreView.rename) {
      event.preventDefault();
      closeGenreRename();
      return;
    }
    const target = event.target;
    if (!target || !target.dataset) return;
    if (
      event.key === 'Enter' &&
      (target.dataset.field === 'export-path' ||
        target.dataset.field === 'sync-folder' ||
        target.dataset.field === 'm3u-folder')
    ) {
      event.preventDefault();
      target.blur();
    } else if (event.key === 'Enter' && target.dataset.field === 'import-path') {
      event.preventDefault();
      void previewImport(target.value);
    }
  }

  function bindEvents() {
    document.addEventListener('click', handleNavClick);
    document.addEventListener('input', handleInput);
    document.addEventListener('change', handleChange);
    document.addEventListener('submit', handleSubmit);
    document.addEventListener('keydown', handleKeydown);

    const retry = $('#retry-boot');
    if (retry) retry.addEventListener('click', () => window.location.reload());

    window.addEventListener('popstate', () => {
      const route = parseHashRoute();
      if (route && route !== state.route) navigate(route, { persist: true });
    });
    window.addEventListener('hashchange', () => {
      const route = parseHashRoute();
      if (route && route !== state.route) navigate(route, { persist: true });
    });

    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        if (livePollTimer) {
          window.clearTimeout(livePollTimer);
          livePollTimer = null;
        }
        stopDashboardPolling();
      } else if (state.route === 'live' && state.database && state.database.connected) {
        startLivePolling();
      } else if (state.route === 'dashboard') {
        scheduleDashboardPoll();
      }
    });
  }

  void init();
})();
