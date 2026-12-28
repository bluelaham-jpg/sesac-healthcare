// tests/test_chs_web.py 가 부른다: chs.gs 를 가짜 Apps Script 환경에서 실행한다.
//   인자 없음 → 검사 결과를 JSON 으로 출력 · 인자가 파일이면 → 화면 점검용 응답을 그 파일에 저장
const fs = require('fs'), vm = require('vm'), zlib = require('zlib');
const book = {};
function sheet() {
  let g = [], max = [1000, 26];
  const cell = (r, c) => (g[r] && g[r][c] !== undefined ? g[r][c] : '');
  return {
    clear() { g = []; }, setFrozenRows() {}, getMaxRows: () => max[0], getMaxColumns: () => max[1],
    insertRowsAfter: (_, n) => { max[0] += n; }, insertColumnsAfter: (_, n) => { max[1] += n; },
    getLastRow: () => g.length, getLastColumn: () => (g[0] || []).length,
    getRange(r, c, h, w) {
      if (r + h - 1 > max[0] || c + w - 1 > max[1]) throw new Error('시트 범위를 벗어났습니다');
      const range = {
        setValues(v) {
          if (v.length !== h || v.some((x) => x.length !== w)) throw new Error('크기가 다릅니다');
          v.forEach((row, i) => { g[r - 1 + i] = g[r - 1 + i] || []; row.forEach((x, j) => { g[r - 1 + i][c - 1 + j] = x; }); });
          return range;
        },
        setFontWeight: () => range, setBackground: () => range,
        getValues: () => Array.from({ length: h }, (_, i) => Array.from({ length: w }, (_, j) => cell(r - 1 + i, c - 1 + j))),
      };
      return range;
    },
  };
}
const ctx = vm.createContext({
  LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
  SpreadsheetApp: { openById: () => ({ getSheetByName: (n) => book[n] || null, insertSheet: (n) => (book[n] = sheet()) }), flush() {} },
  HtmlService: { createHtmlOutputFromFile: (n) => ({ getContent: () => fs.readFileSync(`apps_script/${n}.html`, 'utf8') }) },
  Utilities: {
    base64Decode: (s) => Buffer.from(s, 'base64'), newBlob: (b) => b,
    ungzip: (b) => ({ getDataAsString: () => zlib.gunzipSync(b).toString('utf8') }),
  },
  Logger: { log() {} }, console,
});
for (const f of ['Code.gs', 'chs.gs']) vm.runInContext(fs.readFileSync('apps_script/' + f, 'utf8'), ctx);
const call = (code) => JSON.parse(JSON.stringify(vm.runInContext(code, ctx)));

const before = call('getChsSummary()');
call('setupChs()'); call('setupChs()'); // 두 번 돌려도 같아야 한다
const summary = call('getChsSummary()');
if (process.argv[2]) {
  const trend = {};
  summary.indicators.forEach((x) => { trend[x.no] = call(`getChsTrend(${x.no})`); });
  fs.writeFileSync(process.argv[2], 'const CHS_SUMMARY=' + JSON.stringify(summary) + ';const CHS_TREND=' + JSON.stringify(trend) + ';');
} else {
  // 화면의 계산 함수만 꺼내 같은 자료로 돌린다
  const html = fs.readFileSync('apps_script/frontend.html', 'utf8').replace(/\r/g, '');
  const part = html.slice(html.indexOf('const CHS_TILES'), html.indexOf('function chsSpark'));
  const web = vm.createContext({ S: { chs: summary }, store: { get: () => null }, fmt: String });
  vm.runInContext(part, web);
  const rows = (name) => vm.runInContext(`(() => { const i = S.chs.sgg.regions.findIndex(r => r.join(' ') === ${JSON.stringify(name)});
    const rows = S.chs.indicators.map(x => chsRow(x, i)); const no = l => l.map(r => r.ind.no);
    return { smoke: rows[0], treat: rows.find(r => r.ind.no === 36), weak: no(chsPick(rows, false)), strong: no(chsPick(rows, true)) }; })()`, web);
  console.log(JSON.stringify({
    before, regions: summary.sgg.regions.length, sidos: summary.sido.regions.length, indicators: summary.indicators.length,
    trend: call('getChsTrend(13)').sgg['서울|강남구'], bytes: JSON.stringify(summary).length,
    haenam: rows('전남 해남군'), moves: vm.runInContext('chsMoves(chsInd(1))', web),
    zero: (() => { const r = rows('전남 영암군'); return [r.treat.range, r.treat.clear]; })(),
    edge: vm.runInContext('[chsChange(10, 0, 5, 0).clear, chsWord(null), chsChange(10, 1, null, null), chsChange(10, 1, 5, 1).clear, chsChange(10, 2, 8, 2).clear, chsRange(1, 1)[0]]', web),
  }));
}
