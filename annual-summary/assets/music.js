/* 背景音乐。两种来源：
 *   1) 打包进来的音乐文件：模板目录里的 bgm.m4a（或 bgm.mp3），render.py 会把它嵌进页面（window.__BGM__），循环播放；
 *      换曲子：换掉这个文件，再按新曲子改下面的 FILE_VOL（音量）和 FILE_KEY（调）。
 *   2) 内置的钢琴小曲：约 1 分 50 秒，用 Web Audio 现场合成，不需要任何音频文件。没有 1)，或者 1) 在这台设备上解不开时用它。
 * 浏览器要求用户手势后才能发声：点「开始回忆」、从封面上滑、或点右上角开关时启动。
 * 页面切到后台会停，回来接着放。 */
window.AnnualMusic = (function () {
  'use strict';
  const AC = window.AudioContext || window.webkitAudioContext;
  const api = { onchange: null };
  const BPM = 72, KEY = 3, VOL = 0.55, WET = 0.3;               // 谱子按 C 大调写，KEY 是整体移高的半音数（现在是降 E 大调）
  const E = 30 / BPM, BAR = E * 8;                             // 一个八分音符、一小节各多少秒
  const FILE_VOL = 0.5;                                        // 打包进来的音乐文件放多大声（成品音乐通常录得很响，当背景要压低）
  const FILE_KEY = 4;                                          // 它是什么调（比 C 大调高几个半音；现在这首是 E 大调）：抽到签的那声「叮」跟着它
  let ctx = null, master = null, send = null, sfxOut = null, fileOut = null, bus = null, waves = null;
  let playing = false, wanted = true, away = false, timer = 0, pos = 0, nextT = 0, marks = [];
  let file = !!window.__BGM__, track = null, decoding = false, src = null, offset = 0, startedAt = 0;      // 音乐文件：解码后的声音、放到哪儿了
  let quietUntil = 0;                                          // 抽签音效响着的这段时间，音乐让一让
  try { wanted = window.localStorage.getItem('annual-summary-music') !== 'off'; } catch (e) { /* 隐私模式 */ }

  // ---------- 谱子 ----------
  // 每小节三样：和弦 ｜ 左手分解和弦（八个八分音符，第一个是低音，「|」处换一次踏板）｜ 右手旋律（「.」延长，「-」休止）
  const HEAD = [
    ['C', 'C3 G3 C4 D4 E4 D4 C4 G3', '- G4 E5 . . . D5 .'],
    ['G', 'B2 G3 B3 D4 G4 D4 B3 G3', '- G4 D5 . . . B4 .'],
    ['Am', 'A2 E3 A3 C4 E4 C4 A3 E3', '- E4 C5 . . . B4 .'],
    ['Em', 'G2 E3 G3 B3 E4 B3 G3 E3', 'G4 . . . . . - -'],
  ];
  const ASK = [                                                  // 问句：停在属和弦上，等下一句来答
    ['F', 'F2 C3 F3 A3 C4 A3 F3 C3', '- A4 F5 . . . E5 .'],
    ['C', 'E2 C3 G3 C4 E4 C4 G3 C3', '- G4 E5 . . . C5 .'],
    ['Dm', 'D2 A2 F3 A3 C4 A3 F3 A2', 'D5 . E5 . F5 . E5 .'],
    ['Gsus G', 'G2 D3 G3 C4 | G2 D3 B3 D4', 'D5 . . . . . - -'],
  ];
  const answer = function (last) {                               // 答句：回到主和弦
    return [
      ['F', 'F2 C3 F3 A3 C4 A3 F3 C3', '- A4 F5 . . . E5 .'],
      ['G', 'G2 D3 G3 D4 B3 D4 G3 B3', 'D5 . C5 . B4 . D5 .'],
      ['C', 'C3 G3 C4 D4 E4 D4 C4 G3', 'C5 . . . . . . .'],
      last,
    ];
  };
  const BRIDGE = [                                               // 中段：往上走一点，再落回来
    ['F', 'F2 C3 F3 A3 C4 A3 F3 C3', 'F5 . . E5 C5 . . .'],
    ['G', 'G2 D3 G3 D4 B3 D4 G3 B3', 'D5 . . C5 B4 . . .'],
    ['Em', 'E2 B2 E3 G3 B3 D4 B3 G3', 'E5 . . D5 B4 . . .'],
    ['Am', 'A2 E3 A3 C4 E4 C4 A3 E3', 'C5 . . B4 A4 . . .'],
    ['Dm', 'D2 A2 F3 A3 C4 A3 F3 A2', 'F5 . . E5 D5 . F5 .'],
    ['G', 'G2 D3 G3 B3 D4 G4 D4 B3', 'G5 . . . . . F5 .'],
    ['C', 'C3 G3 C4 D4 E4 D4 C4 G3', 'E5 . . . . . . .'],
    ['Gsus G', 'G2 D3 G3 C4 | G2 D3 B3 D4', 'D5 . . . - - - -'],
  ];
  const PC = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
  const midi = function (n) { return 12 * (+n.slice(-1) + 1) + PC[n[0]]; };       // 'C4' → 60（谱子里没有升降号）
  const hz = function (m) { return 440 * Math.pow(2, (m - 69) / 12); };

  function part(bars, dyn) {                                     // dyn：这一段整体的轻重
    return bars.map(function (bar) {
      const notes = [], halves = bar[1].split(' | '), mel = bar[2] ? bar[2].split(' ') : [];
      halves.forEach(function (half, h) {
        const base = halves.length > 1 ? h * 4 : 0, end = halves.length > 1 ? base + 4 : 8;
        half.split(' ').forEach(function (tk, k) {
          const s = base + k;
          if (tk !== '-') notes.push({ s: s, m: midi(tk), len: end - s, v: (k === 0 ? 0.5 : s === 4 ? 0.36 : 0.3) * dyn, mel: false });
        });
      });
      mel.forEach(function (tk, s) {
        if (tk === '-' || tk === '.') return;
        let len = 1;
        while (mel[s + len] === '.') len++;
        notes.push({ s: s, m: midi(tk), len: len, v: (len === 1 ? 0.62 : s === 0 || len >= 4 ? 0.86 : 0.78) * dyn, mel: true });
      });
      const chords = bar[0].split(' ');
      return {
        notes: notes,
        tones: chords.map(function (c, h) {                      // 翻页的那一声从和弦的三个音里挑；比这半小节里哪个音正好高半音的不要（最刺耳）
          const from = chords.length > 1 ? h * 4 : 0, to = chords.length > 1 ? from + 4 : 8;
          const near = notes.filter(function (n) { return n.s < to && n.s + n.len > from; });
          return (c.indexOf('sus') > 0 ? [0, 5, 7] : c[1] === 'm' ? [0, 3, 7] : [0, 4, 7])
            .map(function (x) { return (PC[c[0]] + x) % 12; })
            .filter(function (pc) { return !near.some(function (n) { return (pc - n.m % 12 + 12) % 12 === 1; }); });
        }),
        dom: chords.map(function (c) { return c[0] === 'G' || c[0] === 'E'; }),
      };
    });
  }
  const SONG = [].concat(
    part([['F', 'F2 C3 F3 A3 C4 E4 C4 A3', ''], ['G', 'G2 D3 G3 B3 D4 B3 G3 D3', '']], 0.82),          // 前奏两小节，循环回来时也是一口气
    part(HEAD.concat(ASK), 0.9),
    part(HEAD.concat(answer(['C', 'C3 G3 C4 E4 G4 E4 C4 G3', '- - - - - C5 D5 E5'])), 1),
    part(BRIDGE, 1.07),
    part(HEAD.concat(answer(['C', 'C3 G3 C4 E4 G4 - - -', ''])), 0.9)
  );

  // ---------- 声音 ----------
  function wave(n, roll) {                                       // 前 n 个泛音，越往上越弱；roll 越大越柔
    const re = new Float32Array(n + 1), im = new Float32Array(n + 1);
    for (let h = 1; h <= n; h++) im[h] = 1 / Math.pow(h, roll);
    return ctx.createPeriodicWave(re, im);
  }

  function init() {
    if (ctx) return true;
    if (!AC) return false;
    ctx = new AC();
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -20; comp.ratio.value = 3;
    comp.connect(ctx.destination);
    const lp = ctx.createBiquadFilter();
    lp.type = 'lowpass'; lp.frequency.value = 5200; lp.Q.value = 0.6;
    master = ctx.createGain(); master.gain.value = VOL;
    master.connect(lp); lp.connect(comp);
    const conv = ctx.createConvolver();                          // 一点厅堂的余响：噪声做的脉冲，越往后越暗、越弱
    const len = Math.floor(ctx.sampleRate * 2.4), buf = ctx.createBuffer(2, len, ctx.sampleRate);
    for (let ch = 0; ch < 2; ch++) {
      const d = buf.getChannelData(ch);
      let y = 0;
      for (let i = 0; i < len; i++) {
        const t = i / ctx.sampleRate;
        y += (0.12 + 0.6 * Math.exp(-t / 0.5)) * (Math.random() * 2 - 1 - y);
        d[i] = y * Math.exp(-t / 0.36) * Math.min(1, t / 0.01);
      }
    }
    conv.buffer = buf;
    const wet = ctx.createGain(); wet.gain.value = WET;
    conv.connect(wet); wet.connect(master);
    send = conv;
    sfxOut = ctx.createGain(); sfxOut.gain.value = 0.9;          // 音效不经过音乐总线：关了背景音乐的人点签也有声音（除非手动静音）
    sfxOut.connect(comp);
    fileOut = ctx.createGain(); fileOut.gain.value = FILE_VOL;   // 音乐文件是混好的成品：不加余响，不过滤，只调音量
    fileOut.connect(ctx.destination);
    waves = {                                                    // 低音区泛音多一些（小喇叭放不出基音，靠泛音听见），高音区少一些（不刺耳）
      bodyLo: wave(8, 1.5), body: wave(5, 1.9), bodyHi: wave(4, 2.3),
      hitLo: wave(16, 1), hit: wave(9, 1.25), hitHi: wave(5, 1.6),
    };
    return true;
  }

  function env(p, t0, off, peak, tau) {
    p.setValueAtTime(0, t0);
    p.linearRampToValueAtTime(peak, t0 + 0.012);
    p.setTargetAtTime(0, t0 + 0.012, tau);                       // 像琴弦一样自己慢慢弱下去
    p.setTargetAtTime(0, off, 0.08);                             // 抬手或换踏板：很快收住，但不是一刀切
  }

  // 一个琴音 = 慢慢衰减的琴身 + 一条差一点点音高的弦（余音才是活的）+ 琴槌敲下去那一下的亮色（很快褪掉）
  function tone(m, t0, off, vel, out) {
    const f = hz(m), k = Math.pow(2, (60 - m) / 30), lo = m < 55, hi = m >= 70;       // 音越低，余音越长
    const amp = 0.2 * vel * Math.min(1.1, Math.max(0.92, 1 + (64 - m) * 0.004));
    const end = Math.max(off, t0 + 0.06);
    const a = ctx.createOscillator(), b = ctx.createOscillator(), h = ctx.createOscillator();
    const g = ctx.createGain(), g2 = ctx.createGain(), gh = ctx.createGain();
    const body = lo ? waves.bodyLo : hi ? waves.bodyHi : waves.body;
    a.setPeriodicWave(body); a.frequency.value = f;
    b.setPeriodicWave(body); b.frequency.value = f * 1.0009; g2.gain.value = 0.16;
    h.setPeriodicWave(lo ? waves.hitLo : hi ? waves.hitHi : waves.hit); h.frequency.value = f;
    g.gain.value = 0; gh.gain.value = 0;
    env(g.gain, t0, end, amp, 2 * k);
    env(gh.gain, t0, end, amp * 0.5 * (0.4 + 0.6 * vel), 0.18 * Math.sqrt(k));
    a.connect(g); b.connect(g2); g2.connect(g); h.connect(gh); g.connect(out); gh.connect(out);
    [a, b, h].forEach(function (o) { o.start(t0); o.stop(end + 0.5); });
  }

  function bell(m, t0, gain) {                                   // 抽到签的那一声「叮」
    const o = ctx.createOscillator(), o2 = ctx.createOscillator(), g = ctx.createGain(), g2 = ctx.createGain();
    o.type = 'sine'; o.frequency.value = hz(m);
    o2.type = 'sine'; o2.frequency.value = hz(m) * 2.76; g2.gain.value = 0.22;
    g.gain.setValueAtTime(0, t0);
    g.gain.linearRampToValueAtTime(gain, t0 + 0.012);
    g.gain.exponentialRampToValueAtTime(0.0004, t0 + 3.4);
    o.connect(g); o2.connect(g2); g2.connect(g); g.connect(sfxOut);
    o.start(t0); o2.start(t0); o.stop(t0 + 3.6); o2.stop(t0 + 3.6);
  }

  function click(t, gain) {                                      // 竹签互相碰撞的「哒」
    const len = Math.floor(ctx.sampleRate * 0.035), buf = ctx.createBuffer(1, len, ctx.sampleRate), d = buf.getChannelData(0);
    for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 3);
    const src = ctx.createBufferSource(), bp = ctx.createBiquadFilter(), g = ctx.createGain();
    src.buffer = buf; bp.type = 'bandpass'; bp.frequency.value = 1300 + Math.random() * 2000; bp.Q.value = 5; g.gain.value = gain;
    src.connect(bp); bp.connect(g); g.connect(sfxOut);
    src.start(t);
  }

  // ---------- 演奏 ----------
  function playBar(i, t) {
    SONG[i].notes.forEach(function (n) {
      const late = n.s ? (Math.random() - 0.5) * 0.014 : 0;      // 手指不会分毫不差；每小节第一拍不动，拍子才稳
      tone(n.m + KEY, t + n.s * E + late, t + (n.s + n.len) * E + (n.mel ? 0.05 : 0), n.v * (0.93 + Math.random() * 0.14), bus);
    });
  }

  function pump() {                                              // 每隔一会儿看一眼：下一小节快到了，就把它的音符提前排好
    if (!playing) return;
    const now = ctx.currentTime;
    if (nextT < now) nextT = now + 0.1;                          // 定时器被系统拖慢过：从现在接着弹，不把落下的小节一口气补上
    while (nextT < now + 1) {
      playBar(pos, nextT);
      marks.push([nextT, pos]);
      if (marks.length > 4) marks.shift();
      nextT += BAR; pos = (pos + 1) % SONG.length;
    }
  }

  function playFile() {                                          // 放打包进来的音乐文件：先解码（只做一次），解不开就改弹内置的小曲
    if (!track) {
      if (decoding) return;
      decoding = true;
      const done = function (buf) {
        decoding = false; track = buf || null; window.__BGM__ = null;
        if (!buf) file = false;
        if (!playing) return;
        if (buf) playFile(); else { playing = false; start(); }
      };
      try {
        const bin = atob(window.__BGM__), bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        const p = ctx.decodeAudioData(bytes.buffer, done, function () { done(null); });
        if (p && p.catch) p.catch(function () {});
      } catch (e) { done(null); }
      return;
    }
    const now = ctx.currentTime;
    src = ctx.createBufferSource(); src.buffer = track; src.loop = true; src.connect(bus);
    bus.gain.setValueAtTime(0, now); bus.gain.setTargetAtTime(quietUntil > now ? 0.4 : 1, now, 0.7);
    if (quietUntil > now) bus.gain.setTargetAtTime(1, quietUntil, 0.5);
    startedAt = now; src.start(now, offset % track.duration);
  }

  function duck(sec) {                                           // 抽签的音效响起时，音乐先让一让，过后再回来
    if (!playing) return;
    const now = ctx.currentTime;
    quietUntil = Math.max(quietUntil, now + sec);
    bus.gain.setTargetAtTime(0.4, now, 0.12);
    bus.gain.setTargetAtTime(1, now + sec, 0.5);
  }

  function chordNow() {                                          // 此刻响着的是哪个和弦、响到什么时候、下一个是什么
    const now = ctx.currentTime;
    let at = null;
    marks.forEach(function (x) { if (x[0] <= now + 0.05) at = x; });
    if (!playing || !at) return null;
    const bar = SONG[at[1]], first = bar.tones.length > 1 && now - at[0] < BAR / 2;       // 一小节两个和弦，现在在前半
    const h = bar.tones.length > 1 && !first ? 1 : 0, nb = first ? bar : SONG[(at[1] + 1) % SONG.length];
    return {
      tones: bar.tones[h], dom: bar.dom[h], end: at[0] + (first ? BAR / 2 : BAR),
      next: nb.tones[first ? 1 : 0], nextLen: nb.tones.length > 1 ? BAR / 2 : BAR,
    };
  }

  function wake() {
    if (ctx.state !== 'running' && ctx.resume) { const p = ctx.resume(); if (p && p.catch) p.catch(function () {}); }
  }

  function start() {
    if (!init()) return;
    wake();
    if (playing) return;
    playing = true; marks = [];
    const now = ctx.currentTime;
    bus = ctx.createGain(); bus.gain.value = 0;                  // 每次开始用一条新的线：上一次没弹完的音留在旧线上一起收掉，不会叠进来
    if (file) {
      bus.connect(fileOut);
      playFile();
    } else {
      bus.gain.setValueAtTime(0, now); bus.gain.setTargetAtTime(1, now, 0.7);
      bus.connect(master); bus.connect(send);
      nextT = now + 0.1;
      pump(); timer = setInterval(pump, 100);
    }
    if (api.onchange) api.onchange(true);
  }

  function stop(quick) {
    if (!ctx || !playing) return;
    playing = false; clearInterval(timer);
    const old = bus;
    old.gain.cancelScheduledValues(ctx.currentTime);             // 还没到点的「回到原音量」一并取消，不然关掉之后又响起来
    old.gain.setTargetAtTime(0, ctx.currentTime, quick ? 0.04 : 0.2);
    if (src) {                                                   // 记住放到哪儿了，下次从这里接着放
      offset += ctx.currentTime - startedAt;
      try { src.stop(ctx.currentTime + 1.5); } catch (e) { /* 已经停了 */ }
      src = null;
    }
    setTimeout(function () { try { old.disconnect(); } catch (e) { /* 已经断开 */ } }, 3000);
    if (api.onchange) api.onchange(false);
  }

  function remember() {
    try { window.localStorage.setItem('annual-summary-music', wanted ? 'on' : 'off'); } catch (e) { /* ignore */ }
  }

  document.addEventListener('visibilitychange', function () {   // 切到后台就停，回来接着弹
    if (document.hidden) { if (playing) { away = true; stop(true); } } else if (away) { away = false; if (wanted) start(); }
  });
  document.addEventListener('pointerdown', function () { if (ctx && playing) wake(); }, true);   // 系统把声音挂起过（来电、锁屏）：碰一下屏幕就恢复

  api.userStart = function () { if (wanted) start(); };
  api.toggle = function () { away = false; if (playing) { stop(); wanted = false; } else { wanted = true; start(); } remember(); };
  api.chime = function () {                                      // 翻页时轻轻带一个音：从此刻的和弦里挑，在旋律上方；换和弦时收住
    const c = playing && chordNow(), now = c && ctx.currentTime;
    if (!c) return;
    let pcs = c.tones, off = c.end;
    const stay = pcs.filter(function (pc) { return c.next.indexOf(pc) >= 0; });   // 下一个和弦里也有的音，可以一直响过去
    if (stay.length && c.end - now < 1.6) { pcs = stay; off = c.end + c.nextLen; }
    off = Math.min(off, now + 2.4);
    if (off - now < 0.3 || !pcs.length) return;                  // 马上要换和弦了，又没有能留下来的音：这一页就不出声
    tone(79 + (pcs[Math.floor(Math.random() * pcs.length)] + 5) % 12 + KEY, now + 0.02, off, 0.34, bus);
  };
  api.isPlaying = function () { return playing; };
  api.sfx = function (kind) {
    if (!wanted || !init()) return;                              // 用户手动静音过，就保持安静
    wake();
    const t0 = ctx.currentTime + 0.02;
    if (kind === 'rattle') {
      duck(3.4);
      for (let i = 0; i < 18; i++) click(t0 + i * 0.06 + Math.random() * 0.03, 0.22 + Math.random() * 0.18);
    } else if (kind === 'ding') {
      const c = chordNow(), d = file ? FILE_KEY : KEY - (c && c.dom ? 5 : 0);     // 跟着曲子的调；内置小曲正好弹到属和弦时换一组音，不打架
      duck(2);
      bell(84 + d, t0, 0.07); bell(79 + d, t0 + 0.13, 0.05); bell(88 + d, t0 + 0.26, 0.045);
    }
  };
  return api;
})();
