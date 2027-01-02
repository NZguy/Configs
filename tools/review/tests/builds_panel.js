// Runs the real docs/review/builds.js with a minimal stand-in for the page and the server, and checks that a panel
// acts only on the project it was drawn for, and that a redraw never swallows a click. test_builds_page.py runs it.
const fs = require('fs'), path = require('path'), vm = require('vm');

class N {
  constructor(tag) {
    Object.assign(this, { tag, children: [], ev: {}, attrs: {}, style: {}, value: '', hidden: false, parent: null, id: '', className: '', text: '' });
    this.classList = { toggle() {}, add() {}, remove() {}, contains() { return false; } };
  }
  set textContent(v) { this.text = v; this.children = []; }
  get textContent() { return this.text + this.children.map(c => typeof c === 'string' ? c : c.textContent).join(''); }
  append(...c) { for (const x of c) { if (x instanceof N) x.parent = this; this.children.push(x); } }
  prepend(...c) { this.children.unshift(...c); }
  replaceWith(n) { const p = this.parent; p.children[p.children.indexOf(this)] = n; n.parent = p; }
  get firstChild() { return this.children[0] || null; }
  get innerHTML() { return this.textContent; }  // what paint() compares before it redraws Home and Board
  get childNodes() { return [...this.children]; }
  replaceChildren(...c) { this.children = []; this.append(...c); }
  setAttribute(k, v) { this.attrs[k] = v; if (k === 'id') this.id = v; if (k === 'value') this.value = v; }
  addEventListener(k, f) { this.ev[k] = f; }
  contains() { return false; }
  querySelector(s) { return find(this, n => s[0] === '.' ? (' ' + n.className + ' ').includes(' ' + s.slice(1) + ' ') : n.tag === s); }
  querySelectorAll() { return []; }
  focus() {}
}
function find(n, ok) {
  for (const c of n.children) {
    if (!(c instanceof N)) continue;
    if (ok(c)) return c;
    const found = find(c, ok);
    if (found) return found;
  }
  return null;
}

const root = new N('section');
const heard = {};
const pages = new N('section');  // the Projects page
const homePage = new N('section'), boardPage = new N('section');
const document = {
  createElement: t => new N(t), querySelector: () => null,
  getElementById: id => id === 'view-builds' ? root : id === 'view-projects' ? pages : id === 'view-home' ? homePage : id === 'view-board' ? boardPage : find(root, n => n.id === id) || find(pages, n => n.id === id),
  addEventListener: (k, f) => { heard[k] = f; }, activeElement: null, hidden: false, title: 'D',
};

// A server with three projects. The first has no features, so that a and b are asked for with ?project=.
const posts = [], bodies = [];
let stall = false, notes = null, onConfirm = null, cloneReady = true, looksGood = false, gone = false, folderGood = false, elsewhere = false;
// Ready for review, which the server keeps in progress: another repo's work, and a folder it can't use. The last two must
// not count, whatever their stage says.
const ready2 = (id, group, open) => ({ key: 'a', id, group, project: 'Configs', title: id + ' work', shown: { stage: 'ready-for-review' }, local: { slug: id, open } });
const others = () => elsewhere ? [ready2('cfg', 'in-progress', true), ready2('lost', 'in-progress', false), ready2('parked', 'stopped', true), ready2('shipped', 'done', true)] : [];
const ready = k => ({ key: k, id: 'door', group: 'ready', title: k + ' door', shown: { stage: 'ready-for-review' }, local: { slug: 'door' }, waiting: 'x', looksGood: false });
const done = k => ({ key: k, id: 'old', group: 'done', title: k + ' old', main: { slug: 'old' }, review: { slug: 'old', status: 'merged', sha: null } });
const published = k => ({ key: k, id: 'pub', group: 'ready', title: k + ' pub', shown: { stage: 'ready-for-review' }, review: { slug: 'pub', status: 'built', sha: 'abcdef1234' }, waiting: 'y', looksGood: true });
const project = k => ({ key: k, name: k, hidden: false, state: 'ok', errors: [], commands: [], job: null });
function answer(url, options) {
  if (options && options.method === 'POST') {
    posts.push(url);
    bodies.push(options.body);
    if (url.includes('/discard') && !options.body.includes('force')) return [409, { error: 'unsent commits', commits: [] }];
    return [200, url.includes('/notes') ? { sent: true, folder: 'C:/x' } : {}];
  }
  const key = url.includes('project=b') ? 'b' : 'a';
  if (url.endsWith('token')) return [200, { token: 't' }];
  if (url.endsWith('builds')) return [200, { cloneReady, rows: [{ ...ready('a'), looksGood }, ready('b'), done('a'), done('b'), published('a'), ...others()], projects: [...['z', 'a', 'b'].map(project), ...(gone ? [{ ...project('y'), hidden: true }] : [])], branches: [], unlisted: [] }];
  if (url.endsWith('roadmap')) return [200, { epics: [], other: [], projects: [] }];
  if (url.includes('local/cfg')) return [200, { slug: 'cfg', pages: ['acceptance.html'], commits: [], files: [], alsoIn: [], folder: 'C:/cfg', notesFolder: null, uncommitted: 0, ahead: 1, open: true,
    ready: { slug: 'cfg', here: null, why: "This is Configs's work.", noPage: null, uncommitted: null, acceptancePage: '/files/acceptance.html', hereResults: {}, gameRunning: false, lastLog: [] } }];
  if (url.includes('branches/pub')) return [200, { slug: 'pub', pulled: true, sha: 'abcdef1234', status: 'built', pulledSha: 'abcdef1234', playtested: true, approved: false,
    uncommitted: [], localCommits: [], commits: [], tests: [], results: {}, hereResults: {}, lastLog: [] }];
  if (url.includes('branches/old')) return [200, { slug: 'old', pulled: true, sha: null, status: 'gone', uncommitted: [], localCommits: [], commits: [] }];
  if (url.includes('merged/old')) return [200, { slug: 'old', title: 'Old', docs: [], manifest: null, hostResults: { tests: [] }, lastLog: [] }];
  return [200, { slug: 'door', pages: [], commits: [], files: [], alsoIn: [], folder: 'C:/' + key, notesFolder: 'C:/' + key, notes, approved: folderGood, playtested: folderGood, uncommitted: 0, ahead: 0, open: true }];
}
function fetch(url, options) {
  if (stall && url.includes('project=b') && !(options && options.method === 'POST')) return new Promise(() => {});
  const [status, data] = answer(url, options);
  return Promise.resolve({ ok: status < 300, status, json: async () => data });
}

const window = { matchMedia: () => ({ matches: false }), confirm: () => (onConfirm && onConfirm(), true), scrollTo() {}, addEventListener() {} };
const context = {
  window, document, fetch, location: { hash: '#builds' }, history: { replaceState() {} }, localStorage: { getItem: () => null, setItem() {} },
  setInterval() {}, setTimeout: (f, ms) => { if (!ms) setImmediate(f); return 0; }, clearTimeout() {}, console, encodeURIComponent,
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../../../docs/review/builds.js'), 'utf8'), context);

const settle = async () => { for (let i = 0; i < 30; i++) await new Promise(r => setImmediate(r)); };
const byId = id => document.getElementById(id);
const heading = () => (find(root, n => n.tag === 'h2' && n.parent.className === 'rb-head') || { textContent: '' }).textContent;
const button = text => find(root, n => n.tag === 'button' && n.textContent === text);
let failed = 0;
function check(what, ok, got) {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${ok ? '' : ': ' + JSON.stringify(got)}`);
  if (!ok) failed++;
}

(async () => {
  const B = window.RemoteBuilds;
  B.visible(true);
  await settle();

  B.open('a/door');
  await settle();
  let box = byId('rb-notes');
  box.value = 'about project A';
  box.ev.input();
  const send = byId('rb-send');
  stall = true;  // b is slow to answer
  B.open('b/door');
  await settle();
  check('the last feature\'s panel is gone while the next one loads', heading() !== 'a door' && !byId('rb-send'), heading());
  send.ev.click();
  await settle();
  check('a button drawn for a project stays with it', posts.length === 1 && posts[0].endsWith('/door/notes?project=a'), posts);
  stall = false;

  B.open('b/door');
  await settle();
  check('a note about a is not in b\'s box', byId('rb-notes').value === '', byId('rb-notes').value);
  box = byId('rb-notes');
  box.value = 'sent';
  box.ev.input();
  byId('rb-send').ev.click();
  await settle();
  check('the box is empty once the note is sent', byId('rb-notes').value === '', byId('rb-notes').value);

  posts.length = 0;
  B.open('a/old');
  await settle();
  onConfirm = () => { onConfirm = null; B.open('b/old'); };  // the selection moves during the first question
  button('Discard local copy').ev.click();
  await settle();
  check('both steps of Discard go to the project it was drawn for', posts.length === 2 && posts.every(p => p.endsWith('/old/discard?project=a')), posts);

  B.open('a/door');
  await settle();
  const approve = byId('rb-approve');
  heard.pointerdown({ button: 0 });
  notes = 'changed while the button is held';
  B.reload();
  await settle();
  check('no redraw replaces a button while the pointer is down', byId('rb-approve') === approve, null);
  heard.pointerup({});
  await settle();
  check('the redraw follows the release', byId('rb-approve') !== approve, null);

  cloneReady = false;  // the first project, z, has no review clone, and the others have rows
  posts.length = 0;
  B.reload();
  await settle();
  const setup = byId('rb-setup');
  check('Set up stays offered while the first project has no review clone', !!setup, null);
  if (setup) setup.ev.click();
  await settle();
  check('Set up is the first project\'s, whichever feature is open', posts.length === 1 && posts[0] === '/api/review/setup', posts);

  posts.length = bodies.length = 0;
  B.open('a/pub');
  await settle();
  check('a pulled copy shows the folder\'s "Looks good" with its own Take back', !!byId('rb-unapprove'), root.textContent.slice(0, 200));
  if (byId('rb-unapprove')) byId('rb-unapprove').ev.click();
  await settle();
  check('Take back goes to the project of the panel', posts.length === 1 && posts[0].endsWith('/pub/mark?project=a'), posts);
  check('Take back asks for that and nothing else', bodies[0] === JSON.stringify({ takeBack: true }), bodies);

  folderGood = true;
  posts.length = bodies.length = 0;
  B.open('b/door');
  await settle();
  if (byId('rb-unapprove')) byId('rb-unapprove').ev.click();
  await settle();
  check('the folder\'s own Take back sends the same', bodies.length === 1 && bodies[0] === JSON.stringify({ takeBack: true }) && posts[0].endsWith('/door/mark?project=b'), posts.concat(bodies));

  // The Projects page, with a removed project and the selector.
  const off = new Set();
  window.ProjectFilter = { shows: k => !off.has(k), state: () => [...off].join(' '), draw() {}, line: n => n ? [context.window.RemoteBuilds.el('p', { text: 'The project filter hides ' + n })] : [] };
  gone = true;
  B.reload();
  await settle();
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../../../docs/review/projects.js'), 'utf8'), context);
  window.Projects.visible(true);
  const cards = () => ['pj-a', 'pj-b'].filter(id => find(pages, n => n.id === id));
  const fold = () => find(pages, n => n.id === 'pj-removed');
  fold().ev.toggle({ target: { open: true } });
  off.add('b');
  window.Projects.changed();  // what filter.js does on a change
  check('the Projects page follows the selector', cards().join() === 'pj-a' && pages.textContent.includes('filter hides'), cards());
  check('a fold opened on Projects stays open across a redraw', fold().attrs.open === '', fold().attrs);

  // Ready for review where it can't be tried: it needs the user on every page, and nothing offers to test or play it.
  off.clear();
  window.Projects.visible(false);
  const before = window.RemoteBuilds.needsCount('a');
  elsewhere = true;
  B.reload();
  await settle();
  check('both ready rows are counted, the stopped and done ones not', B.needsCount('a') === before + 2, [before, B.needsCount('a')]);
  const group = name => find(root, n => n.attrs && n.attrs['aria-label'] === name) || { textContent: '' };
  check('they are listed under Needs you', ['cfg work', 'lost work'].every(t => group('Needs you').textContent.includes(t)) && !group('In progress').textContent.includes('work'), group('In progress').textContent);
  check('a stopped or done row is not', !group('Needs you').textContent.includes('parked work') && !group('Needs you').textContent.includes('shipped work'), group('Needs you').textContent);
  const line = byId('rb-row-a/cfg').textContent;
  check('the list says to read its acceptance page', line.includes('read its acceptance page and try it, then say what to change.') && !line.includes('test and play'), line);
  B.open('a/cfg');
  await settle();
  const next = find(root, n => n.attrs && n.attrs['aria-label'] === 'Next step') || { textContent: '' };
  check('its panel has a Next step box that does not promise Test and play', next.textContent.includes('Read its acceptance page and try it') && !next.textContent.includes('Test and play'), next.textContent);
  check('with the documents under it', root.textContent.indexOf('Documents') > root.textContent.indexOf('Read its acceptance page'), root.textContent.slice(0, 300));
  for (const file of ['home.js', 'board.js']) vm.runInContext(fs.readFileSync(path.join(__dirname, '../../../docs/review', file), 'utf8'), context);
  window.Home.visible(true);
  window.Board.visible(true);
  const card = id => find(homePage, n => n.id === 'hm-need-' + id) || { textContent: '' };
  check('Home has its card, with Open', card('a/cfg').textContent.includes('read its acceptance page') && card('a/cfg').textContent.endsWith('Open'), card('a/cfg').textContent);
  const board = find(boardPage, n => n.id === 'bd-a/cfg') || { textContent: '', className: '' };
  check('Board marks its card and says the same', board.className.includes('bd-need') && board.textContent.includes('You: read its acceptance page and try it.'), [board.className, board.textContent]);
  window.Projects.visible(true);
  window.Projects.changed();
  const now = find(pages, n => n.id === 'pj-a') || { textContent: '' };
  check('the Projects card counts them', now.textContent.includes(`${before + 2} need you`), now.textContent);
  process.exit(failed ? 1 : 0);
})();
