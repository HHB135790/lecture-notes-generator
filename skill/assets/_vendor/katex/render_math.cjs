// 用离线 KaTeX 0.19.2 + mhchem 扩展把化学式等复杂 LaTeX 转成 MathML（输出给 Python mathrender 用）
const fs = require('fs');
const path = require('path');
const katex = require('./katex.min.js');
const mhchemCode = fs.readFileSync(path.join(__dirname, 'mhchem.min.js'), 'utf8');
const mod = { exports: {} };
new Function('module', 'exports', 'require', mhchemCode)(mod, mod.exports, function (name) {
  if (name === 'katex') return katex;
  return require(name);
});
let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', function (chunk) { input += chunk; });
process.stdin.on('end', function () {
  try {
    const req = JSON.parse(input || '{}');
    const html = katex.renderToString(String(req.tex || ''), {
      displayMode: !!req.display,
      output: 'mathml',
      throwOnError: true,
      strict: 'ignore',
      trust: false
    });
    const m = html.match(/<math[\s\S]*<\/math>/);
    if (!m) throw new Error('KaTeX 没有返回 MathML');
    process.stdout.write(JSON.stringify({ ok: true, mathml: m[0] }));
  } catch (e) {
    process.stdout.write(JSON.stringify({ ok: false, error: String((e && e.message) || e).slice(0, 600) }));
  }
});
