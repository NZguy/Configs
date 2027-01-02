// Builds view for docs/index.html#builds: one row per feature, on this PC, on GitHub or on main. Talks to the routes in tools/review/api.py.
// Every value from the server or a branch is shown with textContent, never as HTML.
(function () {
  'use strict';

  const API = '/api/review/';
  const LIST_REFRESH_MS = 30000;
  const VISIBLE_REFRESH_MS = 5000;
  const STATUS = {
    new: ['New', 'warn'], updated: ['Updated', 'warn'], gone: ['Gone', 'bad'], invalid: ['Invalid', 'bad'],
    'not-built': ['Not built', ''], built: ['Built', ''], 'build-failed': ['Build failed', 'bad'],
    'tests-failed': ['Tests failed', 'bad'], 'tests-passed': ['Tests passed', 'ok'], playtested: ['Playtested', 'ok'],
    approved: ['Approved locally', 'ok'], interrupted: ['Interrupted', 'warn'], merged: ['Done', 'ok'],
  };
  const LABELS = {
    designing: 'Designing', 'awaiting-approval': 'Awaiting approval', approved: 'Approved', building: 'Building',
    'ready-for-review': 'Ready for review', done: 'Done', parked: 'Parked', dropped: 'Dropped',
  };
  const MARKS = { 'needs-you': ['● Session needs you', 'warn'], finished: ['● Session finished', 'ok'], working: ['● Session working', 'loc'] };
  const GATES = ['Ready', 'Built', 'Proven', 'Reviewed', 'Documented', 'Accepted'];
  const PAGES = { 'acceptance.html': 'Acceptance', 'design.html': 'Design', 'brief.md': 'Brief', 'playtest-notes.md': 'Playtest notes' };
  const SEEN_KEY = 'remoteBuildsSeen';
  const FINISHED_LATELY = 3;  // how many the list shows above the folded Done

  const root = document.getElementById('view-builds');
  let token = null;
  let branches = [];
  let rows = [];
  let projects = [];    // every listed project, removed ones too. The first is the one the server was started for
  let unlisted = [];    // folders that reported and are not listed, as {folder, lastReport}
  let plan = null;      // the roadmap answer, for Home, Board and a feature with no row
  const jobs = {};      // each project's job, by its key: one runs at a time in each
  const timers = {};
  let selected = null;  // a row's id, with its project's key in front: "key/id"
  let detail = null;    // its review branch, unless the row is in progress
  let local = null;     // its work on this PC, if any
  let remote = null;    // its unpublished branch on GitHub, if any
  let merged = null;    // what main holds for it, once merged
  let history = null;   // its updates from the work database, or null to show what the status file says
  let loads = 0;        // counts list requests, so a slow old answer never replaces a newer one
  let loading = false;
  let loadError = null; // shown above the list until a refresh works
  let drawn = {};       // what each part of the page last showed, so a refresh redraws only what changed
  let message = null;
  let job = null;       // the selected row's project's job
  let started = false;
  let showing = false;
  let liveView = false;  // Home, Board or Projects is in front
  let fetchInfo = { lastChecked: null, fetchError: null, godotFound: true };
  // Typed text and ticked tests survive the list refresh, which redraws the page.
  const drafts = { notes: {}, commit: {}, picked: {}, filter: {}, pickerOpen: {}, open: {} };
  // Test groups in the Run named tests picker, in order. A test sits in the first group it fits.
  const TEST_GROUPS = [
    { id: 'quick', label: 'Quick suite', fits: t => t.suites.includes('quick') },
    { id: 'full', label: 'Full suite', fits: t => t.suites.includes('full') },
    { id: 'legacy', label: 'Legacy engine tests', fits: t => t.suites.includes('legacy') },
    { id: 'manual', label: 'Manual only: each runs until you close the game, so none is in Select all', manual: true, fits: t => t.suites.includes('manual-only') },
    { id: 'other', label: 'Other', fits: () => true },
  ];

  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === 'class') node.className = v;
      else if (k === 'text') node.textContent = v;
      else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
      else if (v === true) node.setAttribute(k, '');
      else if (v !== false && v != null) node.setAttribute(k, v);
    }
    for (const c of children) if (c != null) node.append(c);
    return node;
  }

  function chip(text, tone) { return el('span', { class: 'rb-chip ' + (tone || ''), text }); }

  // A project's label, in its own colour on every page: by its place in the list, where removed ones keep theirs.
  // list: the projects of the answer being drawn, when that is not the one builds.js holds.
  const COLOURS = 6;  // .rb-p0 and on in builds.css
  function projectChip(key, name, list) {
    const at = (list || projects).findIndex(p => p.key === key);
    return name ? chip(name, 'rb-project' + (at < 0 ? '' : ' rb-p' + at % COLOURS)) : null;
  }

  // A redraw between the press and the release of a button would swallow the click, so it waits for the release.
  let pointerHeld = false;
  const held = new Map();  // part of a page -> how to draw it, the newest one wins
  function whenFree(part, draw) {
    if (!pointerHeld) { held.delete(part); draw(); } else held.set(part, draw);
  }
  function released() {
    if (!pointerHeld) return;
    pointerHeld = false;
    setTimeout(() => {  // after the click
      if (pointerHeld) return;
      const all = [...held.values()];
      held.clear();
      for (const draw of all) draw();
    }, 0);
  }
  document.addEventListener('pointerdown', e => { if (e.button === 0) pointerHeld = true; }, true);
  for (const name of ['pointerup', 'pointercancel', 'dragend']) document.addEventListener(name, released, true);
  document.addEventListener('pointermove', e => { if (!e.buttons) released(); }, true);
  window.addEventListener('blur', released);

  function statusChip(status) {
    const [label, tone] = STATUS[status] || [status, ''];
    return chip(label, tone);
  }

  function hostChip(host) {
    if (host === true) return chip('Host passed', 'ok');
    if (host === false) return chip('Host failed', 'bad');
    return chip('No host results', '');
  }

  function when(seconds) {
    if (!seconds) return 'never';
    return new Date(seconds * 1000).toLocaleString();
  }

  function ago(seconds) {
    const s = Math.max(0, Date.now() / 1000 - seconds);
    const [n, unit] = s < 60 ? [0, ''] : s < 3600 ? [s / 60, 'minute'] : s < 86400 ? [s / 3600, 'hour'] : [s / 86400, 'day'];
    return unit ? `${Math.floor(n)} ${unit}${Math.floor(n) === 1 ? '' : 's'} ago` : 'just now';
  }

  function agoText(seconds) { return el('span', { 'data-at': seconds, title: when(seconds), text: ago(seconds) }); }

  // Projects. Everything about a row goes to its own project, and the same name in two projects stays two features.

  function firstKey() { return projects.length ? projects[0].key : null; }

  function keyOf(row) { return row.key || firstKey(); }

  function selectedKey() { return planned(selected) ? planned(selected)[0] : keyOf(rowOf(selected)); }

  // A feature with no row is selected as "plan:key/slug", and its address holds the same two.
  function planned(id) { return id && id.startsWith('plan:') ? id.slice('plan:'.length).split('/') : null; }

  function projectOf(key) { return projects.find(p => p.key === key); }

  function several() { return projects.filter(p => !p.hidden).length > 1; }

  // What goes on a route or in front of a file's address for a project other than the first.
  function ofProject(route, key) {
    return key && key !== firstKey() ? `${route}${route.includes('?') ? '&' : '?'}project=${encodeURIComponent(key)}` : route;
  }

  function filesAt(key) { return key && key !== firstKey() ? '/projects/' + encodeURIComponent(key) : ''; }

  // Whether the project selector shows a project, and what it has switched off.
  function shows(key) { return !window.ProjectFilter || window.ProjectFilter.shows(key); }

  function filtered() { return window.ProjectFilter ? window.ProjectFilter.state() : ''; }

  // The name on a row's chip: another project's work, else the project's, once there is more than one.
  function rowProject(row) {
    const p = several() && projectOf(keyOf(row));
    return row.project || (p ? p.name : null);
  }

  // Whether the selected project's settings name this command. Without it there is no button.
  function can(name) {
    const p = projectOf(selectedKey());
    return !p || p.commands.includes(name);
  }

  function draftKey(slug) { return `${selectedKey() || ''}/${slug}`; }

  // route is under /api/review/, or a whole path.
  async function api(method, route, body, signal) {
    if (method === 'POST' && !token) await loadToken();
    const res = await fetch(route.startsWith('/') ? route : API + route, {
      method,
      signal,
      headers: method === 'POST' ? { 'Content-Type': 'application/json', 'X-Review-Token': token } : {},
      body: method === 'POST' ? JSON.stringify(body || {}) : undefined,
    });
    let data = {};
    try { data = await res.json(); } catch (e) { data = { error: 'HTTP ' + res.status }; }
    return { ok: res.ok, status: res.status, data };
  }

  async function workApi(route) {
    try {
      const res = await fetch('/api/v1/' + route);
      return { ok: res.ok, data: await res.json() };
    } catch (e) { return null; }  // the status file's history is shown instead
  }

  async function loadToken() {
    const r = await api('GET', 'token');
    if (r.ok) token = r.data.token;
  }

  // Alerts: badges, a count in the tab title, and a browser notification for new or updated branches and sessions that need you.

  function seen() {
    try { return JSON.parse(localStorage.getItem(SEEN_KEY) || '{}'); } catch (e) { return {}; }
  }

  function markSeen(slug, sha) {
    const s = seen();
    s[slug] = sha;
    try { localStorage.setItem(SEEN_KEY, JSON.stringify(s)); } catch (e) { /* private mode */ }
  }

  function seenKey(row) { return `${keyOf(row)}/${row.slug}`; }

  // The first project's were stored by name alone before there were several.
  function wasSeen(s, row, sha) { return s[seenKey(row)] === sha || (keyOf(row) === firstKey() && s[row.slug] === sha); }

  function unseen() {
    const s = seen();
    // Published or not, each with the commit that waits. Not one the agent is working on again.
    return rows.filter(r => r.group === 'ready' && r.waiting && !wasSeen(s, r, r.waiting));
  }

  let notified = {};
  let notifiedSessions = {};
  function setBadge(id, text) {
    const badge = document.getElementById(id);
    if (badge) { badge.hidden = !text; badge.textContent = text; }
  }

  function updateAlerts() {
    const fresh = unseen();
    const { needs, unreadable } = window.Sessions ? window.Sessions.alerts() : { needs: [], unreadable: false };
    // The same number as the "Needs you" heading of the list. "?" while the sessions can't be read, so an empty badge
    // isn't taken to mean that nobody needs you.
    const waits = needsList();
    const count = waits.rows.length + waits.sessions.length;
    const total = unreadable ? (count || '') + '?' : String(count || '');
    setBadge('home-badge', String(count || ''));
    if (window.ProjectFilter) window.ProjectFilter.draw();
    setBadge('sessions-badge', unreadable ? '?' : String(needs.length || ''));
    const base = document.title.replace(/^\((?:\d+\??|\?)\) /, '');
    document.title = total ? `(${total}) ${base}` : base;
    if ('Notification' in window && Notification.permission === 'granted') {
      for (const s of needs) {
        if (notifiedSessions[s.id] === s.since) continue;
        notifiedSessions[s.id] = s.since;
        const n = new Notification('Needs you: ' + s.name, { body: [s.waitingFor, s.feature && s.feature.title].filter(Boolean).join('. '), tag: 'session-' + s.id });
        n.onclick = () => { window.focus(); location.hash = '#sessions'; };
      }
      for (const r of fresh) {
        if (notified[seenKey(r)] === r.waiting) continue;
        notified[seenKey(r)] = r.waiting;
        const b = isPublished(r) ? r.review : null;
        const n = new Notification('Build ready: ' + r.title, { body: [rowProject(r), b ? (STATUS[b.status] || [b.status])[0] + ' on review/' + r.slug : 'On this PC, not published'].filter(Boolean).join('. '), tag: 'review-' + seenKey(r) });
        n.onclick = () => { window.focus(); location.hash = '#builds'; select(r.id); };
      }
    }
  }

  // Data

  async function loadBuilds(force) {
    if (loading && !force) return;
    loading = true;
    const mine = ++loads;
    try {
      const [r, roads] = await Promise.all([api('GET', 'builds'), api('GET', 'roadmap')]);
      if (mine !== loads) return;
      if (roads.ok) plan = roads.data;  // else the last good one stays
      if (!r.ok) { loadError = r.data.error || 'Could not load builds'; redrawChanged(); return; }
      loadError = null;
      const was = rows.find(x => x.id === selected);
      projects = r.data.projects || [];
      unlisted = r.data.unlisted || [];
      branches = r.data.branches;
      rows = r.data.rows.map(row => ({ ...row, id: `${row.key || ''}/${row.id}` }));
      followSelected(was);
      // A feature opened from the roadmap has a row once its work starts.
      const named = planned(selected), started = named && rowFor(...named);
      if (started) select(started.id);
      fetchInfo = r.data;
      for (const p of projects) if (p.job) watchIfIdle(p.key);
      if (r.data.job) watchIfIdle(firstKey());
      updateAlerts();
      for (const page of [window.Projects, window.Home, window.Board]) if (page) page.changed();
      if (wanted) { const [slug, key] = wanted; wanted = null; if (selectSlug(slug, key)) return; }
      if (selected && !planned(selected) && !rows.some(x => x.id === selected)) { selected = null; detail = null; local = null; remote = null; merged = null; }
      await loadSelected(force);
    } catch (e) {
      if (mine === loads) { loadError = 'The docs server is not answering. Trying again every few seconds.'; redrawChanged(); }
    } finally {
      if (mine === loads) loading = false;
    }
  }

  function rowOf(id) { return rows.find(x => x.id === id) || {}; }

  function rowFor(key, slug) { return rows.find(x => keyOf(x) === key && slugOf(x) === slug); }

  // A review branch that waits for the user: there, and not merged.
  function isPublished(row) { return !!(row.review && row.review.sha && row.review.status !== 'merged'); }

  function slugOf(row) { return (row.review || row.local || row.remote || row.main || row).slug; }

  function markOf(row) { return window.Sessions && window.Sessions.markFor(slugOf(row), keyOf(row)); }

  let wanted = null;  // a feature to select once the rows are here
  function selectSlug(slug, key) {
    // With a project given, another one's feature of the same name is never taken instead.
    const row = rows.find(x => x.id === slug) || rows.find(x => slugOf(x) === slug && keyOf(x) === (key || firstKey())) || (key ? null : rows.find(x => slugOf(x) === slug));
    if (row) select(row.id);
    return !!row;
  }

  // Someone else's branch with the same name moves local work to its own row, "local:<slug>", and back when that branch goes.
  function followSelected(was) {
    if (!was || !was.local || !['in-progress', 'ready'].includes(was.group)) return;
    const at = was.id.indexOf('/') + 1, id = was.id.slice(at);
    const other = was.id.slice(0, at) + (id.startsWith('local:') ? id.slice('local:'.length) : 'local:' + id);
    const row = rows.find(x => x.id === was.id);
    if ((!row || !row.local) && rows.some(x => x.id === other && x.local)) selected = other;
  }

  async function loadSelected(force) {
    const id = selected;
    const row = rows.find(x => x.id === id);
    let review = null, work = null, onGitHub = null, onMain = null, told = null;
    if (row) {
      const key = keyOf(row);
      const project = fetchInfo.work && (key || fetchInfo.work.project);
      const slug = (row.review || row.local || row.remote || row.main || row).slug;
      const [a, b, c, g, h] = await Promise.all([
        !row.review ? null : api('GET', ofProject('branches/' + encodeURIComponent(row.review.slug), key)),
        row.local ? api('GET', ofProject('local/' + encodeURIComponent(row.local.slug), key)) : null,
        row.main ? api('GET', ofProject('merged/' + encodeURIComponent(row.main.slug), key)) : null,
        row.remote ? api('GET', ofProject('remote/' + encodeURIComponent(row.remote.slug), key)) : null,
        project ? workApi(`projects/${encodeURIComponent(project)}/features/${encodeURIComponent(slug)}`) : null]);
      if (selected !== id) return;  // another row was picked meanwhile
      // After a failed request, keep what the panel shows, with anything typed in it.
      const failed = [a, b, c, g].find(x => x && !x.ok && x.status !== 404);
      if (failed) { loadError = failed.data.error || 'Could not load this build'; redrawChanged(); return; }
      review = a && a.ok ? a.data : null;
      work = b && b.ok ? b.data : null;
      onMain = c && c.ok ? c.data : null;
      onGitHub = g && g.ok ? g.data : null;
      told = h && h.ok && h.data.updates.length ? h.data : null;
    }
    detail = review;
    local = work;
    remote = onGitHub;
    merged = onMain;
    history = told;
    if (force) render(); else redrawChanged();
  }

  function select(id) {
    selected = id;
    if (location.hash.startsWith('#builds/') && !planned(id)) history.replaceState(null, '', '#builds');
    message = null;
    detail = null;
    local = null;
    remote = null;
    merged = null;
    history = null;
    const row = rowOf(id);
    job = jobs[selectedKey()] || null;
    if (row.waiting) markSeen(seenKey(row), row.waiting);
    else if (row.review && row.review.sha) markSeen(seenKey(row), row.review.sha);
    updateAlerts();
    if (root.firstChild) redrawChanged();  // never the last feature's panel under this one
    loadSelected(true);
    if (window.matchMedia('(max-width: 760px)').matches) window.scrollTo(0, 0);
  }

  // A panel's buttons act on what they were drawn for, whatever is selected by the time of the click or a second question.
  function actor(key = selectedKey()) {
    const id = selected;
    return (route, body, confirmText, sent) => act(route === 'refresh' ? null : key, id, route, body, confirmText, sent);
  }

  // sent: called as soon as the server has taken it, before the list is read again.
  async function act(key, id, route, body, confirmText, sent) {
    if (confirmText && !window.confirm(confirmText)) return null;
    message = null;
    let r = await api('POST', ofProject(route, key), body);
    if (r.status === 403) {  // the server was restarted, so it has a new token
      await loadToken();
      r = await api('POST', ofProject(route, key), body);
    }
    if (r.ok && sent) sent(r.data);
    if (!r.ok) {
      if (selected === id) message = { error: true, text: r.data.error || ('HTTP ' + r.status), data: r.data };
      if (r.data.error === 'busy') watchJob(key);
    }
    if (r.ok && r.data && r.data.state === 'running') { job = jobs[key] = r.data; watchJob(key); }
    await loadBuilds(true);
    return r;
  }

  function watchIfIdle(key) {
    if (!(jobs[key] && jobs[key].state === 'running')) watchJob(key);
  }

  function watchJob(key) {
    clearTimeout(timers[key]);
    const tick = async () => {
      const r = await api('GET', ofProject('job', key));
      jobs[key] = r.ok ? r.data.job : null;
      if (key === selectedKey()) { job = jobs[key]; renderJob(); }
      if (jobs[key] && jobs[key].state === 'running') timers[key] = setTimeout(tick, 1000);
      else loadBuilds(true);
    };
    tick();
  }

  // Rendering

  // What each part shows. A part is redrawn only when this changes, so a refresh doesn't disturb typing or scrolling.
  function state() {
    const { job: _, branches: __, rows: ___, projects: ____, unlisted: _____, ...bar } = fetchInfo;
    const told = projects.map(p => [p.key, p.name, p.hidden, p.state, p.errors, shows(p.key)]);
    return {
      bar: JSON.stringify([bar, told, loadError, (jobs[firstKey()] || {}).state]),
      list: JSON.stringify([rows, selected, rows.map(markOf), waitingSessions().map(x => [x.id, x.since]), filtered()]),
      detail: JSON.stringify([selected, planned(selected) && [!!plan, onRoadmap(...planned(selected))], { ...detail, lastLog: null, lastJob: null }, !!(job && job.state === 'running'), rowOf(selected).shown, !!rowOf(selected).looksGood, remote, rowOf(selected).group === 'ready' && detail ? null : local && { ...local, ready: local.ready && { ...local.ready, lastLog: null, lastJob: null } }, merged && { ...merged, lastLog: null, lastJob: null }, local && local.pages]),
      log: JSON.stringify([detail, local && local.ready, merged].map(d => d && [d.lastLog, d.lastJob])),
      local: JSON.stringify(local),
      history: JSON.stringify(history && history.updates),
    };
  }

  function keepFocus(draw) {
    // Redrawing replaces elements, so put the cursor back in the field being typed in.
    const active = document.activeElement;
    const focusId = active && root.contains(active) && active.id;
    const caret = focusId && typeof active.selectionStart === 'number' ? [active.selectionStart, active.selectionEnd] : null;
    draw();
    const again = focusId && document.getElementById(focusId);
    if (again && again !== document.activeElement) { again.focus({ preventScroll: true }); if (caret && again.setSelectionRange) again.setSelectionRange(caret[0], caret[1]); }
  }

  function render() { whenFree('builds-all', renderNow); }

  function renderNow() {
    job = jobs[selectedKey()] || null;
    keepFocus(() => {
      root.textContent = '';
      if (fetchInfo.cloneReady === false && !rows.length) root.append(renderSetup());
      else root.append(renderBar(), renderList(), renderDetail());
      renderJob();
    });
    root.classList.toggle('has-selection', !!selected);
    drawn = state();
  }

  function redrawChanged() { whenFree('builds', redrawNow); }

  function redrawNow() {
    job = jobs[selectedKey()] || null;
    const now = state();
    const bar = root.querySelector('.rb-bar'), list = root.querySelector('.rb-list'), box = root.querySelector('.rb-detail');
    if ((fetchInfo.cloneReady === false && !rows.length) || !bar || !list || !box) { if (now.bar !== drawn.bar || !root.firstChild) renderNow(); return; }
    keepFocus(() => {
      if (now.bar !== drawn.bar) bar.replaceWith(renderBar());
      if (now.list !== drawn.list) list.replaceWith(renderList());
      if (now.detail !== drawn.detail) { box.replaceWith(renderDetail()); renderJob(); }
      else if (now.log !== drawn.log) renderJob();
      const here = document.getElementById('rb-local');
      const told = document.getElementById('rb-timeline');
      if (now.detail === drawn.detail && now.history !== drawn.history && told) told.replaceWith(timeline(rowOf(selected).shown));
      if (now.detail === drawn.detail && now.local !== drawn.local && here) here.replaceWith(renderOnThisPc());
    });
    root.classList.toggle('has-selection', !!selected);
    for (const node of root.querySelectorAll('[data-at]')) node.textContent = ago(Number(node.dataset.at));
    drawn = now;
  }

  // First run: the dashboard needs its own clone, beside the main one, before it can fetch review branches.
  function renderSetup() {
    const running = job && job.state === 'running';
    const box = el('div', { class: 'rb-detail rb-setup', style: 'grid-column: 1 / -1' });
    if (message) box.append(renderMessage());
    box.append(el('div', { class: 'rb-section' },
      el('h3', { text: 'Set up the review clone' }),
      el('p', { text: 'Builds works in its own clone of the repo, so pulling, building and switching review branches never changes this folder or disturbs a session working in it.' }),
      el('p', {}, 'It will clone ', el('code', { text: fetchInfo.remoteUrl || '(no remote URL found: set remoteUrl in tools/review.config.json)' }),
        ' into ', el('code', { text: fetchInfo.cloneDir || '' }), '. Branch folders and the dashboard\'s state go beside it in ', el('code', { text: fetchInfo.reviewHome || '' }), '.'),
      el('div', { class: 'rb-actions' }, setupButton())),
      el('div', { class: 'rb-section' }, el('h3', { text: 'Job log' }), el('div', { id: 'rb-job' })));
    return box;
  }

  // The first project's, whichever project's feature is open.
  function setupButton() {
    const go = actor(firstKey());
    const running = (jobs[firstKey()] || {}).state === 'running';
    return el('button', { type: 'button', class: 'primary', id: 'rb-setup', text: 'Set up review clone', disabled: running || !fetchInfo.remoteUrl, onclick: () => go('setup') });
  }

  function renderBar() {
    const go = actor();
    const bar = el('div', { class: 'rb-bar' },
      el('button', { type: 'button', text: 'Refresh', onclick: () => go('refresh') }),
      el('span', { class: 'muted', text: 'Last checked ' + when(fetchInfo.lastChecked) }));
    // Another project's rows fill the page, so the first one's set-up is offered here.
    if (fetchInfo.cloneReady === false && rows.length) {
      const p = projects[0], state = (jobs[firstKey()] || {}).state;
      bar.append(el('div', { class: 'rb-message' }, el('p', { text: `${p ? p.name : 'This project'} has no review clone yet, so its review branches aren't here. `
        + (state === 'running' ? 'Setting it up...' : state === 'failed' ? 'Setting it up failed.' : `It goes in ${fetchInfo.cloneDir || 'its review folder'}.`) }), setupButton()));
    }
    if ('Notification' in window && Notification.permission === 'default') {
      bar.append(el('button', { type: 'button', text: 'Turn on alerts', onclick: () => Notification.requestPermission().then(render) }));
    }
    if (fetchInfo.fetchError) bar.append(el('div', { class: 'rb-message error', text: 'Could not reach the remote: ' + fetchInfo.fetchError }));
    // Only a project that uses Godot misses it.
    const godot = projects.length ? projects[0].errors.some(e => e.startsWith('Godot was not found')) : !fetchInfo.godotFound;
    if (godot) bar.append(el('div', { class: 'rb-message error', text: 'Godot was not found. Set GODOT_BIN, or GODOT_BIN in .runsettings.' }));
    if (fetchInfo.fetchNote) bar.append(el('div', { class: 'rb-message', text: fetchInfo.fetchNote }));
    if (loadError) bar.append(el('div', { class: 'rb-message error', text: loadError }));
    const work = fetchInfo.work || {};
    if (work.error) bar.append(el('div', { class: 'rb-message error', text: `${work.error} Notes and blocks are not shown, and new reports wait. How to put a backup back is in docs/dashboard.md of the Configs repo.` }));
    if (work.refused) bar.append(el('div', { class: 'rb-message error', text: `${count(work.refused, 'report was', 'reports were')} refused. Each file in ${work.refusedFolder} says why.` }));
    for (const e of fetchInfo.localErrors || []) bar.append(el('div', { class: 'rb-message error', text: e.message || `Could not read local work in ${e.folder}: ${e.error}` }));
    for (const p of projects.filter(x => !x.hidden && shows(x.key))) {
      if (p.state === 'reading') bar.append(el('span', { class: 'muted', text: `Reading ${p.name}...` }));
      // The first project's other problems are said above already.
      const errors = p.key !== firstKey() || p.state === 'problem' ? p.errors : p.errors.filter(e => /mainBranch|projectKey/.test(e));
      if (errors.length) bar.append(el('div', { class: 'rb-message error', text: `${p.name}: ${errors.join(' ')}` }));
    }
    return bar;
  }

  function publisherChip(p) {
    if (!p) return chip('Publisher not given', '');
    return chip((p.kind === 'local' ? 'Local: ' : 'Remote: ') + p.session, p.kind === 'local' ? 'loc' : '');
  }

  // The feature's one status, as chips: its stage, then what else needs saying about it.
  function stageText(s) {
    let text = s.label;
    if (s.stage === 'building' && s.gatesPassed != null) text += `, gate ${Math.min(s.gatesPassed + 1, GATES.length)} of ${GATES.length}`;
    return text + (s.guess ? ' (guess)' : '');
  }

  function stageChips(s) {
    const tone = { done: 'ok', planned: '', parked: '', dropped: '' }[s.stage];
    return [chip(stageText(s), tone == null ? 'warn' : tone),
      s.fromGit ? el('span', { class: 'rb-chip', title: 'Its status says Approved, but code has changed since.', text: 'From Git' }) : null,
      s.blocked ? chip('Blocked: ' + s.blocked, 'bad') : null,
      s.reason ? chip(s.reason, '') : null,
      s.stale ? el('span', { class: 'rb-chip warn', title: 'Work has gone on since the agent last set its status.', text: 'Status may be out of date' }) : null];
  }

  function localChip(w) { return chip(w.session ? 'Local: ' + w.session : 'Local', 'loc'); }

  function remoteChip(w) { return chip(w.session ? 'Remote: ' + w.session : 'Remote', ''); }

  function count(n, one, many) { return `${n} ${n === 1 ? one : many}`; }

  // The six delivery gates: passed, the one being worked on, and the rest.
  function gateBar(p) {
    if (!p || p.gatesPassed == null || !['building', 'ready-for-review'].includes(p.stage)) return null;
    return el('ol', { class: 'rb-gates', 'aria-label': `${p.gatesPassed} of ${GATES.length} delivery gates passed` }, ...GATES.map((name, i) =>
      el('li', { class: i < p.gatesPassed ? 'done' : i === p.gatesPassed ? 'now' : '', title: i < p.gatesPassed ? 'Passed' : i === p.gatesPassed ? 'Next' : 'Later', text: name })));
  }

  // What happened, newest first: stage changes, notes and pictures. Without the database, the status file's stages.
  const NEWEST = 12;
  function timeline(s) {
    const updates = history ? history.updates : ((s && s.history) || []).map(e => ({ stage: e.stage, blocked_reason: e.blocked, session: e.session, created_at: e.at, pictures: [] })).reverse();
    if (!updates.length) return el('div', { id: 'rb-timeline', hidden: true });  // filled when a report arrives
    const box = el('details', { id: 'rb-timeline', class: 'rb-section', open: drafts.open.timeline !== false, ontoggle: e => { drafts.open.timeline = e.target.open; } },
      el('summary', { text: `Timeline (${updates.length})` }), el('ul', { class: 'rb-timeline' }, ...updates.slice(0, NEWEST).map(updateItem)));
    if (updates.length > NEWEST) {
      box.append(el('details', { open: !!drafts.open.earlier, ontoggle: e => { drafts.open.earlier = e.target.open; } },
        el('summary', { text: `${updates.length - NEWEST} earlier` }), el('ul', { class: 'rb-timeline' }, ...updates.slice(NEWEST).map(updateItem))));
    }
    return box;
  }

  function updateItem(u) {
    let what = null;
    if (u.stage) {
      what = u.stage === 'building' && u.gates_passed != null ? `Building, gate ${Math.min(u.gates_passed + 1, GATES.length)} of ${GATES.length}` : LABELS[u.stage] || u.stage;
    }
    const from = [when(Date.parse(u.created_at) / 1000), u.session, u.commit_id && 'commit ' + u.commit_id.slice(0, 8)].filter(Boolean).join(', ');
    return el('li', {}, what ? el('strong', { text: what }) : null, what ? ' ' : null,
      u.blocked_reason ? el('p', { class: 'rb-blocked', text: 'Blocked: ' + u.blocked_reason }) : null,
      u.reason ? el('p', { text: 'Why: ' + u.reason }) : null,
      u.next_step ? el('p', { text: 'Next: ' + u.next_step }) : null,
      u.message ? el('p', { class: 'rb-note', text: u.message }) : null,
      ...u.pictures.map(p => {
        const src = '/api/v1/pictures/' + encodeURIComponent(p.file);
        return el('figure', {}, el('a', { href: src, target: '_blank', rel: 'noopener' }, el('img', { src, alt: p.caption || 'Picture', loading: 'lazy' })), p.caption ? el('figcaption', { text: p.caption }) : null);
      }),
      el('span', { class: 'muted', title: u.branch || null, text: from }));
  }

  // Ready for review where the dashboard can't test or play it: another repo's work, or no folder it can use. The server
  // keeps such a row in progress.
  function openOnly(row) { return row.group === 'in-progress' && !!row.shown && row.shown.stage === 'ready-for-review'; }

  // What waits for the user: work that is ready, and a blocked or unapproved feature.
  function needsYou(row) {
    const s = row.shown;
    return row.group === 'ready' || openOnly(row) || (row.group === 'in-progress' && !!s && (!!s.blocked || s.stage === 'awaiting-approval'));
  }

  // The stage chips, with a block as one short chip: the question itself is written out beside them.
  function shortStage(s) {
    if (!s) return [];
    return [...stageChips({ ...s, blocked: null }), s.blocked ? chip('Blocked', 'bad') : null];
  }

  function cardLine(row) {
    const s = row.shown;
    if (!s) return null;
    const line = (head, text) => el('span', { class: 'rb-line' }, el('strong', { text: head + ' ' }), text);
    if (needsYou(row)) {
      if (s.blocked) return line('Question:', s.blocked);
      if (row.looksGood) return line('You:', 'ask its session to merge it.');
      if (openOnly(row)) return line('You:', 'read its acceptance page and try it, then say what to change.');
      return line('You:', s.stage === 'awaiting-approval' ? 'read the design, then approve it.' : 'test and play it, then say what to change.');
    }
    return row.group === 'in-progress' && s.next ? line('Next:', s.next) : null;
  }

  function renderList() {
    const list = el('div', { class: 'rb-list' });
    const s = seen();
    const item = (id, title, chips, fresh) => {
      const row = rowOf(id);
      const name = el('span', { class: 'rb-title', text: title });
      if (fresh) name.append(el('span', { class: 'rb-new-dot', text: '•', title: 'Not looked at yet' }));
      const mark = MARKS[markOf(row)];
      const updated = row.shown && row.shown.updated && ['ready', 'in-progress'].includes(row.group) ? Date.parse(row.shown.updated) / 1000 : 0;
      return el('button', { type: 'button', id: 'rb-row-' + id, class: 'rb-item', 'aria-current': String(id === selected), onclick: () => select(id) },
        name, el('span', { class: 'rb-meta' }, projectChip(keyOf(row), rowProject(row)), ...chips, row.looksGood ? chip('Looks good', 'ok') : null, mark ? chip(...mark) : null, updated ? el('span', { class: 'muted rb-when' }, agoText(updated)) : null),
        cardLine(row), gateBar(row.group === 'in-progress' && row.shown));
    };
    const doneItem = x => item(x.id, x.title, [el('span', { class: 'muted', text: x.main && x.main.merged ? 'Done ' + x.main.merged : 'Branch only, no feature page' }),
      x.review && x.review.sha ? chip('Branch to clean up', 'warn') : null, x.review && x.review.gameRunning ? chip('Game running', 'warn') : null]);
    const reviewItem = ({ id, title, shown, review: b, local: w, remote: g }) => item(id, title, [statusChip(b.status), ...shortStage(shown).slice(1),
      w && w.newer ? chip(count(w.newer, 'newer commit here', 'newer commits here'), 'loc') : null,
      !w && g && g.newer ? chip(count(g.newer, 'newer commit on GitHub', 'newer commits on GitHub'), '') : null,
      b.gameRunning ? chip('Game running', 'warn') : null], b.sha && b.status !== 'merged' && !wasSeen(s, rowOf(id), b.sha));
    // Ready for review with nothing published: the work in the folder here.
    const hereItem = ({ id, title, shown, waiting, local: w }) => item(id, title, [
      ...shortStage(shown), localChip(w), chip('Not published', ''),
      w.uncommitted ? chip(`${w.uncommitted} uncommitted`, '') : null,
      rowOf(id).review && rowOf(id).review.gameRunning ? chip('Game running', 'warn') : null], !wasSeen(s, rowOf(id), waiting));
    const workItem = ({ id, title, shown, review: b, local: w, remote: g }) => item(id, title, [
      ...shortStage(shown), w ? localChip(w) : g ? remoteChip(g) : null,
      w && w.uncommitted ? chip(`${w.uncommitted} uncommitted`, '') : null,
      w && g && g.notHere ? chip(count(g.notHere, 'newer commit on GitHub', 'newer commits on GitHub'), '') : null,
      b && b.sha && b.status !== 'merged' ? chip('Published version waiting', '') : null,
      w && w.mergedBefore || (!w && g && rowOf(id).main) ? chip('Earlier version merged', 'ok') : null,
      w && w.slugTaken ? chip(`review/${w.slug} is someone else's work`, 'bad') : null]);
    const any = r => r.group !== 'ready' ? workItem(r) : isPublished(r) || !r.local ? reviewItem(r) : hereItem(r);
    const group = (name, title, items) => {
      if (items.length) list.append(el('section', { class: 'rb-group-rows', 'aria-label': name }, el('h2', { title, text: `${name} (${items.length})` }), ...items));
    };
    const showing = rows.filter(r => shows(keyOf(r)));
    const of = name => showing.filter(x => x.group === name);
    // A waiting session has its own card, unless its feature already has one.
    const everything = needsList();
    const needing = everything.rows.filter(r => shows(keyOf(r))), sessions = everything.sessions.filter(x => shows(x.project));
    const hidden = rows.length - showing.length + everything.sessions.length - sessions.length;
    if (window.ProjectFilter) list.append(...window.ProjectFilter.line(hidden, 'item'));
    const waiting = sessions.map(x =>
      el('button', { type: 'button', id: 'rb-session-' + x.id, class: 'rb-item', onclick: () => { location.hash = '#sessions'; } },
        el('span', { class: 'rb-title', text: `Session “${x.name}”` }),
        el('span', { class: 'rb-meta' }, projectChip(x.project, several() && projectOf(x.project) ? projectOf(x.project).name : null), chip('Needs you', 'warn'), x.since ? el('span', { class: 'muted rb-when' }, agoText(x.since)) : null),
        x.waitingFor ? el('span', { class: 'rb-line', text: 'Waits for: ' + x.waitingFor }) : null));
    if (!rows.length) list.append(el('p', { class: 'rb-empty', text: 'No builds yet. A feature appears here when its design starts on this PC, or when an agent anywhere pushes feature/<feature>.' }));
    group('Needs you', 'Ready for review, waiting for your approval, or blocked on a question.', [...needing.map(any), ...waiting]);
    group('In progress', 'Being made on this PC or in the cloud. Nothing here waits for you yet.', of('in-progress').filter(r => !needsYou(r)).map(workItem));
    // Finished work stays here at the bottom, folded, newest first.
    const date = x => (x.main && x.main.merged) || '9999';  // a branch without an acceptance page comes first, to be cleaned up
    const newest = name => of(name).sort((a, b) => date(b).localeCompare(date(a)));
    const folded = (key, name, title, found, draw) => {
      if (!found.length) return;
      const box = el('details', { id: 'rb-fold-' + key, class: 'rb-merged', open: drafts.open[key] || found.some(x => x.id === selected) },
        el('summary', { id: 'rb-fold-heading-' + key, text: `${name} (${found.length})`, title }), ...found.map(draw));
      // Only a click on the heading changes the remembered state, not opening it to show a selected feature.
      box.querySelector('summary').addEventListener('click', () => { drafts.open[key] = !box.open; });
      list.append(box);
    };
    const lately = finishedLately();
    if (lately) list.append(lately);
    folded('done', 'Done', 'Already on main. Open one for its documents, tests and demo.', newest('done'), doneItem);
    folded('small', 'Small changes', 'Finished changes that belong to no feature.', newest('small-change'), doneItem);
    folded('stopped', 'Parked and dropped', 'Stopped, with a branch that still holds work.', of('stopped'), workItem);
    return list;
  }

  function waitingSessions() { return window.Sessions ? window.Sessions.alerts().needs : []; }

  // How many need the user in one project. The selector, Home and Projects all say this number.
  function needsCount(key) {
    const needs = needsList();
    return needs.rows.filter(r => keyOf(r) === key).length + needs.sessions.filter(s => s.project === key).length;
  }

  // What the "Needs you" group holds: features, and waiting sessions whose feature has no card there.
  function needsList() {
    const needing = rows.filter(needsYou);
    const covered = new Set(needing.map(r => `${keyOf(r)}/${slugOf(r)}`));
    return { rows: needing, sessions: waitingSessions().filter(x => !(x.feature && covered.has(`${x.project}/${x.feature.slug}`))) };
  }

  // When a finished feature was finished: the day it merged, else the time of its last status. Null leaves it out.
  function finishedDay(row) {
    const merged = row.main && row.main.merged;
    if (merged) return new Date(merged + 'T00:00:00');
    const updated = row.shown && row.shown.updated;
    if (!updated) return null;
    const at = new Date(updated);
    return new Date(at.getFullYear(), at.getMonth(), at.getDate());
  }

  function dayText(day) {
    const now = new Date();
    const n = Math.round((new Date(now.getFullYear(), now.getMonth(), now.getDate()) - day) / 86400000);
    return n <= 0 ? 'today' : n === 1 ? 'yesterday' : `${n} days ago`;
  }

  function finishedLately() {
    const found = rows.filter(r => shows(keyOf(r)) && ['done', 'small-change'].includes(r.group)).map(r => [r, finishedDay(r)])
      .filter(([, day]) => day && !isNaN(day)).sort((a, b) => b[1] - a[1]).slice(0, FINISHED_LATELY);
    if (!found.length) return null;
    return el('section', { class: 'rb-group-rows rb-lately', 'aria-label': 'Finished lately' }, el('h2', { text: 'Finished lately' }),
      ...found.map(([r, day]) => el('button', { type: 'button', id: 'rb-lately-' + r.id, class: 'rb-short', 'aria-current': String(r.id === selected), onclick: () => select(r.id) },
        el('span', { class: 'rb-title', text: r.title }), projectChip(keyOf(r), rowProject(r)), el('span', { class: 'muted rb-when', text: dayText(day) }))));
  }

  function commitList(commits) {
    const list = el('ul', {});
    for (const c of commits) list.append(el('li', {}, el('code', { text: c.sha }), ' ' + c.subject, el('span', { class: 'muted', text: ` (${c.author}, ${c.date})` })));
    return list;
  }

  // A part that is closed until asked for. Whether it is open is remembered across refreshes.
  function fold(key, title, children, className, openAtFirst) {
    const box = el('details', { id: 'rb-' + key.split(':')[0], class: (className || 'rb-section') + ' rb-picker', open: drafts.open[key] ?? !!openAtFirst },
      el('summary', {}, el('h3', { text: title })), ...children);
    box.addEventListener('toggle', () => { drafts.open[key] = box.open; });
    return box;
  }

  // Folder, commits and uncommitted files of the work on this PC.
  function localFacts(w) {
    const facts = el('dl', { class: 'rb-facts' });
    const add = (name, ...value) => facts.append(el('dt', { text: name }), el('dd', {}, ...value));
    add('Folder', w.open ? w.folder : `Not open in any folder (branch in ${w.folder})`);
    if (w.alsoIn.length) add('Also in', w.alsoIn.join(', '));
    add('Branch', w.branch || 'None yet');
    if (w.lastCommit) add('Last commit', agoText(w.lastCommit.at), `, "${w.lastCommit.subject}"`);
    if (w.branch) add('Ahead of main', count(w.ahead, 'commit', 'commits'));
    if (w.updated) add('Progress updated', agoText(Date.parse(w.updated) / 1000));
    if (w.open) {
      const more = w.uncommitted - w.files.length;
      add('Uncommitted', w.uncommitted ? el('details', { id: 'rb-files', open: !!drafts.filesOpen, ontoggle: e => { drafts.filesOpen = e.target.open; } },
        el('summary', { text: count(w.uncommitted, 'file', 'files') }),
        el('ul', {}, ...w.files.map(f => el('li', {}, el('code', { text: f }))), more > 0 ? el('li', { text: `and ${more} more` }) : null)) : 'None');
    }
    return facts;
  }

  // A published feature's part about newer work on this PC.
  function renderOnThisPc() {
    const box = el('div', { id: 'rb-local' });
    if (!local) return box;
    box.append(el('h4', { text: 'On this PC' }),
      el('p', { text: local.newer ? `${count(local.newer, 'commit', 'commits')} here ${local.newer === 1 ? 'is' : 'are'} not on review/${local.slug} yet.` : `Every commit here is on review/${local.slug}.` }),
      localFacts(local));
    return box;
  }

  function acceptanceUrl(d) {
    const rel = d.manifest.acceptancePage.slice(('docs/features/' + d.slug + '/').length);
    return filesAt(selectedKey()) + '/review-files/' + encodeURIComponent(d.slug) + '/' + rel.split('/').map(encodeURIComponent).join('/');
  }

  // The feature's own folder holds the published commit, or work on top of it, so it can be tested and played with no pull.
  function renderHere(d, running, invalid, working) {
    const h = d.here, slug = d.slug, go = actor();
    const off = running || invalid || d.gameRunning;
    const run = (text, suite, none) => !can(suite === 'acceptance' ? 'tests.named' : `tests.${suite}`) ? null
      : el('button', { type: 'button', text, disabled: off || none, onclick: () => go(`branches/${slug}/run-here`, { suite }) });
    const play = (text, mode, none, kind) => !can(mode === 'demo' ? 'playDemo' : 'play') ? null
      : el('button', { type: 'button', class: kind, text, disabled: off || none, onclick: () => go(`branches/${slug}/play-here`, { mode }) });
    const extra = [h.newer ? count(h.newer, 'newer commit', 'newer commits') : null,
      h.uncommitted ? `${count(h.uncommitted, 'file', 'files')} not committed yet` : null].filter(Boolean).join(' and ');
    const published = d.published !== false;
    const about = !published ? 'This runs the folder as it is now.'
      : extra ? `This plays the folder as it is now: the published version plus ${extra}. To test exactly what was published, pull a separate copy.`
        : 'This folder has exactly what was published. No need to pull it.';
    const section = el('div', { class: 'rb-section', id: 'rb-here' }, el('h4', { text: published && working && !extra ? 'Already on this PC: the published version' : 'Already on this PC' }),
      el('div', { class: 'rb-actions' }, play('Play demo slice', 'demo', !h.demoSlice, 'primary'), play('Play from the start', 'start', false, 'primary'),
        run('Run acceptance integs', 'acceptance', !h.acceptanceTests.length), run('Run quick', 'quick', false), run('Run full', 'full', false)),
      el('p', { class: 'muted', text: about }),
      el('p', { class: 'muted', text: d.gameRunning ? 'The game is running.' : 'The build is checked first. That takes a few seconds if it is already built.' }),
      el('p', { class: 'muted', text: 'Folder: ' + h.folder }));
    section.append(...hereResults(d));
    return section;
  }

  // The published version's build, test and play controls: {run, for the Next step box; rest, for Git details}.
  function publishedControls(d, working) {
    const slug = d.slug, go = actor();
    const running = job && job.state === 'running';
    const built = d.pulled && d.builtSha && d.builtSha === d.pulledSha;
    const invalid = !!d.error || d.status === 'gone';
    const here = d.status === 'merged' ? null : d.here;
    const found = [], rest = [];
    if (d.error && d.status !== 'merged') found.push(el('div', { class: 'rb-message error', text: 'review.json: ' + d.error }));
    if (here) found.push(renderHere(d, running, invalid, working));

    const actions = el('div', { class: 'rb-actions' },
      el('button', { type: 'button', class: here ? '' : 'primary', text: d.pulled ? 'Pull again and build' : 'Pull and build', disabled: running || invalid || d.gameRunning, onclick: () => go(`branches/${slug}/pull`) }),
      !can('tests.named') ? null : el('button', { type: 'button', text: 'Run acceptance integs', disabled: running || !built || invalid || !(d.manifest && d.manifest.acceptanceTests.length), onclick: () => go(`branches/${slug}/run`, { suite: 'acceptance' }) }),
      !can('tests.quick') ? null : el('button', { type: 'button', text: 'Run quick', disabled: running || !built || invalid, onclick: () => go(`branches/${slug}/run`, { suite: 'quick' }) }),
      !can('tests.full') ? null : el('button', { type: 'button', text: 'Run full', disabled: running || !built || invalid, onclick: () => go(`branches/${slug}/run`, { suite: 'full' }) }),
      !can('playDemo') ? null : el('button', { type: 'button', class: here ? '' : 'primary', text: 'Play demo slice', disabled: !built || invalid || d.gameRunning || !(d.manifest && d.manifest.demoSlice), title: d.manifest && d.manifest.demoSlice ? d.manifest.demoSlice.room : 'This branch has no demo slice', onclick: () => go(`branches/${slug}/play`, { mode: 'demo' }) }),
      !can('play') ? null : el('button', { type: 'button', text: 'Play from the start', disabled: !built || invalid || d.gameRunning, onclick: () => go(`branches/${slug}/play`, { mode: 'start' }) }));
    const pulled = [actions,
      el('p', { class: 'muted', text: d.worktree ? 'Folder: ' + d.worktree : 'Not pulled yet. Nothing from this branch runs until you press a button.' }),
      built && d.tests.length ? renderTestPicker(d, slug, running) : null].filter(Boolean);
    // A change with no test and no demo slice, such as documents only, has nothing to pull for. It stays under Git details.
    const nothing = !d.pulled && d.manifest && !d.manifest.acceptanceTests.length && !d.manifest.demoSlice;
    const name = working ? 'Or pull a separate copy of the published version' : 'Or pull a separate copy';
    if (nothing) rest.push(fold('pull:' + slug, 'Pull a copy anyway', pulled));
    else if (here) found.push(fold('pull:' + slug, name, pulled));
    else found.push(el('div', { class: 'rb-section' }, el('h4', { text: working ? 'Build, test and play the published version' : 'Build, test and play on this PC' }), ...pulled));
    return { run: found, rest };
  }

  // While a job for this feature runs, or after it failed, its log is open under the buttons. Otherwise it is folded.
  function jobByButtons(slug) { return !!job && job.slug === slug && job.state !== 'passed'; }

  function jobSection(near) {
    const log = el('div', { id: 'rb-job' });
    return near ? el('div', { class: 'rb-section' }, el('h4', { text: 'Job log' }), log) : fold('log', 'Job log', [log]);
  }

  function hereBefore(d) {
    return d.here ? [] : hereResults(d);
  }

  // Runs in the feature's own folder. They stay visible when that folder has moved on.
  function hereResults(d) {
    const found = [];
    for (const [suite, r] of Object.entries(d.hereResults || {})) {
      const more = r.newer || r.uncommitted;
      const about = r.published ? `The published version plus ${r.newer} newer commits and ${r.uncommitted} uncommitted files` : `${r.uncommitted} uncommitted files`;
      found.push(el('p', {}, chip(suite, ''), ' ', chip(r.passed ? 'Passed' : r.state === 'cancelled' ? 'Cancelled' : 'Failed', r.passed ? 'ok' : 'bad'),
        (r.current === undefined ? (r.published || r.sha) !== d.sha : !r.current) ? chip('Stale', 'warn') : null,
        more ? el('span', { title: about }, chip(r.published ? 'Includes unpublished changes' : 'Includes uncommitted files', 'warn')) : null,
        r.changed ? el('span', { title: r.changed }, chip('Folder changed during the run', 'warn')) : null,
        el('span', { class: 'muted', text: ` ${when(r.at)}, at ${r.sha.slice(0, 8)} in ${r.folder}` })));
      if (r.tests && r.tests.length) found.push(resultsTable(r.tests));
    }
    return found;
  }

  // Work that says ready for review and is not published: run from its folder, or why that can't be done.
  function renderReady(d) {
    const running = job && job.state === 'running';
    const found = [];
    if (d.why) found.push(el('div', { class: 'rb-message', text: d.why }));
    if (d.here) {
      found.push(renderHere(d, running, false, false));
      if (d.uncommitted) found.push(el('div', { class: 'rb-message', text: d.uncommitted }));
      found.push(el('p', { class: 'muted', text: 'It isn\'t published on GitHub, and doesn\'t need to be to try it here.' }));
    }
    if (d.noPage) found.push(el('div', { class: 'rb-message', text: d.noPage }));
    return found;
  }

  // The documents of a feature, one tile for each. found: [name, address, where it is], the copy to read first.
  function documents(found, frame) {
    const byName = new Map();
    for (const [name, href, from] of found) byName.set(name, [...(byName.get(name) || []), [href, from]]);
    if (!byName.size) return null;
    const rank = name => { const at = ['design.html', 'acceptance.html', 'brief.md'].indexOf(name); return at < 0 ? 3 : at; };
    const link = (href, ...inside) => el('a', { href, target: '_blank', rel: 'noopener' }, ...inside);
    const tiles = [...byName].sort(([a], [b]) => rank(a) - rank(b)).map(([name, [[href, from], ...others]]) =>
      el('div', { class: 'rb-doc' }, link(href, el('strong', { text: PAGES[name] || name }), el('span', { class: 'muted', text: from })),
        ...others.map(([other, where]) => link(other, el('span', { class: 'rb-also', text: 'Also ' + where })))));
    return el('section', { class: 'rb-section', 'aria-label': 'Documents' }, el('h3', { text: 'Documents' }), el('div', { class: 'rb-docs' }, ...tiles), frame ? acceptanceFrame(...frame) : null);
  }

  // The acceptance page, read inside the panel. Loaded only once it is opened.
  function acceptanceFrame(src, title) {
    const box = fold('preview', 'Read the acceptance page here', [], 'rb-preview');
    const fill = () => { if (box.open && !box.querySelector('iframe')) box.append(el('iframe', { class: 'rb-frame', src, sandbox: 'allow-scripts allow-forms', title })); };
    box.addEventListener('toggle', fill);
    fill();
    return box;
  }

  function pagesIn(names, base, from) { return names.map(n => [n, base + n, from]); }

  function mainPages() { return merged ? merged.docs.map(d => [d.name, d.url, 'on main']) : []; }

  // An unpublished branch on GitHub: view only.
  function onGitHubFacts() {
    const g = remote;
    const facts = el('dl', { class: 'rb-facts' });
    const add = (name, ...value) => facts.append(el('dt', { text: name }), el('dd', {}, ...value));
    add('Branch', g.branch + ' @ ' + g.sha.slice(0, 8));
    add('Last commit', agoText(g.lastCommit.at), `, "${g.lastCommit.subject}"`);
    add('Ahead of main', count(g.ahead, 'commit', 'commits'));
    return [el('h4', { text: 'On GitHub, not published yet' }), facts,
      g.commits.length ? el('details', {}, el('summary', { text: 'Latest commits not on main' }), commitList(g.commits)) : null].filter(Boolean);
  }

  function remotePages() { return remote ? pagesIn(remote.pages, filesAt(selectedKey()) + '/remote-files/' + encodeURIComponent(remote.slug) + '/', 'on GitHub') : []; }

  function mainRun() {
    const m = merged, go = actor();
    const running = job && job.state === 'running';
    const tests = m.manifest ? m.manifest.acceptanceTests : [];
    const demo = m.manifest && m.manifest.demoSlice;
    const section = el('div', { class: 'rb-section' }, el('h4', { text: 'Test and play on the latest main' }));
    if (tests.length || demo) {
      section.append(el('div', { class: 'rb-actions' },
        tests.length && can('tests.named') ? el('button', { type: 'button', text: 'Run integ tests', disabled: running || (!m.built && m.gameRunning), title: tests.join(', '), onclick: () => go(`merged/${m.slug}/run`) }) : null,
        demo && can('playDemo') ? el('button', { type: 'button', class: 'primary', text: 'Play demo slice', disabled: running || m.gameRunning, title: demo.room, onclick: () => go(`merged/${m.slug}/play`) }) : null),
      el('p', { class: 'muted', text: m.gameRunning ? 'The game is running from main.' : m.built ? 'Main is built and ready.' : 'Main has to be built first, which happens by itself and takes longer.' }));
    } else {
      section.append(el('p', { class: 'muted', text: m.manifest ? 'This feature names no integ tests or demo slice.' : 'This feature has no review.json, so its tests and demo slice are not known.' }));
    }
    if (m.result) {
      const r = m.result;
      section.append(el('p', {}, chip(r.passed ? 'Passed' : r.state === 'cancelled' ? 'Cancelled' : 'Failed', r.passed ? 'ok' : 'bad'), r.sha !== m.sha ? chip('Main has moved since', 'warn') : null,
        el('span', { class: 'muted', text: ` on main at ${r.sha.slice(0, 8)}, ${when(r.at)}` })), resultsTable(r.tests));
    }
    if (m.hostResults.tests.length) section.append(el('details', {}, el('summary', { text: 'Results when it was published' }), resultsTable(m.hostResults.tests)));
    return section;
  }

  // One feature in one column: its name, the Next step box with the run buttons, documents, timeline, then Git details folded.
  // ask: what is needed from the user. run: buttons and results. With neither, there is no box.
  function layout(box, { title, chips, status, alerts = [], ask = [], run = [], docs = [], frame, history, git = [] }) {
    const said = [status && status.session ? `Session “${status.session}”` : null,
      status && status.updated ? el('span', {}, 'status set ', agoText(Date.parse(status.updated) / 1000)) : null].filter(Boolean);
    box.append(el('div', { class: 'rb-head' }, el('h2', { text: title }), el('div', { class: 'rb-meta' }, ...chips),
      said.length ? el('span', { class: 'muted rb-said' }, said[0], said.length > 1 ? ' · ' : null, said[1]) : null));
    box.append(...[status && status.stage === 'building' ? gateBar(status) : null, ...alerts].filter(Boolean));
    if (ask.length || run.length) {
      const name = ask.length ? 'Next step' : 'Test and play';
      box.append(el('section', { class: 'rb-section rb-next' + (ask.length ? ' needs' : ''), 'aria-label': name }, el('h3', { text: name }), ...ask, ...run));
    }
    box.append(...[documents(docs, frame), history].filter(Boolean));
    if (git.length) box.append(fold('git', 'Git details (branch, commits, folder)', git));
  }

  // The sentences at the top of the Next step box.
  function asked(row) {
    const s = row.shown;
    if (!s || !needsYou(row)) return [];
    if (row.looksGood && !s.blocked) return [el('p', {}, el('strong', { text: 'You said it looks good. ' }), 'Ask its session to merge it. Nothing is merged for you.')];
    if (s.blocked) {
      return [el('p', {}, el('strong', { text: 'Answer the question: ' }), s.blocked),
        el('p', { class: 'muted', text: (s.session ? `Answer in the session “${s.session}”.` : 'Answer in its session.') + ' The dashboard cannot answer it yet.' })];
    }
    if (s.stage === 'awaiting-approval') return [el('p', { text: 'Read the design, then approve it in its session or say what to change.' })];
    if (openOnly(row)) return [el('p', { text: 'Read its acceptance page and try it, then say what to change or ask for the merge.' })];
    const m = detail && detail.manifest;
    const what = m && !m.acceptanceTests.length && !m.demoSlice && !detail.here ? 'Look it over' : 'Test and play it';
    return [el('p', { text: what + (detail && detail.pulled ? ', then send notes or merge it.' : ', then say what to change or ask for the merge.') })];
  }

  function renderMerged(box) {
    const m = merged;
    const running = job && job.state === 'running';
    const ask = [];
    // Work in the pulled copy that Clean up would refuse to lose: commit it, throw it away or send it here.
    if (detail && detail.pulled && (detail.uncommitted.length || detail.localCommits.length)) ask.push(renderReview(detail));
    if (detail) ask.push(renderCleanUp(detail, running));
    const near = jobByButtons(m.slug);
    layout(box, {
      title: m.title,
      chips: [projectChip(selectedKey(), rowProject(rowOf(selected))), statusChip('merged'), m.merged ? el('span', { class: 'muted', text: 'On main since ' + m.merged }) : null],
      ask,
      run: [mainRun(), jobSection(near)],
      docs: mainPages(),
      frame: [filesAt(selectedKey()) + '/main-files/' + encodeURIComponent(m.slug) + '/acceptance.html', 'Acceptance page on main'],
      history: timeline(rowOf(selected).shown),
      git: detail && detail.commits && detail.commits.length ? [el('h4', { text: 'Commits not on main' }), commitList(detail.commits)] : [],
    });
  }

  // For a merged feature whose branch, or copy on this PC, is still there.
  function renderCleanUp(d, running) {
    const slug = d.slug, go = actor();
    if (!d.sha) {
      return el('div', { class: 'rb-section' }, el('h4', { text: 'Copy on this PC' }), el('p', { text: 'Its review branch is gone, and your pulled copy is still here.' }),
        el('div', { class: 'rb-actions' }, el('button', { type: 'button', text: 'Discard local copy', disabled: running || d.gameRunning, onclick: () => discard(go, slug) })));
    }
    return el('div', { class: 'rb-section' }, el('h4', { text: 'Merged into main' }),
      el('p', { text: 'Every commit on this branch is on main. Clean up removes the copy on this PC and deletes the branch on GitHub. The feature stays in this list if it has an acceptance page.' }),
      el('div', { class: 'rb-actions' }, el('button', { type: 'button', class: 'primary', text: 'Clean up', disabled: running || d.gameRunning, onclick: () => {
        const typed = window.prompt(`This removes the copy on this PC and deletes review/${slug} on GitHub. Type ${slug} to confirm.`);
        if (typed) go(`branches/${slug}/clean-up`, { confirm: typed, sha: d.sha });
      } }), d.pulled && merged ? el('button', { type: 'button', text: 'Discard local copy', disabled: running || d.gameRunning, onclick: () => discard(go, slug) }) : null));
  }

  // What a published version adds to the panel: its controls, results, the user's review and the branch's facts.
  function publishedParts(d, working) {
    const slug = d.slug, go = actor();
    const row = rowOf(selected);
    const running = job && job.state === 'running';
    const here = d.status === 'merged' ? null : d.here;
    const controls = publishedControls(d, working);
    const page = d.manifest && d.manifest.acceptancePage && d.sha && acceptanceUrl(d);

    const results = d.results || {};
    const localBox = el('div', {}, el('h4', { text: 'This PC' }));
    for (const [suite, r] of Object.entries(results)) {
      const stale = r.sha !== d.pulledSha || d.status === 'updated';
      localBox.append(el('p', {}, chip(suite, ''), ' ', chip(r.passed ? 'Passed' : r.state === 'cancelled' ? 'Cancelled' : 'Failed', r.passed ? 'ok' : 'bad'),
        stale ? chip('Stale', 'warn') : null, el('span', { class: 'muted', text: ' ' + when(r.at) + (r.folder ? ', in ' + r.folder : '') })));
      if (r.tests && r.tests.length) localBox.append(resultsTable(r.tests));
    }
    const elsewhere = here ? [] : hereResults(d);
    localBox.append(...elsewhere);
    const ran = Object.keys(results).length > 0 || elsewhere.length > 0;
    if (!ran) localBox.append(el('p', { class: 'rb-empty', text: 'No local runs yet.' }));
    const host = d.hostResults || {};
    const hostBox = el('div', {}, el('h4', { text: 'Cloud or agent host' }),
      el('p', { class: 'muted', text: d.manifest && d.manifest.host ? `Commit ${d.manifest.host.commit || '?'}, ran ${d.manifest.host.ranAt || '?'}` : '' }),
      resultsTable(host.tests));
    if (host.errors && host.errors.length) hostBox.append(el('div', { class: 'rb-message error', text: host.errors.join('\n') }));

    const facts = el('div', { class: 'rb-meta' }, hostChip(d.host), publisherChip(d.manifest && d.manifest.publisher),
      d.sync ? chip(`ahead ${d.sync.ahead} / behind ${d.sync.behind} main`, d.sync.behind ? 'warn' : '') : null,
      el('span', { class: 'muted', text: ' review/' + slug + (d.sha ? ' @ ' + d.sha.slice(0, 8) : '') }));
    const cleanUp = el('div', {}, el('h4', { text: 'Clean up' }), el('div', { class: 'rb-actions' },
      el('button', { type: 'button', text: 'Discard local copy', disabled: !d.pulled || running || d.gameRunning, onclick: () => discard(go, slug) }),
      el('button', { type: 'button', class: 'danger', text: 'Delete branch on GitHub', disabled: !d.sha, onclick: () => {
        const typed = window.prompt(`This deletes review/${slug} on the remote for everyone. Type ${slug} to confirm.`);
        if (typed) go(`branches/${slug}/delete-remote`, { confirm: typed });
      } })));

    return {
      alerts: d.progressError ? [el('div', { class: 'rb-message error', text: d.progressError })] : [],
      ask: d.status === 'merged' && row.group !== 'done' ? [renderCleanUp(d, running)] : [],
      run: [...controls.run, fold('results:' + slug, 'Test results', [el('div', { class: 'rb-columns' }, hostBox, localBox)], 'rb-section', ran),
        d.pulled ? renderReview(d) : d.notesFolder ? folderReview(d, d.slug, row.group === 'ready') : null].filter(Boolean),
      docs: page ? [['acceptance.html', page, 'in the published version']] : [],
      frame: page ? [page, 'Acceptance page from the branch'] : null,
      git: [facts, ...controls.rest, d.commits && d.commits.length ? el('div', {}, el('h4', { text: 'Commits not on main' }), commitList(d.commits)) : null, cleanUp].filter(Boolean),
    };
  }

  // Work in progress, or ready and unpublished. A version published earlier can still be built and tested.
  function renderWork(box, published) {
    const row = rowOf(selected), s = row.shown, w = local;
    const ready = w && w.ready;
    const extra = published ? publishedParts(published, true) : null;
    const near = published ? jobByButtons(published.slug) : ready ? jobByButtons(ready.slug) : !!merged && jobByButtons(merged.slug);
    const file = w || remote || {};
    const alerts = [];
    if (w && w.taken) alerts.push(el('div', { class: 'rb-message error', text: w.taken }));
    if (file.progressError) alerts.push(el('div', { class: 'rb-message error', text: 'The stage is a guess. ' + file.progressError }));
    else if (s.guess) alerts.push(el('p', { class: 'muted', text: 'The stage is a guess, because the agent has not set a status for this work.' }));
    if (file.progressIgnored && file.progressIgnored.length) alerts.push(el('div', { class: 'rb-message', text: 'progress.json has values that were ignored: ' + file.progressIgnored.join(', ') }));
    if (s.next && !needsYou(row)) alerts.push(el('p', {}, el('strong', { text: 'Next: ' }), s.next));

    const run = [];
    if (ready) run.push(...renderReady(ready), ...hereBefore(ready));
    if (w && w.notesFolder && !published) run.push(folderReview(w, w.slug, row.group === 'ready'));
    if (remote && remote.why) run.push(el('div', { class: 'rb-message', text: remote.why }));
    if (extra) run.push(...extra.run);
    if (merged) run.push(mainRun());
    if (near || published || merged || (ready && ready.here)) run.push(jobSection(near));

    const git = [];
    if (w) git.push(localFacts(w));
    if (remote) git.push(...onGitHubFacts());
    if (w && w.commits.length && !published) git.push(el('h4', { text: 'Latest commits not on main' }), commitList(w.commits));
    // Why there are no buttons, unless that is already said.
    if (!published && !ready && !(w && w.taken) && !(remote && remote.why)) {
      const unlock = openOnly(row) ? 'The dashboard can\'t build, test or play it from here.' : 'Build, test and play unlock when this is ready for review.';
      git.push(el('p', { class: 'muted', text: (merged ? 'The new work is view only. ' : 'View only. ') + unlock + (merged ? ' The merged version can be cleaned up once this work is merged too.' : '') }));
    }
    if (extra) git.push(el('h4', { text: 'The published version' }), ...extra.git);

    const docs = [...(extra ? extra.docs : []),
      ...(w ? pagesIn(w.pages, `${filesAt(selectedKey())}/local-files/${encodeURIComponent(w.slug)}/`, 'in the folder on this PC') : []),
      ...(ready && ready.acceptancePage ? [['acceptance.html', ready.acceptancePage, 'in the folder on this PC']] : []),
      ...remotePages(), ...mainPages()];
    // The page in the folder is listed by name too, so the same address is not offered twice.
    const addresses = new Set();
    layout(box, {
      title: row.title,
      chips: [projectChip(keyOf(row), rowProject(row)), row.looksGood ? chip('Looks good', 'ok') : null, published ? statusChip(published.status) : null, ...shortStage(s), w ? localChip(w) : row.remote ? remoteChip(row.remote) : null, merged ? chip('Earlier version merged', 'ok') : null],
      status: s, alerts: [...alerts, ...(extra ? extra.alerts : [])],
      ask: [...asked(row), ...(extra ? extra.ask : [])], run,
      docs: docs.filter(([, href]) => !addresses.has(href) && addresses.add(href)),
      frame: ready && ready.acceptancePage ? [ready.acceptancePage, 'Acceptance page from the folder'] : extra && extra.frame,
      history: timeline(s), git,
    });
  }

  // Run named tests: closed at first, the branch's acceptance tests on top, then the rest grouped by suite.
  function renderTestPicker(d, slug, running) {
    const own = draftKey(slug), go = actor();
    const picked = drafts.picked[own] || (drafts.picked[own] = new Set());
    const known = new Set(d.tests.map(t => t.name));
    for (const name of [...picked]) if (!known.has(name)) picked.delete(name);
    const acceptance = new Set(d.manifest ? d.manifest.acceptanceTests : []);
    const groups = [{ id: 'acceptance', label: "This branch's acceptance tests", tests: [] }, ...TEST_GROUPS.map(g => ({ ...g, tests: [] }))];
    for (const t of d.tests) {
      if (acceptance.has(t.name)) { groups[0].tests.push(t); continue; }
      groups.slice(1).find(g => g.fits(t)).tests.push(t);
    }
    const order = d.manifest ? d.manifest.acceptanceTests : [];
    groups[0].tests.sort((a, b) => order.indexOf(a.name) - order.indexOf(b.name));
    const isManual = t => t.suites.includes('manual-only');

    const count = el('span', { class: 'rb-chip', id: 'rb-picked-count' });
    const runButton = el('button', { type: 'button', class: 'primary', text: 'Run selected', disabled: true });
    const clear = el('button', { type: 'button', text: 'Clear' });
    const filter = el('input', { type: 'search', id: 'rb-test-filter', placeholder: 'Filter by name or description', 'aria-label': 'Filter tests' });
    filter.value = drafts.filter[own] || '';
    const empty = el('p', { class: 'rb-empty', text: 'No tests match the filter.' });
    const groupBoxes = [];

    function sync() {
      count.textContent = picked.size + ' selected';
      runButton.disabled = running || !picked.size;
      clear.disabled = !picked.size;
      const words = filter.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      let shown = 0;
      for (const g of groupBoxes) {
        let groupShown = 0;
        for (const row of g.rows) {
          const hay = (row.test.name + ' ' + row.test.description).toLowerCase();
          row.label.hidden = !words.every(w => hay.includes(w));
          row.box.checked = picked.has(row.test.name);
          if (!row.label.hidden) groupShown++;
        }
        g.node.hidden = !groupShown;
        shown += groupShown;
        if (g.all) {
          const visible = g.rows.filter(r => !r.label.hidden && !isManual(r.test));
          const on = visible.filter(r => picked.has(r.test.name)).length;
          g.all.checked = visible.length > 0 && on === visible.length;
          g.all.indeterminate = on > 0 && on < visible.length;
          g.all.disabled = !visible.length;
        }
      }
      empty.hidden = shown > 0;
    }

    const list = el('div', { class: 'rb-picker-groups' });
    for (const g of groups) {
      if (!g.tests.length) continue;
      const rows = g.tests.map(t => {
        const box = el('input', { type: 'checkbox', value: t.name });
        box.addEventListener('change', () => { if (box.checked) picked.add(t.name); else picked.delete(t.name); sync(); });
        const label = el('label', { class: 'rb-test' }, box, el('code', { text: t.name }),
          isManual(t) && !g.manual ? chip('Manual: runs until closed', 'warn') : null,
          t.description ? el('span', { class: 'muted', text: t.description }) : null);
        return { test: t, box, label };
      });
      let all = null;
      const head = el('div', { class: 'rb-group-head' });
      if (!g.manual) {
        all = el('input', { type: 'checkbox', 'aria-label': 'Select all in ' + g.label });
        all.addEventListener('change', () => {
          for (const r of rows) if (!r.label.hidden && !isManual(r.test)) { if (all.checked) picked.add(r.test.name); else picked.delete(r.test.name); }
          sync();
        });
        head.append(el('label', {}, all, ' ' + g.label + ' (' + rows.length + ')'));
      } else {
        head.append(el('span', { text: g.label + ' (' + rows.length + ')' }));
      }
      const node = el('fieldset', { class: 'rb-group' }, el('legend', {}, head), ...rows.map(r => r.label));
      list.append(node);
      groupBoxes.push({ node, rows, all });
    }

    filter.addEventListener('input', () => { drafts.filter[own] = filter.value; sync(); });
    clear.addEventListener('click', () => { picked.clear(); sync(); });
    runButton.addEventListener('click', () => {
      const tests = d.tests.map(t => t.name).filter(n => picked.has(n));
      if (tests.length) go(`branches/${slug}/run`, { suite: 'named', tests });
    });

    const details = el('details', { class: 'rb-section rb-picker', open: !!drafts.pickerOpen[own] },
      el('summary', {}, el('h3', { text: 'Run named tests' }), ' ', count),
      el('div', { class: 'rb-actions rb-picker-bar' }, filter, runButton, clear),
      list, empty);
    details.addEventListener('toggle', () => { drafts.pickerOpen[own] = details.open; });
    sync();
    return details;
  }

  function resultsTable(rows) {
    if (!rows || !rows.length) return el('p', { class: 'rb-empty', text: 'No per-test results.' });
    const table = el('table', { class: 'rb-table' }, el('tr', {}, el('th', { text: 'Test' }), el('th', { text: 'Result' }), el('th', { text: 'Failures' })));
    for (const t of rows) {
      table.append(el('tr', {}, el('td', { text: t.scenario }), el('td', {}, chip(t.passed === true ? 'Passed' : t.passed === false ? 'Failed' : 'Unknown', t.passed === true ? 'ok' : t.passed === false ? 'bad' : '')),
        el('td', { text: (t.failures || []).join('; ') })));
    }
    return table;
  }

  function renderDetail() {
    const box = el('div', { class: 'rb-detail' });
    if (selected) box.append(el('button', { type: 'button', class: 'rb-back', text: '‹ All builds', onclick: back }));
    if (message) box.append(renderMessage());
    if (planned(selected)) { renderPlanned(box, ...planned(selected)); return box; }
    const row = rowOf(selected);
    const finished = ['done', 'small-change'].includes(row.group);
    if (merged && finished) { renderMerged(box); return box; }
    const working = ['in-progress', 'stopped'].includes(row.group);
    const waiting = detail && detail.sha && detail.status !== 'merged';  // a published version that isn't on main
    const unpublished = row.group === 'ready' && !!row.local && !isPublished(row);
    if (working || unpublished) {
      if (!(local || remote || detail || merged)) box.append(el('p', { class: 'rb-empty', text: 'Loading...' }));
      else renderWork(box, waiting ? detail : null);
      return box;
    }
    if (!detail) { box.append(el('p', { class: 'rb-empty', text: selected ? 'Loading...' : rows.length ? 'Pick a build.' : '' })); return box; }
    const d = detail;
    const part = publishedParts(d, false);
    const near = jobByButtons(d.slug);
    // An earlier version is on main: folded, so one Play demo slice shows.
    const earlier = merged ? fold('onmain', 'Or test and play the version on main', [mainRun()]) : null;
    layout(box, {
      title: row.title || d.title,
      chips: [projectChip(keyOf(row), rowProject(row)), row.looksGood ? chip('Looks good', 'ok') : null, statusChip(d.status), ...shortStage(row.shown).slice(1)],
      status: row.shown, alerts: part.alerts,
      ask: [...asked(row), ...part.ask],
      run: [...part.run, earlier, jobSection(near)].filter(Boolean),
      docs: [...part.docs, ...(local ? pagesIn(local.pages, `${filesAt(selectedKey())}/local-files/${encodeURIComponent(local.slug)}/`, 'in the folder on this PC') : []),
        ...remotePages(), ...mainPages()],
      frame: part.frame,
      history: timeline(row.shown),
      git: [part.git[0], renderOnThisPc(), ...(remote && !local && row.remote && row.remote.newer ? onGitHubFacts() : []), ...part.git.slice(1)],
    });
    return box;
  }

  // The roadmap's entry for a feature, with its epic and its place in it.
  function onRoadmap(key, slug) {
    for (const epic of plan ? plan.epics.filter(e => e.key === key) : []) {
      const i = epic.features.findIndex(f => f.slug === slug);
      if (i >= 0) return { epic, feature: epic.features[i], number: i + 1 };
    }
    const other = plan && plan.other.find(f => f.key === key && f.slug === slug);
    return other ? { epic: null, feature: other } : null;
  }

  // A feature with no row: nothing of it is on this PC or GitHub, so there is only what the roadmap says.
  function renderPlanned(box, key, slug) {
    const found = onRoadmap(key, slug);
    if (!found) { box.append(el('p', { class: 'rb-empty', text: plan ? 'This feature is not on a roadmap any more.' : 'Loading...' })); return; }
    const { epic, feature: f, number } = found;
    const s = f.shown, p = several() && projectOf(key);
    box.append(el('div', { class: 'rb-head' }, el('h2', { text: f.title }),
      el('div', { class: 'rb-meta' }, ...[projectChip(key, p && p.name), ...(f.next_up ? [chip('Planned, next', 'loc')] : stageChips(s))].filter(Boolean)),
      el('span', { class: 'muted rb-said', text: epic ? `${epic.title}, feature ${number} of ${epic.features.length}` : 'Not on an epic' })));
    const heading = { planned: 'Not started yet', parked: 'Parked', dropped: 'Dropped', done: 'Done', approved: 'Approved, not started' }[s.stage] || stageText(s);
    const said = s.stage === 'done' ? 'Finished, with nothing here to run.' : 'Nothing has been built, so there is nothing to test or play.';
    box.append(el('section', { class: 'rb-section rb-next', 'aria-label': heading }, el('h3', { text: heading }), el('p', { text: said }),
      f.prompt ? el('div', { class: 'rb-actions' }, copyButton(f.prompt, 'rb-copy'), el('span', { class: 'muted', text: 'Paste it into any session, on this PC or in the cloud.' })) : null));
    if (f.summary) box.append(el('section', { class: 'rb-section' }, el('h3', { text: 'What it adds' }), el('p', { text: f.summary })));
    const docs = [];
    if (epic && epic.page) docs.push([`${epic.title} plan`, /^https?:/i.test(epic.page) ? epic.page : `${filesAt(key)}/${epic.page}`, 'the epic’s page']);
    if (f.record) docs.push(['Record', f.record, 'its acceptance page']);
    if (docs.length) {
      box.append(el('section', { class: 'rb-section' }, el('h3', { text: 'Documents' }), el('div', { class: 'rb-docs' },
        ...docs.map(([name, href, note]) => el('div', { class: 'rb-doc' }, el('a', { href, target: '_blank', rel: 'noopener' }, el('strong', { text: name }), el('span', { class: 'muted', text: note })))))));
    }
  }

  function copyButton(prompt, id) {
    const button = el('button', { type: 'button', id, class: 'rm-copy', title: 'Paste it into any session, on this PC or in the cloud', text: 'Copy start prompt' });
    button.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(prompt);
        button.textContent = 'Copied';
      } catch (e) {
        window.prompt('Copy this prompt:', prompt);  // the browser refused to use the clipboard
      }
      setTimeout(() => { button.textContent = 'Copy start prompt'; }, 2000);
    });
    return button;
  }

  // For Home and Board: puts the nodes in place only when they differ, so a refresh leaves focus and scrolling alone.
  function paint(target, nodes) { whenFree(target.id, () => paintNow(target, nodes)); }

  function paintNow(target, nodes) {
    const next = el('div', {}, ...nodes);
    if (target.innerHTML === next.innerHTML) return;
    const focus = target.contains(document.activeElement) && document.activeElement.id;
    target.replaceChildren(...next.childNodes);
    const again = focus && document.getElementById(focus);
    if (again) again.focus({ preventScroll: true });
  }

  // A fold that stays as the user left it across refreshes.
  function keptFold(id, summary, children) {
    const box = el('details', { id, open: !!drafts.open[id] }, el('summary', { text: summary }), ...children);
    box.addEventListener('toggle', () => { drafts.open[id] = box.open; });
    return box;
  }

  // On a narrow screen the list and one feature are two screens.
  function back() {
    if (location.hash.startsWith('#builds/')) history.replaceState(null, '', '#builds');
    selected = null;
    message = null;
    detail = null; local = null; remote = null; merged = null; history = null;
    render();
  }

  // Empties a sent note's box, unless more has been typed meanwhile.
  function noteSent(own, id, text) {
    if (drafts.notes[own] === text) drafts.notes[own] = '';
    const box = document.getElementById('rb-notes');
    if (box && selected === id && box.value === text) box.value = '';
  }

  function renderReview(d) {
    const slug = d.slug, own = draftKey(slug), id = selected, go = actor();
    const section = el('div', { class: 'rb-section' }, el('h4', { text: 'Your review' }));
    const playtested = el('input', { type: 'checkbox', checked: d.playtested });
    const approved = el('input', { type: 'checkbox', checked: d.approved });
    const save = () => go(`branches/${slug}/mark`, { playtested: playtested.checked, approved: approved.checked });
    playtested.addEventListener('change', save);
    approved.addEventListener('change', save);
    section.append(el('p', {}, el('label', {}, playtested, ' Playtested'), '   ', el('label', {}, approved, ' Approved locally (merging to main is still a separate step)')));

    // The row's "Looks good" with this copy's box unticked was said for the feature's own folder.
    if (rowOf(selected).looksGood && !d.approved) {
      section.append(el('p', {}, chip('Looks good', 'ok'), ' Said for the work in the feature\'s own folder. It is not an approval of this pulled copy.'),
        el('div', { class: 'rb-actions' }, el('button', { type: 'button', id: 'rb-unapprove', text: 'Take back “Looks good”',
          onclick: () => go(`branches/${slug}/mark`, { takeBack: true }) })));
    }

    if (d.uncommitted.length) {
      const msg = el('input', { type: 'text', id: 'rb-commit-message', placeholder: 'Commit message' });
      msg.value = drafts.commit[own] || '';
      msg.addEventListener('input', () => { drafts.commit[own] = msg.value; });
      section.append(el('div', { class: 'rb-message' }, el('p', { text: 'Uncommitted changes in this branch folder: ' + d.uncommitted.join(', ') }),
        el('div', { class: 'rb-actions' }, msg,
          el('button', { type: 'button', text: 'Commit them', onclick: async () => {
            if (!msg.value.trim()) return;
            const r = await go(`branches/${slug}/commit`, { message: msg.value });
            if (r && r.ok) drafts.commit[own] = '';
          } }),
          el('button', { type: 'button', class: 'danger', text: 'Throw them away', onclick: () => go(`branches/${slug}/throw-away`, { confirm: true }, 'Throw away the uncommitted changes in this branch folder? This cannot be undone.') }))));
    }

    const notes = el('textarea', { id: 'rb-notes', placeholder: 'Playtest notes: where, when, what you were doing and how it felt.' });
    notes.value = drafts.notes[own] || '';
    notes.addEventListener('input', () => { drafts.notes[own] = notes.value; });
    const willPush = d.localCommits.length ? el('p', { class: 'muted', text: 'Sending also pushes: ' + d.localCommits.map(c => c.subject).join('; ') }) : null;
    section.append(...[el('h4', { text: 'Playtest notes' }),
      d.notesError ? el('div', { class: 'rb-message error', text: 'Not sent yet: ' + d.notesError }) : null,
      notes, willPush,
      el('div', { class: 'rb-actions' },
        el('button', { type: 'button', class: 'primary', text: 'Send notes', disabled: !!d.uncommitted.length || d.status === 'gone', onclick: () => {
          const text = notes.value;
          if (text.trim()) go(`branches/${slug}/notes`, { text }, null, answer => { if (answer.sent !== false) noteSent(own, id, text); });
        } }),
        d.localCommits.length ? el('button', { type: 'button', text: 'Retry sending', onclick: () => go(`branches/${slug}/notes`, { retry: true }) }) : null)].filter(Boolean));
    if (d.notes) section.append(el('details', { open: !!drafts.notesOpen, ontoggle: e => { drafts.notesOpen = e.target.open; } }, el('summary', { text: 'Notes on the branch so far' }), el('div', { class: 'rb-log', text: d.notes })));
    return section;
  }

  // Notes and "Looks good" with no pulled copy: they go to the feature's own folder, with no git command.
  function folderReview(d, slug, ready) {
    const key = draftKey(slug), id = selected, go = actor();
    const notes = el('textarea', { id: 'rb-notes', 'aria-label': 'Notes', placeholder: 'Notes: where, when, what you were doing and how it felt.' });
    notes.value = drafts.notes[key] || '';
    notes.addEventListener('input', () => { drafts.notes[key] = notes.value; });
    const mark = (playtested, approved) => go(`branches/${slug}/mark`, { playtested, approved });
    const section = el('div', { class: 'rb-section', id: 'rb-review' }, el('h4', { text: 'Your review' }));
    if (d.approved) {
      section.append(el('p', {}, chip('Looks good', 'ok'), ' Ask its session to merge it. This ends if the work changes.'),
        el('div', { class: 'rb-actions' }, el('button', { type: 'button', id: 'rb-unapprove', text: 'Take back “Looks good”', onclick: () => go(`branches/${slug}/mark`, { takeBack: true }) })));
    } else if (ready) {
      section.append(el('div', { class: 'rb-actions' }, el('button', { type: 'button', id: 'rb-approve', class: 'primary', text: 'Looks good', onclick: () => mark(true, true) })),
        el('p', { class: 'muted', text: 'Remembered for the work as it is now. It never merges.' }));
    }
    section.append(notes, el('div', { class: 'rb-actions' }, el('button', { type: 'button', id: 'rb-send', text: 'Send notes', onclick: async () => {
      const text = notes.value;
      if (!text.trim()) return;
      const r = await go(`branches/${slug}/notes`, { text }, null, () => noteSent(key, id, text));
      if (r && r.ok && selected === id) { message = { text: `Note added to docs/features/${slug}/playtest-notes.md in ${r.data.folder}. Its agent reads it when it next looks.` }; render(); }
    } })), el('p', { class: 'muted', text: `Added to docs/features/${slug}/playtest-notes.md in ${d.notesFolder}. Nothing is committed.` }));
    if (d.notes) section.append(el('details', { open: !!drafts.notesOpen, ontoggle: e => { drafts.notesOpen = e.target.open; } }, el('summary', { text: 'Notes so far' }), el('div', { class: 'rb-log', text: d.notes })));
    return section;
  }

  async function discard(go, slug) {
    const r = await go(`branches/${slug}/discard`, {}, `Remove your local copy of review/${slug}? The branch on the remote stays.`);
    if (r && r.data && r.data.error === 'unsent commits') {
      const list = r.data.commits.map(c => c.subject).join('\n');
      if (window.confirm('These commits were never pushed and will be lost:\n' + list + '\n\nDiscard anyway?')) go(`branches/${slug}/discard`, { force: true });
    }
  }

  function renderMessage() {
    const box = el('div', { class: 'rb-message' + (message.error ? ' error' : ''), text: message.text });
    const data = message.data || {};
    if (data.files) box.append(el('div', { text: 'Files: ' + data.files.join(', ') }));
    if (data.commits) box.append(el('div', { text: 'Commits not on any remote: ' + data.commits.map(c => c.sha + ' ' + c.subject).join('; ') }));
    if (data.error === 'uncommitted changes') box.append(el('div', { text: 'Commit them or throw them away under Your review, then try again.' }));
    return box;
  }

  function renderJob() {
    const holder = document.getElementById('rb-job');
    if (!holder) return;
    holder.textContent = '';
    // Only the latest job has a log, so take whichever view holds it.
    const here = local && local.ready;
    const d = detail || (here && here.lastLog.length ? here : merged || here);
    const shown = job || (d && d.lastLog && d.lastLog.length ? { state: (d.lastJob || {}).state, kind: (d.lastJob || {}).kind, lines: d.lastLog, slug: d.slug } : null);
    if (!shown) { holder.append(el('p', { class: 'rb-empty', text: 'No job yet.' })); return; }
    const go = actor();
    const head = el('p', {}, chip(({ 'main-tests': 'integ tests', 'main-play': 'demo slice', 'here-tests': 'tests', 'here-play': 'play' }[shown.kind] || shown.kind || 'job') + ': ' + (shown.state || ''), shown.state === 'passed' ? 'ok' : shown.state === 'running' ? 'warn' : 'bad'),
      el('span', { class: 'muted', text: shown.kind === 'setup' ? ' review clone' : (shown.kind || '').startsWith('main-') ? ` ${shown.slug} on main` : (shown.kind || '').startsWith('here-') ? ` ${shown.slug}, in its own folder` : ' review/' + shown.slug }));
    if (shown.state === 'running' && shown.kind !== 'setup') head.append(' ', el('button', { type: 'button', text: 'Cancel', onclick: () => go('job/cancel') }));
    const log = el('div', { class: 'rb-log', text: (shown.lines || []).join('\n') });
    holder.append(head, log);
    log.scrollTop = log.scrollHeight;
  }

  function start() {
    if (started) return;
    started = true;
    loadToken().catch(() => {}).then(() => loadBuilds(true));
    const shown = () => showing || liveView;
    setInterval(() => { if (shown() && !document.hidden) loadBuilds(); }, VISIBLE_REFRESH_MS);
    // In the background, only often enough for the badge and alerts.
    setInterval(() => { if (document.hidden ? shown() : !shown()) loadBuilds(); }, LIST_REFRESH_MS);
  }

  window.RemoteBuilds = {
    el, chip, projectChip, stageChips, api, loadToken, whenFree,  // for roadmap.js, sessions.js and projects.js
    needsYou, openOnly, agoText, keyOf, filesAt,
    needs: needsList,  // every project's, whatever the selector shows
    needsCount,
    slugOf, gateBar, shortStage, statusLine: stageText, finishedDay, dayText, copyButton, paint, keptFold,
    data: () => ({ projects, rows, unlisted, plan }),
    // The address #builds/<project>/<name>: its row, or what the roadmap says of it.
    route(key, slug) {
      const row = rowFor(key, slug);
      select(row ? row.id : `plan:${key}/${slug}`);
    },
    // Home's "All finished work": Builds with its Done list open.
    showDone() {
      drafts.open.done = true;
      location.hash = '#builds';
      back();
    },
    openPlanned(key, slug) { location.hash = `#builds/${encodeURIComponent(key)}/${encodeURIComponent(slug)}`; },
    // Home, Board and Projects refresh as often as Builds while they are in front.
    live(isLive) {
      if (isLive && !liveView) loadBuilds(true);
      liveView = isLive;
    },
    // The selector changed. A feature open from a project it now hides is closed.
    filterChanged() {
      if (selected && !shows(selectedKey())) back();
      else if (root.firstChild) render();
    },
    reload: () => loadBuilds(true),
    open(id) { location.hash = '#builds'; select(id); },
    openSlug(slug, key) {
      location.hash = '#builds';
      if (!selectSlug(slug, key) && !rows.length) wanted = [slug, key];
    },
    // For sessions.js, after each answer: the badges, title, notifications and the rows' session marks.
    updateAlerts() {
      updateAlerts();
      for (const page of [window.Home, window.Board]) if (page) page.changed();
      if (root.firstChild) redrawChanged();
    },
    visible(isVisible) {
      showing = isVisible;
      start();
      if (isVisible) render();
    },
  };
  // Start polling on any view, so the badge and alerts work while reading docs.
  start();
})();
