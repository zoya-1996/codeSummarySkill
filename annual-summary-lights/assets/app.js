/* Code Year Review · H5 runtime（无依赖）
 * 数据：window.__DATA__（collect.py 生成）+ window.__STORY__（Claude 写的文案，可选）
 * 任何一页的文案缺失，都会用下面的默认文案兜底；任何一页渲染出错，只会跳过那一页。 */
(function () {
  'use strict';

  const D = window.__DATA__;
  const S = window.__STORY__ || {};
  const stage = document.getElementById('stage');
  if (!D || !D.totals) {
    stage.innerHTML = '<div class="empty">还没有数据。<br>请先运行 collect.py，再用 render.py 生成这个页面。</div>';
    return;
  }

  /* ───────────────────────── utils ───────────────────────── */
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ESC[c]);
  const md = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, '<em>$1</em>').replace(/\n/g, '<br>')
    .replace(/([A-Za-z0-9_.@/]+(?:-[A-Za-z0-9_.@/]+)+)/g, '<span class="nw">$1</span>');
  const fmt = (n) => Math.round(n || 0).toLocaleString('en-US');
  const wanNum = (n) => (n / 1e4).toFixed(n >= 1e5 ? 1 : 2).replace(/\.?0+$/, '');
  const wan = (n) => (n >= 1e4 ? wanNum(n) + '\u00A0万' : fmt(n));
  const wanLines = (n) => (n >= 1e4 ? `${wanNum(n)}\u00A0万行` : `${fmt(n)}\u00A0行`);
  const wanShort = (n) => (n >= 1e4 ? (n / 1e4).toFixed(1).replace(/\.0$/, '') + '万' : fmt(n));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const sum = (a) => a.reduce((x, y) => x + y, 0);
  const pad2 = (n) => String(n).padStart(2, '0');
  const WD = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日'];
  const toDate = (s) => { const p = s.split('-').map(Number); return new Date(p[0], p[1] - 1, p[2]); };
  const iso = (d) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
  const md2 = (s) => { const d = toDate(s); return `${d.getMonth() + 1}月${d.getDate()}日`; };
  const ymd = (s) => { const d = toDate(s); return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`; };
  const dotDate = (s) => String(s || '').replace(/-/g, '.');
  const daypart = (h) => (h < 5 ? '凌晨' : h < 8 ? '清晨' : h < 11 ? '上午' : h < 13 ? '中午' : h < 18 ? '下午' : h < 23 ? '晚上' : '深夜');
  const trunc = (s, n) => { const a = Array.from(String(s)); return a.length > n ? a.slice(0, n - 1).join('') + '…' : a.join(''); };
  const hashStr = (s) => { let h = 2166136261; for (const ch of String(s)) { h ^= ch.codePointAt(0); h = Math.imul(h, 16777619); } return h >>> 0; };
  const mulberry = (a) => () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const hexRgb = (h) => { h = String(h || '#888').replace('#', ''); if (h.length === 3) h = h.split('').map((c) => c + c).join(''); const n = parseInt(h, 16) || 0; return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
  const liftRgb = (hex) => { // 深色的语言色在夜空上看不清，提亮一点
    let [r, g, b] = hexRgb(hex); const L = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255, min = 0.5;
    if (L < min) { const k = (min - L) / (1 - L + 1e-6); r = Math.round(r + (255 - r) * k); g = Math.round(g + (255 - g) * k); b = Math.round(b + (255 - b) * k); }
    return [r, g, b];
  };
  const liftCss = (hex) => `rgb(${liftRgb(hex).join(',')})`;
  // ?static：静态预览模式（关闭动画、星空只画几帧），方便截图检查排版
  const STATIC = /[?&]static\b/.test(location.search);
  if (STATIC) document.documentElement.classList.add('static');
  const reduce = STATIC || window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const touch = window.matchMedia('(hover: none), (pointer: coarse)').matches;
  // 地址栏 # 后面：空的或者是页码，才由我们写页码（#7 直接打开第 7 页）；托管平台在那里放了别的（例如访问凭证），就一个字都不动，
  // 不然翻几页之后刷新、转发当前地址，都会打不开
  const OWN_HASH = /^(#\d*)?$/.test(location.hash);
  const Music = window.AnnualMusic || { userStart() {}, toggle() {}, chime() {}, isPlaying: () => false };

  /* ───────────────────────── data ───────────────────────── */
  const T = D.totals, M = D.moments || {}, meta = D.meta || {}, W = D.wealth || {};
  const SP = S.pages || {};
  const NAME = S.name || (D.me && D.me.name) || '你';
  const hasCommits = T.commits > 0;
  const PERSONA = meta.persona || (hasCommits ? 'code' : 'mixed');
  const VERB = meta.verb || (hasCommits ? '提交' : '保存');
  const NEXT = String(meta.nextLabel || (Number(String(meta.labelBig || new Date().getFullYear()).slice(0, 4)) + 1));
  const FORTUNE_ONLY = S.mode === 'fortune' || meta.mode === 'fortune';
  const DOCS = D.docs || {};
  const OFFICEISH = PERSONA === 'office' || PERSONA === 'creative' || (!hasCommits && (DOCS.touched || 0) > 0);
  const THING = OFFICEISH ? '文件' : '代码';            // 「保存文件」还是「提交代码」
  const WORKING = OFFICEISH ? '忙' : '写代码';
  const FTAG = { word: ['W', '#2B579A'], ppt: ['P', '#D24726'], excel: ['X', '#217346'], pdf: ['PDF', '#E2574C'], design: ['Ps', '#A259FF'], image: ['图', '#E59A1F'], media: ['▶', '#E91E63'], note: ['M', '#7C7C86'], code: ['</>', '#3FA9D8'] };
  const ftag = (cat) => { const f = FTAG[cat] || FTAG.code; return `<span class="ftag" style="--c:${f[1]}">${f[0]}</span>`; };
  const baseName = (x) => String(x || '').split('/').pop();
  const stemName = (x) => baseName(x).replace(/\.[^.]+$/, '');
  const skip = new Set(S.skip || []);
  const daily = D.daily || {};
  const dayTotal = (s) => { const v = daily[s]; return v ? v[0] + v[1] : 0; };
  const HR = D.hourly || new Array(24).fill(0), HT = sum(HR) || 1;
  const share = (hs) => sum(hs.map((h) => HR[h])) / HT;
  const nightShare = share([22, 23, 0, 1, 2, 3, 4]);
  const morningShare = share([5, 6, 7, 8]);
  const officeShare = share([9, 10, 11, 12, 13, 14, 15, 16, 17, 18]);
  const eveShare = share([19, 20, 21]);
  const peakHour = HR.indexOf(Math.max.apply(null, HR));
  const aiShare = hasCommits ? (T.aiCoauthored || 0) / T.commits : 0;
  const CAT_COLOR = { feat: '#FFC46E', fix: '#FF968A', refactor: '#BBA7FF', perf: '#8FE3C0', style: '#FFB3D1', docs: '#9DB8FF', test: '#6FD3E0', chore: '#8E93AE', init: '#FFE6B5', revert: '#FF7A59', wip: '#A6A0B8', other: 'rgba(255,255,255,.26)' };

  const WEEKS = (function () {
    if (!meta.since || !meta.until) return [];
    const since = toDate(meta.since), until = toDate(meta.until), today = toDate(meta.today || meta.until);
    const d = new Date(since); d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    const out = []; let idx = 0;
    while (d <= until && out.length < 120) {
      const w = { count: 0, days: [] };
      for (let k = 0; k < 7; k++) {
        const s = iso(d), inRange = d >= since && d <= until, n = inRange ? dayTotal(s) : 0;
        w.days.push({ date: s, n, inRange, future: d > today, idx: inRange ? idx++ : 0 });
        w.count += n; d.setDate(d.getDate() + 1);
      }
      out.push(w);
    }
    return out;
  })();
  const NZ = Object.keys(daily).map(dayTotal).filter((n) => n > 0).sort((a, b) => a - b);
  const qt = (p) => (NZ.length ? NZ[Math.min(NZ.length - 1, Math.floor(p * NZ.length))] : 1);
  const Q1 = qt(0.25), Q2 = qt(0.5), Q3 = qt(0.8);
  const level = (n) => (!n ? 0 : n <= Q1 ? 1 : n <= Q2 ? 2 : n <= Q3 ? 3 : 4);

  const copy = (id, def) => {
    const s = SP[id] || {};
    const body = Array.isArray(s.body) ? s.body : s.body ? [s.body] : (def.body || []);
    return { kicker: s.kicker || def.kicker, headline: s.headline || def.headline, body: body.filter(Boolean), s };
  };
  const kick = (t) => `<div class="kicker" data-r><span class="no"></span><span>${esc(t)}</span></div>`;
  const h1 = (t) => (t ? `<h1 class="h1" data-r>${md(t)}</h1>` : '');
  const paras = (a) => a.filter(Boolean).map((t) => `<p class="p" data-r>${md(t)}</p>`).join('');

  const ICON = {
    arrow: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
    image: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="9" cy="9" r="2"/><path d="M21 15l-5-5L5 21"/></svg>',
    commit: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" style="flex:none"><circle cx="12" cy="12" r="3.2"/><path d="M3 12h5.8M15.2 12H21"/></svg>',
  };

  const whatDid = (m) => (m.kind === 'commit' || m.message ? `提交「${m.message}」` : `${m.kind === 'create' ? '新建' : '保存'}「${m.name || baseName(m.file || '')}」`);

  function momentCard(m) {
    if (!m) return '';
    const when = `${dotDate(m.date)} ${esc(m.time)}`;
    if (m.kind === 'commit') {
      return `<div class="ccard glass" data-r>
        <div class="cc-head"><span class="cc-dot"></span><span class="cc-repo">${esc(m.project)}</span><span class="cc-hash">${esc(m.hash || '')}</span></div>
        <div class="cc-msg"><span class="pr">❯</span><span class="typed" data-text="${esc(m.message)}">${esc(m.message)}</span><span class="caret"></span></div>
        <div class="cc-foot">${m.add != null ? `<span class="add">+${fmt(m.add)}</span><span class="del">−${fmt(m.del)}</span>` : ''}<span class="t">${when}</span></div>
      </div>`;
    }
    const isDoc = m.cat && m.cat !== 'code';
    const label = m.kind === 'create' ? '新建' : '保存';
    const text = isDoc ? (m.name || baseName(m.file)) : m.file;
    const foot = m.files > 1 ? `同一分钟${label}了 ${m.files} 个文件` : m.kind === 'create' ? '这一天，它诞生了' : '最后一次保存';
    return `<div class="ccard glass" data-r>
      <div class="cc-head">${isDoc ? ftag(m.cat) : '<span class="cc-dot save"></span>'}<span class="cc-repo">${esc(m.project)}</span><span class="cc-hash">${label}</span></div>
      <div class="cc-msg${isDoc ? ' doc' : ''}">${isDoc ? '' : '<span class="pr">⌘S</span>'}<span class="typed" data-text="${esc(text)}">${esc(text)}</span><span class="caret"></span></div>
      <div class="cc-foot"><span>${foot}</span><span class="t">${when}</span></div>
    </div>`;
  }

  function skyline(kind, H) {
    const VW = 460, r = mulberry(hashStr(kind + NAME + meta.label));
    const counts = WEEKS.map((w) => w.count);
    while (counts.length < 24) counts.push(0);
    const n = counts.length, max = Math.max(1, ...counts), bw = VW / n;
    let b = '', w = '';
    counts.forEach((c, i) => {
      const v = Math.sqrt(c / max);
      const h = Math.round(H * (0.15 + 0.5 * v) + r() * H * 0.14);
      const x = i * bw, y = H - h;
      b += `<rect x="${(x + 0.35).toFixed(1)}" y="${y}" width="${(bw - 0.7).toFixed(1)}" height="${h + 2}"/>`;
      if (v > 0.75 && r() < 0.5) b += `<rect x="${(x + bw / 2 - 0.5).toFixed(1)}" y="${y - 9}" width="1" height="9"/>`;
      const rows = Math.floor((h - 8) / 7);
      for (let k = 0; k < rows; k++) {
        if (r() < 0.1 + v * 0.5) w += `<rect class="sw" x="${(x + bw / 2 - 1.5).toFixed(1)}" y="${y + 6 + k * 7}" width="3" height="3" style="--d:${(r() * 4).toFixed(2)}s;--o:${(0.35 + r() * 0.65).toFixed(2)}"/>`;
      }
    });
    return `<svg class="skyline" viewBox="0 0 ${VW} ${H}" preserveAspectRatio="xMidYMax meet" aria-hidden="true">
      <defs><linearGradient id="sk-${kind}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0D1131"/><stop offset="1" stop-color="#03040B"/></linearGradient>
      <radialGradient id="hz-${kind}" cx=".5" cy="1" r=".75"><stop offset="0" stop-color="#FFAA5A" stop-opacity=".26"/><stop offset="1" stop-color="#FFAA5A" stop-opacity="0"/></radialGradient></defs>
      <rect class="haze" x="0" y="0" width="${VW}" height="${H}" fill="url(#hz-${kind})"/>
      <g fill="url(#sk-${kind})">${b}</g><g>${w}</g></svg>`;
  }

  /* ───────────────────────── pages ───────────────────────── */
  function pCover() {
    const s = SP.cover || {};
    const title = S.title || s.title || '那些亮着灯的夜晚';
    const yrs = (D.career && D.career.years) || 1;
    const sub = s.subtitle || (yrs >= 2 && hasCommits ? `致 ${NAME} · 写代码的第 ${yrs} 年` : `致 ${NAME}`);
    const big = String(meta.labelBig || meta.label || '');
    const digits = Array.from(big).map((ch) => `<span data-r>${esc(ch)}</span>`).join('');
    return {
      id: 'cover',
      html: `<div class="inner">
        <div class="cover-k" data-r>YEAR IN REVIEW · 年度总结</div>
        <div class="yr${big.length > 4 ? ' long' : ''}" aria-label="${esc(big)}">${digits}</div>
        ${meta.labelSmall ? `<div class="yr-sub" data-r>${esc(meta.labelSmall)}</div>` : ''}
        <h1 class="cover-title" data-r>${md(title)}</h1>
        <p class="cover-sub" data-r>${md(sub)}</p>
        <button class="btn-start" type="button" data-r data-act="start">开始回忆 ${ICON.arrow}</button>
        <p class="cover-tip" data-r>${touch ? '上滑或轻触按钮开始' : '滚动鼠标、按 ↓ 或点按钮开始'} · 右上角可开关音乐</p>
      </div>${skyline('cover', 190)}`,
    };
  }

  function pFirst() {
    const f = M.first; if (!f) return null;
    const c = copy('first', {
      kicker: '序章 · 第一盏灯',
      headline: f.kind === 'commit' ? '故事，从这一行开始' : f.kind === 'create' ? '故事，\n从新建这份文件开始' : '故事，从这个文件开始',
      body: [`这是你在 ${meta.label} 留下的第一个足迹。`, T.events > 1 ? `在它之后，还有 ${fmt(T.events - 1)} 个。` : ''],
    });
    const d = toDate(f.date);
    return {
      id: 'first',
      html: `<div class="inner">${kick(c.kicker)}
        <div class="datehero" data-r><span class="num">${d.getMonth() + 1}</span><span class="u">月</span><span class="num">${d.getDate()}</span><span class="u">日</span></div>
        <div class="datemeta" data-r>${WD[f.weekday]} · ${daypart(f.hour)} ${esc(f.time)}</div>
        ${momentCard(f)}${h1(c.headline)}${paras(c.body)}</div>`,
    };
  }

  function pNumbers() {
    const lines = W.yearLines || 0, words = DOCS.words || 0, slides = DOCS.slides || 0;
    const stats = [];
    if (OFFICEISH) {
      if (DOCS.touched) stats.push({ v: DOCS.touched, u: '份', l: '动过的文件' });
      stats.push({ v: T.activeDays, u: '天', l: '有你的足迹' });
      if (words >= 1e4) stats.push({ v: words, u: '万字', l: '文档里的字', f: 'wan' });
      else if (slides) stats.push({ v: slides, u: '页', l: 'PPT' });
      else if (words) stats.push({ v: words, u: '字', l: '文档里的字' });
      stats.push({ v: T.projects, u: '个', l: '项目' });
      if (stats.length < 4 && DOCS.editMinutes) stats.push({ v: Math.round(DOCS.editMinutes / 60), u: '小时', l: '文件里记下的编辑时长' });
      if (stats.length < 4) stats.push({ v: T.saves, u: '次', l: '保存' });
    } else {
      if (hasCommits) stats.push({ v: T.commits, u: '次', l: '提交' });
      stats.push({ v: T.activeDays, u: '天', l: '有你的足迹' });
      if (lines) stats.push({ v: lines, u: lines >= 1e4 ? '万行' : '行', l: W.yearLinesGit ? '写下的代码' : '经手的代码', f: lines >= 1e4 ? 'wan' : '' });
      stats.push({ v: T.projects, u: '个', l: '项目' });
      if (stats.length < 4 && DOCS.touched) stats.push({ v: DOCS.touched, u: '份', l: '动过的文件' });
      if (stats.length < 4 && T.saves) stats.push({ v: T.saves, u: '次', l: '保存' });
      if (stats.length < 4) stats.push({ v: T.nightEvents, u: '次', l: '夜里的足迹' });
    }
    const cells = stats.slice(0, 4).map((s2) => `<div class="stat"><div class="num"><span data-count="${s2.v}" data-fmt="${s2.f || ''}">${s2.f === 'wan' ? wanNum(s2.v) : fmt(s2.v)}</span><small>${s2.u}</small></div><div class="lab">${s2.l}</div></div>`).join('');
    let prevLine = '';
    if (D.prev && D.prev.commits && hasCommits && !OFFICEISH) {
      const r = T.commits / D.prev.commits - 1;
      prevLine = r >= 0.05 ? `比上一年多了 **${Math.round(r * 100)}%**。` : r <= -0.05 ? `比上一年少了 ${Math.round(-r * 100)}%——慢下来，也是一种成长。` : '和上一年差不多，稳稳当当。';
    }
    const avg = T.activeDays ? T.events / T.activeDays : 0;
    const span = meta.partial ? `到今天为止的 ${meta.daysElapsed} 天里` : `这 ${meta.daysTotal} 天里`;
    const hours = DOCS.editMinutes ? Math.round(DOCS.editMinutes / 60) : 0;
    const c = copy('numbers', {
      kicker: '这一年',
      headline: `这是你的 ${meta.label}，\n用数字写成`,
      body: [OFFICEISH
        ? `${span}，有 ${T.activeDays} 天你在忙${hours ? `；文件里记下的编辑时长，加起来有 ${hours} 个小时` : ''}。`
        : `${span}，有 ${T.activeDays} 天你在写代码，平均每个活跃日 ${avg.toFixed(1)} 个足迹。${prevLine}`],
    });
    let items = [];
    const cats = (D.categories || []).filter((x) => x.count > 0);
    const fmix = (D.mix || []).filter((x) => x.count > 0);
    if (!OFFICEISH && hasCommits && cats.length >= 2) {
      const named = cats.filter((x) => x.key !== 'other').slice(0, 6);
      items = named.map((x) => ({ label: x.label, n: x.count, c: CAT_COLOR[x.key] || CAT_COLOR.other }));
      const rest = sum(cats.map((x) => x.count)) - sum(named.map((x) => x.count));
      if (rest > 0) items.push({ label: '其他', n: rest, c: CAT_COLOR.other });
    } else if (fmix.length >= 2) {
      items = fmix.slice(0, 7).map((x) => ({ label: x.label, n: x.count, c: liftCss(x.color) }));
    }
    const tot = sum(items.map((x) => x.n)) || 1;
    const mix = items.length >= 2 ? `<div class="mix" data-r><div class="mix-bar">${items.map((it, k) => `<i style="flex:${it.n} 1 0;--c:${it.c};--k:${k}"></i>`).join('')}</div>
        <div class="mix-legend">${items.map((it) => `<span><b style="--c:${it.c}"></b>${esc(it.label)} ${Math.max(1, Math.round((it.n / tot) * 100))}%</span>`).join('')}</div></div>` : '';
    return { id: 'numbers', html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}<div class="stats" data-r>${cells}</div>${mix}${paras(c.body)}</div>` };
  }

  function pCity() {
    const n = WEEKS.length; if (!n || !T.activeDays) return null;
    const VW = n * 10, base = 84;
    const maxW = Math.max(1, ...WEEKS.map((w) => w.count));
    let blds = '', wins = '', glow = '';
    WEEKS.forEach((w, i) => {
      const x = i * 10 + 1;
      const extra = Math.round(6 + 66 * Math.sqrt(w.count / maxW));
      const top = base - 5 - extra;
      blds += `<rect class="b" x="${x}" y="${top}" width="8" height="${130 - top}" rx=".8"/>`;
      w.days.forEach((d, k) => {
        if (!d.inRange) return;
        const lv = level(d.n), y = base + k * 6;
        wins += `<rect class="w${d.future ? ' f' : ''}${lv ? ' l' + lv : ''}" x="${x + 2}" y="${y}" width="4" height="4" style="transition-delay:${Math.round(d.idx * 5.2)}ms"/>`;
        if (lv >= 3) glow += `<rect x="${x + 1}" y="${y - 1}" width="6" height="6"/>`;
      });
    });
    const months = [];
    WEEKS.forEach((w, i) => w.days.forEach((d) => { if (d.inRange && d.date.slice(8) === '01') months.push({ i, m: Number(d.date.slice(5, 7)) }); }));
    const step = months.length > 12 ? Math.ceil(months.length / 12) : 1;
    const labels = months.filter((_, k) => k % step === 0).map(({ i, m }) => `<span style="left:${(((i + 0.5) / n) * 100).toFixed(2)}%">${m}月</span>`).join('');
    const span = meta.partial ? `到今天的 ${meta.daysElapsed} 天里` : `这 ${meta.daysTotal} 天里`;
    const c = copy('city', {
      kicker: '亮灯的城',
      headline: `${span}，\n有 **${T.activeDays}** 天，你的窗口亮着灯`,
      body: ['每一栋楼是一周，每一扇窗是一天。灯越亮，那天你写得越多。',
        M.streak && (M.streak.projects || []).length ? `最长的那 ${M.streak.days} 天，你大多在 ${M.streak.projects.join('、')} 里。` : '',
        M.break && M.comeback ? `歇了 ${M.break.days} 天之后，回来的第一件事是${whatDid(M.comeback)}。` : ''],
    });
    const st = M.streak, br = M.break, facts = [];
    if (st && st.days >= 2) facts.push(`<div class="fact glass"><div class="num">${st.days}<small>天</small></div><div class="lab">最长连续亮灯<br>${md2(st.start)} – ${md2(st.end)}</div></div>`);
    if (br) facts.push(`<div class="fact glass"><div class="num">${br.days}<small>天</small></div><div class="lab">最长的一次熄灯<br>${md2(br.start)} – ${md2(br.end)}</div></div>`);
    if (facts.length === 1) facts[0] = facts[0].replace('fact glass', 'fact glass wide');
    const lg = ['rgba(255,255,255,.08)', 'rgba(255,200,130,.42)', 'rgba(255,196,110,.7)', '#FFC46E', '#FFEBC4'].map((c2) => `<i style="background:${c2}"></i>`).join('');
    return {
      id: 'city',
      html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}
        <div class="city" data-r>
          <svg viewBox="0 0 ${VW} 132" role="img" aria-label="全年每天的足迹">
            <defs><linearGradient id="cityB" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1B2050"/><stop offset="1" stop-color="#0A0C24"/></linearGradient>
            <filter id="cityGlow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.6"/></filter></defs>
            <g>${blds}</g><g class="glow" fill="#FFB257" filter="url(#cityGlow)">${glow}</g><g>${wins}</g>
            <line class="ground" x1="0" x2="${VW}" y1="130.5" y2="130.5"/>
          </svg>
          <div class="city-m">${labels}</div>
          <div class="city-tip"></div>
        </div>
        <div class="legend" data-r>少 ${lg} 多</div>
        ${facts.length ? `<div class="facts" data-r>${facts.join('')}</div>` : ''}
        ${paras(c.body)}</div>`,
      init(el) {
        const svg = $('.city svg', el), tip = $('.city-tip', el);
        let hideT = 0;
        svg.addEventListener('click', (e) => {
          e.stopPropagation();
          const r = svg.getBoundingClientRect();
          const i = clamp(Math.floor(((e.clientX - r.left) / r.width) * n), 0, n - 1);
          const w = WEEKS[i], ds = w.days.filter((d) => d.inRange);
          if (!ds.length) return;
          const best = ds.reduce((a, b) => (b.n > a.n ? b : a), ds[0]);
          const wk = (D.weeks || {})[w.days[0].date] || {};
          const said = wk.text && wk.text !== '私密文件' ? `<span class="tip-q${wk.kind === 'commit' ? '' : ' doc'}">${esc(wk.text)}</span>` : '';
          tip.innerHTML = `${md2(ds[0].date)} – ${md2(ds[ds.length - 1].date)} · <b>${w.count}</b> 个足迹${best.n ? `<br>最亮的一天：${md2(best.date)}（${best.n}）` : ''}${w.count && wk.project ? `<br>主要在 <b>${esc(wk.project)}</b>` : ''}${w.count ? said : ''}`;
          const half = tip.offsetWidth / 2, cw = r.width;      // 提示变宽了：按实际宽度夹在日历范围内，不出屏幕
          tip.style.left = `${clamp(((i + 0.5) / n) * cw, Math.min(half, cw / 2), Math.max(cw - half, cw / 2))}px`;
          tip.classList.add('show');
          clearTimeout(hideT); hideT = setTimeout(() => tip.classList.remove('show'), w.count && (wk.project || said) ? 4200 : 2600);
        });
      },
    };
  }

  function pTimeline() {
    const ms = D.months || []; if (ms.length < 2 || !T.events) return null;
    const maxE = Math.max(1, ...ms.map((m) => m.events));
    const items = (SP.timeline && SP.timeline.items) || {};
    const peak = ms.reduce((a, b) => (b.events > a.events ? b : a), ms[0]);
    const multiYear = new Set(ms.map((m) => m.month.slice(0, 4))).size > 1;
    const rows = ms.map((m) => {
      const v = m.events / maxE, s = 6 + v * 12, mm = Number(m.month.slice(5));
      const label = multiYear && mm === 1 ? `${m.month.slice(2, 4)}.1` : `${mm}月`;
      const top = m.projects && m.projects[0];
      const text = items[m.month] ? md(items[m.month]) : m.events ? `<b>${esc(top ? top.name : '')}</b>${m.events} 个足迹` : m.future ? '未完待续' : '歇了一歇';
      // 点开一个月：那个月有几天亮着灯、主要在哪几个项目，以及当月的几条原话
      const samples = (m.samples || []).filter((x) => x && x.text && x.date && x.text !== '私密文件').slice(0, 3);
      const stat = [`${m.activeDays || 0} 天有足迹`, `${fmt(m.events)} 个足迹`, (m.projects || []).slice(0, 2).map((p) => p.name).join('、')].filter(Boolean).map(esc).join(' · ');
      const more = m.events ? `<span class="chev" aria-hidden="true">›</span><div class="tl-more"><div class="tl-in"><div class="tl-stat">${stat}</div>${samples.map((x) => `<div class="tl-s${x.kind === 'commit' ? '' : ' doc'}"><i>${Number(x.date.slice(5, 7))}/${Number(x.date.slice(8))}</i><span>${esc(x.text)}</span></div>`).join('')}</div></div>` : '';
      return `<li class="${m.events ? 'has-more' : 'zero'}${m.future ? ' future' : ''}${m === peak && m.events ? ' peak' : ''}" data-r><span class="m">${label}</span><span class="dot" style="--s:${s.toFixed(1)}px;--v:${v.toFixed(2)}"></span><span class="t">${text}</span>${more}</li>`;
    }).join('');
    const c = copy('timeline', {
      kicker: `${ms.length} 个月`,
      headline: `${Number(peak.month.slice(5))}月最忙，\n你留下了 **${peak.events}** 个足迹`,
      body: [],
    });
    return {
      id: 'timeline',
      html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}<ol class="tl">${rows}</ol><div class="tl-hint" data-r>点一个月，看看那个月的你</div>${paras(c.body)}</div>`,
      init(el) {
        const lis = $$('.tl li.has-more', el), hintEl = $('.tl-hint', el);
        lis.forEach((li) => li.addEventListener('click', () => {
          const on = !li.classList.contains('open');
          lis.forEach((x) => x.classList.remove('open'));
          li.classList.toggle('open', on);
          if (hintEl) hintEl.classList.add('gone');
        }));
        const first = $('.tl li.peak.has-more', el);      // 默认展开最忙的那个月，也让人知道月份可以点开
        if (first) first.classList.add('open');
      },
    };
  }

  function pRhythm() {
    if (!sum(HR)) return null;
    const r0 = SP.rhythm || {};
    let persona = nightShare >= 0.3 ? '夜猫子' : morningShare >= 0.15 ? '早起鸟' : officeShare >= 0.72 ? '准点派' : eveShare + nightShare >= 0.4 ? '晚风派' : '全天候选手';
    persona = r0.persona || persona;
    const cx = 150, cy = 150, R0 = 58, RL = 62, maxH = Math.max(...HR, 1), OR = R0 + RL + 16;
    let bars = '', ticks = '', labels = '';
    for (let h = 0; h < 24; h++) {
      const a = (h / 24) * Math.PI * 2 - Math.PI / 2, ca = Math.cos(a), sa = Math.sin(a);
      const len = HR[h] ? 7 + (HR[h] / maxH) * RL : 0;
      const col = h >= 22 || h < 5 ? '#FFC46E' : h < 8 ? '#FF968A' : h < 18 ? '#9DB8FF' : '#BBA7FF';
      if (len) bars += `<line class="bar" x1="${(cx + ca * R0).toFixed(1)}" y1="${(cy + sa * R0).toFixed(1)}" x2="${(cx + ca * (R0 + len)).toFixed(1)}" y2="${(cy + sa * (R0 + len)).toFixed(1)}" stroke="${col}" style="--len:${len.toFixed(1)};--k:${h}"${h === peakHour ? ' filter="url(#barGlow)"' : ''}/>`;
      ticks += `<circle cx="${(cx + ca * (R0 - 9)).toFixed(1)}" cy="${(cy + sa * (R0 - 9)).toFixed(1)}" r="${h % 6 ? 0.9 : 1.6}" fill="rgba(255,255,255,${h % 6 ? 0.22 : 0.55})"/>`;
      if (h === 6 || h === 18) labels += `<text class="hl" x="${(cx + ca * OR).toFixed(1)}" y="${(cy + sa * OR).toFixed(1)}">${h}:00</text>`;
    }
    const oy = OR;
    const icons = `<defs><mask id="moonM"><circle r="7" fill="#fff"/><circle cx="3.4" cy="-2.4" r="6.2" fill="#000"/></mask>
      <filter id="barGlow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
      <g transform="translate(${cx} ${cy - oy})"><circle r="7" fill="#EEF0FF" mask="url(#moonM)"/></g>
      <g transform="translate(${cx} ${cy + oy})" stroke="#FFD27A" stroke-width="1.4" stroke-linecap="round"><circle r="4.6" fill="#FFD27A" stroke="none"/>${[0, 45, 90, 135, 180, 225, 270, 315].map((d) => { const a = (d * Math.PI) / 180; return `<line x1="${(Math.cos(a) * 7.5).toFixed(1)}" y1="${(Math.sin(a) * 7.5).toFixed(1)}" x2="${(Math.cos(a) * 10).toFixed(1)}" y2="${(Math.sin(a) * 10).toFixed(1)}"/>`; }).join('')}</g>`;
    const WK = D.weekday || [0, 0, 0, 0, 0, 0, 0], wmax = Math.max(...WK, 1);
    const wk = WK.map((v, i) => `<i class="${i >= 5 ? 'we' : ''}" style="--h:${((v / wmax) * 100).toFixed(1)}%;--k:${i}"></i>`).join('');
    const c = copy('rhythm', {
      kicker: '作息',
      headline: /鸟|猫/.test(persona) ? `你是一只**${persona}**` : `你是**${persona}**`,
      body: [
        `你最常在 **${peakHour} 点**前后${WORKING}，${Math.round(nightShare * 100)}% 的足迹留在了晚上十点之后。`,
        T.weekendDays ? `有 ${T.weekendDays} 个周末的日子，你也和${THING}待在一起。` : '周末，你都留给了自己。',
      ],
    });
    return {
      id: 'rhythm',
      html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}
        <div class="clock" data-r><svg viewBox="0 0 300 300" aria-hidden="true">${icons}
          <circle class="ring" cx="${cx}" cy="${cy}" r="${R0}"/><circle class="ring" cx="${cx}" cy="${cy}" r="${R0 + RL + 4}" stroke-dasharray="1 5"/>
          ${ticks}${labels}${bars}</svg>
          <div class="center"><div class="num">${peakHour}<small>:00</small></div><div class="lab">最常出没</div></div></div>
        <div data-r><div class="week">${wk}</div><div class="week-l"><span>一</span><span>二</span><span>三</span><span>四</span><span>五</span><span>六</span><span>日</span></div></div>
        ${paras(c.body)}</div>`,
    };
  }

  function pNight() {
    const m = M.latestNight;
    if (!m) {
      const c = copy('night', { kicker: '深夜', headline: '你把夜晚留给了自己', body: [`这一年，你几乎没有在深夜${WORKING}。`, '能按时收工、好好睡觉，本身就是一种了不起的本事。'] });
      const moon = '<svg class="sleep-moon" viewBox="0 0 120 120" data-r aria-hidden="true"><defs><mask id="slm"><rect width="120" height="120" fill="#fff"/><circle cx="74" cy="44" r="34" fill="#000"/></mask></defs><circle cx="56" cy="60" r="38" fill="#F3EEDC" mask="url(#slm)"/><text x="88" y="38" font-family="Didot,serif" font-size="18" fill="#F3EEDC" opacity=".8">z</text><text x="100" y="24" font-family="Didot,serif" font-size="13" fill="#F3EEDC" opacity=".55">z</text></svg>';
      return { id: 'night', html: `<div class="inner">${kick(c.kicker)}${moon}${h1(c.headline)}${paras(c.body)}</div>` };
    }
    const hm = m.time.split(':');
    const c = copy('night', {
      kicker: '深夜',
      headline: m.hour < 5 ? '城市都睡了，你还醒着' : '夜已经很深了，你还在',
      body: [
        m.session ? `那一晚，你从 ${m.session.start} 一直忙到 ${m.time}，留下了 ${m.session.count} 个足迹。` : '',
        T.deepNightEvents ? `这一年，你有 **${T.deepNightEvents}** 次在午夜之后${VERB}${THING}。` : `这一年，你有 **${T.nightEvents}** 次在晚上十点之后${VERB}${THING}。`,
        m.session ? '' : '那些夜里，屏幕的光是你唯一的灯。也请记得早点睡。',
      ],
    });
    return {
      id: 'night',
      html: `<div class="inner">${kick(c.kicker)}
        <div class="nclock" data-r><span>${hm[0]}<span class="colon">:</span>${hm[1]}</span><small>${daypart(m.hour)}</small></div>
        <div class="ndate" data-r>${ymd(m.date)} · ${WD[m.weekday]}</div>
        ${momentCard(m)}${h1(c.headline)}${paras(c.body)}</div>`,
    };
  }

  function pHoliday() {
    const hs = (D.holidays || []).slice(0, 4); if (!hs.length) return null;
    const f = hs[0].name;
    const head = f === '除夕' || f.indexOf('大年') === 0 ? '万家灯火的时候，\n你守着另一盏灯' : f === '中秋节' ? '月亮最圆的那天，\n你也在' : f === '程序员节' ? '1024，\n属于你的节日' : f === '跨年夜' ? '新年钟声响起时，\n你还在' : '节日里，\n你也没有走远';
    const items = hs.map((h) => {
      const it = h.items[0] || {};
      const what = it.kind === 'commit' ? it.message : `保存了 ${it.file || ''}`;
      return `<li class="glass" data-r><span class="tag">${esc(h.name)}</span><div><div class="when">${md2(h.date)} · ${esc(it.time || '')}${h.count > 1 ? ` · 共 ${h.count} 次` : ''}</div><div class="what">${esc(what)}</div></div></li>`;
    }).join('');
    const c = copy('holiday', { kicker: '节日', headline: head, body: [`这一年，有 ${D.holidays.length} 个节日里留下了你的足迹。`, '希望那些时刻，也有人在等你回家。'] });
    return { id: 'holiday', html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}<ul class="hol">${items}</ul>${paras(c.body)}</div>` };
  }

  function pBug() {
    const b = M.bugBattle; if (!b || !b.commits || !b.commits.length) return null;
    const hrs = Math.floor(b.minutes / 60), mins = b.minutes % 60;
    const dur = hrs ? `${hrs} 小时${mins ? ` ${mins} 分` : ''}` : `${mins} 分钟`;
    const list = b.commits;
    const li = (c2, cls) => `<li class="${cls || ''}" data-r><time>${esc(c2.time)}</time><span class="d"></span><span class="m">${esc(c2.message)}</span></li>`;
    const rows = list.length > 7
      ? list.slice(0, 3).map((x) => li(x)).join('') + `<li class="gap" data-r><time></time><span class="d"></span><span class="m">…… 中间又提交了 ${list.length - 5} 次 ……</span></li>` + list.slice(-2).map((x, i) => li(x, i === 1 ? 'win' : '')).join('')
      : list.map((x, i) => li(x, i === list.length - 1 ? 'win' : '')).join('');
    const last = list[list.length - 1];
    const tf = (D.topFiles || [])[0];
    const c = copy('bug', {
      kicker: '交手',
      headline: `${md2(b.date)}，你和一个 bug\n缠斗了 **${dur}**`,
      body: [
        `从 ${b.start} 到${b.endDate !== b.date ? '次日 ' : ' '}${b.end}，你在 ${b.project} 里提交了 ${b.count} 次，最后一条写着「${last.message}」。`,
        T.fixCommits ? `全年你一共提交了 **${fmt(T.fixCommits)}** 次修复。每一个被你修好的 bug，都有人因此少了一点烦恼。` : '',
      ],
    });
    const note = tf ? `<p class="note" data-r>这一年被你改得最多的文件<br><span class="mono">${esc(tf.path)}</span> · ${tf.commits} 次</p>` : '';
    return { id: 'bug', html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}<ol class="battle">${rows}</ol>${paras(c.body)}${note}</div>` };
  }

  function pVersions() {
    const fams = DOCS.families || [], fam = fams[0], mr = DOCS.mostRevised, le = DOCS.longestEdit;
    if (!(fam && fam.count >= 3) && !mr && !le) return null;
    let visual = '', head = '', body = [];
    if (fam && fam.count >= 3) {
      let list = fam.files.map((n, i) => ({ n, i }));
      if (list.length > 6) list = list.slice(0, 2).concat([{ gap: list.length - 5 }], list.slice(-3));
      visual = `<ol class="vers">${list.map((x, k) => x.gap
        ? `<li class="gap" data-r>…… 中间还有 ${x.gap} 版 ……</li>`
        : `<li class="${x.i === fam.files.length - 1 ? 'last' : ''}" data-r style="--x:${(k % 2 ? 1 : -1) * Math.min(10, 2 + k * 1.5)}px">${ftag(fam.cat)}<span class="vn">${esc(x.n)}</span>${x.i === fam.files.length - 1 ? '<em class="vtag">最新</em>' : ''}</li>`).join('')}</ol>`;
      const days = Math.max(1, Math.round((toDate(fam.last) - toDate(fam.first)) / 864e5) + 1);
      head = `「${fam.name}」，\n你改出了 **${fam.count}** 个版本`;
      body.push(`从「${fam.files[0]}」到「${fam.files[fam.files.length - 1]}」，${days} 天里你改了 ${fam.count} 版。`);
    } else {
      const d0 = mr || le;
      head = mr ? `「${stemName(mr.name)}」，\n你保存了 **${mr.revision}** 次` : `「${stemName(le.name)}」，\n你编辑了 **${(le.editMin / 60).toFixed(1)}** 小时`;
      visual = `<ol class="vers"><li class="last" data-r>${ftag(d0.cat)}<span class="vn">${esc(d0.name)}</span><em class="vtag">${d0.date ? md2(d0.date) : ''}</em></li></ol>`;
    }
    const chips = [];
    if (DOCS.finals) chips.push(`<div class="vchip glass"><span class="num">${DOCS.finals}</span><span>次「最终」<i>出现在文件名里</i></span></div>`);
    if (mr) chips.push(`<div class="vchip glass"><span class="num">${mr.revision}</span><span>次保存<i>${esc(stemName(mr.name))}</i></span></div>`);
    if (le && (!mr || le.name !== mr.name)) chips.push(`<div class="vchip glass"><span class="num">${Math.round(le.editMin / 60)}</span><span>小时编辑<i>${esc(stemName(le.name))}</i></span></div>`);
    else if (mr && mr.editMin >= 60) chips.push(`<div class="vchip glass"><span class="num">${Math.round(mr.editMin / 60)}</span><span>小时累计编辑<i>同一份文件</i></span></div>`);
    body.push(DOCS.finals ? `「最终」写了 ${DOCS.finals} 次，真正的最终版，永远是下一版。改稿很辛苦，但每一版都离更好近了一点。` : '改稿很辛苦，但每一版都离更好近了一点。');
    const c = copy('versions', { kicker: '最终版的最终版', headline: head, body });
    return { id: 'versions', html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}${visual}${chips.length ? `<div class="vchips" data-r>${chips.join('')}</div>` : ''}${paras(c.body)}</div>` };
  }

  function pBusiest() {
    const b = M.busiestDay; if (!b || b.count < 2) return null;
    const items = (b.items || []).filter((it) => it && it.time);
    const mins = (t) => { const p = String(t).split(':').map(Number); return p[0] * 60 + (p[1] || 0); };
    const buckets = new Map();
    items.forEach((it) => { const k = Math.floor(mins(it.time) / 20); buckets.set(k, (buckets.get(k) || 0) + 1); });
    const maxB = Math.max(1, ...buckets.values());
    let k = 0;
    const ticks = Array.from(buckets.entries()).sort((a, z) => a[0] - z[0]).map(([bk, n]) => `<span class="tick" data-b="${bk}" style="left:${(((bk * 20 + 10) / 1440) * 100).toFixed(2)}%;--h:${Math.round(12 + (n / maxB) * 54)}px;--k:${k++}"></span>`).join('');
    const pos = (t) => (mins(t) / 1440) * 100;
    const hrs = [0, 6, 12, 18, 24].map((h) => `<span class="hr" style="left:${(h / 24) * 100}%">${h}</span>`).join('');
    const p1 = pos(b.first), p2 = pos(b.last);
    const edges = p2 - p1 > 16 ? `<span class="edge" style="left:${clamp(p1, 6, 94)}%">${esc(b.first)}</span><span class="edge" style="left:${clamp(p2, 6, 94)}%">${esc(b.last)}</span>` : `<span class="edge" style="left:${clamp((p1 + p2) / 2, 10, 90)}%">${esc(b.first)} – ${esc(b.last)}</span>`;
    const allCommits = b.commits === b.count;
    const replay = items.length >= 2;      // 那一天的每一个足迹都在数据里：让时间条可以拖着回放
    const c = copy('busiest', {
      kicker: '最长的一天',
      headline: allCommits ? `${md2(b.date)}，\n你一天提交了 **${b.count}** 次` : `${md2(b.date)}，\n你留下了 **${b.count}** 个足迹`,
      body: [`从 ${b.first} 到 ${b.last}，${(b.projects || []).join('、')} 陪你过完了这一天。`, replay ? '' : '那天发生了什么？是上线、是救火，还是灵感突然来了？'],
    });
    return {
      id: 'busiest',
      html: `<div class="inner">${kick(c.kicker)}
        <div class="bigday" data-r><span class="num" data-count="${b.count}">${b.count}</span><span class="u">${allCommits ? '次提交' : '个足迹'}</span></div>
        <div class="bigday-d" data-r>${ymd(b.date)} · ${WD[b.weekday]}</div>
        <div class="strip${replay ? ' scrub' : ''}" data-r><span class="axis"></span>${ticks}${hrs}${edges}${replay ? '<span class="cursor"></span>' : ''}</div>
        ${replay ? `<div class="replay" data-r>
          <button class="rp-nav" type="button" data-rp="-1" aria-label="上一个足迹">‹</button>
          <div class="rp-main"><div class="rp-top"><span class="rp-time"></span><span class="rp-proj"></span><span class="rp-idx"></span></div><div class="rp-text"></div></div>
          <button class="rp-nav" type="button" data-rp="1" aria-label="下一个足迹">›</button>
        </div>
        <div class="rp-hint" data-r>拖动时间条，或点两边的箭头，回放这一天</div>` : ''}
        ${h1(c.headline)}${paras(c.body)}</div>`,
      init(el) {
        if (!replay) return;
        const strip = $('.strip', el), cursor = $('.cursor', el), main = $('.rp-main', el), hintEl = $('.rp-hint', el);
        const tEl = $('.rp-time', el), pEl = $('.rp-proj', el), iEl = $('.rp-idx', el), xEl = $('.rp-text', el), tickEls = $$('.tick', el);
        let idx = -1, timer = 0, played = false, down = false;
        const stop = () => { clearTimeout(timer); timer = 0; };
        const show = (i, byUser) => {
          if (byUser) { stop(); played = true; if (hintEl) { hintEl.classList.add('gone'); hintEl.setAttribute('aria-hidden', 'true'); } }
          i = clamp(i, 0, items.length - 1);
          if (i === idx) return;
          idx = i;
          const it = items[i], m = mins(it.time), bk = String(Math.floor(m / 20));
          tEl.textContent = it.time; pEl.textContent = it.project || ''; iEl.textContent = `${i + 1} / ${items.length}`;
          xEl.textContent = it.text || ''; xEl.classList.toggle('doc', it.kind !== 'commit');
          cursor.style.left = `${((m / 1440) * 100).toFixed(2)}%`;
          tickEls.forEach((t) => t.classList.toggle('on', t.dataset.b === bk));
          main.classList.remove('pop'); void main.offsetWidth; main.classList.add('pop');
        };
        const pick = (x) => {
          const r = strip.getBoundingClientRect(), m = clamp((x - r.left) / (r.width || 1), 0, 1) * 1440;
          let best = 0, bd = Infinity;
          items.forEach((it, i) => { const d = Math.abs(mins(it.time) - m); if (d < bd || (d === bd && m > mins(it.time))) { bd = d; best = i; } });
          show(best, true);
        };
        strip.addEventListener('pointerdown', (e) => { down = true; try { strip.setPointerCapture(e.pointerId); } catch (err) { /* 老浏览器 */ } pick(e.clientX); });
        strip.addEventListener('pointermove', (e) => { if (down) pick(e.clientX); });
        ['pointerup', 'pointercancel'].forEach((n) => strip.addEventListener(n, () => { down = false; }));
        $$('.rp-nav', el).forEach((bt) => bt.addEventListener('click', () => show(idx + Number(bt.dataset.rp), true)));
        show(0);
        // 第一次翻到这一页时自动走一遍：从第一个足迹到最后一个，让人知道这里可以回放
        el._replay = {
          start() {
            if (played || reduce) return;
            played = true;
            const n = Math.min(7, items.length), seq = Array.from({ length: n }, (_, j) => Math.round((j * (items.length - 1)) / (n - 1)));
            let j = 0;
            const step = () => { show(seq[j++]); if (j < seq.length) timer = setTimeout(step, 780); };
            timer = setTimeout(step, 1900);
          },
          stop,
        };
      },
      enter(el) { if (el._replay) el._replay.start(); },
      leave(el) { if (el._replay) el._replay.stop(); },
    };
  }

  /* 「还记得吗」：正面是自己写过的一句话（或存过的一个文件），点一下翻开，背面是哪一天、在哪个项目 */
  function recallItems() {
    const sp = SP.recall || {};
    const textOf = (m) => (m.message ? m.message : (m.name || baseName(m.file || '')) || m.text || '');
    if (Array.isArray(sp.items) && sp.items.length) {
      return sp.items.filter((x) => x && x.text && x.date).slice(0, 6)
        .map((x) => ({ text: String(x.text), date: String(x.date), time: x.time || '', project: x.project || '', note: x.note || '', doc: !!x.doc }));
    }
    const shown = new Set();      // 别的页面已经出现过的原话不再出一遍
    [M.first, M.last, M.latestNight].forEach((m) => m && shown.add(textOf(m)));
    ((M.bugBattle || {}).commits || []).forEach((x) => shown.add(x.message));
    ((M.teamNight || {}).messages || []).forEach((x) => shown.add(x.message));
    (D.holidays || []).slice(0, 4).forEach((h) => (h.items || []).slice(0, 1).forEach((m) => shown.add(textOf(m))));
    const pool = [], seen = new Set();
    const add = (m, note, group) => {
      if (!m || !m.date) return;
      const t = textOf(m);
      if (!t || t === '私密文件' || shown.has(t) || seen.has(t)) return;
      seen.add(t);
      pool.push({ text: t, date: m.date, time: m.time || '', project: m.project || '', note, group, doc: !m.message, weak: !m.message && (m.cat || 'code') === 'code' });
    };
    (D.emotional || []).forEach((m) => add(m, '带着情绪写下的一句', 'emo'));
    if (M.break) add(M.comeback, `歇了 ${M.break.days} 天，回来后的第一件事`, 'back');
    (((M.milestones || {}).items) || []).forEach((m) => add(m, `${meta.label}的第 ${fmt(m.n)} ${m.unit === 'event' ? '个足迹' : '次提交'}`, 'mile'));
    (D.newProjects || []).forEach((np) => np.first && add(Object.assign({ project: np.name }, np.first), '这个项目的第一个足迹', 'new'));
    (D.nightTop || []).slice(1).forEach((m) => add(m, m.hour < 5 ? '那天，你熬到了凌晨' : '那天，你到深夜还没睡', 'night'));
    add(M.earliestMorning, '这一年，你起得最早的一次', 'morning');
    const picked = [];
    const groups = ['emo', 'back', 'night', 'mile', 'morning', 'new'].map((g) => pool.filter((x) => x.group === g && !x.weak));
    for (let round = 0; round < 5 && picked.length < 5; round++) {   // 轮流从每一类里各取一张，五张牌尽量是五种回忆
      groups.forEach((g) => { if (g[round] && picked.length < 5) picked.push(g[round]); });
    }
    pool.forEach((x) => { if (x.weak && picked.length < 3) picked.push(x); });
    return picked.sort((a, z) => (a.date + a.time < z.date + z.time ? -1 : 1));
  }

  function pRecall() {
    const items = recallItems(); if (items.length < 3) return null;
    const WK = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
    const allDoc = items.every((x) => x.doc);
    const c = copy('recall', {
      kicker: '还记得吗',
      headline: allDoc ? '这些文件，\n是你哪一天存下的？' : '这些话，\n是你哪一天写下的？',
      body: [],
    });
    const cards = items.map((x) => {
      const when = `${md2(x.date)} · ${WK[toDate(x.date).getDay()]}${x.time ? ` · ${esc(x.time)}` : ''}`;
      const where = [x.project, x.note].filter(Boolean).map(esc).join(' · ');
      return `<li data-r><button class="rc-card" type="button" aria-pressed="false">
        <span class="rc-face rc-front"><span class="rc-q${x.doc ? ' doc' : ''}">${esc(x.text)}</span><span class="rc-ask">哪一天？</span></span>
        <span class="rc-face rc-back"><span class="rc-when">${when}</span>${where ? `<span class="rc-where">${where}</span>` : ''}</span>
      </button></li>`;
    }).join('');
    return {
      id: 'recall',
      html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}<ul class="recall">${cards}</ul>
        <div class="rc-foot" data-r>点一张，翻开看看是哪一天</div>${paras(c.body)}</div>`,
      init(el) {
        const cs = $$('.rc-card', el), foot = $('.rc-foot', el);
        const sync = () => {
          const n = cs.filter((x) => x.classList.contains('open')).length;
          foot.textContent = n === 0 ? '点一张，翻开看看是哪一天' : n < cs.length ? `翻开了 ${n} / ${cs.length} 张` : '都翻开了。这一年，你都记得。';
        };
        cs.forEach((card) => card.addEventListener('click', () => {
          const on = card.classList.toggle('open');
          card.setAttribute('aria-pressed', on ? 'true' : 'false');
          sync();
        }));
        if (STATIC && cs[0]) { cs[0].classList.add('open'); sync(); }
      },
    };
  }

  function pTogether() {
    const mates = (D.teammates || []).slice(0, 6), ais = (D.aiPartners || []).slice(0, 3), tn = M.teamNight;
    const nodes = mates.map((m) => Object.assign({ ai: false }, m)).concat(ais.map((m) => Object.assign({}, m, { ai: true })));
    const docOnly = mates.length > 0 && mates.every((m) => !m.commits && !m.pair);
    const cx = 160, cy = 126;
    const defs = `<defs><radialGradient id="meG" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#FFE3B0" stop-opacity=".55"/><stop offset="1" stop-color="#FFB45E" stop-opacity="0"/></radialGradient>
      <radialGradient id="meG2" cx=".4" cy=".35" r=".7"><stop offset="0" stop-color="#FFF6E2"/><stop offset=".7" stop-color="#FFC46E"/><stop offset="1" stop-color="#F09A4E"/></radialGradient></defs>`;
    const me = `<g class="node" style="--k:0"><circle class="pulse" cx="${cx}" cy="${cy}" r="34" fill="url(#meG)"/><circle cx="${cx}" cy="${cy}" r="21" fill="url(#meG2)"/><text class="me-t" x="${cx}" y="${cy}">你</text></g>`;
    let svg;
    if (!nodes.length) {
      const r = mulberry(7);
      const rings = [52, 84, 112].map((rr, i) => `<circle cx="${cx}" cy="${cy}" r="${rr}" fill="none" stroke="rgba(255,255,255,${0.1 - i * 0.025})" stroke-dasharray="${i === 1 ? '2 6' : 'none'}"/>`).join('');
      let dust = '';
      for (let i = 0; i < 26; i++) { const a = r() * 6.283, rr = 40 + r() * 90; dust += `<circle cx="${(cx + Math.cos(a) * rr * 1.25).toFixed(1)}" cy="${(cy + Math.sin(a) * rr * 0.85).toFixed(1)}" r="${(0.5 + r() * 1.2).toFixed(1)}" fill="rgba(255,240,220,${(0.2 + r() * 0.5).toFixed(2)})"/>`; }
      svg = `<svg viewBox="0 0 320 252" aria-hidden="true">${defs}${rings}${dust}${me}</svg>`;
    } else {
      const r = mulberry(hashStr(NAME + 'constellation'));
      const n = nodes.length;
      const closeness = (x) => (x.ai ? x.pair + x.commits : x.sharedDays + x.pair + (x.docs || 0));
      const weight = (x) => x.commits + x.pair + (x.docs || 0) * 3;
      const maxCl = Math.max(1, ...nodes.map(closeness));
      const maxC = Math.max(1, ...nodes.map(weight));
      let lines = '', dots = '';
      nodes.forEach((x, i) => {
        const ang = -Math.PI / 2 + (i + 0.5) * ((Math.PI * 2) / n) + (r() - 0.5) * 0.3;
        const cl = closeness(x) / maxCl, rad = 1 - 0.22 * cl;
        const px = cx + Math.cos(ang) * 120 * rad, py = cy + Math.sin(ang) * 88 * rad;
        const nr = x.ai ? 11 : 8 + 7 * Math.sqrt(weight(x) / maxC);
        const len = Math.hypot(px - cx, py - cy);
        const col = x.ai ? '#AFC0FF' : `hsl(${hashStr(x.name) % 360} 72% 80%)`;
        const sub = x.ai ? `${x.pair + x.commits} 次合作` : x.docs && !x.sharedDays ? `一起改过 ${x.docs} 份` : x.sharedDays ? `并肩 ${x.sharedDays} 天` : `${x.commits} 次提交`;
        lines += `<line class="ln${x.ai ? ' ai' : ''}" x1="${cx}" y1="${cy}" x2="${px.toFixed(1)}" y2="${py.toFixed(1)}" stroke-width="${(0.8 + 2 * cl).toFixed(2)}" style="--len:${len.toFixed(1)};--k:${i}"/>`;
        const initial = esc(Array.from(x.name.trim() || '?')[0].toUpperCase());
        dots += `<g class="node" style="--k:${i + 1}">
          <circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="${(nr * 1.8).toFixed(1)}" fill="${col}" opacity=".07"/>
          <circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="${nr.toFixed(1)}" fill="${x.ai ? 'rgba(120,140,255,.22)' : col}"${x.ai ? ' stroke="#AFC0FF" stroke-width="1.2" stroke-dasharray="2.4 2.4"' : ''}/>
          ${x.ai ? `<text class="ai-t" x="${px.toFixed(1)}" y="${py.toFixed(1)}">AI</text>` : `<text class="me-t" x="${px.toFixed(1)}" y="${py.toFixed(1)}" style="font-size:${Math.max(10, nr).toFixed(0)}px">${initial}</text>`}
          <text class="nm" x="${px.toFixed(1)}" y="${(py + nr + 14).toFixed(1)}">${esc(trunc(x.name, 9))}</text>
          <text class="ct" x="${px.toFixed(1)}" y="${(py + nr + 27).toFixed(1)}">${sub}</text></g>`;
      });
      svg = `<svg viewBox="0 0 320 262" aria-hidden="true">${defs}${lines}${dots}${me}</svg>`;
    }
    const body = [];
    if (tn) {
      const others = tn.people.filter((p) => !p.me).map((p) => p.name);
      body.push(`${md2(tn.date)} 深夜，你和 ${others.join('、')} 在 ${tn.project} 里一共提交了 ${tn.total} 次，最后一次在${tn.endNextDay ? '凌晨 ' : ' '}${tn.end}。那晚，你们一起扛过了什么。`);
    }
    if (docOnly) {
      const names = mates.slice(0, 4).map((m) => m.name);
      body.push(`${names.join('、')}${mates.length > 4 ? ' 等人' : ''}，都在你的文件里留下过名字。`, '一起把事情做成，是这一年很好的部分。');
    }
    if (T.aiCoauthored) body.push(`你的 ${fmt(T.commits)} 次提交里，有 **${T.aiCoauthored}** 次署上了 AI 伙伴的名字${ais[0] ? `，最常并肩的是 ${ais[0].name}` : ''}。`);
    if (!nodes.length) body.push(OFFICEISH ? '这一年的文件，大多是你一个人完成的。' : '大多数提交上，只有你自己的名字。', '一个人埋头做事，其实也在和未来的某个读者、某个用户并肩。');
    const c = copy('together', {
      kicker: '并肩',
      headline: mates.length ? (docOnly ? `这一年，有 **${mates.length}** 位同事\n和你改过同一份文件` : `这一年，有 **${mates.length}** 位伙伴\n和你在同一个仓库里`) : ais.length ? '这一年，\nAI 成了你最常并肩的伙伴' : '这一年，\n你一个人走了很远',
      body,
    });
    return { id: 'together', html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}<div class="constel" data-r>${svg}</div>${paras(c.body)}</div>` };
  }

  function pProjects() {
    const ps = (D.projects || []).slice(0, 8); if (!ps.length) return null;
    const items = (SP.projects && SP.projects.items) || {};
    const cards = ps.map((p, i) => {
      const langs = (p.languages || []).slice(0, 4);
      const l0 = langs[0] || { color: '#FFC46E' };
      const rgb = liftRgb(l0.color);
      const desc = items[p.id] || items[p.name] || p.description || p.readmeTitle || (l0.name ? `一个 ${l0.name} 项目` : '一个安静的小项目');
      const bar = langs.map((l) => `<i style="--w:${(l.share * 100).toFixed(1)}%;--c:${liftCss(l.color)}"></i>`).join('');
      const legend = langs.slice(0, 3).map((l) => `<span><b style="--c:${liftCss(l.color)}"></b>${esc(l.name)}</span>`).join('');
      const stats = p.source === 'git'
        ? [[fmt(p.commits), '次提交'], ['+' + wanShort(p.linesAdded), '行'], [p.activeDays, '天']]
        : p.docs || (p.files && !p.loc)
          ? [[fmt(p.files || p.docs), '个文件'], [p.slides ? fmt(p.slides) : fmt(p.events), p.slides ? '页 PPT' : '次保存'], [p.activeDays, '天']]
          : [[fmt(p.events), '次保存'], [wanShort(p.loc), '行代码'], [p.activeDays, '天']];
      const mx = Math.max(1, ...(p.monthly || [0]));
      const spark = (p.monthly || []).map((v) => `<i class="${v === mx && v ? 'hi' : ''}" style="--h:${Math.round((v / mx) * 100)}%"></i>`).join('');
      return `<article class="pcard glass" style="--cg:rgba(${rgb.join(',')},.36)">
        <div class="pc-idx">${pad2(i + 1)} / ${pad2(ps.length)}</div>${p.isNew ? '<span class="pc-new">今年新开</span>' : ''}
        <h3 class="pc-name">${esc(p.name)}</h3><p class="pc-desc">${md(desc)}</p>
        <div class="pc-lang">${bar}</div><div class="pc-langs">${legend}</div>
        <div class="pc-stats">${stats.map((s) => `<div><b>${s[0]}</b><span>${s[1]}</span></div>`).join('')}</div>
        <div class="pc-spark">${spark}</div></article>`;
    }).join('');
    const c = copy('projects', {
      kicker: '作品',
      headline: `今年，\n你在 **${T.projects}** 个项目里留下了足迹`,
      body: [T.newProjects ? `其中 ${T.newProjects} 个，是今年从零开始的。` : '', T.projects > ps.length ? `这里放的是陪你最久的 ${ps.length} 个。` : ''],
    });
    return {
      id: 'projects',
      html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}<div class="cards scroll-x" data-r>${cards}</div><div class="dots" data-r>${ps.map((_, i) => `<i class="${i ? '' : 'cur'}"></i>`).join('')}</div>${paras(c.body)}</div>`,
      init(el) {
        const sc = $('.cards', el), ds = $$('.dots i', el);
        sc.addEventListener('scroll', () => {
          const first = sc.children[0]; if (!first) return;
          const idx = clamp(Math.round(sc.scrollLeft / (first.offsetWidth + 14)), 0, ds.length - 1);
          ds.forEach((d, i) => d.classList.toggle('cur', i === idx));
        }, { passive: true });
      },
    };
  }

  function photo(name, year) {
    const r = mulberry(hashStr(name)), hue = Math.floor(r() * 360), v = Math.floor(r() * 3), id = 'ph' + hashStr(name + year);
    const c1 = `hsl(${hue} 52% 64%)`, c2 = `hsl(${(hue + 36) % 360} 48% 30%)`, c3 = `hsl(${(hue + 190) % 360} 50% 86%)`;
    let art = `<rect width="100" height="92" fill="url(#${id})"/>`;
    if (v === 0) {
      art += `<circle cx="${(28 + r() * 44).toFixed(0)}" cy="50" r="15" fill="${c3}" opacity=".92"/><rect y="56" width="100" height="36" fill="${c2}" opacity=".88"/>`;
      for (let i = 0; i < 5; i++) art += `<rect x="${(10 + r() * 60).toFixed(0)}" y="${62 + i * 6}" width="${(10 + r() * 22).toFixed(0)}" height="1.4" fill="${c3}" opacity="${(0.25 + r() * 0.4).toFixed(2)}"/>`;
    } else if (v === 1) {
      art += `<circle cx="76" cy="22" r="8" fill="${c3}"/><path d="M0 70 L22 40 L42 60 L66 28 L100 66 L100 92 L0 92Z" fill="${c2}"/><path d="M0 82 L30 62 L54 78 L80 58 L100 74 L100 92 L0 92Z" fill="${c2}" opacity=".7"/>`;
    } else {
      for (let i = 0; i < 8; i++) art += `<rect x="${12 + (i % 3) * 6}" y="${14 + i * 8}" width="${(18 + r() * 52).toFixed(0)}" height="3.2" rx="1.6" fill="${c3}" opacity="${(0.45 + r() * 0.45).toFixed(2)}"/>`;
    }
    art += `<text x="93" y="86" text-anchor="end" font-family="Didot, 'Bodoni 72', serif" font-size="13" fill="rgba(255,255,255,.88)">${esc(year)}</text>`;
    return `<svg viewBox="0 0 100 92" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c1}"/><stop offset="1" stop-color="${c2}"/></linearGradient></defs>${art}</svg>`;
  }

  function pOld() {
    const olds = (D.oldProjects || []).slice(0, 4);
    const first = D.career && D.career.first;
    if (!olds.length && !(first && D.career.years >= 2)) return null;
    const items = (SP.oldtimes && SP.oldtimes.items) || {};
    const rots = [-3, 2.4, 1.6, -2.2];
    const pol = olds.map((p, i) => `<div data-r><figure class="pola" style="--rot:${rots[i % 4]}deg"><div class="img">${photo(p.name, (p.myFirst || p.created || '').slice(0, 4))}</div>
      <figcaption><b>${esc(p.name)}</b><span class="yy">${dotDate(p.myFirst).slice(0, 7)} — ${dotDate(p.myLast).slice(0, 7)}</span><span>${md(items[p.id] || items[p.name] || p.description || p.readmeTitle || '')}</span></figcaption></figure></div>`).join('');
    const c = copy('oldtimes', {
      kicker: '旧时光',
      headline: olds.length ? '还记得它们吗？' : '一路走来',
      body: [first ? `在这些项目里，你最早的足迹来自 ${ymd(first.date)} 的 ${first.project}。` : '', olds.length ? '它们安静地躺在硬盘里，像一本没写完的日记。每一个，都是那时的你。' : ''],
    });
    return { id: 'oldtimes', html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}${olds.length ? `<div class="polas${olds.length === 1 ? ' one' : ''}">${pol}</div>` : ''}${paras(c.body)}</div>` };
  }

  function pWealth() {
    const words = W.docWords || DOCS.words || 0, slides = W.slides || DOCS.slides || 0, dpages = W.docPages || DOCS.pages || 0;
    const lines = W.yearLines || 0;
    const office = OFFICEISH && (words || slides || dpages);
    if (!office && !lines && !W.allLines) return null;
    const pages = Math.max(1, Math.round(office ? dpages + slides + lines / 50 : (lines || W.allLines) / 50));
    const cm = pages / 100;
    const cmTxt = cm >= 10 ? cm.toFixed(0) : cm.toFixed(1);
    const cmp = cm < 0.8 ? '还没有一部手机厚，但每一页都算数' : cm < 5 ? '比一部手机还厚' : cm < 12 ? '比一本《新华字典》还厚' : cm < 25 ? '比一罐可乐还高' : cm < 50 ? '快赶上一台显示器的高度了' : cm < 75 ? '比一台显示器还高' : cm < 170 ? '比你的办公桌还高' : cm < 300 ? '比一个成年人还高' : '有一层楼那么高了';
    const sheets = clamp(Math.round(Math.log2(pages + 1) * 1.6), 4, 18);
    const cx = 118, rw = 86, rh = 28, th = 4.2, gap = 5.4;
    const baseY = 34 + rh + (sheets - 1) * gap;
    const VH = baseY + rh + th + 8;
    let s = '';
    for (let k = 0; k < sheets; k++) {
      const y = baseY - k * gap;
      const isTop = k === sheets - 1;
      s += `<g class="sheet" style="--k:${k}"><path d="M${cx - rw} ${y} L${cx} ${y + rh} L${cx} ${y + rh + th} L${cx - rw} ${y + th}Z" fill="#CDBFAA"/><path d="M${cx} ${y + rh} L${cx + rw} ${y} L${cx + rw} ${y + th} L${cx} ${y + rh + th}Z" fill="#B4A690"/><path d="M${cx} ${y - rh} L${cx + rw} ${y} L${cx} ${y + rh} L${cx - rw} ${y}Z" fill="${isTop ? '#FBF6EC' : '#EFE6D6'}"/>`;
      if (isTop) {
        const r = mulberry(11);
        let ln = '';
        for (let i = 0; i < 8; i++) ln += `<rect x="${12 + (i % 3) * 7}" y="${12 + i * 10}" width="${(22 + r() * 48).toFixed(0)}" height="4" rx="2" fill="${i % 4 === 0 ? '#E08A4E' : '#8E7F6B'}" opacity="${i % 4 === 0 ? 0.6 : 0.42}"/>`;
        s += `<g transform="matrix(${rw / 100} ${rh / 100} ${-rw / 100} ${rh / 100} ${cx} ${y - rh})">${ln}</g>`;
      }
      s += '</g>';
    }
    const topY = baseY - (sheets - 1) * gap - rh, botY = baseY + rh + th, rx = cx + rw + 22;
    let rt = '';
    for (let i = 0; i <= 6; i++) { const y = botY - ((botY - topY) * i) / 6; rt += `<line x1="${rx}" x2="${rx + (i % 3 ? 4 : 8)}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="rgba(255,214,160,.5)"/>`; }
    const ruler = `<line x1="${rx}" x2="${rx}" y1="${botY}" y2="${topY}" stroke="#FFC46E" stroke-width="1.2"/>${rt}
      <text x="${rx + 12}" y="${topY + 4}" font-family="Didot, 'Bodoni 72', serif" font-size="20" fill="#FFC46E">${cmTxt}<tspan font-size="10" fill="rgba(244,237,227,.6)" font-family="-apple-system, sans-serif"> cm</tspan></text>`;
    let head, body;
    if (office) {
      head = words >= 1e4 ? `今年，\n你写下了 **${wanNum(words)} 万**字` : slides ? `今年，\n你做了 **${fmt(slides)}** 页 PPT` : `今年，\n你写下了 **${fmt(words)}** 字`;
      body = [
        words >= 5000 ? `差不多是 ${(words / 120000).toFixed(1)} 本《活着》的字数。` : '',
        slides ? `${fmt(slides)} 页 PPT，按一页讲一分钟，够你连讲 ${(slides / 60).toFixed(1)} 个小时。` : '',
        `打印出来大约 **${fmt(pages)}** 页纸，摞起来有 ${cmTxt} 厘米高——${cmp}。`,
        '它们是你这一年最宝贵的财富：被很多人读过、用过，也会被你自己反复打开。',
      ];
    } else {
      head = (W.yearLinesGit ? '今年，\n你写下了 ' : '今年，\n经你手的代码有 ') + ((lines || W.allLines) >= 1e4 ? `**${wanNum(lines || W.allLines)} 万**行` : `**${fmt(lines || W.allLines)}** 行`) + (W.yearLinesGit ? '代码' : '');
      body = [
        `如果把它们打印出来，大约是 **${fmt(pages)}** 页 A4 纸，摞起来有 ${cmTxt} 厘米高——${cmp}。`,
        W.allLines > lines * 1.05 && lines ? `算上这些项目里更早的日子，你一共写下了约 ${wanLines(W.allLines)}。` : '',
        '它们是你这一年最宝贵的财富：此刻正在某台服务器上、某个人的手机里，安静地运行着。',
      ];
    }
    const c = copy('wealth', { kicker: '财富', headline: head, body });
    return { id: 'wealth', html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}<div class="paper" data-r><svg viewBox="0 0 300 ${VH.toFixed(0)}" aria-hidden="true">${s}${ruler}</svg></div>${paras(c.body)}</div>` };
  }

  function pKeywords() {
    const custom = SP.keywords && SP.keywords.words;
    let words = (custom || D.keywords || []).map((w) => (Array.isArray(w) ? { t: String(w[0]), n: +w[1] || 1 } : { t: String(w), n: 1 }));
    if (custom && words.every((w) => w.n === 1)) words = words.map((w, i) => ({ t: w.t, n: words.length - i }));
    words = words.filter((w) => w.t.trim()).slice(0, 22);
    if (words.length < 6) return null;
    const Wc = Math.max(240, Math.min(window.innerWidth, 460) - 52), Hc = window.innerHeight <= 720 ? 250 : 288;
    const max = words[0].n, min = words[words.length - 1].n;
    const estW = (t, fs) => Array.from(t).reduce((a, ch) => a + fs * (/[　-鿿＀-￯]/.test(ch) ? 1.02 : /[A-Z]/.test(ch) ? 0.64 : /[a-z0-9]/.test(ch) ? 0.52 : 0.4), 0);
    const placed = [], out = [], r = mulberry(hashStr(words.map((w) => w.t).join('')));
    words.forEach((w, i) => {
      const k = max === min ? 0.5 : (w.n - min) / (max - min);
      const fs = i === 0 ? 44 : 13 + Math.sqrt(k) * 22;
      const bw = estW(w.t, fs), bh = fs * 1.1;
      for (let s2 = 0; s2 < 1200; s2++) {
        const a = s2 * 0.3, rad = 1.5 * a;
        const x = Wc / 2 + rad * Math.cos(a) * 1.35 - bw / 2, y = Hc / 2 + rad * Math.sin(a) * 0.78 - bh / 2;
        if (x < 0 || y < 0 || x + bw > Wc || y + bh > Hc) continue;
        const bx = { x: x - 4, y: y - 3, w: bw + 8, h: bh + 6 };
        if (placed.some((p) => p.x < bx.x + bx.w && bx.x < p.x + p.w && p.y < bx.y + bx.h && bx.y < p.y + p.h)) continue;
        placed.push(bx);
        out.push(`<span class="${/[　-鿿]/.test(w.t) ? '' : 'en'}${i === 0 ? ' top' : ''}" style="--x:${x.toFixed(0)}px;--y:${y.toFixed(0)}px;--o:${i === 0 ? 1 : (0.42 + 0.58 * k).toFixed(2)};--k:${i};font-size:${fs.toFixed(0)}px"><i style="--fd:${(2.4 + r() * 2.6).toFixed(1)}s">${esc(w.t)}</i></span>`);
        break;
      }
    });
    const c = copy('keywords', {
      kicker: '关键词',
      headline: `你今年说得最多的，\n是「**${words[0].t}**」`,
      body: [OFFICEISH ? '文件名是写给未来自己的小纸条。这些词，拼出了你的这一年。' : '提交信息是写给未来自己的小纸条。这些词，拼出了你的这一年。'],
    });
    return { id: 'keywords', html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}<div class="cloud" style="width:${Wc}px">${out.join('')}</div>${paras(c.body)}</div>` };
  }

  function sealSVG(title, id) {
    let ch = Array.from(String(title).replace(/\s+/g, '')).slice(0, 6);
    if (ch.length === 1 || ch.length === 3 || ch.length === 5) ch.push('印');
    const cols = ch.length <= 2 ? 1 : 2, rows = Math.ceil(ch.length / cols);
    const right = ch.slice(0, rows), left = ch.slice(rows);
    const cellH = 128 / rows, fs = Math.min(128 / cols, cellH) * 0.8;
    let txt = '';
    const put = (arr, x) => arr.forEach((c2, r2) => { txt += `<text x="${x}" y="${(20 + cellH * (r2 + 0.5)).toFixed(1)}" font-size="${fs.toFixed(1)}">${esc(c2)}</text>`; });
    if (cols === 1) put(right, 84); else { put(right, 84 + 32); put(left, 84 - 32); }
    return `<svg class="seal" viewBox="0 0 168 168" aria-label="${esc(title)}"><defs>
      <filter id="${id}" x="-10%" y="-10%" width="120%" height="120%"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="4" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="3.4" xChannelSelector="R" yChannelSelector="G" result="d"/>
      <feTurbulence type="fractalNoise" baseFrequency="1.4" numOctaves="1" seed="11" result="n2"/><feColorMatrix in="n2" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -5 3.6" result="m"/><feComposite in="d" in2="m" operator="in"/></filter></defs>
      <g filter="url(#${id})"><rect x="6" y="6" width="156" height="156" rx="14" fill="#C8382D"/><rect x="15" y="15" width="138" height="138" rx="8" fill="none" stroke="#F8E5CF" stroke-width="3"/>
      <g fill="#F8E5CF" font-family="'Songti SC','STSong','Noto Serif SC',serif" font-weight="900" text-anchor="middle" dominant-baseline="central">${txt}</g></g></svg>`;
  }

  function badgeInfo() {
    const b = SP.badge || {};
    const fam = (DOCS.families || [])[0], mr = DOCS.mostRevised;
    const traits = [];
    if (OFFICEISH && ((fam && fam.count >= 4) || (DOCS.finals || 0) >= 4)) traits.push('改稿达人');
    if ((DOCS.slides || 0) >= 100) traits.push('PPT 高手');
    if (mr && mr.cat === 'excel' && mr.revision >= 40) traits.push('表格达人');
    if (nightShare >= 0.22) traits.push('夜猫子');
    if (hasCommits && T.fixCommits / T.commits >= 0.28) traits.push('捉虫高手');
    if (M.streak && M.streak.days >= 14) traits.push('连续打卡');
    if (T.weekendDays >= 20) traits.push('周末战士');
    if (T.newProjects >= 2) traits.push('开荒者');
    if (aiShare >= 0.3) traits.push('人机协作');
    if (T.projects >= 6) traits.push('多线程');
    if (M.bugBattle) traits.push('越挫越勇');
    let title = OFFICEISH ? '靠谱担当' : '代码耕耘者', desc = OFFICEISH ? '交给你的事，总有回音。' : '一行一行，把想法种进了现实里。';
    if (aiShare >= 0.5) { title = '人机合一'; desc = '你和 AI 一起，把这一年过成了一支双人舞。'; }
    else if (OFFICEISH && fam && (fam.count >= 5 || (DOCS.finals || 0) >= 5)) { title = '改稿大师'; desc = `文件名里写了 ${DOCS.finals || fam.count} 次「最终」，你比谁都清楚：真正的最终版，永远是下一版。`; }
    else if (OFFICEISH && (DOCS.slides || 0) >= 200) { title = '汇报达人'; desc = `这一年做了 ${fmt(DOCS.slides)} 页 PPT，每一页都是你的表达。`; }
    else if (OFFICEISH && mr && mr.cat === 'excel' && mr.revision >= 50) { title = '表格魔法师'; desc = `一张表保存了 ${mr.revision} 次，数字在你手里都有了秩序。`; }
    else if (OFFICEISH && (DOCS.words || 0) >= 50000) { title = '笔耕不辍'; desc = `这一年写下了 ${wanNum(DOCS.words)} 万字，字字都算数。`; }
    else if (nightShare >= 0.3) { title = '深夜守灯人'; desc = '当城市睡去，你的窗口还亮着。'; }
    else if (hasCommits && T.fixCommits / T.commits >= 0.35) { title = '捉虫大师'; desc = '再狡猾的 bug，也逃不过你的眼睛。'; }
    else if (M.streak && M.streak.days >= 21) { title = '灯火不熄'; desc = `连续 ${M.streak.days} 天亮着灯，你是自己最好的坚持。`; }
    else if (T.projects >= 8) { title = '多线程玩家'; desc = '同时推着好几个项目往前走，还都推得动。'; }
    else if (T.newProjects >= 3) { title = '造物者'; desc = '这一年，你从零造出了好几个新东西。'; }
    else if (T.weekendDays >= 30) { title = '周末骑士'; desc = '连周末，你也交给了热爱。'; }
    return { title: b.title || title, desc: b.desc || desc, tags: (b.tags || traits).slice(0, 4) };
  }

  function pBadge() {
    const b = badgeInfo();
    const c = copy('badge', { kicker: '年度称号' });
    return {
      id: 'badge',
      html: `<div class="inner">${kick(c.kicker)}${sealSVG(b.title, 'rough1')}<h1 class="badge-title" data-r>${esc(b.title)}</h1><p class="p badge-desc" data-r>${md(b.desc)}</p>
        ${b.tags.length ? `<div class="tags" data-r>${b.tags.map((t) => `<span>${esc(t)}</span>`).join('')}</div>` : ''}</div>`,
      enter(el) { clearTimeout(el._sh); el.classList.remove('shake'); if (!reduce) el._sh = setTimeout(() => el.classList.add('shake'), 1050); },
    };
  }

  function defaultLetter() {
    const out = [], f = M.first, ln = M.latestNight, bb = M.bugBattle, tn = M.teamNight;
    const fam = (DOCS.families || [])[0], mr = DOCS.mostRevised;
    const what = (m) => (m.kind === 'commit' ? `「${m.message}」` : `「${m.name || baseName(m.file)}」`);
    if (OFFICEISH) out.push(`我是你在 ${meta.label} 动过的 ${fmt(DOCS.touched || T.saves)} 份文件。${f ? `我们的故事从 ${md2(f.date)} 的${what(f)}开始，` : ''}之后的 ${T.activeDays} 个日子里，你一次次打开我们，把想法写成了方案、表格和汇报。`);
    else out.push(`我是你在 ${meta.label} 写下的代码。${f ? `我们的故事从 ${md2(f.date)} 开始，` : ''}之后的 ${T.activeDays} 个日子里，你一次次打开编辑器，把模糊的想法，变成了能运行的东西。`);
    const mem = [];
    if (ln) mem.push(`我记得 ${md2(ln.date)}${daypart(ln.hour)}的 ${ln.time}，城市都睡了，你还在${ln.kind === 'commit' ? `提交${what(ln)}` : `改${what(ln)}`}`);
    if (bb) mem.push(`也记得 ${md2(bb.date)}，你和一个 bug 缠斗到 ${bb.end}，最后写下「${bb.commits[bb.commits.length - 1].message}」——那一刻，我替你松了一口气`);
    if (fam && fam.count >= 3) mem.push(`也记得「${fam.name}」，你从第一版一路改到了第 ${fam.count} 版`);
    else if (mr) mem.push(`也记得「${mr.name}」，你保存了 ${mr.revision} 次`);
    if (mem.length) out.push(mem.join('；') + '。');
    const names = (D.projects || []).slice(0, 3).map((p) => p.name);
    if (names.length) out.push(`这一年，你在 ${T.projects} 个项目之间来回奔走：${names.join('、')}${T.projects > 3 ? '……' : ''}。它们有的已经交付，有的还在路上，但都因为你而存在。`);
    if (tn) out.push(`还有那个和 ${tn.people.filter((p) => !p.me).map((p) => p.name).join('、')} 一起熬过的夜晚。写代码，从来不只是一个人的事。`);
    else {
      const mates = (D.teammates || []).filter((m) => m.docs).slice(0, 3).map((m) => m.name);
      if (mates.length) out.push(`还有 ${mates.join('、')}，和你在同一份文件里留下过名字。把事情做成，从来不只是一个人的事。`);
    }
    out.push(`谢谢你没有放弃。新的一年，愿你少一些深夜，多一些晴天；愿你的每一${OFFICEISH ? '稿都一次通过' : '次上线都风平浪静'}，也愿你被这个世界温柔以待。`);
    return out;
  }

  function pLetter() {
    const L = SP.letter || {};
    const c = copy('letter', { kicker: '一封信' });
    const greet = L.greeting || `亲爱的${/^[\u4e00-\u9fff]/.test(NAME) ? '' : ' '}${NAME}：`;
    const ps = Array.isArray(L.paragraphs) && L.paragraphs.length ? L.paragraphs : defaultLetter();
    const sign = L.signature || (hasCommits && !OFFICEISH ? `—— 你在 ${meta.label} 写下的 ${fmt(T.commits)} 次提交` : OFFICEISH && DOCS.touched ? `—— 你在 ${meta.label} 动过的 ${fmt(DOCS.touched)} 份文件` : `—— 你在 ${meta.label} 留下的每一个足迹`);
    const today = toDate(meta.today || meta.until);
    const pm = `<svg class="postmark" viewBox="0 0 100 100" aria-hidden="true"><defs><path id="pmc" d="M50,50 m-35,0 a35,35 0 1,1 70,0 a35,35 0 1,1 -70,0"/></defs>
      <circle cx="50" cy="50" r="46" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="50" cy="50" r="26" fill="none" stroke="currentColor" stroke-width="1.2"/>
      <text font-family="'SF Mono', Menlo, monospace" font-size="8.6" letter-spacing="1.5" fill="currentColor"><textPath href="#pmc">${OFFICEISH ? 'WORK' : 'CODE'} · YEAR · IN · REVIEW · ${esc(meta.labelBig || '')} ·</textPath></text>
      <text x="50" y="50" text-anchor="middle" font-family="Didot, serif" font-size="15" fill="currentColor">${pad2(today.getMonth() + 1)}.${pad2(today.getDate())}</text>
      <text x="50" y="62" text-anchor="middle" font-family="'SF Mono', Menlo, monospace" font-size="7" fill="currentColor">${today.getFullYear()}</text></svg>`;
    return {
      id: 'letter',
      html: `<div class="inner">${kick(c.kicker)}<article class="letter" data-r>${pm}<p class="greet">${md(greet)}</p>${ps.map((p) => `<p>${md(p)}</p>`).join('')}<p class="sign">${md(sign)}<time>${dotDate(meta.today || '')}</time></p></article></div>`,
    };
  }

  function pFinale() {
    const last = M.last;
    const left = meta.partial ? Math.round((toDate(meta.until) - toDate(meta.today)) / 864e5) : 0;
    const hasFt = !skip.has('fortune');
    const c = copy('finale', {
      kicker: '黎明',
      headline: '天亮了',
      body: [
        last ? `${meta.label} 的${meta.partial ? '最近一次' : '最后一次'}${last.kind === 'commit' ? '提交' : '保存'}，停在 ${md2(last.date)} ${last.time}。` : '',
        meta.partial && left > 0 ? `这一年还剩 ${left} 天，故事还在继续。` : '新的一年，继续写下去吧。',
      ],
    });
    const lastTxt = last ? (last.kind === 'commit' ? last.message : last.name || baseName(last.file)) : '';
    const actions = hasFt
      ? `<div class="actions" data-r><button class="btn-ghost ft-cue" type="button" data-act="next">新的一年，抽一支签 <span aria-hidden="true">↓</span></button></div>`
      : `<div class="actions" data-r><button class="btn-primary" type="button" data-act="poster">${ICON.image}生成年度海报</button><button class="btn-ghost" type="button" data-act="replay">再看一遍</button></div>
        <p class="fine" data-r>数据都来自你本地的文件，只在这台设备上生成</p>`;
    return {
      id: 'finale',
      html: `<div class="inner">${kick(c.kicker)}<h1 class="dawn-title" data-r>${md(c.headline)}</h1>${paras(c.body)}
        ${last ? `<div data-r><span class="last-chip">${last.kind === 'commit' ? ICON.commit : ftag(last.cat)}<span>${esc(lastTxt)}</span></span></div>` : ''}
        ${actions}</div>${skyline('finale', 150)}`,
    };
  }

  /* ───────────────────────── 新年签 ───────────────────────── */
  const CN_DIGIT = '零一二三四五六七八九';
  const cnNum = (n) => (n < 10 ? CN_DIGIT[n] : n < 20 ? '十' + (n % 10 ? CN_DIGIT[n % 10] : '') : CN_DIGIT[Math.floor(n / 10)] + '十' + (n % 10 ? CN_DIGIT[n % 10] : ''));
  function lotCtx() {
    const fam = (DOCS.families || [])[0], b = M.bugBattle;
    return {
      deep: T.deepNightEvents || 0, night: T.nightEvents || 0, latest: M.latestNight ? M.latestNight.time : '',
      projects: T.projects || 0, newp: T.newProjects || 0, finals: DOCS.finals || 0, vers: fam ? fam.count : 0,
      battle: b ? (Math.floor(b.minutes / 60) ? `${Math.floor(b.minutes / 60)} 个多小时` : `${b.minutes} 分钟`) : '',
      mates: (D.teammates || []).length, ai: T.aiCoauthored || 0, rest: M.break ? M.break.days : 0,
      weekend: T.weekendDays || 0, streak: M.streak ? M.streak.days : 0, events: T.events || 0, days: T.activeDays || 0,
    };
  }
  const LOTS = [
    { w: '松弛', v: '灯火不必彻夜明，留一盏给自己。', t: 'night', r: (c) => `这一年，你有 ${c.deep || c.night} 次在深夜还在${VERB}。${NEXT}，学会准时合上电脑。` },
    { w: '早睡', v: '月亮下班的时候，你也下班。', t: 'night', r: (c) => (c.latest ? `你最晚的一次，停在凌晨 ${c.latest}。${NEXT}，把这个时间往前挪一挪。` : `${NEXT}，把熬掉的夜还给睡眠。`) },
    { w: '晴天', v: '少一些深夜，多一些晴天。', t: 'night', r: () => `夜里的灯你点得够多了。${NEXT}，多晒晒太阳。` },
    { w: '深耕', v: '一口井挖深，胜过十口井挖浅。', t: 'many', r: (c) => `这一年你同时推着 ${c.projects} 个项目往前走。${NEXT}，挑一两件，往深里走。` },
    { w: '专注', v: '一事精致，便能动人。', t: 'many', r: (c) => `在 ${c.projects} 个项目之间来回奔走，辛苦了。${NEXT}，把心放在最重要的那件事上。` },
    { w: '开花', v: '去年种下的，今年会开花。', t: 'new', r: (c) => `今年你从零开始了 ${c.newp} 个项目。${NEXT}，看着它们长大。` },
    { w: '定稿', v: '千改万改终有时，一稿既定万事顺。', t: 'versions', r: (c) => (c.finals ? `今年的文件名里写了 ${c.finals} 次「最终」。${NEXT}，祝你一稿就定。` : `${NEXT}，祝你一稿就定。`) },
    { w: '一稿过', v: '初稿即终稿，所交皆所愿。', t: 'versions', r: (c) => (c.vers ? `改出 ${c.vers} 个版本的日子过去了。${NEXT}，第一版就是最终版。` : `${NEXT}，第一版就是最终版。`) },
    { w: '笃定', v: '风过不动，心中有数。', t: 'bug', r: (c) => `你和 bug 缠斗过 ${c.battle || '很久'}，最后赢了。${NEXT}，遇事更从容。` },
    { w: '共创', v: '独行快，众行远。', t: 'team', r: (c) => `这一年有 ${c.mates} 位伙伴和你并肩。${NEXT}，继续一起把事做成。` },
    { w: '驾驭', v: '工具是翅膀，方向在你手里。', t: 'ai', r: (c) => `你有 ${c.ai} 次提交署上了 AI 的名字。${NEXT}，让它帮你飞得更高，方向由你来定。` },
    { w: '出发', v: '休整已毕，正好远行。', t: 'rest', r: (c) => `这一年你给自己放过 ${c.rest} 天的假。${NEXT}，带着充好的电出发。` },
    { w: '远方', v: '屏幕之外，还有山海。', t: 'weekend', r: (c) => `有 ${c.weekend} 个周末的日子，你也在忙。${NEXT}，多留几个周末去看山看海。` },
    { w: '长期主义', v: '日拱一卒，功不唐捐。', t: 'streak', r: (c) => `你最长连续 ${c.streak} 天没有停下。这份坚持，会在${NEXT}兑现。` },
    { w: '丰收', v: '春种一粒，秋收满仓。', t: 'growth', r: () => `你今年跑得比去年快多了。${NEXT}，好好收获。` },
    { w: '勇敢', v: '想做的事，现在就开始。', t: 'light', r: () => `这一年你走得不快，但一直在走。${NEXT}，大胆一点。` },
    { w: '平安', v: '无 bug，无加班，无意外。', t: 'code', r: () => `${NEXT}，愿你的每一次上线都风平浪静。` },
    { w: '生长', v: '每一次落笔，都是一圈年轮。', t: '', r: (c) => (c.events ? `这一年你留下了 ${c.events} 个足迹。${NEXT}，继续一圈一圈地长。` : `${NEXT}，继续一圈一圈地长。`) },
    { w: '发光', v: '你本来就亮。', t: '', r: (c) => (c.days ? `${c.days} 个亮着灯的日子，都是你自己点亮的。` : `${NEXT}，别忘了你本来就亮。`) },
    { w: '好运', v: '好事正在路上，请注意查收。', t: '', r: () => `认真了一整年，${NEXT}，该轮到好运来找你了。` },
    { w: '自洽', v: '不赶路，不内耗，自有节奏。', t: '', r: () => `${NEXT}，按自己的节奏来，就很好。` },
    { w: '顺遂', v: '一路有光，所行皆坦途。', t: '', r: () => `${NEXT}，愿你走的每一步都有光。` },
    { w: '心想事成', v: '所求皆如愿，所行化坦途。', t: '', r: () => `${NEXT}，愿你想做的事，都有回音。` },
  ];
  function lotPool() {
    const custom = SP.fortune && Array.isArray(SP.fortune.lots) ? SP.fortune.lots : null;
    if (custom && custom.length) {
      return custom.slice(0, 10).map((l) => ({ w: String(l.word || l.w || '').trim(), v: String(l.verse || l.v || ''), r: String(l.reading || l.r || ''), lv: String(l.level || '上上签') })).filter((l) => l.w);
    }
    const tr = new Set(D.traits || []);
    if (PERSONA === 'code' && hasCommits) tr.add('code');
    const c = lotCtx();
    const matched = LOTS.filter((l) => l.t && tr.has(l.t)).slice(0, 6);
    const pool = matched.concat(LOTS.filter((l) => !l.t)).slice(0, Math.max(6, Math.min(8, matched.length + 3)));
    return pool.map((l, i) => ({ w: l.w, v: l.v, r: l.r(c), lv: l.t ? (i < 2 ? '上上签' : '上吉') : i % 2 ? '中吉' : '大吉' }));
  }
  const LOT_KEY = `annual-summary-lot:${NEXT}:${NAME}`;
  const loadLot = () => { try { const v = JSON.parse(window.localStorage.getItem(LOT_KEY) || 'null'); return v && v.w ? v : null; } catch (e) { return null; } };
  const saveLot = (l) => { try { window.localStorage.setItem(LOT_KEY, JSON.stringify({ w: l.w })); } catch (e) { /* 隐私模式 */ } };
  let mainLot = null, drawing = false, shakeHandler = null;
  const TUBE_SVG = (function () {
    let sticks = '';
    [-36, -26, -16, -6, 4, 14, 24, 34].forEach((x, i) => {
      const rot = (x / 40) * 8 + (i % 2 ? 1.6 : -1.6), h = 96 + ((i * 37) % 23);
      sticks += `<g transform="translate(${100 + x} 120) rotate(${rot.toFixed(1)})"><g class="stk" style="--k:${i}"><rect x="-3.2" y="${30 - h}" width="6.4" height="${h}" rx="2.2" fill="url(#stkG)"/><rect x="-3.2" y="${30 - h}" width="6.4" height="15" rx="2.2" fill="#C8382D"/></g></g>`;
    });
    return `<svg class="tube-svg" viewBox="0 0 200 282" aria-hidden="true"><defs>
      <linearGradient id="stkG" x1="0" x2="1"><stop offset="0" stop-color="#F0D8A4"/><stop offset="1" stop-color="#C9A465"/></linearGradient>
      <linearGradient id="tubeG" x1="0" x2="1"><stop offset="0" stop-color="#6A3B19"/><stop offset=".2" stop-color="#B57439"/><stop offset=".5" stop-color="#DCA05C"/><stop offset=".8" stop-color="#A9672F"/><stop offset="1" stop-color="#5A3214"/></linearGradient>
      <radialGradient id="tubeSh" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#1A0A02" stop-opacity=".5"/><stop offset="1" stop-color="#1A0A02" stop-opacity="0"/></radialGradient></defs>
      <ellipse cx="100" cy="270" rx="72" ry="10" fill="url(#tubeSh)"/>
      <g class="tube-g"><g>${sticks}</g>
        <path d="M48 120 L53 258 Q100 274 147 258 L152 120 Z" fill="url(#tubeG)"/>
        <path d="M50 176 Q100 188 150 176" stroke="#5A3214" stroke-width="3" fill="none" opacity=".5"/><path d="M52 230 Q100 242 148 230" stroke="#5A3214" stroke-width="3" fill="none" opacity=".5"/>
        <ellipse cx="100" cy="120" rx="52" ry="11" fill="#3A200C"/><ellipse cx="100" cy="120" rx="52" ry="11" fill="none" stroke="#EDBA74" stroke-width="2.5"/>
        <rect x="84" y="142" width="32" height="96" rx="4" fill="#C8382D"/><rect x="87.5" y="145.5" width="25" height="89" rx="3" fill="none" stroke="#F3D9B0" stroke-width="1"/>
        <g fill="#F8E6CB" font-family="'Songti SC','STSong','Noto Serif SC',serif" font-weight="900" font-size="18" text-anchor="middle"><text x="100" y="169">新</text><text x="100" y="196">年</text><text x="100" y="223">签</text></g>
      </g></svg>`;
  })();
  function showLot(el, l, isMain, animate) {
    el._shown = l;
    const no = (hashStr(l.w) % 99) + 1;
    const card = $('.lot', el);
    card.innerHTML = `<div class="lot-in">
      <div class="lc-top"><span>${esc(NEXT)}</span><span>第${cnNum(no)}签</span></div>
      <div class="lc-level">${esc(l.lv || '上上签')}</div>
      <div class="lc-word${Array.from(l.w).length > 2 ? ' long' : ''}">${esc(l.w)}</div>
      <div class="lc-verse">${md(l.v)}</div><div class="lc-sep"></div>
      <div class="lc-read"><b>解签</b>${md(l.r)}</div>
      <div class="lc-foot">${isMain ? '正签 · 已为你记下' : mainLot ? `这支是抽着玩的 · 正签是「${esc(mainLot.w)}」` : ''}</div></div>`;
    el.classList.add('ft-drawn');
    if (animate && !reduce) { card.classList.remove('pop'); void card.offsetWidth; card.classList.add('pop'); }
  }
  function drawLot(el, again) {
    if (drawing || !el._pool || !el._pool.length) return;
    drawing = true;
    const pool = el._pool;
    let pick = pool[Math.floor(Math.random() * pool.length)];
    if (again && pool.length > 1) { let guard = 0; while (el._shown && pick.w === el._shown.w && guard++ < 12) pick = pool[Math.floor(Math.random() * pool.length)]; }
    el.classList.remove('ft-drawn');
    el.classList.add('ft-shaking');
    if (Music.sfx) Music.sfx('rattle');
    setTimeout(() => {
      el.classList.remove('ft-shaking');
      el.classList.add('ft-flying');
      setTimeout(() => {
        el.classList.remove('ft-flying');
        const isMain = !mainLot;
        if (isMain) { mainLot = pick; saveLot(pick); }
        showLot(el, pick, isMain, true);
        if (Music.sfx) Music.sfx('ding');
        drawing = false;
      }, reduce ? 0 : 620);
    }, reduce ? 0 : 1150);
  }
  function armShake(el) {
    disarmShake();
    if (typeof window.DeviceMotionEvent === 'undefined' || typeof window.DeviceMotionEvent.requestPermission === 'function') return;
    let last = 0, live = false;
    shakeHandler = (e) => {
      const a = e.accelerationIncludingGravity; if (!a || a.x == null) return;
      if (!live) { live = true; const b = el.querySelector('.ft-draw'); if (b) b.textContent = '摇一摇 · 抽签'; }
      const g = Math.abs(a.x || 0) + Math.abs(a.y || 0) + Math.abs(a.z || 0), now = Date.now();
      if (g > 32 && now - last > 2500) { last = now; drawLot(el, el.classList.contains('ft-drawn')); }
    };
    window.addEventListener('devicemotion', shakeHandler);
  }
  function disarmShake() { if (shakeHandler) { window.removeEventListener('devicemotion', shakeHandler); shakeHandler = null; } }
  function pFortune() {
    const pool = lotPool(); if (!pool.length) return null;
    const c = copy('fortune', {
      kicker: '新年签',
      headline: `给 ${NEXT}，\n抽一支签`,
      body: [FORTUNE_ONLY ? '签筒里的每一支，都是为你准备的。抽到哪支，都算数。' : '签筒里的每一支，都是照着你这一年写的。抽到哪支，都算数。'],
    });
    return {
      id: 'fortune',
      html: `<div class="inner">${kick(c.kicker)}${h1(c.headline)}${paras(c.body)}
        <div class="ft-stage" data-r><button class="tube" type="button" data-act="draw" aria-label="抽一支签">${TUBE_SVG}</button><span class="fly-stick" aria-hidden="true"></span><article class="lot" aria-live="polite"></article></div>
        <div class="ft-actions" data-r>
          <button class="btn-start ft-draw" type="button" data-act="draw">抽一支签</button>
          <div class="ft-after"><button class="btn-primary" type="button" data-act="poster">${ICON.image}${FORTUNE_ONLY ? '生成我的签' : '生成年度海报'}</button>
            <div class="ft-row"><button class="btn-ghost" type="button" data-act="redraw">再抽一支</button>${FORTUNE_ONLY ? '' : '<button class="btn-ghost" type="button" data-act="replay">从头再看</button>'}</div></div>
        </div>
        <p class="fine ft-fine" data-r>${FORTUNE_ONLY ? '签文是新年祝福，图个好彩头' : '数据都来自你本地的文件，只在这台设备上生成 · 签文是新年祝福'}</p></div>`,
      init(el) {
        el._pool = pool;
        const saved = loadLot(), cur = saved && pool.find((l) => l.w === saved.w);
        if (cur) { mainLot = cur; showLot(el, cur, true, false); }
        else if (/[?&]drawn\b/.test(location.search)) { mainLot = pool[0]; showLot(el, pool[0], true, false); }   // 预览/截图用
      },
      enter(el) { armShake(el); },
      leave() { disarmShake(); },
    };
  }
  function pFortuneCover() {
    const s2 = SP.cover || {};
    const parts = NEXT.split(' '), big = parts[0], small = parts.slice(1).join(' ');
    const digits = Array.from(big).map((ch) => `<span data-r>${esc(ch)}</span>`).join('');
    return {
      id: 'cover',
      html: `<div class="inner">
        <div class="cover-k" data-r>NEW YEAR · 新年签</div>
        <div class="yr" aria-label="${esc(big)}">${digits}</div>
        ${small ? `<div class="yr-sub" data-r>${esc(small)}</div>` : ''}
        <h1 class="cover-title" data-r>${md(s2.title || S.title || '抽一支新年签')}</h1>
        <p class="cover-sub" data-r>${md(s2.subtitle || `致 ${NAME} · 你的年度关键词`)}</p>
        <button class="btn-start" type="button" data-r data-act="start">去抽签 ${ICON.arrow}</button>
        <p class="cover-tip" data-r>右上角可开关音乐</p>
      </div>${skyline('cover', 190)}`,
    };
  }

  /* ───────────────────────── build ───────────────────────── */
  const FACTORIES = FORTUNE_ONLY ? [pFortuneCover, pFortune]
    : [pCover, pFirst, pNumbers, pCity, pTimeline, pRhythm, pNight, pHoliday, pBug, pVersions, pBusiest, pRecall, pTogether, pProjects, pOld, pWealth, pKeywords, pBadge, pLetter, pFinale, pFortune];
  const IDS = FORTUNE_ONLY ? ['cover', 'fortune']
    : ['cover', 'first', 'numbers', 'city', 'timeline', 'rhythm', 'night', 'holiday', 'bug', 'versions', 'busiest', 'recall', 'together', 'projects', 'oldtimes', 'wealth', 'keywords', 'badge', 'letter', 'finale', 'fortune'];
  const pages = [];
  FACTORIES.forEach((f, i) => {
    if (skip.has(IDS[i]) && IDS[i] !== 'cover' && IDS[i] !== 'finale') return;
    try { const p = f(); if (p) pages.push(p); } catch (e) { console.warn('[annual-summary] 跳过页面', IDS[i], e); }
  });
  pages.forEach((p, i) => {
    const el = document.createElement('section');
    el.className = 'page p-' + p.id;
    el.setAttribute('aria-label', p.id);
    el.innerHTML = p.html;
    $$('.kicker .no', el).forEach((n) => (n.textContent = pad2(i)));
    $$('[data-r]', el).forEach((n, k) => n.style.setProperty('--i', k));
    stage.appendChild(el);
    p.el = el;
    el.addEventListener('scroll', () => {
      if (pages[cur] !== p) return;
      const atBottom = el.scrollTop + el.clientHeight >= el.scrollHeight - 6;
      hint.classList.toggle('hide', !atBottom || cur === pages.length - 1);
    }, { passive: true });
    if (p.init) { try { p.init(el); } catch (e) { console.warn(e); } }
  });

  /* ───────────────────────── sky ───────────────────────── */
  const sky = (function () {
    const cv = document.getElementById('sky'), ctx = cv.getContext('2d');
    const RAMP = [
      [0.0, '#03040C', '#080C26', '#16173E', 1.0, 0.0],
      [0.4, '#04061A', '#0C1238', '#221C50', 1.0, 0.05],
      [0.62, '#060820', '#171A4C', '#3A2762', 0.9, 0.12],
      [0.78, '#0B0D28', '#2C1F55', '#6E3866', 0.7, 0.25],
      [0.88, '#16183E', '#563163', '#B65B67', 0.45, 0.45],
      [0.95, '#24335F', '#A35A78', '#EF9A6B', 0.16, 0.75],
      [1.0, '#3B5C95', '#DD887A', '#FFD49C', 0.0, 1.0],
    ].map((a) => ({ p: a[0], a: hexRgb(a[1]), b: hexRgb(a[2]), c: hexRgb(a[3]), s: a[4], w: a[5] }));
    const mix = (x, y, k) => x + (y - x) * k;
    const mixc = (a, b, k) => [mix(a[0], b[0], k), mix(a[1], b[1], k), mix(a[2], b[2], k)];
    const col = (c, a) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a == null ? 1 : a})`;
    const smooth = (a, b, x) => { const k = clamp((x - a) / (b - a), 0, 1); return k * k * (3 - 2 * k); };
    let Wd = 0, Hd = 0, dpr = 1, stars = [], t = 0, target = 0, peekT = null, last = 0, raf = 0;
    let shoots = [], sparks = [], nextShoot = 2600, moonImg = null, moonR = 16, bandY = 56;
    const glow = (function () {
      const c = document.createElement('canvas'); c.width = c.height = 64;
      const g = c.getContext('2d'), gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
      gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.12, 'rgba(255,255,255,.6)'); gr.addColorStop(0.4, 'rgba(255,255,255,.12)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
      g.fillStyle = gr; g.fillRect(0, 0, 64, 64); return c;
    })();
    function sample(x) {
      x = clamp(x, 0, 1);
      let i = 0; while (i < RAMP.length - 2 && x > RAMP[i + 1].p) i++;
      const A = RAMP[i], B = RAMP[i + 1], k = (x - A.p) / (B.p - A.p || 1);
      return { a: mixc(A.a, B.a, k), b: mixc(A.b, B.b, k), c: mixc(A.c, B.c, k), s: mix(A.s, B.s, k), w: mix(A.w, B.w, k) };
    }
    function makeMoon(R) {
      const c = document.createElement('canvas'), s = Math.ceil((R * 2 + 4) * dpr); c.width = c.height = s;
      const g = c.getContext('2d'); g.scale(dpr, dpr); const o = R + 2;
      const grd = g.createRadialGradient(o - R * 0.3, o - R * 0.3, R * 0.1, o, o, R); grd.addColorStop(0, '#FFFDF4'); grd.addColorStop(1, '#E4DDC8');
      g.fillStyle = grd; g.beginPath(); g.arc(o, o, R, 0, 6.2832); g.fill();
      g.globalCompositeOperation = 'destination-out'; g.beginPath(); g.arc(o + R * 0.46, o - R * 0.24, R * 0.9, 0, 6.2832); g.fill();
      return c;
    }
    function resize() {
      dpr = Math.min(2, window.devicePixelRatio || 1); Wd = window.innerWidth; Hd = window.innerHeight;
      cv.width = Math.round(Wd * dpr); cv.height = Math.round(Hd * dpr); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const r = mulberry(20261208), n = Math.min(340, Math.round((Wd * Hd) / 2300));
      stars = Array.from({ length: n }, () => {
        const big = r() < 0.07;
        return { x: r() * Wd, y: Math.pow(r(), 1.4) * Hd * 0.95, s: big ? 1.1 + r() * 0.9 : 0.35 + r() * 0.75, a: 0.3 + r() * 0.7, f: 0.5 + r() * 2.2, ph: r() * 6.283, c: r() < 0.12 ? [255, 226, 184] : r() < 0.22 ? [196, 212, 255] : [255, 255, 255], z: 0.3 + r() * 0.7, big };
      });
      const col0 = Math.min(Wd, 460), margin = (Wd - col0) / 2;
      moonR = margin > 130 ? clamp(Wd * 0.018, 16, 24) : clamp(Wd * 0.036, 11, 15);
      const pb = document.getElementById('progress');
      bandY = (pb ? pb.getBoundingClientRect().bottom : 14) + 30;
      moonImg = makeMoon(moonR);
    }
    let idleUntil = 0;
    function frame(now) {
      if (STATIC && now > idleUntil) return;
      raf = requestAnimationFrame(frame);
      const dt = Math.min(80, now - (last || now)); last = now;
      const goal = peekT == null ? target : peekT;
      t += (goal - t) * (1 - Math.exp(-dt / 420));
      const s = sample(t);
      const g = ctx.createLinearGradient(0, 0, 0, Hd);
      g.addColorStop(0, col(s.a)); g.addColorStop(0.58, col(s.b)); g.addColorStop(1, col(s.c));
      ctx.fillStyle = g; ctx.fillRect(0, 0, Wd, Hd);
      if (s.s > 0.3) {
        const mb = ctx.createLinearGradient(0, Hd * 0.05, Wd, Hd * 0.6);
        mb.addColorStop(0, 'rgba(120,130,255,0)'); mb.addColorStop(0.5, `rgba(150,140,255,${0.05 * s.s})`); mb.addColorStop(1, 'rgba(120,130,255,0)');
        ctx.fillStyle = mb; ctx.fillRect(0, 0, Wd, Hd);
      }
      if (s.w > 0.01) {
        const hz = ctx.createRadialGradient(Wd / 2, Hd * 1.08, 0, Wd / 2, Hd * 1.08, Math.max(Wd, Hd) * 0.95);
        hz.addColorStop(0, `rgba(255,196,128,${0.6 * s.w})`); hz.addColorStop(0.4, `rgba(255,140,110,${0.22 * s.w})`); hz.addColorStop(1, 'rgba(255,140,110,0)');
        ctx.fillStyle = hz; ctx.fillRect(0, 0, Wd, Hd);
      }
      if (s.s > 0.01) {
        const tt = now / 1000;
        for (let i = 0; i < stars.length; i++) {
          const st = stars[i];
          const a = st.a * (reduce ? 0.85 : 0.62 + 0.38 * Math.sin(tt * st.f + st.ph)) * s.s;
          if (a < 0.03) continue;
          const y = st.y - t * 70 * st.z;
          ctx.fillStyle = col(st.c, a.toFixed(3));
          if (st.big) {
            ctx.globalAlpha = a * 0.55; ctx.drawImage(glow, st.x - st.s * 6, y - st.s * 6, st.s * 12, st.s * 12); ctx.globalAlpha = 1;
            ctx.beginPath(); ctx.arc(st.x, y, st.s * 0.8, 0, 6.2832); ctx.fill();
          } else ctx.fillRect(st.x, y, st.s * 1.5, st.s * 1.5);
        }
      }
      const ma = 1 - smooth(0.74, 0.94, t);
      if (ma > 0.01 && moonImg) {
        // 宽屏：月亮在内容栏右侧的天空里慢慢西沉；手机：封面在右上方，之后升到顶部那条空白带里，随夜色向左移
        const col0 = Math.min(Wd, 460), colR = (Wd + col0) / 2, margin = Wd - colR;
        let mx, my;
        if (margin > 130) { mx = colR + margin * (0.55 - 0.28 * t); my = Hd * (0.16 + 0.22 * t * t); }
        else { const k = smooth(0, 0.16, t); mx = Wd * (0.8 - 0.42 * t); my = Hd * 0.13 + (bandY - Hd * 0.13) * k; }
        const hg = ctx.createRadialGradient(mx, my, moonR * 0.6, mx, my, moonR * 7);
        hg.addColorStop(0, `rgba(226,232,255,${0.2 * ma})`); hg.addColorStop(1, 'rgba(226,232,255,0)');
        ctx.fillStyle = hg; ctx.fillRect(mx - moonR * 7, my - moonR * 7, moonR * 14, moonR * 14);
        ctx.globalAlpha = ma; ctx.drawImage(moonImg, mx - moonR - 2, my - moonR - 2, moonR * 2 + 4, moonR * 2 + 4); ctx.globalAlpha = 1;
      }
      const sk = smooth(0.9, 1, t);
      if (sk > 0.01) {
        const R = Math.min(Wd, 460) * 0.2, x = Wd / 2, y = Hd + R * 0.7 - sk * R * 1.55;
        const sg = ctx.createRadialGradient(x, y, 0, x, y, R * 5.5);
        sg.addColorStop(0, `rgba(255,240,205,${0.85 * sk})`); sg.addColorStop(0.14, `rgba(255,214,160,${0.55 * sk})`); sg.addColorStop(0.45, `rgba(255,160,120,${0.16 * sk})`); sg.addColorStop(1, 'rgba(255,160,120,0)');
        ctx.fillStyle = sg; ctx.fillRect(0, 0, Wd, Hd);
        ctx.fillStyle = `rgba(255,246,226,${sk})`; ctx.beginPath(); ctx.arc(x, y, R, 0, 6.2832); ctx.fill();
      }
      if (!reduce && s.s > 0.55) {
        nextShoot -= dt;
        if (nextShoot <= 0) {
          nextShoot = 4200 + Math.random() * 6500;
          const ang = Math.PI * (0.78 + Math.random() * 0.1);
          shoots.push({ x: Wd * (0.35 + Math.random() * 0.75), y: Hd * Math.random() * 0.32, vx: Math.cos(ang) * 0.9, vy: Math.sin(ang) * 0.9, life: 0, max: 900 + Math.random() * 500, len: 110 + Math.random() * 90 });
        }
      }
      shoots = shoots.filter((o) => {
        o.life += dt; const p = o.life / o.max; if (p >= 1) return false;
        o.x += o.vx * dt; o.y += o.vy * dt;
        const a = Math.sin(p * Math.PI) * 0.9 * s.s, tx = o.x - (o.vx / 0.9) * o.len, ty = o.y - (o.vy / 0.9) * o.len;
        const lg = ctx.createLinearGradient(o.x, o.y, tx, ty); lg.addColorStop(0, `rgba(255,248,230,${a})`); lg.addColorStop(1, 'rgba(255,248,230,0)');
        ctx.strokeStyle = lg; ctx.lineWidth = 1.4; ctx.beginPath(); ctx.moveTo(o.x, o.y); ctx.lineTo(tx, ty); ctx.stroke();
        return true;
      });
      sparks = sparks.filter((p) => {
        p.life += dt; const k = p.life / p.max; if (k >= 1) return false;
        p.x += p.vx * dt; p.y += p.vy * dt; p.vy += 0.00045 * dt;
        ctx.fillStyle = `rgba(${p.c},${((1 - k) * 0.95).toFixed(3)})`; ctx.beginPath(); ctx.arc(p.x, p.y, p.r * (1 - k * 0.5), 0, 6.2832); ctx.fill();
        return true;
      });
    }
    function start() { cancelAnimationFrame(raf); last = 0; idleUntil = performance.now() + 600; raf = requestAnimationFrame(frame); }
    resize();
    window.addEventListener('resize', resize);
    document.addEventListener('visibilitychange', () => (document.hidden ? cancelAnimationFrame(raf) : start()));
    start();
    return {
      to(x) { target = x; peekT = null; if (STATIC) { t = x; start(); } },
      jump(x) { target = t = x; peekT = null; if (STATIC) start(); },
      peek(x) { peekT = x; },
      sparkle(x, y) {
        if (reduce) return;
        for (let i = 0; i < 14; i++) { const a = Math.random() * 6.2832, v = 0.05 + Math.random() * 0.16; sparks.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 0.05, life: 0, max: 700 + Math.random() * 500, r: 0.8 + Math.random() * 1.6, c: Math.random() < 0.5 ? '255,214,150' : '255,246,226' }); }
      },
    };
  })();

  /* ───────────────────────── pager ───────────────────────── */
  const prog = document.getElementById('progress');
  prog.innerHTML = pages.map(() => '<i></i>').join('');
  const segs = $$('i', prog);
  const hint = document.getElementById('hint');
  $('span', hint).textContent = touch ? '上滑继续' : '向下滚动';
  const skyT = (i) => (FORTUNE_ONLY ? (i === 0 ? 0.86 : 1) : Math.pow(i / Math.max(1, pages.length - 1), 1.55));
  let cur = -1, busy = false, moves = 0;

  function countUp(n) {
    const to = +n.dataset.count, f = n.dataset.fmt;
    const show = (v) => (n.textContent = f === 'wan' ? wanNum(v) : fmt(v));
    cancelAnimationFrame(n._raf);
    if (reduce || !to) { show(to); return; }
    show(0);
    const t0 = performance.now() + 380, dur = 1500;
    const step = (now) => { const p = clamp((now - t0) / dur, 0, 1); show(to * (1 - Math.pow(1 - p, 4))); if (p < 1) n._raf = requestAnimationFrame(step); };
    n._raf = requestAnimationFrame(step);
  }
  function typeText(n) {
    const text = n.dataset.text || '';
    clearTimeout(n._t); clearInterval(n._iv);
    if (reduce) { n.textContent = text; return; }
    n.textContent = '';
    const chars = Array.from(text); let k = 0;
    n._t = setTimeout(() => { n._iv = setInterval(() => { n.textContent += chars[k++] || ''; if (k >= chars.length) clearInterval(n._iv); }, 36); }, 950);
  }
  function go(i) {
    i = clamp(i, 0, pages.length - 1);
    if (i === cur || busy) return;
    const dir = i > cur ? 1 : -1, prev = pages[cur], next = pages[i];
    if (prev) {
      const pe = prev.el;
      pe.classList.remove('is-on', 'shake');
      if (prev.leave) prev.leave(pe);
      pe.classList.add(dir > 0 ? 'out-up' : 'out-down');
      setTimeout(() => pe.classList.remove('out-up', 'out-down'), 600);
    }
    cur = i;
    next.el.scrollTop = 0;
    void next.el.offsetWidth;
    next.el.classList.add('is-on');
    $$('[data-count]', next.el).forEach(countUp);
    $$('.typed', next.el).forEach(typeText);
    if (next.enter) next.enter(next.el);
    sky.to(skyT(i));
    segs.forEach((s, k) => s.classList.toggle('done', k <= i));
    const longPage = next.el.scrollHeight > next.el.clientHeight + 4;
    hint.classList.toggle('hide', i === 0 || i === pages.length - 1 || longPage || next.id === 'finale');
    if (prev) { moves++; if (moves >= 3) hint.classList.add('quiet'); Music.chime(); }
    if (OWN_HASH) { try { history.replaceState(null, '', '#' + (i + 1)); } catch (e) { /* file:// 等环境 */ } }
    busy = true; setTimeout(() => (busy = false), 620);
  }
  const canScroll = (el, dy) => (dy < 0 ? el.scrollTop + el.clientHeight < el.scrollHeight - 1 : el.scrollTop > 0);
  const scrollTarget = (node, pageEl) => {
    for (let n = node; n && n !== document.body; n = n.parentElement) {
      if (n.classList && n.classList.contains('scroll-x')) return { x: n };
      if (n === pageEl) return n.scrollHeight > n.clientHeight + 2 ? { y: n } : null;
    }
    return null;
  };
  const modal = document.getElementById('posterModal');
  const modalOpen = () => !modal.hidden;

  let sy = 0, sx = 0, st = 0, mode = null, tgt = null, dragY = 0;
  function dragTo(dy) {
    dragY = dy;
    const inn = $('.inner', pages[cur].el); if (!inn) return;
    const edge = (dy > 0 && cur === 0) || (dy < 0 && cur === pages.length - 1);
    inn.classList.add('drag');
    inn.style.transform = `translate3d(0, ${(dy * (edge ? 0.12 : 0.3)).toFixed(1)}px, 0)`;
    inn.style.opacity = String(1 - Math.min(0.45, Math.abs(dy) / 700));
    const nb = clamp(cur + (dy < 0 ? 1 : -1), 0, pages.length - 1);
    sky.peek(skyT(cur) + (skyT(nb) - skyT(cur)) * clamp(Math.abs(dy) / 320, 0, 1) * 0.6);
  }
  function release(dy, dt) {
    const inn = $('.inner', pages[cur].el);
    if (inn) {
      inn.classList.remove('drag');
      inn.style.transition = 'transform .45s cubic-bezier(.16,1,.3,1), opacity .45s';
      inn.style.transform = ''; inn.style.opacity = '';
      setTimeout(() => { inn.style.transition = ''; }, 470);
    }
    const v = Math.abs(dy) / Math.max(dt, 1);
    if (Math.abs(dy) > 70 || (Math.abs(dy) > 24 && v > 0.45)) {
      if (cur === 0 && dy < 0) Music.userStart();
      go(cur + (dy < 0 ? 1 : -1));
    } else sky.to(skyT(cur));
  }
  document.addEventListener('touchstart', (e) => {
    if (e.touches.length !== 1 || modalOpen() || cur < 0) return;
    const t = e.touches[0]; sy = t.clientY; sx = t.clientX; st = performance.now(); mode = null; dragY = 0;
    tgt = scrollTarget(e.target, pages[cur].el);
  }, { passive: true });
  document.addEventListener('touchmove', (e) => {
    if (modalOpen() || e.touches.length !== 1 || cur < 0) return;
    const t = e.touches[0], dy = t.clientY - sy, dx = t.clientX - sx;
    if (!mode) {
      if (Math.abs(dx) < 7 && Math.abs(dy) < 7) return;
      if (Math.abs(dx) > Math.abs(dy)) mode = tgt && tgt.x ? 'native' : 'none';
      else if (tgt && tgt.y && canScroll(tgt.y, dy)) mode = 'native';
      else mode = 'page';
    }
    if (mode === 'page') { e.preventDefault(); dragTo(dy); } else if (mode === 'none') e.preventDefault();
  }, { passive: false });
  document.addEventListener('touchend', () => { if (mode === 'page') release(dragY, performance.now() - st); mode = null; });
  document.addEventListener('touchcancel', () => { if (mode === 'page') release(0, 1); mode = null; });

  let wAcc = 0, wLast = 0, wLock = 0;
  window.addEventListener('wheel', (e) => {
    if (modalOpen() || cur < 0) return;
    const now = performance.now(), el = pages[cur].el;
    const sxEl = e.target.closest && e.target.closest('.scroll-x');
    if (sxEl && Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
    if (el.scrollHeight > el.clientHeight + 2 && canScroll(el, -e.deltaY)) { wAcc = 0; return; }
    e.preventDefault();
    if (now - wLast > 260) wAcc = 0;
    wLast = now;
    if (now < wLock) { wLock = Math.max(wLock, now + 180); return; }
    wAcc += e.deltaY;
    if (Math.abs(wAcc) > 50) { go(cur + (wAcc > 0 ? 1 : -1)); wAcc = 0; wLock = now + 720; }
  }, { passive: false });

  window.addEventListener('keydown', (e) => {
    if (modalOpen()) { if (e.key === 'Escape') closePoster(); return; }
    if (e.target.closest && e.target.closest('button, a') && (e.key === ' ' || e.key === 'Enter')) return;
    if (['ArrowDown', 'PageDown', ' '].indexOf(e.key) >= 0) { e.preventDefault(); if (cur === 0) Music.userStart(); go(cur + 1); }
    else if (['ArrowUp', 'PageUp'].indexOf(e.key) >= 0) { e.preventDefault(); go(cur - 1); }
    else if (e.key === 'Home') go(0);
    else if (e.key === 'End') go(pages.length - 1);
  });

  document.addEventListener('click', (e) => {
    const a = e.target.closest('[data-act]');
    if (a) {
      const act = a.dataset.act;
      if (act === 'start') { Music.userStart(); go(1); } else if (act === 'replay') go(0); else if (act === 'poster') openPoster();
      else if (act === 'next') go(cur + 1);
      else if (act === 'draw' || act === 'redraw') {
        const pg = a.closest('.page');
        if (pg) { Music.userStart(); drawLot(pg, act === 'redraw' || pg.classList.contains('ft-drawn')); }
      }
      return;
    }
    if (e.target.closest('#musicBtn, #hint, .modal, .city, .cards, .letter, .lot, .strip, .replay, .recall, .tl, a, button')) return;
    sky.sparkle(e.clientX, e.clientY);
  });
  hint.addEventListener('click', () => { if (cur === 0) Music.userStart(); go(cur + 1); });
  const mbtn = document.getElementById('musicBtn');
  mbtn.addEventListener('click', () => Music.toggle());
  Music.onchange = (on) => mbtn.classList.toggle('playing', on);

  /* ───────────────────────── poster ───────────────────────── */
  function spaced(x, text, px, py, gap) {
    let cx = px;
    for (const ch of Array.from(text)) { x.fillText(ch, cx, py); cx += x.measureText(ch).width + gap; }
    return cx - gap;
  }
  const NO_START = '，。、！？；：」』）》〉…—,.!?;:)]}%';
  // 折行：作者写的 \n 照样换行；避头点（标点不放在行首，宁可让上一行稍微超出一点）；放不下时最后一行收省略号
  function wrapLines(x, text, maxW, maxLines, measure) {
    const mw = measure || ((s) => x.measureText(s).width);
    const src = String(text), out = []; let line = '';
    for (const ch of Array.from(src)) {
      if (out.length === maxLines) break;
      if (ch === '\n') { if (line) { out.push(line); line = ''; } continue; }
      if (line && mw(line + ch) > maxW && NO_START.indexOf(ch) < 0) { out.push(line); line = ''; if (out.length === maxLines) break; }
      line += ch;
    }
    if (line && out.length < maxLines) out.push(line);
    const shown = out.reduce((t, l) => t + Array.from(l).length, 0), total = Array.from(src.replace(/\n/g, '')).length;
    if (shown < total && out.length) {
      let last = out[out.length - 1];
      while (last && mw(last + '…') > maxW) last = Array.from(last).slice(0, -1).join('');
      out[out.length - 1] = last + '…';
    }
    return out;
  }
  const spacedW = (x, text, gap) => { const a = Array.from(text); return a.reduce((t, ch) => t + x.measureText(ch).width, 0) + gap * Math.max(0, a.length - 1); };
  // 带 \n 的标题拼回一行：中文直接相连，英文单词之间补一个空格
  const joinLines = (s) => String(s).replace(/\*\*/g, '').split('\n').map((t) => t.trim()).filter(Boolean)
    .reduce((a, b) => a + (/[A-Za-z0-9]$/.test(a) && /^[A-Za-z0-9]/.test(b) ? ' ' : '') + b, '');
  // 海报标题：照作者的 \n 分成最多两行；放不下就在逗号后折行，或缩小字号；没有逗号再从中间附近折；最后才收省略号
  function fitPosterTitle(x, title, maxW, family) {
    const segs = String(title).replace(/\*\*/g, '').split('\n').map((t) => t.trim()).filter(Boolean);
    const lines = segs.length > 2 ? [segs[0], joinLines(segs.slice(1).join('\n'))] : (segs.length ? segs : ['']);
    const a = lines.length === 1 ? Array.from(lines[0]) : null, BREAK = '，、：；,;: ', SIZES = [60, 54, 48, 44];
    const size = (fs) => { x.font = `700 ${fs}px ${family}`; const gap = Math.round(fs * 0.13); return { fs, gap, m: (t) => spacedW(x, t, gap) }; };
    const split2 = (m, ok) => {   // 在 ok 允许的位置断成两行，两行都放得下，取最靠中间的那个位置
      let best = 0;
      for (let i = 1; i < a.length; i++) {
        if (!ok(i)) continue;
        const l1 = a.slice(0, i).join('').trim(), l2 = a.slice(i).join('').trim();
        if (l1 && l2 && m(l1) <= maxW && m(l2) <= maxW && (!best || Math.abs(i - a.length / 2) < Math.abs(best - a.length / 2))) best = i;
      }
      return best ? [a.slice(0, best).join('').trim(), a.slice(best).join('').trim()] : null;
    };
    for (const fs of SIZES) {
      const z = size(fs);
      if (lines.every((l) => z.m(l) <= maxW)) return { lines, fs, gap: z.gap };
      const two = a && split2(z.m, (i) => BREAK.indexOf(a[i - 1]) >= 0);
      if (two) return { lines: two, fs, gap: z.gap };
    }
    if (a) for (const fs of SIZES) {
      const z = size(fs), two = split2(z.m, (i) => NO_START.indexOf(a[i]) < 0);
      if (two) return { lines: two, fs, gap: z.gap };
    }
    const z = size(44);
    return { lines: wrapLines(x, lines.join('\n'), maxW, 2, z.m), fs: 44, gap: z.gap };
  }
  function posterSeal(x, title, cx, cy, size) {
    let ch = Array.from(String(title).replace(/\s+/g, '')).slice(0, 6);
    if (ch.length === 1 || ch.length === 3 || ch.length === 5) ch.push('印');
    const cols = ch.length <= 2 ? 1 : 2, rows = Math.ceil(ch.length / cols);
    x.save(); x.translate(cx, cy); x.rotate(-0.1);
    const h = size / 2;
    x.fillStyle = '#C8382D'; roundRect(x, -h, -h, size, size, size * 0.09); x.fill();
    x.strokeStyle = '#F8E5CF'; x.lineWidth = size * 0.02; roundRect(x, -h + size * 0.06, -h + size * 0.06, size * 0.88, size * 0.88, size * 0.05); x.stroke();
    const inner = size * 0.76, cellH = inner / rows, fs = Math.min(inner / cols, cellH) * 0.8;
    x.fillStyle = '#F8E5CF'; x.font = `900 ${fs.toFixed(0)}px "Songti SC", "STSong", "Noto Serif SC", serif`; x.textAlign = 'center'; x.textBaseline = 'middle';
    const right = ch.slice(0, rows), left = ch.slice(rows);
    const colX = cols === 1 ? [0] : [inner / 4, -inner / 4];
    [right, left].forEach((arr, ci) => arr.forEach((c2, r2) => x.fillText(c2, colX[ci] || 0, -inner / 2 + cellH * (r2 + 0.5))));
    x.restore(); x.textAlign = 'left'; x.textBaseline = 'alphabetic';
  }
  function roundRect(x, a, b, w, h, r) { x.beginPath(); x.moveTo(a + r, b); x.arcTo(a + w, b, a + w, b + h, r); x.arcTo(a + w, b + h, a, b + h, r); x.arcTo(a, b + h, a, b, r); x.arcTo(a, b, a + w, b, r); x.closePath(); }
  function spacedCenter(x, text, cx, y, gap) {
    const chars = Array.from(text), wsum = chars.reduce((t, ch) => t + x.measureText(ch).width, 0) + gap * (chars.length - 1);
    return spaced(x, text, cx - wsum / 2, y, gap);
  }
  const FONTS = { serif: '"Songti SC", "STSong", "Noto Serif SC", serif', disp: 'Didot, "Bodoni 72", "Times New Roman", serif', mono: '"SF Mono", Menlo, Consolas, monospace', sans: '-apple-system, "PingFang SC", "Microsoft YaHei", sans-serif' };
  function posterStats() {
    const lines = W.yearLines || 0, words = DOCS.words || 0, slides = DOCS.slides || 0, st = [];
    if (OFFICEISH) {
      if (DOCS.touched) st.push([fmt(DOCS.touched), '份文件']);
      st.push([String(T.activeDays), '天有你的足迹']);
      if (words >= 1e4) st.push([wanNum(words), '万字']); else if (slides) st.push([fmt(slides), '页 PPT']);
      st.push([String(T.projects), '个项目']);
    } else {
      if (hasCommits) st.push([fmt(T.commits), '次提交']);
      st.push([String(T.activeDays), '天有你的足迹']);
      if (lines) st.push([lines >= 1e4 ? wanNum(lines) : fmt(lines), lines >= 1e4 ? '万行代码' : '行代码']);
      st.push([String(T.projects), '个项目']);
    }
    if (st.length < 4) st.push([String(T.nightEvents || 0), '次深夜足迹']);
    return st.slice(0, 4);
  }
  function posterLot() {
    const l = mainLot; if (!l) return null;
    const PW = 1080, PH = 1920, c = document.createElement('canvas'); c.width = PW; c.height = PH;
    const x = c.getContext('2d'), F = FONTS;
    const g = x.createLinearGradient(0, 0, 0, PH);
    g.addColorStop(0, '#22315C'); g.addColorStop(0.45, '#7E4B78'); g.addColorStop(0.76, '#E88E68'); g.addColorStop(1, '#FFD49C');
    x.fillStyle = g; x.fillRect(0, 0, PW, PH);
    const r = mulberry(hashStr(l.w + NAME));
    for (let i = 0; i < 140; i++) { x.fillStyle = `rgba(255,255,255,${(0.1 + r() * 0.45).toFixed(2)})`; x.beginPath(); x.arc(r() * PW, Math.pow(r(), 1.6) * PH * 0.4, 0.8 + r() * 1.6, 0, 6.2832); x.fill(); }
    const sg = x.createRadialGradient(540, 1760, 0, 540, 1760, 900); sg.addColorStop(0, 'rgba(255,238,196,.75)'); sg.addColorStop(0.2, 'rgba(255,210,150,.35)'); sg.addColorStop(1, 'rgba(255,190,140,0)');
    x.fillStyle = sg; x.fillRect(0, 0, PW, PH);
    x.fillStyle = 'rgba(255,247,230,.96)'; x.beginPath(); x.arc(540, 1790, 150, 0, 6.2832); x.fill();
    x.fillStyle = 'rgba(255,246,232,.72)'; x.font = `500 26px ${F.mono}`; spacedCenter(x, 'NEW YEAR · 新年签', 540, 150, 8);
    const yg = x.createLinearGradient(0, 170, 0, 320); yg.addColorStop(0, '#FFFFFF'); yg.addColorStop(1, '#FFD9A6');
    x.fillStyle = yg; x.font = `400 150px ${F.disp}`; x.textAlign = 'center'; x.fillText(NEXT.split(' ')[0], 540, 315); x.textAlign = 'left';
    const x0 = 150, y0 = 380, w = 780, h = 1080;
    x.save(); x.shadowColor = 'rgba(40,10,0,.35)'; x.shadowBlur = 50; x.shadowOffsetY = 24; x.fillStyle = '#F8EFDD'; roundRect(x, x0, y0, w, h, 14); x.fill(); x.restore();
    x.strokeStyle = '#B8342A'; x.lineWidth = 4; roundRect(x, x0 + 22, y0 + 22, w - 44, h - 44, 8); x.stroke();
    x.lineWidth = 1.5; x.strokeStyle = 'rgba(184,52,42,.55)'; roundRect(x, x0 + 34, y0 + 34, w - 68, h - 68, 6); x.stroke();
    const no = (hashStr(l.w) % 99) + 1;
    x.fillStyle = '#B8342A'; x.font = `600 30px ${F.serif}`; x.fillText(NEXT, x0 + 72, y0 + 104);
    x.textAlign = 'right'; x.fillText(`第${cnNum(no)}签`, x0 + w - 72, y0 + 104); x.textAlign = 'left';
    x.font = `700 30px ${F.serif}`; const lv = l.lv || '上上签', lvw = x.measureText(lv).width + 56;
    x.fillStyle = '#C8382D'; roundRect(x, 540 - lvw / 2, y0 + 140, lvw, 58, 6); x.fill();
    x.fillStyle = '#FBE9CF'; spacedCenter(x, lv, 540, y0 + 180, 8);
    const kwLen = Array.from(l.w).length;
    x.fillStyle = '#8E1F17'; x.font = `900 ${kwLen > 3 ? 130 : kwLen > 2 ? 160 : 220}px ${F.serif}`; spacedCenter(x, l.w, 540, y0 + 450, kwLen > 2 ? 10 : 26);
    x.fillStyle = '#4A372C'; x.font = `400 40px ${F.serif}`; x.textAlign = 'center';
    wrapLines(x, l.v, w - 180, 2).forEach((t2, i) => x.fillText(t2, 540, y0 + 560 + i * 60)); x.textAlign = 'left';
    const lg = x.createLinearGradient(x0 + 120, 0, x0 + w - 120, 0); lg.addColorStop(0, 'rgba(184,52,42,0)'); lg.addColorStop(0.5, 'rgba(184,52,42,.6)'); lg.addColorStop(1, 'rgba(184,52,42,0)');
    x.fillStyle = lg; x.fillRect(x0 + 120, y0 + 690, w - 240, 2);
    x.fillStyle = '#B8342A'; x.font = `700 32px ${F.serif}`; x.fillText('解签', x0 + 84, y0 + 780);
    x.fillStyle = '#5A463A'; x.font = `400 34px ${F.serif}`;
    wrapLines(x, l.r.replace(/\*\*/g, ''), w - 168, 5).forEach((t2, i) => x.fillText(t2, x0 + 84, y0 + 840 + i * 54));
    x.fillStyle = 'rgba(255,248,238,.92)'; x.font = `400 36px ${F.serif}`; x.textAlign = 'center'; x.fillText(`—— 致 ${NAME}`, 540, y0 + h + 90);
    x.fillStyle = 'rgba(70,32,20,.62)'; x.font = `400 24px ${F.sans}`; x.fillText(`年度总结 · 新年签 · ${dotDate(meta.today || '')}`, 540, PH - 56); x.textAlign = 'left';
    return c.toDataURL('image/png');
  }
  function poster() {
    if (FORTUNE_ONLY) return posterLot();
    const PW = 1080, PH = 1920, c = document.createElement('canvas'); c.width = PW; c.height = PH;
    const x = c.getContext('2d'), F = FONTS;
    const g = x.createLinearGradient(0, 0, 0, PH);
    g.addColorStop(0, '#050716'); g.addColorStop(0.42, '#111747'); g.addColorStop(0.7, '#3A2560'); g.addColorStop(0.88, '#A2546E'); g.addColorStop(1, '#F2A06C');
    x.fillStyle = g; x.fillRect(0, 0, PW, PH);
    const r = mulberry(hashStr(NAME + meta.label));
    for (let i = 0; i < 280; i++) { const big = r() < 0.06; x.fillStyle = `rgba(255,255,255,${(0.25 + r() * 0.7).toFixed(2)})`; x.beginPath(); x.arc(r() * PW, Math.pow(r(), 1.5) * PH * 0.72, big ? 2.6 : 0.8 + r() * 1.3, 0, 6.2832); x.fill(); }
    const mg = x.createRadialGradient(880, 230, 30, 880, 230, 300); mg.addColorStop(0, 'rgba(226,232,255,.25)'); mg.addColorStop(1, 'rgba(226,232,255,0)'); x.fillStyle = mg; x.fillRect(560, 0, 520, 560);
    const mc = document.createElement('canvas'); mc.width = mc.height = 100;
    const mx = mc.getContext('2d'); mx.fillStyle = '#F6F1E2'; mx.beginPath(); mx.arc(50, 50, 46, 0, 6.2832); mx.fill();
    mx.globalCompositeOperation = 'destination-out'; mx.beginPath(); mx.arc(71, 38, 42, 0, 6.2832); mx.fill();
    x.drawImage(mc, 830, 180);
    x.fillStyle = 'rgba(255,240,220,.58)'; x.font = `500 26px ${F.mono}`; spaced(x, 'YEAR IN REVIEW · 年度总结', 96, 176, 6);
    const big = String(meta.labelBig || '');
    const yg = x.createLinearGradient(0, 230, 0, 480); yg.addColorStop(0, '#FFF9EF'); yg.addColorStop(0.6, '#FFD9A0'); yg.addColorStop(1, '#EE9A5C');
    x.fillStyle = yg; x.font = `400 ${big.length > 4 ? 170 : 270}px ${F.disp}`; x.fillText(big, 84, 468);
    let y = 468;
    if (meta.labelSmall) { x.fillStyle = '#FFC46E'; x.font = `500 32px ${F.sans}`; spaced(x, meta.labelSmall, 100, 530, 14); y = 530; }
    const title = S.title || (SP.cover && SP.cover.title) || '那些亮着灯的夜晚';
    // 标题只占印章左边的位置（印章中心 x=870、边长 170、略微转了个角度，左缘约在 777）
    const tt = fitPosterTitle(x, title, 650, F.serif), lh = Math.round(tt.fs * 1.3), extra = (tt.lines.length - 1) * lh;
    x.fillStyle = '#F4EDE3'; x.font = `700 ${tt.fs}px ${F.serif}`;
    tt.lines.forEach((l, i) => spaced(x, l, 96, y + 104 + i * lh, tt.gap));
    x.fillStyle = 'rgba(244,237,227,.7)'; x.font = `400 34px ${F.serif}`; x.fillText(`致 ${NAME}`, 98, y + 168 + extra);
    posterSeal(x, badgeInfo().title, 870, y + 70 + extra / 2, 170);
    const gy = y + 250 + extra;
    x.strokeStyle = 'rgba(244,237,227,.16)'; x.lineWidth = 2;
    x.beginPath(); x.moveTo(96, gy); x.lineTo(PW - 96, gy); x.moveTo(96, gy + 200); x.lineTo(PW - 96, gy + 200); x.moveTo(96, gy + 400); x.lineTo(PW - 96, gy + 400); x.moveTo(PW / 2, gy); x.lineTo(PW / 2, gy + 400); x.stroke();
    posterStats().forEach((sv, i) => {
      const cx = i % 2 ? PW / 2 + 44 : 96, cy = gy + (i < 2 ? 0 : 200);
      x.fillStyle = '#F4EDE3'; x.font = `400 112px ${F.disp}`; x.fillText(sv[0], cx, cy + 128);
      x.fillStyle = 'rgba(244,237,227,.56)'; x.font = `400 30px ${F.serif}`; x.fillText(sv[1], cx + 2, cy + 174);
    });
    const lot = mainLot;
    if (lot) {
      const ly = Math.min(gy + 470, PH - 606);   // 签文最后一行留在城市天际线上方
      x.fillStyle = '#FFC46E'; x.font = `500 28px ${F.sans}`; spaced(x, `${NEXT} 年度关键词`, 98, ly, 6);
      x.fillStyle = '#FFE8C4'; x.font = `900 ${Array.from(lot.w).length > 2 ? 104 : 132}px ${F.serif}`;
      const kwEnd = spaced(x, lot.w, 92, ly + 150, 14);
      x.font = `700 28px ${F.serif}`; const lv = lot.lv || '上上签', lvw = x.measureText(lv).width + 40;
      x.fillStyle = '#C8382D'; roundRect(x, kwEnd + 30, ly + 76, lvw, 50, 6); x.fill();
      x.fillStyle = '#FBE9CF'; x.fillText(lv, kwEnd + 50, ly + 112);
      x.fillStyle = 'rgba(255,246,232,.9)'; x.font = `400 36px ${F.serif}`;
      wrapLines(x, lot.v, PW - 192, 2).forEach((l, i) => x.fillText(l, 98, ly + 222 + i * 54));
    } else {
      const quote = (S.poster && S.poster.quote) || `${T.activeDays} 个亮着灯的日子，${hasCommits && !OFFICEISH ? fmt(T.commits) + ' 次提交' : T.projects + ' 个项目'}，每一次都算数。`;
      x.fillStyle = 'rgba(255,246,232,.92)'; x.font = `400 40px ${F.serif}`;
      wrapLines(x, quote, PW - 192, 3).forEach((l, i) => x.fillText(l, 96, gy + 500 + i * 62));
    }
    const n = Math.max(WEEKS.length, 24), bw = PW / n, maxW = Math.max(1, ...WEEKS.map((w) => w.count));
    const sk = x.createLinearGradient(0, PH - 330, 0, PH); sk.addColorStop(0, '#0E1132'); sk.addColorStop(1, '#05060F');
    for (let i = 0; i < n; i++) {
      const w = WEEKS[i] || { count: 0 }, v = Math.sqrt(w.count / maxW);
      const h = 70 + v * 210 + r() * 40, bx = i * bw, by = PH - h;
      x.fillStyle = sk; x.fillRect(bx + 1, by, bw - 2, h);
      for (let k = 0; by + 12 + k * 16 < PH - 10; k++) {
        if (r() < 0.12 + v * 0.5) { x.fillStyle = `rgba(255,213,146,${(0.4 + r() * 0.6).toFixed(2)})`; x.fillRect(bx + bw / 2 - 3, by + 12 + k * 16, 6, 6); }
      }
    }
    const fg = x.createLinearGradient(0, PH - 150, 0, PH); fg.addColorStop(0, 'rgba(4,5,14,0)'); fg.addColorStop(1, 'rgba(4,5,14,.85)');
    x.fillStyle = fg; x.fillRect(0, PH - 150, PW, 150);
    x.fillStyle = 'rgba(255,240,220,.78)'; x.font = `400 24px ${F.sans}`; x.textAlign = 'center';
    x.fillText(`${trunc(joinLines(title), 20)} · 生成于 ${dotDate(meta.today || '')}`, PW / 2, PH - 44); x.textAlign = 'left';
    return c.toDataURL('image/png');
  }
  // 存海报：手机上长按图片保存（微信和各家手机浏览器都支持）；浏览器能调系统分享的，再给一个「分享图片」按钮；电脑上点「下载图片」。
  // 不用 <a download> 直接指向图片：不少手机浏览器不认 download，会把它当成打开一个新地址，
  // 发布在托管平台上的页面（例如 WorkBuddy 发布的应用）就跳到了「链接不完整」这样的错误页。
  let posterFile = null;
  function pngFile(url, name) {
    const bin = atob(url.slice(url.indexOf(',') + 1)), buf = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) buf[i] = bin.charCodeAt(i);
    return new File([buf], name, { type: 'image/png' });
  }
  function openPoster() {
    let url;
    try { url = poster(); } catch (e) { console.warn('[annual-summary] 海报生成失败', e); return; }
    if (!url) return;
    $('img', modal).src = url;
    try { posterFile = pngFile(url, FORTUNE_ONLY ? `新年签-${NEXT}.png` : `年度总结-${meta.labelBig || ''}.png`); } catch (e) { posterFile = null; }
    let share = false;
    try { share = !!(touch && posterFile && navigator.share && navigator.canShare && navigator.canShare({ files: [posterFile] })); } catch (e) { /* 不支持就只长按 */ }
    const btn = $('.dl', modal);
    btn.hidden = touch ? !share : !posterFile;
    btn.textContent = touch ? '分享图片' : '下载图片';
    $('.tip', modal).textContent = touch ? '长按图片保存，分享给朋友' : posterFile ? '点击下载，或右键图片另存为' : '右键图片，另存为';
    modal.hidden = false; requestAnimationFrame(() => modal.classList.add('open'));
  }
  function savePoster() {
    if (!posterFile) return;
    if (touch) {                                                 // 系统分享面板：iOS 里有「存储图像」，也能直接发给微信好友
      navigator.share({ files: [posterFile] }).catch((e) => {
        if (!e || e.name !== 'AbortError') $('.tip', modal).textContent = '这里没法直接分享：长按图片保存，再发给朋友';
      });
      return;
    }
    const href = URL.createObjectURL(posterFile), a = document.createElement('a');   // 电脑：在本页里下载，不打开新地址
    a.href = href; a.download = posterFile.name; a.hidden = true;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(href), 60000);
  }
  function closePoster() { modal.classList.remove('open'); setTimeout(() => { modal.hidden = true; }, 350); }
  modal.addEventListener('click', (e) => {
    if (e.target === modal || e.target.closest('.close')) closePoster();
    else if (e.target.closest('.dl')) savePoster();
  });

  /* ───────────────────────── start ───────────────────────── */
  const h = OWN_HASH ? parseInt(location.hash.slice(1), 10) : 0;
  const startAt = h > 0 ? clamp(h - 1, 0, pages.length - 1) : 0;
  sky.jump(skyT(startAt));
  requestAnimationFrame(() => go(startAt));
  window.__ANNUAL__ = { go, poster, pages: pages.map((p) => p.id) };
})();
