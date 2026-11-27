// iRacing Season Grid: renders the full season as a series × week table,
// coloured by which tracks and cars the visitor owns (kept in localStorage).

const STORE_KEY = 'irgrid.v1';
const WEEK_MS = 7 * 24 * 60 * 60 * 1000;

const CATEGORIES = [
  { id: 'oval', label: 'Oval' },
  { id: 'sports', label: 'Sports Car' },
  { id: 'formula', label: 'Formula Car' },
  { id: 'dirt-oval', label: 'Dirt Oval' },
  { id: 'dirt-road', label: 'Dirt Road' },
  { id: 'unranked', label: 'Unranked' },
];
const LICENSES = ['R', 'D', 'C', 'B', 'A'];
const LIC_COLORS = { R: 'var(--lic-R)', D: 'var(--lic-D)', C: 'var(--lic-C)', B: 'var(--lic-B)', A: 'var(--lic-A)' };

const $ = (sel) => document.querySelector(sel);

let data;
const state = loadState();
let dialogTab = 'tracks';

// ---------------------------------------------------------------- storage

function loadState() {
  const fallback = {
    owned: { tracks: [], cars: [] },
    favorites: [],
    filters: { cats: [], lics: [], q: '', carOwnedOnly: false, hidePast: false, favOnly: false },
    dialog: { sort: 'value', hideFree: true },
  };
  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY));
    if (!saved) return withSets(fallback);
    return withSets({
      owned: { ...fallback.owned, ...saved.owned },
      favorites: Array.isArray(saved.favorites) ? saved.favorites : [],
      filters: { ...fallback.filters, ...saved.filters },
      dialog: { ...fallback.dialog, ...saved.dialog },
    });
  } catch {
    return withSets(fallback);
  }
}

function withSets(s) {
  s.owned.tracks = new Set(s.owned.tracks);
  s.owned.cars = new Set(s.owned.cars);
  s.favorites = new Set(s.favorites);
  return s;
}

function saveState() {
  localStorage.setItem(STORE_KEY, JSON.stringify({
    owned: { tracks: [...state.owned.tracks], cars: [...state.owned.cars] },
    favorites: [...state.favorites],
    filters: state.filters,
    dialog: state.dialog,
  }));
}

// ---------------------------------------------------------------- ownership logic

const trackOwned = (id) => Boolean(data.tracks[id]?.free) || state.owned.tracks.has(id);
const carOwned = (id) => Boolean(data.cars[id]?.free) || state.owned.cars.has(id);
const seriesHasCar = (s) => s.cars.some(carOwned);
// Most series use the same cars all season; some name the car(s) per week instead.
const weekCars = (s, w) => w.cars || s.cars;
const weekHasCar = (s, w) => weekCars(s, w).some(carOwned);
const weekRaceable = (s, w) => Boolean(w) && trackOwned(w.track) && weekHasCar(s, w);

function raceableWeeks(s) {
  return s.weeks.filter((w) => weekRaceable(s, w)).length;
}

function activeWeeks(s) {
  return s.weeks.filter(Boolean).length;
}

// Race-weeks you'd gain by buying a track: weeks at that track where you already own a car for that week.
function trackValue(id) {
  let n = 0;
  for (const s of data.series) {
    n += s.weeks.filter((w) => w && w.track === id && weekHasCar(s, w)).length;
  }
  return n;
}

// Race-weeks you'd gain by buying a car: weeks on owned tracks that this car would open up.
function carValue(id) {
  let n = 0;
  for (const s of data.series) {
    n += s.weeks.filter((w) => w && weekCars(s, w).includes(id) && !weekHasCar(s, w) && trackOwned(w.track)).length;
  }
  return n;
}

function trackUsage(id) {
  let weeks = 0;
  const series = new Set();
  for (const s of data.series) {
    for (const w of s.weeks) {
      if (w && w.track === id) { weeks++; series.add(s.id); }
    }
  }
  return { weeks, series: series.size };
}

function carUsage(id) {
  let weeks = 0;
  let series = 0;
  for (const s of data.series) {
    const n = s.weeks.filter((w) => w && weekCars(s, w).includes(id)).length;
    if (n) { weeks += n; series++; }
  }
  return { weeks, series };
}

// ---------------------------------------------------------------- dates

function seasonStart() {
  return Date.parse(data.season.start);
}

function weekCount() {
  return Math.max(data.season.weeks || 12, ...data.series.map((s) => s.weeks.length));
}

// 1-based current week, 0 before the season, null after it.
function currentWeek(now = Date.now()) {
  const diff = now - seasonStart();
  if (diff < 0) return 0;
  const w = Math.floor(diff / WEEK_MS) + 1;
  return w > weekCount() ? null : w;
}

const dateFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
const weekDate = (i) => dateFmt.format(new Date(seasonStart() + i * WEEK_MS));

// ---------------------------------------------------------------- filtering

function matchesQuery(s, q) {
  if (!q) return true;
  if (s.name.toLowerCase().includes(q)) return true;
  if (s.cars.some((c) => (data.cars[c]?.name || c).toLowerCase().includes(q))) return true;
  return s.weeks.some((w) => w && trackMatches(w, q));
}

function trackMatches(w, q) {
  const t = data.tracks[w.track];
  return (t?.name || w.track).toLowerCase().includes(q) || (t?.short || '').toLowerCase().includes(q) ||
    (w.config || '').toLowerCase().includes(q);
}

function visibleSeries() {
  const f = state.filters;
  const q = f.q.trim().toLowerCase();
  return data.series
    .filter((s) => f.cats.length === 0 || f.cats.includes(s.category))
    .filter((s) => f.lics.length === 0 || f.lics.includes(s.license))
    .filter((s) => !f.carOwnedOnly || seriesHasCar(s))
    .filter((s) => !f.favOnly || isFav(s))
    .filter((s) => matchesQuery(s, q))
    .sort((a, b) =>
      Number(isFav(b)) - Number(isFav(a)) ||
      catIndex(a.category) - catIndex(b.category) ||
      LICENSES.indexOf(a.license) - LICENSES.indexOf(b.license) ||
      a.name.localeCompare(b.name));
}

const catIndex = (id) => {
  const i = CATEGORIES.findIndex((c) => c.id === id);
  return i === -1 ? CATEGORIES.length : i;
};
const catLabel = (id) => CATEGORIES.find((c) => c.id === id)?.label || id;
const isFav = (s) => state.favorites.has(s.id);
// Favourites get their own group at the top of the grid.
const groupOf = (s) => (isFav(s) ? 'fav' : s.category);
const groupLabel = (g) => (g === 'fav' ? '★ Favourites' : catLabel(g));

// ---------------------------------------------------------------- rendering helpers

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') node.className = v;
    else if (k === 'style') node.style.cssText = v;
    else if (k.startsWith('data-')) node.setAttribute(k, v);
    else if (k in node) node[k] = v;
    else node.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

// ---------------------------------------------------------------- grid

function renderGrid() {
  const grid = $('#grid');
  const series = visibleSeries();
  const weeks = weekCount();
  const cur = currentWeek();
  const q = state.filters.q.trim().toLowerCase();

  grid.classList.toggle('hide-past', state.filters.hidePast);
  grid.replaceChildren();
  $('#empty').hidden = series.length > 0;
  if (series.length === 0) { renderSummary(series); return; }

  // Only hide past weeks while a season is running; after it ends, keep everything visible.
  const pastClass = (i) => (cur && i + 1 < cur ? 'past' : '');

  const headRow = el('tr', {}, el('th', { class: 'series-h', scope: 'col' }, 'Series'));
  for (let i = 0; i < weeks; i++) {
    const isCur = cur === i + 1;
    headRow.append(el('th', {
      scope: 'col',
      class: [isCur ? 'current' : '', pastClass(i)].join(' ').trim(),
    }, isCur ? `Week ${i + 1} · now` : `Week ${i + 1}`, el('span', { class: 'wk-date' }, weekDate(i))));
  }
  grid.append(el('thead', {}, headRow));

  const body = el('tbody');
  let lastGroup = null;
  for (const s of series) {
    const group = groupOf(s);
    if (group !== lastGroup) {
      lastGroup = group;
      body.append(el('tr', { class: `group-row${group === 'fav' ? ' fav-group' : ''}` },
        el('th', { colSpan: weeks + 1, scope: 'rowgroup' }, el('span', {}, groupLabel(group)))));
    }
    body.append(seriesRow(s, weeks, cur, q, pastClass));
  }
  grid.append(body);
  renderSummary(series);
}

function seriesRow(s, weeks, cur, q, pastClass) {
  const hasCar = seriesHasCar(s);
  const raceable = raceableWeeks(s);
  const total = activeWeeks(s);
  const carNames = s.cars.map((c) => `${carOwned(c) ? '✓' : '·'} ${data.cars[c]?.name || c}`).join('\n');

  const fav = isFav(s);
  const head = el('th', { class: 'series-cell', scope: 'row', title: `Cars:\n${carNames}` },
    el('div', { class: 'series-title' },
      el('button', {
        type: 'button',
        class: 'star',
        'data-series': s.id,
        'aria-pressed': String(fav),
        'aria-label': fav ? `Remove ${s.name} from favourites` : `Add ${s.name} to favourites`,
        title: fav ? 'Remove from favourites' : 'Add to favourites',
      }, fav ? '★' : '☆'),
      el('span', { class: 'series-name' }, s.name)),
    el('div', { class: 'series-meta' },
      el('span', { class: 'lic-badge', style: `--lic-color:${LIC_COLORS[s.license] || 'var(--muted)'}` }, s.license),
      // The PDF only says "Fixed" in some series names, so an unmarked series isn't necessarily open setup.
      s.fixed ? el('span', { class: 'fixed' }, 'Fixed') : null,
      el('span', { class: 'cars' },
        s.weeks.some((w) => w && w.cars) ? 'car varies' : s.cars.length === 1 ? '1 car' : `${s.cars.length} cars`),
      hasCar
        ? el('span', { class: 'count', title: 'Weeks you can race / weeks in season' }, `${raceable}/${total}`)
        : el('span', { class: 'count none' }, 'no car')));

  const row = el('tr', { class: hasCar ? '' : 'no-car' }, head);
  for (let i = 0; i < weeks; i++) {
    const w = s.weeks[i];
    const classes = ['cell', pastClass(i), cur === i + 1 ? 'current' : ''];
    if (!w) {
      row.append(el('td', { class: [...classes, 'off'].join(' '), title: 'No round this week' }, '–'));
      continue;
    }
    const t = data.tracks[w.track];
    const free = Boolean(t?.free);
    const owned = trackOwned(w.track);
    classes.push(free ? 'free' : owned ? 'owned' : 'missing');
    if (w.cars && hasCar && !weekHasCar(s, w)) classes.push('week-nocar');
    if (q && trackMatches(w, q)) classes.push('match');
    const name = t?.short || t?.name || w.track;
    const tip = [
      `${t?.name || w.track}${w.config ? ` – ${w.config}` : ''}`,
      `Week ${i + 1} · ${weekDate(i)}`,
      w.cars ? `Cars this week: ${w.cars.map((c) => data.cars[c]?.name || c).join(', ')}` : null,
      free ? 'Free content' : owned ? 'Owned · click to unmark' : 'Not owned · click to mark as owned',
    ].filter(Boolean).join('\n');
    row.append(el('td', { class: classes.filter(Boolean).join(' '), 'data-track': w.track, title: tip },
      el('span', { class: 't' }, name),
      w.config ? el('span', { class: 'c' }, w.config) : null));
  }
  return row;
}

function renderSummary(series) {
  const cur = currentWeek();
  let raceable = 0;
  let total = 0;
  let thisWeek = 0;
  for (const s of series) {
    raceable += raceableWeeks(s);
    total += activeWeeks(s);
    if (cur && weekRaceable(s, s.weeks[cur - 1])) thisWeek++;
  }
  const parts = [
    `Showing <strong>${series.length}</strong> of ${data.series.length} series`,
    `you can race <strong>${raceable}</strong> of ${total} race-weeks`,
  ];
  if (cur) parts.push(`<strong>${thisWeek}</strong> series raceable in week ${cur}`);
  $('#summary').innerHTML = parts.join(' · ');
}

// ---------------------------------------------------------------- filters UI

function renderFilters() {
  const presentCats = CATEGORIES.filter((c) => data.series.some((s) => s.category === c.id));
  $('#filter-category').replaceChildren(...presentCats.map((c) =>
    chip(c.label, state.filters.cats.includes(c.id), () => toggleIn(state.filters.cats, c.id))));
  $('#filter-license').replaceChildren(...LICENSES.map((l) => {
    const b = chip(l, state.filters.lics.includes(l), () => toggleIn(state.filters.lics, l));
    b.classList.add('lic');
    b.style.setProperty('--lic-color', LIC_COLORS[l]);
    return b;
  }));
  $('#filter-search').value = state.filters.q;
  $('#filter-car-owned').checked = state.filters.carOwnedOnly;
  $('#filter-fav-only').checked = state.filters.favOnly;
  $('#filter-hide-past').checked = state.filters.hidePast;
}

function chip(label, pressed, onToggle) {
  const b = el('button', { type: 'button', class: 'chip', 'aria-pressed': String(pressed) }, label);
  b.addEventListener('click', () => {
    onToggle();
    b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') === 'true' ? 'false' : 'true');
    saveState();
    renderGrid();
  });
  return b;
}

function toggleIn(arr, v) {
  const i = arr.indexOf(v);
  if (i === -1) arr.push(v); else arr.splice(i, 1);
}

// ---------------------------------------------------------------- content dialog

function renderContentList() {
  const isTracks = dialogTab === 'tracks';
  const source = isTracks ? data.tracks : data.cars;
  const owned = isTracks ? state.owned.tracks : state.owned.cars;
  const q = $('#content-search').value.trim().toLowerCase();
  const { sort, hideFree } = state.dialog;

  const items = Object.entries(source)
    .map(([id, item]) => {
      const usage = isTracks ? trackUsage(id) : carUsage(id);
      const isOwned = Boolean(item.free) || owned.has(id);
      const value = isOwned ? 0 : isTracks ? trackValue(id) : carValue(id);
      return { id, item, usage, isOwned, value };
    })
    .filter((x) => x.usage.series > 0 || owned.has(x.id))
    .filter((x) => !hideFree || !x.item.free)
    .filter((x) => !q || x.item.name.toLowerCase().includes(q));

  const byName = (a, b) => a.item.name.localeCompare(b.item.name);
  items.sort({
    name: byName,
    usage: (a, b) => b.usage.weeks - a.usage.weeks || byName(a, b),
    value: (a, b) => Number(a.isOwned) - Number(b.isOwned) || b.value - a.value || b.usage.weeks - a.usage.weeks || byName(a, b),
  }[sort] || byName);

  $('#content-note').textContent = isTracks
    ? '“+N races” = race-weeks this track would add in series where you already own a car.'
    : '“+N races” = race-weeks this car would add with tracks you already own, in series where you have no car yet.';

  $('#content-list').replaceChildren(...items.map((x) => {
    const cb = el('input', { type: 'checkbox', checked: x.isOwned, disabled: Boolean(x.item.free) });
    cb.addEventListener('change', () => {
      if (cb.checked) owned.add(x.id); else owned.delete(x.id);
      saveState();
      renderGrid();
      renderContentList();
    });
    const usage = `${x.usage.weeks} week${x.usage.weeks === 1 ? '' : 's'} in ${x.usage.series} series`;
    return el('li', {}, el('label', {},
      cb,
      el('span', { class: 'name' }, x.item.name, x.item.free ? el('span', { class: 'tag' }, 'free') : null),
      x.isOwned ? null : el('span', { class: `value${x.value ? '' : ' zero'}` }, x.value ? `+${x.value} races` : '+0'),
      el('span', { class: 'usage' }, usage)));
  }));
}

function setDialogTab(tab) {
  dialogTab = tab;
  document.querySelectorAll('.tab').forEach((t) => t.setAttribute('aria-selected', String(t.dataset.tab === tab)));
  $('#content-search').value = '';
  renderContentList();
}

function exportOwned() {
  const blob = new Blob([JSON.stringify({
    tracks: [...state.owned.tracks].sort(),
    cars: [...state.owned.cars].sort(),
    favorites: [...state.favorites].sort(),
  }, null, 2)], { type: 'application/json' });
  const a = el('a', { href: URL.createObjectURL(blob), download: 'iracing-owned-content.json' });
  a.click();
  URL.revokeObjectURL(a.href);
}

async function importOwned(file) {
  try {
    const parsed = JSON.parse(await file.text());
    if (!Array.isArray(parsed.tracks) || !Array.isArray(parsed.cars)) throw new Error('missing tracks/cars arrays');
    state.owned.tracks = new Set(parsed.tracks.map(String));
    state.owned.cars = new Set(parsed.cars.map(String));
    // Favourites are optional in the file; an owned-content-only file keeps the current ones.
    if (Array.isArray(parsed.favorites)) state.favorites = new Set(parsed.favorites.map(String));
    saveState();
    renderGrid();
    renderContentList();
  } catch (err) {
    alert(`Could not import that file: ${err.message}`);
  }
}

// ---------------------------------------------------------------- events

function wireEvents() {
  $('#filter-search').addEventListener('input', (e) => {
    state.filters.q = e.target.value;
    saveState();
    renderGrid();
  });
  $('#filter-car-owned').addEventListener('change', (e) => {
    state.filters.carOwnedOnly = e.target.checked;
    saveState();
    renderGrid();
  });
  $('#filter-hide-past').addEventListener('change', (e) => {
    state.filters.hidePast = e.target.checked;
    saveState();
    renderGrid();
  });
  $('#filter-fav-only').addEventListener('change', (e) => {
    state.filters.favOnly = e.target.checked;
    saveState();
    renderGrid();
  });

  $('#grid').addEventListener('click', (e) => {
    // Star a series to pin it to the favourites group.
    const star = e.target.closest('button.star');
    if (star) {
      const id = star.dataset.series;
      if (state.favorites.has(id)) state.favorites.delete(id); else state.favorites.add(id);
      saveState();
      renderGrid();
      return;
    }

    // Click a track cell to toggle ownership of that track.
    const cell = e.target.closest('td[data-track]');
    if (!cell) return;
    const id = cell.dataset.track;
    if (data.tracks[id]?.free) return;
    if (state.owned.tracks.has(id)) state.owned.tracks.delete(id); else state.owned.tracks.add(id);
    saveState();
    renderGrid();
    highlightTrack(id);
  });

  // Hover a cell to outline every other week that uses the same track.
  $('#grid').addEventListener('mouseover', (e) => {
    const cell = e.target.closest('td[data-track]');
    highlightTrack(cell ? cell.dataset.track : null);
  });
  $('#grid').addEventListener('mouseleave', () => highlightTrack(null));

  const dialog = $('#content-dialog');
  $('#open-content').addEventListener('click', () => {
    $('#content-sort').value = state.dialog.sort;
    $('#content-hide-free').checked = state.dialog.hideFree;
    setDialogTab(dialogTab);
    dialog.showModal();
  });
  dialog.addEventListener('click', (e) => { if (e.target === dialog) dialog.close(); });
  document.querySelectorAll('.tab').forEach((t) => t.addEventListener('click', () => setDialogTab(t.dataset.tab)));
  $('#content-search').addEventListener('input', renderContentList);
  $('#content-sort').addEventListener('change', (e) => { state.dialog.sort = e.target.value; saveState(); renderContentList(); });
  $('#content-hide-free').addEventListener('change', (e) => { state.dialog.hideFree = e.target.checked; saveState(); renderContentList(); });
  $('#export-owned').addEventListener('click', exportOwned);
  $('#import-owned').addEventListener('change', (e) => {
    const f = e.target.files[0];
    if (f) importOwned(f);
    e.target.value = '';
  });
  $('#clear-owned').addEventListener('click', () => {
    if (!confirm('Unmark all owned tracks and cars?')) return;
    state.owned.tracks.clear();
    state.owned.cars.clear();
    saveState();
    renderGrid();
    renderContentList();
  });
}

let highlighted = null;
function highlightTrack(id) {
  if (id === highlighted) return;
  highlighted = id;
  document.querySelectorAll('#grid td.hl').forEach((c) => c.classList.remove('hl'));
  if (id) document.querySelectorAll(`#grid td[data-track="${CSS.escape(id)}"]`).forEach((c) => c.classList.add('hl'));
}

// ---------------------------------------------------------------- boot

async function main() {
  try {
    const res = await fetch('data/schedule.json', { cache: 'no-cache' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    data = await res.json();
  } catch (err) {
    $('#season-label').textContent = `Could not load the schedule (${err.message}). If you opened index.html directly, serve the folder over HTTP instead.`;
    return;
  }

  const cur = currentWeek();
  const when = cur === 0 ? 'starts ' + weekDate(0) : cur === null ? 'season finished' : `week ${cur} of ${weekCount()}`;
  $('#season-label').textContent = `${data.season.name} · ${when}`;
  $('#sample-banner').hidden = !data.season.sample;

  renderFilters();
  wireEvents();
  renderGrid();
}

main();
