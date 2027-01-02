// The project selector at the top right of docs/index.html: which projects the pages show. The browser remembers it.
// The counts on it, the menu badges and alerts cover every project. A page says how much the filter hides.
// Every value is shown with textContent, never as HTML.
(function () {
  'use strict';

  const KEY = 'projectFilterOff';  // the keys switched off, so a project added later is shown
  const { el } = window.RemoteBuilds;
  const button = document.getElementById('pf-button');
  const panel = document.getElementById('pf-panel');
  let off = new Set(read());
  let search = '';
  let drawn = null;

  function read() {
    try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (e) { return []; }
  }

  function shows(key) { return !key || !off.has(key); }

  function set(keys) {
    off = new Set(keys);
    try { localStorage.setItem(KEY, JSON.stringify([...off])); } catch (e) { /* private mode */ }
    draw();
    window.RemoteBuilds.filterChanged();
    for (const page of [window.Roadmap, window.Sessions, window.Projects, window.Home, window.Board]) if (page) page.changed();
    if (window.drawDocs) window.drawDocs();
  }

  // What a page says when the filter hides some of it, as the nodes to put there.
  function line(n, one, many) {
    if (!n) return [];
    return [el('p', { class: 'pf-line' }, `The project filter hides ${n} ${n === 1 ? one : many || one + 's'}. `,
      el('button', { type: 'button', class: 'pf-link', text: 'Show all projects', onclick: () => set([]) }))];
  }

  function listed() {
    const needs = window.RemoteBuilds.needs();
    const count = key => needs.rows.filter(r => window.RemoteBuilds.keyOf(r) === key).length + needs.sessions.filter(s => s.project === key).length;
    return window.RemoteBuilds.data().projects.filter(p => !p.hidden).map(p => ({ key: p.key, name: p.name, needs: count(p.key) }))
      .sort((a, b) => (b.needs > 0) - (a.needs > 0) || a.name.localeCompare(b.name));
  }

  const badge = n => n ? el('span', { class: 'badge', text: String(n) }) : null;

  function draw() {
    const all = listed();
    const needs = window.RemoteBuilds.needs();
    const total = needs.rows.length + needs.sessions.length;
    const now = JSON.stringify([all, total, [...off], search]);
    if (now === drawn) return;
    drawn = now;
    const on = all.filter(p => shows(p.key));
    button.replaceChildren(...[on.length === all.length ? 'All projects' : `${on.length} of ${all.length} projects`,
      badge(total), el('span', { 'aria-hidden': 'true', text: ' ▾' })].filter(Boolean));
    button.classList.toggle('pf-some', on.length !== all.length);
    const box = panel.querySelector('input[type=search]');
    box.placeholder = `Search ${all.length} project${all.length === 1 ? '' : 's'}...`;
    panel.querySelector('.pf-count').textContent = `${on.length} shown · counts are what needs you`;
    const focus = panel.contains(document.activeElement) && document.activeElement.id;
    const found = all.filter(p => p.name.toLowerCase().includes(search.toLowerCase()));
    panel.querySelector('ul').replaceChildren(...found.map(p => {
      const tick = el('input', { type: 'checkbox', id: 'pf-tick-' + p.key, checked: shows(p.key), onchange: () =>
        set(tick.checked ? [...off].filter(k => k !== p.key) : [...off, p.key]) });
      return el('li', {}, el('label', {}, tick, el('span', { class: 'pf-name', text: p.name })),
        el('button', { type: 'button', id: 'pf-only-' + p.key, class: 'pf-link pf-only', text: 'Only this one', onclick: () =>
          set(all.filter(x => x.key !== p.key).map(x => x.key)) }), badge(p.needs));
    }));
    if (!found.length) panel.querySelector('ul').append(el('li', { class: 'muted', text: 'No project has that name.' }));
    const again = focus && document.getElementById(focus);
    if (again) again.focus({ preventScroll: true });
  }

  panel.append(
    el('input', { type: 'search', id: 'pf-search', 'aria-label': 'Search projects', autocomplete: 'off', oninput: e => { search = e.target.value.trim(); draw(); } }),
    el('div', { class: 'pf-top' },
      el('button', { type: 'button', id: 'pf-all', class: 'pf-link', text: 'All', onclick: () => set([]) }),
      el('button', { type: 'button', id: 'pf-none', class: 'pf-link', text: 'None', onclick: () => set(listed().map(p => p.key)) }),
      el('span', { class: 'muted pf-count' })),
    el('ul', {}),
    el('p', { class: 'muted', text: 'Projects that need you are listed first, then by name.' }));

  window.ProjectFilter = { shows, line, draw, state: () => [...off].sort().join(' ') };
  draw();
})();
