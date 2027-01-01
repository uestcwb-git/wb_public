/**
 * 古文字字形查询 · 后端服务（零依赖，Node 18+）
 *
 * 功能：
 *   GET  /                -> 前端页面（public/index.html）
 *   GET  /api/char?c=马   -> 查询某字的书体字形数据（JSON）
 *   GET  /img?u=/xx/yy.svg-> 汉典图片代理（带 Referer 绕过防盗链）
 *
 * 数据来源：汉典 zdic.net「字源字形」「说文解字」栏目，
 * 字形图出自《说文解字》《甲骨文合集》《金文编》等著录，详见页面底部说明。
 */

const http = require('http');
const fs = require('fs');
const path = require('path');

const PORT = process.env.PORT || 3000;
const UA =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36';
const CACHE_DIR = path.join(__dirname, 'cache');
if (!fs.existsSync(CACHE_DIR)) fs.mkdirSync(CACHE_DIR, { recursive: true });

/* ---------------- 工具 ---------------- */

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

// 去掉 HTML 标签并反转义常见实体
function stripTags(s) {
  return s
    .replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#x?[0-9a-fA-F]+;/g, '')
    .trim();
}

async function fetchText(url, referer) {
  const res = await fetch(url, {
    headers: {
      'User-Agent': UA,
      Referer: referer || 'https://zdic.net/',
      'Accept-Language': 'zh-CN,zh;q=0.9',
    },
  });
  if (!res.ok) throw new Error('HTTP ' + res.status + ' for ' + url);
  return await res.text();
}

// 取某个字的页面 HTML（带磁盘缓存）
async function getCharPage(ch) {
  const cp = ch.codePointAt(0).toString(16).toUpperCase().padStart(4, '0');
  const cacheFile = path.join(CACHE_DIR, cp + '.html');
  if (fs.existsSync(cacheFile)) {
    return fs.readFileSync(cacheFile, 'utf-8');
  }
  const url = 'https://zdic.net/hans/' + encodeURIComponent(ch);
  const html = await fetchText(url);
  fs.writeFileSync(cacheFile, html);
  return html;
}

/* ---------------- 页面解析 ---------------- */

// 截取 <section ... id="xxx" ...> 到下一个 <section 为止
function cutSection(html, id) {
  const start = html.indexOf('id="' + id + '"');
  if (start < 0) return '';
  const begin = html.lastIndexOf('<section', start);
  const next = html.indexOf('<section', start + 10);
  return next > begin ? html.slice(begin, next) : html.slice(begin);
}

// 解析「字源字形」栏目里各书体的字形实例组
function parseGlyphGroups(zyzxHtml) {
  const groups = [];
  if (!zyzxHtml) return groups;
  const detailsParts = zyzxHtml.split('<details');
  for (const part of detailsParts.slice(1)) {
    const typeM = part.match(/data-script-type="([^"]+)"/);
    const nameM = part.match(/<span class="phon-group__name">([^<]+)<\/span>/);
    if (!typeM) continue;
    const glyphs = [];
    // 每个 <figure> 内：一张图 + 一个出处说明
    const figRe =
      /<figure class="glyph-grid__item">[\s\S]*?<img src="(https:\/\/img\.zdic\.net\/[^"]+)"[\s\S]*?(?:<figcaption class="glyph-grid__caption"[^>]*>([\s\S]*?)<\/figcaption>)?<\/figure>/g;
    let m;
    while ((m = figRe.exec(part))) {
      const caption = m[2] ? stripTags(m[2]) : '';
      glyphs.push({ src: m[1], caption });
    }
    if (glyphs.length) {
      groups.push({ type: typeM[1], name: nameM ? nameM[1] : typeM[1], glyphs });
    }
  }
  return groups;
}

// 解析「字源演变」代表字形（图片 + 书体名），仅接受已知书体标签
function parseEvolution(zyzxHtml) {
  const out = [];
  if (!zyzxHtml) return out;
  const KNOWN = ['甲骨文', '金文', '楚系简帛', '说文', '秦系简牍', '楷书'];
  const itemRe =
    /<div class="glyph-evolution__item">[^<]*<a[^>]*>\s*<img src="(https:\/\/img\.zdic\.net\/[^"]+)"[^>]*alt="([^"]*)"[^>]*>[\s\S]{0,200}?<span class="glyph-evolution__label">([^<]+)<\/span>|<div class="glyph-evolution__item">[^<]*<span class="glyph-evolution__link">\s*<img src="(https:\/\/img\.zdic\.net\/[^"]+)"[^>]*alt="([^"]*)"[^>]*>[\s\S]{0,200}?<span class="glyph-evolution__label">([^<]+)<\/span>/g;
  let m;
  while ((m = itemRe.exec(zyzxHtml))) {
    const src = m[1] || m[4];
    const label = (m[3] || m[6] || '').trim();
    if (!KNOWN.includes(label)) continue;
    out.push({ src, alt: m[2] || m[5] || '', label });
  }
  return out;
}

// 解析「说文解字」+「说文解字注」栏目
// 返回 { refChar, shuowen: [{src, kind}] }  kind: xiaozhuan | zhouwen(籀文/大篆) | guwen(古文)
function parseShuowen(html) {
  const result = { refChar: null, shuowen: [] };
  const swjz = cutSection(html, 'swjz');
  if (!swjz) return result;

  // 说文未收该字头，指向参考字（通常是繁体）
  const refM = swjz.match(/请参考「<a href="\/hans\/[^"]+"[^>]*>([^<]+)<\/a>/);
  if (refM) result.refChar = refM[1];

  // 说文正字小篆图（swxz 目录）
  const swxzM = swjz.match(/<img src="(https:\/\/img\.zdic\.net\/swxz\/[^"]+)"/);
  if (swxzM) result.shuowen.push({ src: swxzM[1], kind: 'xiaozhuan' });

  // 说文解字注：每段 <p><img src=".../xz/swdz/xxx.svg">...</p>
  // 依据段内文字判断该图为 篆文 / 古文 / 籀文
  const pRe = /<p><img[^>]*src="(https:\/\/img\.zdic\.net\/xz\/swdz\/[^"]+)"[\s\S]*?<\/p>/g;
  let m;
  while ((m = pRe.exec(swjz))) {
    const text = stripTags(m[0]);
    let kind = 'zhuanwen';
    if (/籒|籀/.test(text)) kind = 'zhouwen';
    else if (/古文/.test(text)) kind = 'guwen';
    result.shuowen.push({ src: m[1], kind });
  }
  return result;
}

/* ---------------- 组装结果 ---------------- */

// 把汉典书体归类为我们界面上的分组
const GROUP_DEFS = [
  {
    key: 'dazhuan',
    title: '大篆（战国文字）',
    types: ['chuwenzi', 'chuanchao'],
    note: '战国楚系简帛、传抄古文等，属大篆体系文字',
  },
  {
    key: 'xiaozhuan',
    title: '小篆',
    types: ['xiaozhuan'],
    note: '《说文解字》小篆',
  },
  {
    key: 'jinwen',
    title: '金文',
    types: ['jinwen'],
    note: '商周青铜器铭文',
  },
  {
    key: 'qinli',
    title: '隶书（秦隶·早期）',
    types: ['qinwenzi'],
    note: '秦系简牍文字，即早期隶书（秦隶）；汉隶碑刻字形后续版本补充',
  },
];

// 图片改走本站代理，避免汉典防盗链
function proxied(src) {
  const u = new URL(src);
  return '/img?u=' + encodeURIComponent(u.pathname);
}

async function queryChar(ch, depth) {
  if (depth === undefined) depth = 0;
  const html = await getCharPage(ch);

  const zyzxHtml = cutSection(html, 'zyzx');
  const groups = parseGlyphGroups(zyzxHtml);
  const evolution = parseEvolution(zyzxHtml);
  const sw = parseShuowen(html);

  // 说文未收时，参考字（繁体）的小篆/籀文/古文补充进来
  let refChar = null;
  if (sw.refChar && depth < 1) {
    refChar = sw.refChar;
    try {
      await sleep(300); // 轻微限速，礼貌抓取
      const sub = await queryChar(sw.refChar, depth + 1);
      for (const g of sub.shuowen) sw.shuowen.push(g);
    } catch (e) {
      /* 参考字抓取失败不致命 */
    }
  }

  // 把说文图并入对应分组（籀文/古文→大篆，小篆/篆文→小篆）
  const extra = { xiaozhuan: [], dazhuan: [] };
  for (const g of sw.shuowen) {
    if (g.kind === 'xiaozhuan' || g.kind === 'zhuanwen') {
      extra.xiaozhuan.push({ src: g.src, caption: '《说文解字》' });
    } else if (g.kind === 'zhouwen') {
      extra.dazhuan.push({ src: g.src, caption: '《说文解字》籀文' });
    } else if (g.kind === 'guwen') {
      extra.dazhuan.push({ src: g.src, caption: '《说文解字》古文' });
    }
  }

  const scripts = [];
  for (const def of GROUP_DEFS) {
    let glyphs = [];
    for (const grp of groups) {
      if (def.types.includes(grp.type)) {
        glyphs.push(
          ...grp.glyphs.map((g) => ({
            src: proxied(g.src),
            caption: grp.name + (g.caption ? ' · ' + g.caption : ''),
          }))
        );
      }
    }
    if (extra[def.key]) {
      glyphs.push(...extra[def.key].map((g) => ({ ...g, src: proxied(g.src) })));
    }
    // 去重
    const seen = new Set();
    glyphs = glyphs.filter((g) => (seen.has(g.src) ? false : (seen.add(g.src), true)));
    scripts.push({
      key: def.key,
      title: def.title,
      note: def.note,
      count: glyphs.length,
      glyphs: glyphs.slice(0, 60), // 控制单字返回量
    });
  }

  // 字源演变（代表字形，供结果页顶部"演变"展示；按要求去掉甲骨文）
  const evo = evolution
    .filter((e) => e.label !== '甲骨文')
    .map((e) => ({ ...e, src: proxied(e.src) }));

  return { char: ch, refChar, scripts, evolution: evo };
}

/* ---------------- 图片代理 ---------------- */

async function proxyImage(imgPath, res) {
  const upstream = await fetch('https://img.zdic.net' + imgPath, {
    headers: { 'User-Agent': UA, Referer: 'https://zdic.net/' },
  });
  if (!upstream.ok) {
    res.writeHead(upstream.status, { 'Content-Type': 'text/plain' });
    res.end('upstream ' + upstream.status);
    return;
  }
  const buf = Buffer.from(await upstream.arrayBuffer());
  res.writeHead(200, {
    'Content-Type': upstream.headers.get('content-type') || 'image/svg+xml',
    'Cache-Control': 'public, max-age=86400',
  });
  res.end(buf);
}

/* ---------------- HTTP 服务 ---------------- */

const server = http.createServer(async (req, res) => {
  try {
    const u = new URL(req.url, 'http://localhost');

    if (u.pathname === '/' || u.pathname === '/index.html') {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(fs.readFileSync(path.join(__dirname, 'index.html')));
      return;
    }

    // 静态资源（manifest / sw.js / 图标），仅允许白名单文件名（无目录层级）
    const MIME = {
      '.webmanifest': 'application/manifest+json; charset=utf-8',
      '.js': 'application/javascript; charset=utf-8',
      '.png': 'image/png',
      '.svg': 'image/svg+xml',
      '.html': 'text/html; charset=utf-8',
    };
    const rel = decodeURIComponent(u.pathname);
    if (/^\/(manifest\.webmanifest|sw\.js|[\w.\-]+\.png)$/.test(rel)) {
      const fp = path.join(__dirname, rel.replace('/', path.sep));
      if (fs.existsSync(fp)) {
        res.writeHead(200, {
          'Content-Type': MIME[path.extname(fp)] || 'application/octet-stream',
          'Cache-Control': 'public, max-age=3600',
        });
        res.end(fs.readFileSync(fp));
        return;
      }
    }

    if (u.pathname === '/api/char') {
      const raw = (u.searchParams.get('c') || '').trim();
      if (!raw) {
        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ error: '缺少参数 c（要查询的汉字）' }));
        return;
      }
      const ch = Array.from(raw)[0];
      if (!/[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]/.test(ch)) {
        res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ error: '「' + ch + '」不是汉字' }));
        return;
      }
      try {
        const data = await queryChar(ch);
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify(data));
      } catch (e) {
        res.writeHead(502, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ error: '字库源暂时无法访问，请稍后再试（' + e.message + '）' }));
      }
      return;
    }

    if (u.pathname === '/img') {
      const p = u.searchParams.get('u') || '';
      if (!/^\/[a-z0-9/_\-]+\.svg$/i.test(p)) {
        res.writeHead(400, { 'Content-Type': 'text/plain' });
        res.end('bad path');
        return;
      }
      await proxyImage(p, res);
      return;
    }

    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Not Found');
  } catch (e) {
    res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Server Error: ' + e.message);
  }
});

server.listen(PORT, () => {
  console.log('古文字字形查询服务已启动: http://localhost:' + PORT);
});
