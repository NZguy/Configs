// Projects view for docs/index.html#projects: add a folder (looked at first, its commands listed), remove and add back,
// and what each project is doing or why it can't be read. Uses the helpers and the builds answer of builds.js.
// Every value is shown with textContent, never as HTML.
(function () {
  'use strict';

  const { el, chip, projectChip, api, loadToken, reload, data, needsCount, openOnly, whenFree } = window.RemoteBuilds;
  const root = document.getElementById('view-projects');
  const GUIDE = '/dashboard/docs/add-a-project.md';
  let showing = false;
  let drawn = null;
  let removedOpen = false;  // the "Removed from the list" fold, kept across redraws
  let typed = '';       // the folder in the box, kept across refreshes
  let found = null;     // what a look at that folder gave, waiting to be confirmed
  let problem = null;   // why the last step did not work
  let done = null;      // what the last step did
  let busy = false;

  async function post(body) {
    await loadToken();  // the server may have been restarted since
    try {
      return await api('POST', 'projects', body);
    } catch (e) {
      return { ok: false, data: { error: 'The docs server is not answering.' } };
    }
  }

  async function step(body, then) {
    if (busy) return;
    busy = true;
    problem = null;
    done = null;
    draw();
    const r = await post(body);
    busy = false;
    if (r.ok) then(r.data);
    else problem = r.data.error || 'That did not work';
    draw();
    if (r.ok && !body.check) await reload();
  }

  const look = () => { found = null; step({ folder: typed, check: true }, d => { found = d; }); };
  const add = () => {
    const name = found.name;
    step({ folder: found.folder }, () => { found = null; typed = ''; done = `${name} is added. It shows on Builds and Roadmap once it has been read.`; });
  };

  function adding() {
    const box = el('input', { type: 'text', id: 'pj-folder', 'aria-label': 'Folder to add', placeholder: 'Paste a folder here, for example C:\\Users\\you\\my-game', spellcheck: 'false', autocomplete: 'off' });
    box.value = typed;
    box.addEventListener('input', () => { typed = box.value; });
    const form = el('form', { class: 'pj-form', onsubmit: e => { e.preventDefault(); if (typed.trim()) look(); } }, box,
      el('button', { type: 'submit', class: 'primary', disabled: busy, text: 'Add' }));
    const section = el('section', { class: 'rb-section', 'aria-label': 'Add a project' }, el('h2', { text: 'Add a project' }), form);
    if (busy) section.append(el('p', { class: 'muted', role: 'status', text: 'Working...' }));
    if (problem) section.append(el('div', { class: 'rb-message error', role: 'alert', text: problem }));
    if (done) section.append(el('p', { role: 'status', text: done }));
    if (found) section.append(confirm());
    return section;
  }

  // Nothing is added yet. The commands are shown as they would run, since adding a project trusts them.
  function confirm() {
    return el('div', { class: 'pj-found' },
      el('h3', { text: `${found.name} was found. Nothing is added yet.` }),
      el('p', {}, el('code', { text: found.folder })),
      el('p', { text: found.remote ? 'It has a GitHub copy, so the dashboard makes a review copy of it next to the folder.' : 'It has no GitHub copy. The dashboard reads this folder, and runs its work from its own folders.' }),
      found.commands.length
        ? el('div', {}, el('p', {}, el('strong', { text: 'Its run buttons will run these commands on this PC:' })),
          el('dl', { class: 'rb-facts' }, ...found.commands.flatMap(c => [el('dt', { text: c.name }), el('dd', {}, el('code', { text: c.run }))])))
        : el('p', { text: 'It names no commands, so it has no run buttons. Documents, the roadmap and statuses work.' }),
      el('div', { class: 'rb-actions' },
        el('button', { type: 'button', class: 'primary', id: 'pj-confirm', disabled: busy, text: `Add ${found.name}`, onclick: add }),
        el('button', { type: 'button', text: 'Cancel', onclick: () => { found = null; draw(); } })));
  }

  // The settings' names as people read them: "build, tests, play, play demo".
  function readable(commands) {
    const words = { listTests: 'list tests', playDemo: 'play demo', prepare: 'prepare', build: 'build', play: 'play' };
    return [...new Set(commands.map(c => c.startsWith('tests.') ? 'tests' : words[c] || c))].join(', ');
  }

  function doing(p, rows) {
    if (p.state === 'reading') return 'Reading...';
    const mine = rows.filter(r => r.key === p.key);
    const needs = needsCount(p.key);
    const said = [needs ? `${needs} ${needs === 1 ? 'needs' : 'need'} you` : null, p.job ? 'a job is running' : null,
      mine.some(r => r.group === 'in-progress' && !openOnly(r)) ? 'work in progress' : null].filter(Boolean);
    return said.join(', ') || 'Nothing waiting';
  }

  // The project the server was started for has no Remove: it takes in waiting reports and backs the database up.
  function card(p, rows, first) {
    const facts = el('dl', { class: 'rb-facts' },
      el('dt', { text: 'Commands' }),
      el('dd', {}, p.commands.length ? readable(p.commands) : p.state === 'problem' ? 'not known' : 'none found: no run buttons'),
      el('dt', { text: 'Code' }), el('dd', { text: p.remote ? 'Has a GitHub copy' : 'No GitHub copy' }),
      el('dt', { text: 'Now' }), el('dd', { text: doing(p, rows) }));
    return el('article', { class: 'rb-section pj-card', id: 'pj-' + p.key },
      el('div', { class: 'pj-top' }, projectChip(p.key, p.name),
        el('span', { class: 'muted' }, p.lastRead ? 'Last read ' : 'Not read yet', p.lastRead ? window.RemoteBuilds.agoText(p.lastRead) : null)),
      el('p', {}, el('code', { text: p.folder })),
      ...p.errors.map(e => el('div', { class: 'rb-message error', text: e })),
      facts,
      el('div', { class: 'pj-links' }, el('a', { href: '#roadmap', text: 'Open roadmap' }), el('a', { href: '#builds', text: 'Open Builds' }),
        first ? null : el('button', { type: 'button', class: 'pj-remove', id: 'pj-remove-' + p.key, text: 'Remove from list', onclick: () => {
          if (window.confirm(`Remove ${p.name} from the list? It disappears from every page. Nothing is deleted, and adding the folder again brings it back.`)) {
            step({ key: p.key, hidden: true }, () => { done = `${p.name} is removed from the list.`; });
          }
        } })));
  }

  // A folder that reported and is not listed. Its reports wait, and are stored once it is added.
  function folderName(folder) { return folder.split(/[\\/]/).filter(Boolean).pop(); }

  function offered(unlisted) {
    return el('section', { class: 'pj-unlisted', 'aria-label': 'Not in your projects' },
      el('h2', { class: 'pj-count', text: 'Not in your projects' }),
      ...unlisted.map((u, i) => el('article', { class: 'rb-section pj-card' },
        el('div', { class: 'pj-top' }, el('strong', { text: folderName(u.folder) }),
          el('span', { class: 'muted' }, 'last report ', window.RemoteBuilds.agoText(u.lastReport))),
        el('p', {}, el('code', { text: u.folder }), '. View only.'),
        el('div', { class: 'rb-actions' }, el('button', { type: 'button', id: 'pj-offer-' + i, text: 'Add this folder', onclick: () => offer(u.folder) })))));
  }

  // Looked at first like a pasted folder, so its commands are seen before it is added.
  function offer(folder) {
    typed = folder;
    look();
    const box = document.getElementById('pj-folder');
    if (box) box.scrollIntoView({ block: 'center' });
  }

  function draw() { whenFree('projects', drawNow); }

  function drawNow() {
    const { projects, rows, unlisted } = data();
    const shown = projects.filter(p => !p.hidden), hidden = projects.filter(p => p.hidden);
    const focus = document.activeElement && root.contains(document.activeElement) ? document.activeElement : null;
    const caret = focus && focus.id === 'pj-folder' ? [focus.selectionStart, focus.selectionEnd] : null;
    root.textContent = '';
    const picked = shown.filter(p => !window.ProjectFilter || window.ProjectFilter.shows(p.key));
    const main = el('div', { class: 'pj-main' }, adding(),
      el('h2', { class: 'pj-count', text: `Your projects (${shown.length})` }),
      ...(window.ProjectFilter ? window.ProjectFilter.line(shown.length - picked.length, 'project') : []),
      el('div', { class: 'pj-cards' }, ...picked.map(p => card(p, rows, p.key === projects[0].key))));
    if (unlisted.length) main.append(offered(unlisted));
    if (hidden.length) {
      main.append(el('details', { class: 'rb-section', id: 'pj-removed', open: removedOpen, ontoggle: e => { removedOpen = e.target.open; } },
        el('summary', { text: `Removed from the list (${hidden.length})` }),
        ...hidden.map(p => el('p', { class: 'pj-back' }, projectChip(p.key, p.name), ' ', el('code', { text: p.folder }), ' ',
          el('button', { type: 'button', id: 'pj-back-' + p.key, text: 'Add back', onclick: () => step({ key: p.key, hidden: false }, () => { done = `${p.name} is back.`; }) })))));
    }
    const side = el('aside', { class: 'rb-section pj-side' }, el('h3', { text: 'What adding does' }),
      el('p', { text: 'The dashboard reads the folder’s documents and follows its agents. Adding writes nothing there. Send notes adds your note to one file, because you pressed it. A run button builds in the folder or in a copy.' }),
      el('p', {}, el('strong', { text: 'Adding a project trusts it:' }), ' its run buttons run the commands in its ', el('code', { text: 'tools/review.config.json' }), '.'),
      el('p', { class: 'muted', text: 'Removing only hides the project. Nothing is deleted.' }),
      el('p', {}, el('a', { href: GUIDE, target: '_blank', rel: 'noopener', text: 'How to add a project' })));
    root.append(main, side);
    const again = focus && focus.id && document.getElementById(focus.id);
    if (again) { again.focus({ preventScroll: true }); if (caret) again.setSelectionRange(...caret); }
  }

  // Redrawn only when the projects changed, so a refresh leaves typing and open parts alone.
  function changed() {
    if (!showing) return;
    const { projects, rows, unlisted } = data();
    const now = JSON.stringify([projects.map(p => ({ ...p, lastRead: !!p.lastRead, job: !!p.job })), rows.map(r => [r.key, r.group, r.shown && r.shown.stage]),
      projects.map(p => needsCount(p.key)), unlisted.map(u => u.folder), projects.map(p => !window.ProjectFilter || window.ProjectFilter.shows(p.key))]);
    if (now !== drawn) { drawn = now; draw(); return; }
    for (const p of projects) {  // only the times moved on, so only they are rewritten
      const at = document.querySelector(`#pj-${p.key} [data-at]`);
      if (at && p.lastRead) at.replaceWith(window.RemoteBuilds.agoText(p.lastRead));
    }
  }

  window.Projects = {
    changed,
    offer(folder) { location.hash = '#projects'; offer(folder); },
    visible(isVisible) {
      showing = isVisible;
      if (isVisible) { drawn = null; changed(); }
    },
  };
})();
