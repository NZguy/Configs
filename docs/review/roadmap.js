// Roadmap view for docs/index.html#roadmap: every epic with its features in order, done and planned together.
// Uses the helpers and the statuses of builds.js. Every value is shown with textContent, never as HTML.
(function () {
  'use strict';

  const REFRESH_MS = 5000;
  const { el, chip, stageChips, api, open } = window.RemoteBuilds;
  const root = document.getElementById('view-roadmap');
  let showing = false;
  let drawn = null;  // what the page last showed, so a refresh that changes nothing leaves it alone

  async function load() {
    let data;
    try {
      const r = await api('GET', 'roadmap');
      data = r.ok ? r.data : { problem: r.data.error || 'Could not load the roadmap' };
    } catch (e) {
      data = { problem: 'The docs server is not answering. Trying again every few seconds.' };
    }
    const now = JSON.stringify(data);
    const offline = root.querySelector('.rm-offline');
    if (offline && !data.problem) offline.remove();
    if (now === drawn) return;
    if (data.problem && drawn) {  // keep the last good list
      if (offline) offline.textContent = data.problem; else root.prepend(el('div', { class: 'rb-message error rm-offline', text: data.problem }));
      return;
    }
    drawn = now;
    const active = document.activeElement && root.contains(document.activeElement) && document.activeElement.id;
    root.textContent = '';
    render(data);
    if (active && document.getElementById(active)) document.getElementById(active).focus({ preventScroll: true });
  }

  function problem(text) { return el('div', { class: 'rb-message error', text }); }

  function render(data) {
    if (data.problem) { root.append(problem(data.problem)); return; }
    if (!data.cloneReady) { root.append(el('p', {}, 'Set up the review clone in ', el('a', { href: '#builds', text: 'Builds' }), ' first.')); return; }
    if (data.error) root.append(problem(data.error));
    for (const epic of data.epics) {
      root.append(section(epic.id, epic.title, `${epic.done} of ${epic.features.length} done`, epic.page, epic.features, true));
    }
    if (data.other.length) root.append(section('other', 'Other work', 'not on the roadmap yet', null, data.other, false));
  }

  // An epic's page is in this project, or a full address when its roadmap is kept somewhere else.
  function pageLink(page, attrs) {
    const full = /^https?:\/\//i.test(page);
    const outside = full && !page.startsWith(location.origin + '/');
    return el('a', { ...attrs, href: full ? page : '/' + page, target: outside ? '_blank' : null, rel: outside ? 'noopener' : null });
  }

  function section(id, title, note, page, features, numbered) {
    return el('section', { class: 'rm-epic', 'aria-labelledby': 'rm-' + id },
      el('h2', { id: 'rm-' + id }, title + ' ', el('span', { class: 'muted', text: note }),
        page ? pageLink(page, { text: 'Plan' }) : null),
      el('ol', { class: 'rm-features' }, ...features.map((f, i) => feature(f, numbered ? i + 1 : null, page))));
  }

  function feature(f, number, page) {
    const s = f.shown;
    const name = f.row ? el('button', { type: 'button', id: 'rm-open-' + f.slug, class: 'rm-name', title: 'Open in Builds', text: f.title, onclick: () => open(f.row) })
      : f.record ? el('a', { class: 'rm-name', href: f.record, title: 'Open the record', text: f.title })
      : page ? pageLink(page, { class: 'rm-name', title: 'Open the plan', text: f.title }) : el('strong', { text: f.title });
    const chips = stageChips(s);
    if (s.stage === 'done' && f.merged) chips[0] = chip('Done ' + f.merged, 'ok');
    if (f.next_up) chips[0] = chip('Planned, next', 'loc');
    return el('li', { id: 'rm-' + f.slug, class: ['parked', 'dropped'].includes(s.stage) ? 'rm-off' : '' },
      el('span', { class: 'rm-number', text: number == null ? '' : String(number) }),
      el('div', { class: 'rm-text' }, name, f.summary ? el('span', { class: 'muted', text: f.summary }) : null),
      el('div', { class: 'rb-meta' }, ...chips, f.where ? chip(f.where === 'local' ? 'Local' : 'Remote', f.where === 'local' ? 'loc' : '') : null,
        f.record && f.row ? el('a', { href: f.record, text: 'Record' }) : null,
        f.prompt ? copyButton(f) : null));
  }

  function copyButton(f) {
    const button = el('button', { type: 'button', id: 'rm-copy-' + f.slug, class: 'rm-copy', title: 'Paste it into any session, on this PC or in the cloud', text: 'Copy start prompt' });
    button.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(f.prompt);
        button.textContent = 'Copied';
      } catch (e) {
        window.prompt('Copy this prompt:', f.prompt);  // the browser refused to use the clipboard
      }
      setTimeout(() => { button.textContent = 'Copy start prompt'; }, 2000);
    });
    return button;
  }

  setInterval(() => { if (showing && !document.hidden) load(); }, REFRESH_MS);

  window.Roadmap = {
    visible(isVisible) {
      showing = isVisible;
      if (isVisible) load();
    },
  };
})();
