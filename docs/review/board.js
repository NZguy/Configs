// The Board view of docs/index.html#board: a column for each stage. View only: a card opens on Builds.
// A feature with a row is drawn from the row, and one without from the roadmap, so each has one card.
(function () {
  'use strict';

  const FIRST = 4;  // of Planned and Done, before the rest folds
  const B = window.RemoteBuilds;
  const { el, chip } = B;
  const root = document.getElementById('view-board');
  const COLUMNS = { planned: 'planned', designing: 'design', 'awaiting-approval': 'design', approved: 'design', building: 'building',
    'ready-for-review': 'review', done: 'done', parked: 'off', dropped: 'off' };
  let showing = false;

  const shows = key => !window.ProjectFilter || window.ProjectFilter.shows(key);

  function cards() {
    const { rows, plan } = B.data();
    const sessions = window.Sessions ? window.Sessions.list() : [];
    const found = rows.map(row => {
      const s = row.shown;
      const column = COLUMNS[s && s.stage] || (['done', 'small-change'].includes(row.group) ? 'done' : 'building');
      const key = B.keyOf(row);
      const session = sessions.find(x => x.project === key && x.feature && x.feature.slug === B.slugOf(row) && x.group === 'working');
      return { id: row.id, key, column, title: row.title, row, status: s, session, day: column === 'done' ? B.finishedDay(row) : null, open: () => B.open(row.id) };
    });
    // The roadmap's, and work on main that is on no epic.
    const listed = plan ? [...plan.epics.flatMap(e => e.features.map(f => [e.key, e.title, f])), ...plan.other.map(f => [f.key, null, f])] : [];
    for (const [key, epic, f] of listed.filter(([, , f]) => !f.row)) {
      const day = f.merged ? new Date(f.merged + 'T00:00:00') : null;
      found.push({ id: `${key}/${f.slug}`, key, column: COLUMNS[f.shown.stage] || 'planned', title: f.title, status: f.shown,
        epic, next: f.next_up, day, open: () => B.openPlanned(key, f.slug) });
    }
    return found;
  }

  // One line: the block, else what you have to do, else its session, else the next step.
  function said(c) {
    const s = c.status || {};
    if (c.column === 'planned') return c.epic ? el('span', { class: 'muted', text: c.epic }) : null;
    if (c.column === 'done') return c.day && !isNaN(c.day) ? el('span', { class: 'muted', text: B.dayText(c.day) }) : null;
    if (s.blocked) return el('span', {}, el('strong', { class: 'rb-blocked', text: 'Blocked. ' }), s.blocked);
    if (c.row && B.needsYou(c.row)) {
      return el('span', {}, el('strong', { text: 'You: ' }), c.row.looksGood ? 'ask its session to merge it.' : s.stage === 'awaiting-approval' ? 'approve the design.'
        : B.openOnly(c.row) ? 'read its acceptance page and try it.' : 'test and play it.');
    }
    if (c.session) return el('span', { class: 'muted' }, el('span', { class: 'bd-dot', text: '● ' }), `“${c.session.name}” working`);
    if (c.column === 'off') return s.reason ? el('span', { class: 'muted', text: s.reason }) : null;
    return s.next ? el('span', { class: 'muted', text: 'Next: ' + s.next }) : c.epic ? el('span', { class: 'muted', text: c.epic }) : null;
  }

  function card(c) {
    const project = B.data().projects.find(p => p.key === c.key);
    return el('button', { type: 'button', id: 'bd-' + c.id, class: 'bd-card' + (c.row && B.needsYou(c.row) ? ' bd-need' : ''), onclick: c.open },
      project ? B.projectChip(c.key, project.name) : null, el('span', { class: 'rb-title', text: c.title }),
      c.column === 'off' ? chip(c.status.label || c.status.stage, '') : null, c.row && c.row.looksGood ? chip('Looks good', 'ok') : null, said(c),
      c.column === 'building' ? B.gateBar(c.status) : null);
  }

  function column(name, found, folded) {
    const first = folded ? found.slice(0, FIRST) : found, rest = found.slice(first.length);
    return el('section', { class: 'bd-col', 'aria-label': name }, el('h2', { text: `${name} (${found.length})` }), ...first.map(card),
      rest.length ? B.keptFold('bd-more-' + name.split(',')[0].replace(' ', '-'), `${rest.length} ${folded}`, rest.map(card)) : null);
  }

  function draw() {
    const all = cards(), shown = all.filter(c => shows(c.key));
    const of = name => shown.filter(c => c.column === name);
    const newest = (a, b) => (b.day && !isNaN(b.day) ? +b.day : 0) - (a.day && !isNaN(a.day) ? +a.day : 0);
    const off = of('off');
    B.paint(root, [
      ...(window.ProjectFilter ? window.ProjectFilter.line(all.length - shown.length, 'item') : []),
      el('div', { class: 'bd-top muted' }, el('span', { text: 'Click a card to open it on Builds.' }),
        off.length ? B.keptFold('bd-off', `Parked and dropped (${off.length})`, [el('div', { class: 'bd-cols' }, ...off.map(card))]) : null),
      el('div', { class: 'bd-cols' },
        column('Planned, next', of('planned').sort((a, b) => !!b.next - !!a.next), 'more'),
        column('Design', of('design')), column('Building', of('building')), column('Your review', of('review')),
        column('Done', of('done').sort(newest), 'older')),
    ]);
  }

  window.Board = {
    changed() { if (showing) draw(); },
    visible(isVisible) {
      showing = isVisible;
      root.hidden = !isVisible;
      if (isVisible) draw();
    },
  };
})();
