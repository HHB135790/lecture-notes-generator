// print_pdf.js —— 用 Edge/Chrome 的 CDP 把 HTML 打成 A4 PDF（含背景色与页码）
// 用法：node print_pdf.js <html> <out.pdf> [--with-page-number]
// 页码默认由 CSS @page 的 @bottom-center 负责（封面 @page cover 不显示）。
// 不要再开 CDP displayHeaderFooter：CSS 与 CDP 两层页码会叠加成"双页码"。
// 仅当 HTML 无 CSS 页码时才显式加 --with-page-number。
// 依赖：本机 Edge（--headless --remote-debugging-port），node >= 21（内置 fetch/WebSocket）

const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');

const args = process.argv.slice(2);
const htmlPath = path.resolve(args[0]);
const outPath = path.resolve(args[1]);
const showPageNumber = args.includes('--with-page-number'); // 默认关闭：CSS @page 已负责页码，CDP 再加会双页码
const PORT = 9333 + Math.floor(Math.random() * 200);

const CANDIDATES = [
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
];
const exe = CANDIDATES.find(p => fs.existsSync(p));
if (!exe) { console.error('找不到 Edge/Chrome'); process.exit(1); }

// Edge 的临时 profile 目录：默认放系统临时目录；若该目录不可写（受限环境下 Edge 会起不来、
// CDP 端口不监听），就退回「输出文件所在目录」（任务目录一定有写权限）。
let profile = path.join(require('os').tmpdir(), 'pdfprint-' + Date.now());
try {
  fs.mkdirSync(profile, { recursive: true });
} catch (e) {
  profile = path.join(path.dirname(outPath), '.pdfprint-' + Date.now());
  fs.mkdirSync(profile, { recursive: true });
}
const proc = spawn(exe, [
  '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
  '--remote-debugging-port=' + PORT, '--user-data-dir=' + profile,
  '--allow-file-access-from-files', '--no-sandbox', 'about:blank',
], { stdio: 'ignore' });

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function waitVersion() {
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/version`);
      if (r.ok) return await r.json();
    } catch (_) {}
    await sleep(250);
  }
  throw new Error('浏览器未启动');
}

function cdp(wsUrl) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(wsUrl);
    let id = 0;
    const pending = new Map();
    const events = [];
    ws.addEventListener('message', ev => {
      const msg = JSON.parse(ev.data);
      if (msg.id && pending.has(msg.id)) {
        const { res, rej } = pending.get(msg.id);
        pending.delete(msg.id);
        msg.error ? rej(new Error(JSON.stringify(msg.error))) : res(msg.result);
      } else if (msg.method) {
        events.forEach(fn => fn(msg));
      }
    });
    ws.addEventListener('error', e => reject(e));
    ws.addEventListener('open', () => resolve({
      send(method, params = {}) {
        return new Promise((res, rej) => {
          const mid = ++id;
          pending.set(mid, { res, rej });
          ws.send(JSON.stringify({ id: mid, method, params }));
        });
      },
      on(fn) { events.push(fn); },
      close() { ws.close(); },
    }));
  });
}

(async () => {
  const ver = await waitVersion();
  const browser = await cdp(ver.webSocketDebuggerUrl);

  const fileUrl = 'file:///' + htmlPath.replace(/\\/g, '/');
  const { targetId } = await browser.send('Target.createTarget', { url: 'about:blank' });
  const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
  const target = list.find(t => t.id === targetId);
  const page = await cdp(target.webSocketDebuggerUrl);

  await page.send('Page.enable');
  const loaded = new Promise(res => page.on(m => { if (m.method === 'Page.loadEventFired') res(); }));
  await page.send('Page.navigate', { url: fileUrl });
  await Promise.race([loaded, sleep(15000)]);
  await sleep(600); // 等字体与图片

  const footer = showPageNumber
    ? '<div style="width:100%;text-align:center;font-family:SimSun,serif;font-size:9pt;color:#5A6270;">' +
      '<span class="pageNumber"></span></div>'
    : '<div></div>';

  const { data } = await page.send('Page.printToPDF', {
    printBackground: true,
    paperWidth: 8.27, paperHeight: 11.69,          // A4, 英寸
    marginTop: 0.866, marginBottom: 0.866,          // 2.2cm
    marginLeft: 0.866, marginRight: 0.866,
    displayHeaderFooter: showPageNumber,
    headerTemplate: '<div></div>',
    footerTemplate: footer,
    preferCSSPageSize: false,
    scale: 1,
  });
  fs.writeFileSync(outPath, Buffer.from(data, 'base64'));
  console.log('wrote ' + outPath + ' (' + Math.round(fs.statSync(outPath).size / 1024) + ' KB)');

  page.close(); browser.close(); proc.kill();
  // 清理 profile 目录：Edge 可能还没完全退出，删不掉就重试几次
  const cleanup = (n) => setTimeout(() => {
    try { fs.rmSync(profile, { recursive: true, force: true }); }
    catch (_) { if (n > 0) cleanup(n - 1); }
  }, 400);
  cleanup(8);
})().catch(e => { console.error('ERR', e.message); try { proc.kill(); } catch (_) {} process.exit(1); });
