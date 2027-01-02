// Home, the start page of docs/index.html#home: what needs you, what is being worked on, and what finished.
// It is drawn from the answers Builds, Roadmap and Sessions already give. Every value is shown with textContent.
(function () {
  'use strict';

  const NEXT_UP = 1;  // for each project
  const FINISHED = 8;
  const PROJECTS = 6;
  const B = window.RemoteBuilds;
  const { el, chip } = B;
  const root = document.getElementById('view-home');
  let showing = false;

  const shows = key => !window.ProjectFilter || window.ProjectFilter.shows(key);
  const project = key => { const p = B.data().projects.find(x => x.key === key); return p ? B.projectChip(key, p.name) : null; };
  const working = (sessions, key, slug) => sessions.find(s => s.group === 'working' && s.project === key && s.feature && s.feature.slug === slug);

  // How long ago, in one unit: "20 minutes".
  function since(seconds) {
    const s = Math.max(0, Date.now() / 1000 - seconds);
    const [n, unit] = s < 60 ? [0, ''] : s < 3600 ? [s / 60, 'minute'] : s < 86400 ? [s / 3600, 'hour'] : [s / 86400, 'day'];
    return unit ? `${Math.floor(n)} ${unit}${Math.floor(n) === 1 ? '' : 's'}` : 'less than a minute';
  }

  const when = seconds => seconds ? el('span', { class: 'muted hm-when', text: since(seconds) }) : null;

  function head(key, title, chips, at) {
    return el('span', { class: 'rb-meta' }, project(key), el('span', { class: 'rb-title', text: title }), ...chips, when(at));
  }

  const line = (start, text) => el('span', {}, el('strong', { text: start + ' ' }), text);

  function needCard(row) {
    const s = row.shown || {};
    const ready = row.group === 'ready';
    const ask = s.blocked ? line('Question:', `“${s.blocked}”`)
      : line('You:', row.looksGood ? 'ask its session to merge it.' : s.stage === 'awaiting-approval' ? 'read the design and approve it in its session.'
        : B.openOnly(row) ? 'read its acceptance page and try it, then say what to change.' : 'test and play it, then say what to change.');
    const chips = [...(s.blocked ? [chip('Blocked', 'bad')] : B.shortStage(row.shown)), row.looksGood ? chip('Looks good', 'ok') : null].filter(Boolean);
    return el('button', { type: 'button', class: 'hm-card', id: 'hm-need-' + row.id, onclick: () => B.open(row.id) },
      head(B.keyOf(row), row.title, chips, s.updated && Date.parse(s.updated) / 1000), ask,
      el('span', { class: 'hm-go', text: ready && !s.blocked ? 'Test and play' : 'Open' }));
  }

  function sessionCard(x) {
    return el('button', { type: 'button', class: 'hm-card', id: 'hm-need-' + x.id, onclick: () => { location.hash = '#sessions'; } },
      head(x.project, `Session “${x.name}”`, [chip('Needs you', 'warn')], x.since),
      x.waitingFor ? el('span', { text: 'Waits for: ' + x.waitingFor }) : null, el('span', { class: 'hm-go', text: 'Open' }));
  }

  function workingCard(s, rows) {
    const f = s.feature;
    const row = f && rows.find(r => B.keyOf(r) === s.project && B.slugOf(r) === f.slug);
    const status = row && row.shown;
    const next = (status && status.next) || (f && f.next);
    const open = () => { if (row) B.open(row.id); else if (f) B.openSlug(f.slug, s.project); else location.hash = '#sessions'; };
    return el('button', { type: 'button', class: 'hm-card', id: 'hm-work-' + s.id, onclick: open },
      head(s.project, f ? f.title : `Session “${s.name}”`, B.shortStage(status), null),
      el('span', { class: 'muted' }, el('span', { class: 'bd-dot', text: '● ' }), (f ? `Session “${s.name}” working` : 'Working') + (s.since ? `, ${since(s.since)}` : '')),
      next ? el('span', {}, el('span', { class: 'muted', text: 'Next: ' }), next) : null,
      B.gateBar(status));
  }

  // The first planned feature the roadmap flags in each project.
  function nextUp(plan) {
    const taken = {}, found = [];
    for (const epic of plan ? plan.epics : []) {
      for (const f of epic.features.filter(x => x.next_up)) {
        taken[epic.key] = (taken[epic.key] || 0) + 1;
        if (taken[epic.key] <= NEXT_UP) found.push({ key: epic.key, epic, f });
      }
    }
    return found;
  }

  function nextCard({ key, epic, f }, rows) {
    const row = rows.find(r => B.keyOf(r) === key && B.slugOf(r) === f.slug);
    return el('button', { type: 'button', class: 'hm-card', id: `hm-next-${key}-${f.slug}`, onclick: () => row ? B.open(row.id) : B.openPlanned(key, f.slug) },
      el('span', { class: 'rb-meta' }, el('span', { class: 'rb-title', text: f.title }), project(key), el('span', { class: 'muted hm-when', text: `next in ${epic.title}` })));
  }

  function finishedRow([row, day]) {
    return el('button', { type: 'button', class: 'hm-row', id: 'hm-done-' + row.id, onclick: () => B.open(row.id) },
      el('span', { class: 'rb-title', text: row.title }), project(B.keyOf(row)), el('span', { class: 'muted', text: day ? B.dayText(day) : '' }));
  }

  // Each shown project with what is going on in it, the busiest first.
  function summary(projects, sessions) {
    const found = projects.map(p => {
      const need = B.needsCount(p.key);
      const work = sessions.filter(s => s.group === 'working' && s.project === p.key).length;
      return { p, need, work };
    }).sort((a, b) => (b.need + b.work) - (a.need + a.work) || b.need - a.need || a.p.name.localeCompare(b.p.name));
    const row = ({ p, need, work }) => el('a', { class: 'hm-row', id: 'hm-project-' + p.key, href: '#projects' }, project(p.key),
      el('span', { class: 'muted', text: [work ? `${work} working` : null, need ? `${need} ${need === 1 ? 'needs' : 'need'} you` : null,
        p.state === 'problem' ? 'has a problem' : null].filter(Boolean).join(', ') || (p.state === 'reading' ? 'reading' : 'quiet') }));
    const rest = found.slice(PROJECTS);
    return [el('h2', { text: found.length > PROJECTS ? `Projects, busiest ${PROJECTS} of ${found.length}` : 'Projects' }),
      el('div', { class: 'hm-rows' }, ...found.slice(0, PROJECTS).map(row)),
      rest.length ? B.keptFold('hm-more-projects', `${rest.length} more`, [el('div', { class: 'hm-rows' }, ...rest.map(row))]) : null];
  }

  function draw() {
    const { projects, rows, unlisted, plan } = B.data();
    const everything = B.needs();
    const alerts = window.Sessions ? window.Sessions.alerts() : { unreadable: false };
    const sessions = window.Sessions ? window.Sessions.list() : [];
    const needRows = everything.rows.filter(r => shows(B.keyOf(r))), needSessions = everything.sessions.filter(s => shows(s.project));
    const atWork = sessions.filter(s => s.group === 'working'), workShown = atWork.filter(s => shows(s.project));
    const next = nextUp(plan), nextShown = next.filter(n => shows(n.key));
    const done = rows.filter(r => ['done', 'small-change'].includes(r.group)).map(r => [r, B.finishedDay(r)]);
    const doneShown = done.filter(([r]) => shows(B.keyOf(r)));
    const dated = doneShown.filter(([, day]) => day && !isNaN(day)).sort((a, b) => b[1] - a[1]);
    const lately = dated.slice(0, FINISHED);
    const hidden = (everything.rows.length - needRows.length) + (everything.sessions.length - needSessions.length)
      + (atWork.length - workShown.length) + (next.length - nextShown.length) + (done.length - doneShown.length);
    const reading = projects.some(p => !p.hidden && p.state === 'reading');
    const first = el('div', {}, el('h2', { text: `Needs you (${needRows.length + needSessions.length})` }),
      ...needRows.map(needCard), ...needSessions.map(sessionCard),
      needRows.length + needSessions.length ? null : el('p', { class: 'muted', text: reading ? 'Reading...' : 'Nothing needs you.' }),
      unlisted.length ? el('h2', { text: 'Not in your projects' }) : null,
      ...unlisted.map((u, i) => el('div', { class: 'hm-card' },
        el('span', { class: 'rb-meta' }, el('span', { class: 'rb-title', text: u.folder.split(/[\\/]/).filter(Boolean).pop() }),
          el('span', { class: 'muted', text: `last report ${since(u.lastReport)} ago` })),
        el('span', { class: 'muted', text: `${u.folder}. View only.` }),
        el('button', { type: 'button', id: 'hm-add-' + i, 'data-folder': u.folder, text: 'Add this folder' }))));
    const second = el('div', {}, el('h2', { text: `Working now (${workShown.length})` }),
      alerts.unreadable ? el('p', { class: 'muted', text: 'The sessions can’t be read, so none are shown.' }) : null,
      ...workShown.map(s => workingCard(s, rows)),
      !workShown.length && !alerts.unreadable ? el('p', { class: 'muted', text: 'No session is working.' }) : null,
      nextShown.length ? el('h2', { text: 'Next up on the roadmaps' }) : null,
      ...nextShown.map(n => nextCard(n, rows)));
    const third = el('div', {}, el('h2', { text: 'Finished lately' }),
      lately.length ? el('div', { class: 'hm-rows' }, ...lately.map(finishedRow)) : el('p', { class: 'muted', text: 'Nothing finished lately.' }),
      doneShown.length ? el('button', { type: 'button', class: 'hm-row', id: 'hm-all-done', onclick: () => B.showDone(), text: `All finished work (${doneShown.length})` }) : null,
      ...summary(projects.filter(p => !p.hidden && shows(p.key)), sessions));
    B.paint(root, [...(window.ProjectFilter ? window.ProjectFilter.line(hidden, 'item') : []), el('div', { class: 'hm-cols' }, first, second, third)]);
  }

  // Bound once to the page, as a redraw may wait for the pointer and these need more than their row's name.
  root.addEventListener('click', e => {
    const button = e.target.closest('[data-folder]');
    if (button) window.Projects.offer(button.dataset.folder);
  });

  window.Home = {
    changed() { if (showing) draw(); },
    visible(isVisible) {
      showing = isVisible;
      root.hidden = !isVisible;
      if (isVisible) draw();
    },
  };
})();
