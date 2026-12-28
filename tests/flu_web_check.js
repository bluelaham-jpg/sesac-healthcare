// tests/test_flu.py 가 부른다: Code.gs 를 가짜 Apps Script 환경에서 실행하고 결과를 JSON 으로 낸다.
const fs = require('fs'), path = require('path'), vm = require('vm');
const raw = process.argv[2];
const load = (n) => fs.readFileSync(path.join(raw, n + '.json'), 'utf8');

// 새 절기가 목록에는 떴지만 값이 아직 없는 응답
function empty(u) {
  if (u.includes('sariListAjax')) return JSON.stringify({ value: { headerList: [], data: [{ TITLE: '전체' }, { TITLE: '인플루엔자 환자수' }] } });
  if (u.includes('ariListAjax')) return JSON.stringify({ value: { ...JSON.parse(load('ari')).value, data: [] } });
  return JSON.stringify({ selectedSeason: '27/28절기', thresholds: {}, chartData: [] });
}
function env(opts) {
  const flu = [['절기', '주', '절기주차', '유행기준', 'ILI', '검출률_의원', '검출률_LAB', '입원_ARI_인플', '입원_ARI_코로나',
    '입원_SARI_전체', '입원_SARI_인플', '응급실_인플'], ['2025-2026', 35, 52, 9.1, 13.3, 9, 9, 9, 9, 9, 9, 9]]
    .concat(Array.from({ length: opts.oldWeeks }, (_, i) => ['2026-2027', 51 + i, i + 1, 12.9, 1, 1, 1, 1, 1, 1, 1, 1]));
  const cat = [['id', 'period'], ['other', 'p'], ['d17_flu_weekly', 'old']];
  const sheet = (g) => ({
    getDataRange: () => ({ getValues: () => g.map((r) => r.slice()), getDisplayValues: () => g.map((r) => r.map(String)) }),
    getRange: (r, c) => ({
      setValues: (v) => v.forEach((row, i) => { g[r - 1 + i] = row.slice(); }),
      setValue: (v) => { g[r - 1][c - 1] = v; },
    }),
  });
  const ok = (t) => ({ getResponseCode: () => 200, getContentText: () => t });
  const answer = (u, p) => {
    if (decodeURIComponent(u).includes('27/28') || (p && p.startYear === '2027')) return ok(empty(u));
    if (u.includes('metric=kriss') && opts.krissEmpty) return ok(JSON.stringify({ selectedSeason: '26/27절기', chartData: [] }));
    if (u.includes('/overview')) return ok(JSON.stringify({ seasons: opts.newSeason ? ['27/28절기', '26/27절기'] : ['26/27절기'] }));
    if (u.includes('metric=kriss')) return ok(load('kriss_2026'));
    if (u.includes('metric=lab')) return ok(load('lab_2026'));
    if (u.includes('metric=nedis')) return ok(load('cmp_nedis'));
    if (u.includes('ili-seasonal')) return ok(load('ili'));
    if (u.includes('ariListAjax') && !u.includes('sari')) return opts.portalDown ? ok('<!DOCTYPE html>') : ok(load('ari'));
    if (u.includes('sariListAjax')) return ok(load('sari_2026'));
    throw new Error('모르는 주소 ' + u);
  };
  const sheets = { 'D17_독감신호_주별': sheet(flu), _catalog: sheet(cat) };
  const ctx = vm.createContext({
    LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
    SpreadsheetApp: { openById: () => ({ getSheetByName: (n) => sheets[n] || null }), flush() {} },
    UrlFetchApp: { fetch: answer, fetchAll: (a) => a.map((x) => answer(x.url, x.payload)) },
    Utilities: { formatDate: () => '2026' }, Logger: { log() {} }, console,
  });
  vm.runInContext(fs.readFileSync('apps_script/Code.gs', 'utf8'), ctx);
  return { ctx, flu, cat };
}
function failsUntouched(opts) {
  const e = env(opts), before = JSON.stringify([e.flu, e.cat]);
  try { vm.runInContext('refreshFluWeekly()', e.ctx); return false; } catch (x) { return JSON.stringify([e.flu, e.cat]) === before; }
}

const e = env({ oldWeeks: 2 });
vm.runInContext('refreshFluWeekly()', e.ctx);
const html = fs.readFileSync('apps_script/frontend.html', 'utf8');
const judge = vm.runInNewContext(html.match(/const DETECT_MIN = .*/)[0] + '\n' + html.match(/function judgeFlu[\s\S]*?\n}/)[0] + '\njudgeFlu');
const cases = {};
[[12.9, 12.9, 40], [13, 12.9, 5], [13, 12.9, 4.9], [50, 12.9, null]].forEach((c) => {
  cases[c.map((x) => (x === null ? 'None' : x)).join('|')] = judge(...c);
});
console.log(JSON.stringify({
  season_rows: e.flu.filter((r) => r[0] === '2026-2027').map((r) => r.map((v) => (v === '' ? null : v))),
  other_rows_kept: e.flu.length === 5 && e.flu[1][4] === 13.3,
  period: e.cat[2][1],
  portal_error_leaves_sheet: failsUntouched({ oldWeeks: 2, portalDown: true }),
  fewer_weeks_leaves_sheet: failsUntouched({ oldWeeks: 4 }),
  empty_signal_leaves_sheet: failsUntouched({ oldWeeks: 2, krissEmpty: true }),
  new_season_without_data_keeps_going: (() => {
    const n = env({ oldWeeks: 2, newSeason: true });
    vm.runInContext('refreshFluWeekly()', n.ctx);
    return JSON.stringify(n.flu) === JSON.stringify(e.flu);
  })(),
  judge: cases,
}));
