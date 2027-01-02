// Sessions view for docs/index.html#sessions: the Claude sessions on this PC, and which ones need you.
// Asks on every view, because the badge, the alerts and the marks in Builds come from here. Uses the helpers of builds.js.
// Every value is shown with textContent, never as HTML.
(function () {
  'use strict';

  const ROUTE = '/api/v1/sessions';
  const REFRESH_MS = 10000;
  const STALE_SECONDS = 30;
  const GROUPS = [['needs-you', 'Needs you'], ['finished', 'Finished'], ['working', 'Working'], ['idle', 'Idle']];
  const TONES = { 'needs-you': 'warn', finished: 'ok', working: 'loc' };  // the chip colours of builds.css
  const MARKED = ['needs-you', 'finished', 'working'];  // the most urgent first
  const { el, chip, projectChip, api, loadToken, openSlug, whenFree } = window.RemoteBuilds;
  const root = document.getElementById('view-sessions');
  let showing = false;
  let answer = null;    // the newest answer, and when it came
  let good = null;      // the same, while the newest one holds a list that was read
  let failed = false;   // the newest request got no answer
  let reading = false;  // the tab is back with an old answer
  let asked = 0, answered = 0;

  // Seconds since the server last read the list, as far as an answer tells.
  // A clock that moved backwards counts as time passed too, so it can't keep an old list looking fresh.
  function age(from) { return from && from.data.age != null ? from.data.age + Math.abs(Date.now() - from.at) / 1000 : null; }

  // What may be shown: the sessions, or why there is no list. Never an old state as current.
  function view() {
    if (failed) {
      const old = age(good);
      if (old == null || old > STALE_SECONDS) return { error: 'The docs server is not answering', age: old };
    } else if (answer && !answer.data.ok) return { error: answer.data.error, age: age(answer) };
    if (reading || !good || age(good) > STALE_SECONDS) return { reading: true };  // the PC slept with the tab in view
    return { sessions: good.data.sessions };
  }

  async function load() {
    const mine = ++asked;
    if (good && age(good) > STALE_SECONDS) update();  // take the old states off the screen while asking
    let data = null;
    try {
      const r = await api('GET', ROUTE, null, AbortSignal.timeout(REFRESH_MS));
      if (r.ok) data = r.data;
    } catch (e) { /* no answer */ }
    if (mine < answered) return;  // a newer request was answered first
    answered = mine;
    failed = !data;
    if (data) {
      answer = { data, at: Date.now() };
      good = data.ok ? answer : null;
      reading = false;
    }
    update();
  }

  function update() {
    if (showing) draw();
    window.RemoteBuilds.updateAlerts();
  }

  function duration(since) {
    const s = Math.max(0, Date.now() / 1000 - since);
    const [n, unit] = s < 60 ? [0, ''] : s < 3600 ? [s / 60, 'minute'] : s < 86400 ? [s / 3600, 'hour'] : [s / 86400, 'day'];
    return unit ? `${Math.floor(n)} ${unit}${Math.floor(n) === 1 ? '' : 's'}` : 'less than a minute';
  }

  async function markSeen(s) {
    try {
      const send = () => api('POST', ROUTE + '/seen', { id: s.id, since: s.since });
      if ((await send()).status === 403) {  // the server was restarted, so it has a new token
        await loadToken();
        await send();
      }
    } catch (e) { /* the next answer says how things are */ }
    load();
  }

  function row(s, label) {
    let state = label;
    // "at least less than a minute" says nothing, so a start that isn't known shows no time until a minute has passed.
    if (s.since != null && !(s.atLeast && Date.now() / 1000 - s.since < 60)) state += `, ${s.atLeast ? 'at least ' : ''}${duration(s.since)}`;
    const f = s.feature;
    const project = window.RemoteBuilds.data().projects.find(p => p.key === s.project);
    return el('div', { class: 'ss-row' + (s.group === 'needs-you' ? ' ss-need' : '') },
      el('div', { class: 'rb-meta' }, el('strong', { text: s.name }), project ? projectChip(project.key, project.name) : null, chip(state, TONES[s.group]),
        s.running ? null : chip('Not running', ''), s.note ? chip(s.note, 'warn') : null),
      el('div', {}, f ? el('a', { id: 'ss-feature-' + s.id, href: '#builds', text: f.title, onclick: e => { e.preventDefault(); openSlug(f.slug, s.project); } })
        : el('span', { class: 'muted', text: 'No feature' })),
      f && f.next ? el('div', { text: 'Next: ' + f.next }) : null,
      s.waitingFor ? el('div', { text: 'Waits for: ' + s.waitingFor }) : null,
      s.group === 'finished' ? el('button', { type: 'button', id: 'ss-seen-' + s.id, text: 'Mark seen', onclick: () => markSeen(s) }) : null);
  }

  function draw() { whenFree('sessions', drawNow); }

  function drawNow() {
    const active = document.activeElement && root.contains(document.activeElement) && document.activeElement.id;
    const now = view();
    root.textContent = '';
    if (now.error) {
      const last = now.age == null ? '' : ` Last read ${now.age < 60 ? 'less than a minute' : duration(Date.now() / 1000 - now.age)} ago.`;
      root.append(el('div', { class: 'rb-message error', text: `Can't read Claude's list of sessions, so no state is shown. ${now.error}.${last}` }));
    } else if (now.reading) {
      root.append(el('p', { class: 'rb-empty', text: 'Reading...' }));
    } else {
      root.append(el('p', { class: 'muted', text: `Read ${Math.round(age(good))} seconds ago` }));
      if (!now.sessions.length) root.append(el('p', { class: 'rb-empty', text: 'No Claude sessions on this PC' }));
      const shown = now.sessions.filter(s => !window.ProjectFilter || window.ProjectFilter.shows(s.project));
      if (window.ProjectFilter) root.append(...window.ProjectFilter.line(now.sessions.length - shown.length, 'session'));
      for (const [group, label] of GROUPS) {
        const found = shown.filter(s => s.group === group);
        if (found.length) {
          root.append(el('section', { class: 'rb-group-rows', 'aria-label': label },
            el('h2', { text: `${label} (${found.length})` }), ...found.map(s => row(s, label))));
        }
      }
    }
    const again = active && document.getElementById(active);
    if (again) again.focus({ preventScroll: true });
  }

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) return;
    if (good && age(good) > STALE_SECONDS) { reading = true; update(); }
    load();
  });
  setInterval(load, REFRESH_MS);

  window.Sessions = {
    changed() { if (showing) draw(); },
    // For Home and Board: every session of the newest list that may be shown.
    list() { return view().sessions || []; },
    visible(isVisible) {
      showing = isVisible;
      if (isVisible) draw();
    },
    // For the badge and notifications in builds.js.
    alerts() {
      const now = view();
      return { needs: (now.sessions || []).filter(s => s.group === 'needs-you'), unreadable: !!now.error };
    },
    // For the rows in builds.js: the most urgent state of the sessions on a project's feature, or null.
    markFor(slug, project) {
      const found = (view().sessions || []).filter(s => s.project === project && s.feature && s.feature.slug === slug);
      return MARKED.find(group => found.some(s => s.group === group)) || null;
    },
  };
  load();
})();
