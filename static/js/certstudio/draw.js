/* A certificate design as SVG (UPG-800).
 *
 * certstudio/layout.py decides where everything goes in the PDF; the sums here
 * are the same, in the same order, so the page in the browser is the page that
 * is printed. tests/test_certificate_studio_engine.py compares the two: change them together.
 *
 *   const draw = CertDraw.create({fonts, shapes, art, logos, assetUrl});
 *   await draw.loadFonts(doc);
 *   svg.replaceChildren(...draw.page(doc, {values, people, qr}).map(CertDraw.dom));
 *
 * Pictures of the page are plain objects {n: name, a: attributes, c: children or
 * text}, which `dom` turns into elements and `string` into text.
 */
(function (root) {
  'use strict';

  const SVG = 'http://www.w3.org/2000/svg';
  const SHRINK = 0.97, STEPS = 76, ONE_LINE = 0.6, KAPPA = 0.5522847498, SLANT = Math.tan(12 * Math.PI / 180);
  const PAGES = {landscape: [842, 595], portrait: [595, 842]};
  const LOGOS = ['logo', 'logo-light', 'crest'];
  const MERGE = ['name', 'title', 'title_first', 'title_rest', 'phrase', 'event', 'date', 'position', 'team', 'usn',
    'college', 'designation', 'role', 'hours', 'points', 'topic', 'grade', 'course', 'note', 'department', 'venue',
    'university', 'issued_on', 'number', 'link'];
  const WORDING = ['title', 'title_first', 'title_rest', 'phrase'];
  const LATIN = '"kern" 1,"liga" 0,"clig" 0,"dlig" 0,"hlig" 0,"calt" 0';
  const FULL = '"kern" 1,"dlig" 0';

  // ── Details inside a text ─────────────────────────────────────────────────

  const FIELD = () => /\{\{\s*([a-z_]+)\s*\}\}/g;

  function fieldsIn(text) {
    return Array.from(String(text || '').matchAll(FIELD()), m => m[1]).filter(k => MERGE.includes(k));
  }

  function squeeze(value) {
    return String(value === undefined || value === null || value === 0 || value === false ? '' : value)
      .split(/\s+/).filter(Boolean).join(' ');
  }

  function titleParts(title) {
    const words = squeeze(title), parts = /^(.+?) (of .+)$/i.exec(words);
    if (parts) return {title_first: parts[1], title_rest: parts[2]};
    const alone = ['', 'certificate'].includes(words.toLowerCase());
    return {title_first: alone ? words : 'Certificate', title_rest: alone ? '' : `of ${words}`};
  }

  function merged(text, values) {
    if ('title' in values) values = Object.assign({}, values, titleParts(values.title));
    const empty = key => !squeeze(values[key]);
    const lines = [];
    String(text || '').replace(/[\r\0]/g, '').replace(/\[([^[\]]*)\]/g, (whole, inside) => {
      const keys = fieldsIn(inside);
      if (!keys.length) return whole;
      return keys.some(empty) ? '\0' : inside;
    }).split('\n').forEach(line => {
      const left = line.replace(FIELD(), (m, key) => (MERGE.includes(key) && empty(key) ? '\0' : 'x'));
      if (left.includes('\0') && !left.replace(/\0/g, '').replace(/^[ ,.;*]+|[ ,.;*]+$/g, '')) return;
      lines.push(line.replace(/\0/g, ''));
    });
    const out = [];
    const add = (piece, level) => {
      if (!piece) return;
      const last = out[out.length - 1];
      if (last && last[1] === level) last[0] += piece;
      else out.push([piece, level]);
    };
    let loud = false;
    lines.join('\n').split(/(\*\*|\{\{\s*[a-z_]+\s*\}\})/).forEach(part => {
      if (part === '**') { loud = !loud; return; }
      const m = /^\{\{\s*([a-z_]+)\s*\}\}$/.exec(part);
      if (m && MERGE.includes(m[1])) {
        add(squeeze(values[m[1]]).normalize('NFC'), loud ? 2 : WORDING.includes(m[1]) ? 0 : 1);
      } else add(part.normalize('NFC'), loud ? 2 : 0);
    });
    return tidy(out);
  }

  function tidy(pieces) {
    const out = [];
    let last = '\n';
    pieces.forEach(([piece, level]) => {
      let kept = '';
      for (let ch of piece.replace(/\r/g, '')) {
        if (ch === '\t') ch = ' ';
        if (ch === ' ' && (last === ' ' || last === '\n')) continue;
        if (',.;'.includes(ch) && last === ' ' && (kept || out.length)) {
          if (kept) kept = kept.slice(0, -1);
          else if (out[out.length - 1][0].endsWith(' ')) out[out.length - 1][0] = out[out.length - 1][0].slice(0, -1);
        }
        kept += ch;
        last = ch;
      }
      if (kept) out.push([kept, level]);
    });
    return out.filter(p => p[0]);
  }

  // ── Letters and scripts ───────────────────────────────────────────────────

  function script(code) {
    if (code >= 0x0C80 && code <= 0x0CFF) return 'k';
    if ((code >= 0x0900 && code <= 0x097F) || (code >= 0xA8E0 && code <= 0xA8FF)) return 'd';
    return 'n';
  }

  function sticky(ch) {
    const code = ch.codePointAt(0);
    return (code <= 0x08FF && !/\p{L}/u.test(ch)) || (code >= 0x2000 && code <= 0x206F);
  }

  function indic(text) {
    for (const ch of text) if (script(ch.codePointAt(0)) !== 'n') return true;
    return false;
  }

  const count = text => Array.from(text).length;

  function cased(pieces, how) {
    if (how === 'upper') return pieces.map(([t, l]) => [t.toUpperCase(), l]);
    if (how === 'lower') return pieces.map(([t, l]) => [t.toLowerCase(), l]);
    if (how === 'title') {
      let start = true;
      return pieces.map(([t, l]) => {
        let kept = '';
        for (const ch of t) {
          kept += start ? ch.toUpperCase() : ch;
          start = ' \n-('.includes(ch);
        }
        return [kept, l];
      });
    }
    return pieces;
  }

  function wordsOf(pieces) {
    const paragraphs = [[]];
    let word = [];
    const close = () => {
      if (word.length) { paragraphs[paragraphs.length - 1].push(word); word = []; }
    };
    pieces.forEach(([text, level]) => {
      let buffer = '';
      for (const ch of text) {
        if (ch === ' ' || ch === '\n') {
          if (buffer) { word.push([buffer, level]); buffer = ''; }
          close();
          if (ch === '\n') paragraphs.push([]);
        } else buffer += ch;
      }
      if (buffer) word.push([buffer, level]);
    });
    close();
    return paragraphs;
  }

  function joined(words) {
    const out = [];
    words.forEach((word, n) => word.forEach(([text, level], m) => {
      if (n && m === 0) out[out.length - 1][0] += ' ';
      const last = out[out.length - 1];
      if (last && last[1] === level) last[0] += text;
      else out.push([text, level]);
    }));
    return out;
  }

  // ── Outlines ──────────────────────────────────────────────────────────────

  const f = n => String(Math.round(n * 1000) / 1000);

  function boxPath(x, y, w, h, corner, r) {
    r = Math.min(r || 0, w / 2, h / 2);
    const right = x + w, below = y + h;
    if (!corner || corner === 'square' || r <= 0) return `M${f(x)} ${f(y)}H${f(right)}V${f(below)}H${f(x)}Z`;
    if (corner === 'round' || corner === 'scoop') {
      const k = r * KAPPA;
      const curve = (...n) => 'C' + n.map(f).join(' ');
      if (corner === 'round') {
        return `M${f(x + r)} ${f(y)}H${f(right - r)}` + curve(right - r + k, y, right, y + r - k, right, y + r)
          + `V${f(below - r)}` + curve(right, below - r + k, right - r + k, below, right - r, below)
          + `H${f(x + r)}` + curve(x + r - k, below, x, below - r + k, x, below - r)
          + `V${f(y + r)}` + curve(x, y + r - k, x + r - k, y, x + r, y) + 'Z';
      }
      return `M${f(x + r)} ${f(y)}H${f(right - r)}` + curve(right - r, y + k, right - k, y + r, right, y + r)
        + `V${f(below - r)}` + curve(right - k, below - r, right - r, below - k, right - r, below)
        + `H${f(x + r)}` + curve(x + r, below - k, x + k, below - r, x, below - r)
        + `V${f(y + r)}` + curve(x + k, y + r, x + r, y + k, x + r, y) + 'Z';
    }
    const half = r / 2;
    const walk = corner === 'cut' ? [[r, 0], [0, r]] : corner === 'notch' ? [[r, 0], [r, r], [0, r]]
      : [[r, 0], [r, half], [half, half], [half, r], [0, r]];
    const back = walk.slice().reverse();
    const points = [...walk.map(([a, b]) => [x + a, y + b]), ...back.map(([a, b]) => [x + a, below - b]),
      ...walk.map(([a, b]) => [right - a, below - b]), ...back.map(([a, b]) => [right - a, y + b])];
    return 'M' + points.map(p => p.map(f).join(' ')).join('L') + 'Z';
  }

  function oval(x, y, w, h) {
    const rx = w / 2, ry = h / 2, cx = x + rx, cy = y + ry, kx = rx * KAPPA, ky = ry * KAPPA;
    const c = (...n) => 'C' + n.map(f).join(' ');
    return `M${f(cx + rx)} ${f(cy)}` + c(cx + rx, cy + ky, cx + kx, cy + ry, cx, cy + ry)
      + c(cx - kx, cy + ry, cx - rx, cy + ky, cx - rx, cy) + c(cx - rx, cy - ky, cx - kx, cy - ry, cx, cy - ry)
      + c(cx + kx, cy - ry, cx + rx, cy - ky, cx + rx, cy) + 'Z';
  }

  /* A library path has M, L, C and Z only, so scaling is every other number. */
  function scaledPath(d, sx, sy) {
    let odd = false;
    return d.replace(/-?\d*\.?\d+(?:e-?\d+)?/gi, n => {
      odd = !odd;
      return f(Number(n) * (odd ? sx : sy));
    });
  }

  function dashes(kind, sw) {
    return {dash: [4 * sw, 3 * sw], long: [9 * sw, 4 * sw], dot: [0.01, 2.2 * sw]}[kind];
  }

  function gradientLine(w, h, angle) {
    const a = angle * Math.PI / 180, half = (Math.abs(w * Math.cos(a)) + Math.abs(h * Math.sin(a))) / 2;
    return [w / 2 - Math.cos(a) * half, h / 2 - Math.sin(a) * half, w / 2 + Math.cos(a) * half,
      h / 2 + Math.sin(a) * half];
  }

  function lineEnds(item) {
    const sw = item.sw, w = item.w, y = item.h / 2, size = Math.max(3 * sw, 5), shapes = [];
    let start = 0, stop = w;
    [['a', 0, 1], ['b', w, -1]].forEach(([end, at, way]) => {
      const kind = item[end] || 'none';
      let inside = 0;
      if (kind === 'arrow') {
        const x = at + way * size * 1.3;
        shapes.push(`M${f(at)} ${f(y)}L${f(x)} ${f(y - size * 0.6)}L${f(x)} ${f(y + size * 0.6)}Z`);
        inside = size * 1.1;
      } else if (kind === 'diamond') {
        const half = size * 0.6;
        shapes.push(`M${f(at)} ${f(y)}L${f(at + way * half)} ${f(y - half)}L${f(at + way * 2 * half)} ${f(y)}`
          + `L${f(at + way * half)} ${f(y + half)}Z`);
        inside = half;
      } else if (kind === 'dot') {
        const half = size * 0.5;
        shapes.push(oval(Math.min(at, at + way * 2 * half), y - half, 2 * half, 2 * half));
        inside = half;
      } else if (kind === 'bar') {
        const thick = Math.max(sw, 0.8);
        shapes.push(boxPath(Math.min(at, at + way * thick), y - size * 0.6, thick, size * 1.2));
      } else return;
      if (end === 'a') start = inside;
      else stop = w - inside;
    });
    return [start, Math.max(start, stop), shapes];
  }

  function motifPlaces(item, cornerBox, edgeBox) {
    const m = item.motif, w = item.w, h = item.h, inset = m.in, size = m.size, out = [];
    if (edgeBox) {
      const [ew, eh] = edgeBox, tall = m.es || size, kept = cornerBox ? size : 0;
      ['top', 'bottom', 'left', 'right'].forEach(side => {
        const long = (side === 'top' || side === 'bottom' ? w : h) - 2 * inset - 2 * kept;
        if (long <= 1) return;
        const n = Math.min(400, Math.max(1, Math.floor(long / (tall * ew / eh) + 0.5)));
        const step = long / n, sx = step / ew, sy = tall / eh;
        for (let i = 0; i < n; i++) {
          const along = inset + kept + i * step;
          out.push({art: 'edge', at: side === 'top' ? [sx, 0, 0, sy, along, inset]
            : side === 'bottom' ? [sx, 0, 0, -sy, along, h - inset]
              : side === 'left' ? [0, sx, sy, 0, inset, along] : [0, sx, -sy, 0, w - inset, along]});
        }
      });
    }
    if (cornerBox) {
      const s = size / Math.max(...cornerBox);
      [[1, 1], [-1, 1], [1, -1], [-1, -1]].forEach(([fx, fy]) => {
        out.push({art: 'corner', at: [s * fx, 0, 0, s * fy, fx > 0 ? inset : w - inset, fy > 0 ? inset : h - inset]});
      });
    }
    return out;
  }

  function tiles(item, vb) {
    let size = item.size;
    for (;;) {
      const tw = size, th = size * vb[1] / vb[0];
      const cols = Math.ceil(item.w / tw - 1e-9), rows = Math.ceil(item.h / th - 1e-9);
      if (cols * rows <= 6000) return [tw, th, cols, rows];
      size *= 1.2;
    }
  }

  function filterMatrix(flt, colourOf) {
    let m = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0];
    const then = n => {
      const out = [];
      for (let row = 0; row < 3; row++) {
        for (let col = 0; col < 4; col++) {
          let sum = col === 3 ? n[row * 4 + 3] : 0;
          for (let k = 0; k < 3; k++) sum += n[row * 4 + k] * m[k * 4 + col];
          out.push(sum);
        }
      }
      m = out;
    };
    const grey = [0.299, 0.587, 0.114];
    if (flt.colour) {
      const s = 1 + flt.colour / 100;
      then([0, 1, 2].flatMap(i => [...grey.map((g, j) => g * (1 - s) + (i === j ? s : 0)), 0]));
    }
    if (flt.warmth) {
      const k = flt.warmth / 100 * 0.18;
      then([1 + k, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1 - k, 0]);
    }
    if (flt.contrast) {
      const k = 1 + flt.contrast / 100, b = 0.5 - 0.5 * k;
      then([k, 0, 0, b, 0, k, 0, b, 0, 0, k, b]);
    }
    if (flt.light) {
      const k = flt.light / 100 * 0.6;
      then([1, 0, 0, k, 0, 1, 0, k, 0, 0, 1, k]);
    }
    if (flt.tint) {
      const by = (flt.by === undefined ? 100 : flt.by) / 100, tint = colourOf(flt.tint);
      const rgb = [1, 3, 5].map(i => parseInt(tint.slice(i, i + 2), 16) / 255);
      then([0, 1, 2].flatMap(i => [...grey.map((g, j) => g * (1 - rgb[i]) * by + (i === j ? 1 - by : 0)), rgb[i] * by]));
    }
    return m.map(v => Math.round(v * 1e6) / 1e6);
  }

  function qrPaths(rows, style) {
    const n = rows.length, plain = [], rings = [];
    const eye = (r, c) => (r < 7 && (c < 7 || c >= n - 7)) || (r >= n - 7 && c < 7);
    rows.forEach((row, r) => {
      let c = 0;
      while (c < n) {
        if (row[c] !== '1' || (style !== 'square' && eye(r, c))) { c++; continue; }
        const start = c;
        if (style === 'square') {
          while (c < n && row[c] === '1') c++;
          plain.push(boxPath(start, r, c - start, r < n - 1 ? 1.02 : 1));
          continue;
        }
        plain.push(style === 'dots' ? oval(c + 0.05, r + 0.05, 0.9, 0.9) : boxPath(c, r, 1, 1, 'round', 0.35));
        c++;
      }
    });
    if (style !== 'square') {
      [[0, 0], [0, n - 7], [n - 7, 0]].forEach(([r, c]) => {
        rings.push(boxPath(c, r, 7, 7, 'round', 2) + boxPath(c + 1, r + 1, 5, 5, 'round', 1.2));
        plain.push(boxPath(c + 2, r + 2, 3, 3, 'round', 0.9));
      });
    }
    return [plain.join(''), rings.join('')];
  }

  function plainText(value) {
    return String(value || '').replace(/\{\{/g, '{ {').replace(/\*\*/g, '* *').replace(/\[/g, '(').replace(/\]/g, ')');
  }

  function signs(item, people) {
    const shown = item.n ? people.slice(item.n - 1, item.n) : people;
    if (!shown.length) return [];
    const {w, h} = item, n = shown.length, out = [];
    const column = Math.min((w - item.gap * (n - 1)) / n, Math.max(150, h * 2.6));
    const nameH = item.size * 1.3, titleH = item.size2 * 1.2 * 2, lineY = Math.max(4, h - nameH - titleH - 3);
    shown.forEach((person, i) => {
      let middle = w * (2 * i + 1) / (2 * n);
      if (n === 1 && item.al !== 'c') middle = item.al === 'l' ? column / 2 : w - column / 2;
      const left = middle - column / 2;
      if (person.image) {
        const ratio = person.ar || 3, wide = Math.min(column * 0.86, (lineY - 1) * ratio), tall = wide / ratio;
        out.push({t: 'picture', x: middle - wide / 2, y: lineY - 1 - tall, w: wide, h: tall, image: person.image});
      }
      if (item.line) {
        out.push({t: 'line', x: left, y: lineY - 1, w: column, h: 2, sw: item.lw, stroke: item.line, cap: 'b',
          a: 'none', b: 'none'});
      }
      const common = {t: 'text', x: left, w: column, al: 'c', lh: 1.2, ls: 0};
      out.push(Object.assign({}, common, {y: lineY + 2, h: nameH, text: plainText(person.name), font: item.font,
        size: item.size, fill: item.c, va: 'm', one: 1}, item.b ? {b: 1} : {}));
      out.push(Object.assign({}, common, {y: lineY + 2 + nameH, h: titleH, text: plainText(person.title),
        font: item.font2, size: item.size2, fill: item.c2, va: 't'}));
    });
    return out;
  }

  // ── Elements ──────────────────────────────────────────────────────────────

  const node = (n, a, c) => ({n, a: a || {}, c: c || []});

  function dom(tree) {
    const el = document.createElementNS(SVG, tree.n);
    Object.keys(tree.a).forEach(k => {
      if (tree.a[k] === null || tree.a[k] === undefined) return;
      if (k === 'style') el.style.cssText = tree.a[k];         // the page's rules allow this, not a style attribute
      else el.setAttribute(k, tree.a[k]);
    });
    if (typeof tree.c === 'string') el.textContent = tree.c;
    else tree.c.forEach(child => el.appendChild(dom(child)));
    return el;
  }

  const escaped = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

  function string(tree) {
    const attributes = Object.keys(tree.a).filter(k => tree.a[k] !== null && tree.a[k] !== undefined)
      .map(k => ` ${k}="${escaped(tree.a[k])}"`).join('');
    const inside = typeof tree.c === 'string' ? escaped(tree.c) : tree.c.map(string).join('');
    return `<${tree.n}${attributes}>${inside}</${tree.n}>`;
  }

  // ── The engine ────────────────────────────────────────────────────────────

  let engines = 0;

  function create(options) {
    const listing = options.fonts, shapes = options.shapes || {}, art = options.art || {};
    const engine = ++engines, table = {}, measured = new Map(), loading = {};
    let ids = 0;

    const register = entry => {
      if (!entry.covers) {
        const spans = entry.has;
        entry.covers = ch => {
          const code = ch.codePointAt(0);
          let low = 0, high = spans.length - 1;
          while (low <= high) {
            const mid = (low + high) >> 1;
            if (code < spans[mid][0]) high = mid - 1;
            else if (code > spans[mid][1]) low = mid + 1;
            else return true;
          }
          return false;
        };
        entry.family = `cs-${entry.key}`;
      }
      return entry;
    };
    listing.fonts.forEach(e => { table[e.key] = register(e); });
    Object.values(listing.fallback).forEach(register);
    const addFonts = entries => (entries || []).forEach(e => { table[e.key] = register(e); });
    addFonts(options.ownFonts);

    const fontOf = (key, theme) => table[key && key[0] === '@' ? theme.f[key.slice(1)] : key] || table[listing.default];
    const colourOf = (value, theme) => (value && value[0] === '@' ? theme.c[Number(value[1]) - 1] || '#000000' : value);

    // Fonts are loaded when a design uses them
    function loadFace(entry, bold) {
      const heavy = bold && entry.bold, family = entry.family + (heavy ? '-b' : '');
      if (!loading[family]) {
        const face = new FontFace(family, `url("${heavy ? entry.bold : entry.url}")`);
        loading[family] = face.load().then(ready => { document.fonts.add(ready); measured.clear(); });
        loading[family].catch(() => { delete loading[family]; });
      }
      return loading[family];
    }

    function loadFonts(doc, values) {
      const wanted = [];
      const want = (key, text, bold) => {
        const face = fontOf(key, doc.theme);
        wanted.push(loadFace(face, bold));
        const kinds = new Set();
        for (const ch of text) if (!face.covers(ch)) kinds.add(script(ch.codePointAt(0)));
        kinds.forEach(kind => wanted.push(loadFace(listing.fallback[kind], bold)));
      };
      doc.items.forEach(item => {
        if (item.t === 'text') {
          const text = item.text + Object.values(values || {}).join('');
          const loud = item.b || item.text.includes('**') || (item.merge && item.merge.b);
          want(item.font, text, false);
          if (loud) want(item.font, text, true);
          if (item.merge && item.merge.font) { want(item.merge.font, text, false); want(item.merge.font, text, true); }
        } else if (item.t === 'signs') {
          want(item.font, '', true); want(item.font, '', false); want(item.font2, '', false);
        }
      });
      return Promise.allSettled(wanted);
    }

    // The width of a piece of text at size 1
    let ruler = null;
    function browserWidth(text, family, features) {
      if (!ruler) {
        const svg = document.createElementNS(SVG, 'svg');
        svg.setAttribute('aria-hidden', 'true');
        svg.style.cssText = 'position:absolute;left:-99999px;top:0;width:10px;height:10px;visibility:hidden';
        ruler = document.createElementNS(SVG, 'text');
        ruler.style.cssText = 'white-space:pre;font-size:1000px;text-rendering:geometricPrecision';
        svg.appendChild(ruler);
        document.body.appendChild(svg);
      }
      ruler.style.fontFamily = family;
      ruler.style.fontFeatureSettings = features;
      ruler.textContent = text;
      return ruler.getComputedTextLength() / 1000;
    }
    const measure = options.measure || browserWidth;

    function widthOf(text, family, whole) {
      if (!text) return 0;
      const key = `${family}|${whole ? 1 : 0}|${text}`;
      let width = measured.get(key);
      if (width === undefined) {
        width = measure(text, family, whole ? FULL : LATIN);
        if (measured.size > 20000) measured.clear();
        measured.set(key, width);
      }
      return width;
    }

    function runs(text, face) {
      const out = [];
      let written = '';                         // the script of the letters in the last run: a run holds one
      for (const ch of text) {
        const last = out[out.length - 1];
        let kind = last ? last[0] : '';
        const holds = k => (k === 'f' ? face : listing.fallback[k]).covers(ch);
        if (!(kind && sticky(ch) && holds(kind))) {
          if (face.covers(ch)) kind = 'f';
          else {
            const code = ch.codePointAt(0);
            kind = script(code);
            if (!listing.fallback[kind].covers(ch)) {
              if (!listing.fallback.n.covers(ch)) {
                if ((code === 0x200C || code === 0x200D) && last) last[1] += ch;
                continue;
              }
              kind = 'n';
            }
          }
        }
        const now = sticky(ch) ? '' : script(ch.codePointAt(0));
        if (last && last[0] === kind && !(now && written && now !== written)) {
          last[1] += ch;
          written = written || now;
        } else {
          out.push([kind, ch]);
          written = now;
        }
      }
      return out;
    }

    function styleOf(item, level, theme) {
      const merge = item.merge || {};
      return {
        font: fontOf(level && merge.font ? merge.font : item.font, theme),
        bold: Boolean(item.b) || level === 2 || (level === 1 && Boolean(merge.b)),
        colour: level ? merge.c : null
      };
    }

    function partOf(level, kind, text, style, x, spacing) {
      const font = kind === 'f' ? style.font : listing.fallback[kind], whole = indic(text);
      const family = font.family + (style.bold && font.bold ? '-b' : '');
      const w = widthOf(text, family, whole) + (whole ? 0 : spacing * count(text));
      return {level, kind, text, family, x, w, spaced: !whole};
    }

    function partsOf(pieces, styles, spacing) {
      const out = [];
      let x = 0;
      pieces.forEach(([text, level]) => runs(text, styles[level].font).forEach(([kind, run]) => {
        const part = partOf(level, kind, run, styles[level], x, spacing);
        out.push(part);
        x += part.w;
      }));
      if (out.length && out[out.length - 1].spaced) x -= spacing;
      return [out, Math.max(0, x)];
    }

    /* A text, laid out: {size, scale, over, lines, glyphs, top, height, left, width, styles} */
    function text(item, values, theme) {
      const block = {size: 1, scale: 1, over: false, lines: [], glyphs: [], top: 0, height: 0, left: 0, width: 0,
        styles: [0, 1, 2].map(level => styleOf(item, level, theme))};
      const pieces = cased(merged(item.text, values), item.case);
      const spacing = item.ls / 1000, width = item.w, height = item.h, full = item.size, lead = item.lh;
      if (item.curve) return curved(item, block, pieces, spacing);
      const paragraphs = wordsOf(pieces);
      if (!paragraphs.some(p => p.length)) return block;
      const whole = paragraphs.map(p => partsOf(joined(p), block.styles, spacing));

      const wrapped = size => {
        const lines = [];
        paragraphs.forEach((words, i) => {
          if (!words.length || whole[i][1] * size <= width + 0.01) { lines.push(whole[i]); return; }
          let line = [], laid = null;
          words.forEach(word => {
            const trial = partsOf(joined([...line, word]), block.styles, spacing);
            if (line.length && trial[1] * size > width + 0.01) {
              lines.push(laid);
              line = [word];
              laid = partsOf(joined(line), block.styles, spacing);
            } else {
              line.push(word);
              laid = trial;
            }
          });
          lines.push(laid);
        });
        return lines;
      };
      const fits = (lines, size) => ((lines.length - 1) * lead + Math.min(lead, 1)) * size <= height + 0.5
        && lines.every(line => line[1] * size <= width + 0.01);
      const largest = lay => {
        let size, lines;
        for (let k = 0; k < STEPS; k++) {
          size = full * Math.pow(SHRINK, k);
          lines = lay(size);
          if (fits(lines, size)) return [size, lines, false];
        }
        return [size, lines, true];
      };
      let best;
      if (item.one) {
        best = largest(() => whole);
        if (best[2] || best[0] < ONE_LINE * full) {
          const second = largest(wrapped);
          if ((best[2] && !second[2]) || (best[2] === second[2] && second[0] > best[0])) best = second;
        }
      } else best = largest(wrapped);
      const [size, lines, over] = best, face = block.styles[0].font, step = size * lead, total = lines.length * step;
      Object.assign(block, {size, over, scale: size / full, height: total,
        top: {t: 0, m: (height - total) / 2, b: height - total}[item.va]});
      block.lines = lines.map(([parts, w1], n) => {
        const w = w1 * size;
        return {x: {l: 0, c: (width - w) / 2, r: width - w}[item.al],
          y: block.top + n * step + step / 2 + (face.asc - face.desc) / 2 * size, w, parts};
      });
      block.left = Math.min(...block.lines.map(line => line.x));
      block.width = Math.max(...block.lines.map(line => line.w));
      return block;
    }

    function curved(item, block, pieces, spacing) {
      const units = [];
      pieces.forEach(([piece, level]) => {
        let word = '';
        for (const ch of piece.replace(/\n/g, ' ')) {
          if (indic(ch) || (word && ch !== ' ' && sticky(ch))) { word += ch; continue; }
          if (word) { units.push([level, word]); word = ''; }
          units.push([level, ch]);
        }
        if (word) units.push([level, word]);
      });
      const parts = units.flatMap(([level, unit]) => runs(unit, block.styles[level].font)
        .map(([kind, run]) => partOf(level, kind, run, block.styles[level], 0, spacing)));
      if (!parts.length) return block;
      const long = parts.reduce((sum, p) => sum + p.w, 0) - (parts[parts.length - 1].spaced ? spacing : 0);
      const face = block.styles[0].font, bend = item.curve / 100, half = Math.PI * Math.abs(bend);
      const radius = Math.max(long, 0.001) / (2 * half), rise = radius * (1 - Math.cos(half));
      const outer = radius + (bend > 0 ? face.asc : face.desc);
      const wide = 2 * outer * Math.sin(Math.min(half, Math.PI / 2)), tall = rise + face.asc + face.desc;
      let size;
      for (let k = 0; k < STEPS; k++) {
        size = item.size * Math.pow(SHRINK, k);
        block.over = !(wide * size <= item.w + 0.5 && tall * size <= item.h + 0.5);
        if (!block.over) break;
      }
      const height = tall * size, width = Math.min(wide, Math.max(wide, long)) * size;
      const top = {t: 0, m: (item.h - height) / 2, b: item.h - height}[item.va];
      const middle = {l: wide * size / 2, c: item.w / 2, r: item.w - wide * size / 2}[item.al];
      const base = top + (bend > 0 ? face.asc * size : height - face.desc * size), r = radius * size;
      Object.assign(block, {size, scale: size / item.size, height, width, top, left: middle - width / 2,
        hub: {y: bend > 0 ? base + r : base - r, r}});                      // the circle the letters stand on
      let at = 0;
      parts.forEach(part => {
        const own = part.w - (part.spaced ? spacing : 0), angle = (at + own / 2 - long / 2) / radius;
        block.glyphs.push({x: middle + r * Math.sin(angle),
          y: bend > 0 ? base + r - r * Math.cos(angle) : base - r + r * Math.cos(angle),
          r: (bend > 0 ? angle : -angle) * 180 / Math.PI, w: own * size, part});
        at += part.w;
      });
      return block;
    }

    // ── Drawing ─────────────────────────────────────────────────────────────

    const newId = () => `cs${engine}-${++ids}`;

    /* [attribute value, definitions] of a paint over a box; `turned` undoes a letter's own direction */
    function ink(paint, theme, box, turned) {
      if (!paint) return ['none', []];
      if (typeof paint === 'string') return [colourOf(paint, theme), []];
      const [x, y, w, h] = box, id = newId();
      const stops = paint.s.map(([at, colour]) => node('stop', {offset: at, 'stop-color': colourOf(colour, theme)}));
      const common = {id, gradientUnits: 'userSpaceOnUse', gradientTransform: turned || null};
      if (paint.g === 'radial') {
        return [`url(#${id})`, [node('radialGradient', Object.assign(common, {cx: f(x + w / 2), cy: f(y + h / 2),
          r: f(Math.hypot(w, h) / 2 || 1)}), stops)]];
      }
      const [x0, y0, x1, y1] = gradientLine(w, h, paint.a);
      return [`url(#${id})`, [node('linearGradient', Object.assign(common, {x1: f(x + x0), y1: f(y + y0), x2: f(x + x1),
        y2: f(y + y1)}), stops)]];
    }

    function filled(d, paint, theme, box, evenodd) {
      if (!paint) return [];
      const [value, defs] = ink(paint, theme, box);
      return [...defs, node('path', {d, fill: value, 'fill-rule': evenodd ? 'evenodd' : null})];
    }

    function stroked(d, paint, sw, theme, box, dash, cap, join) {
      if (!paint || !(sw > 0)) return [];
      const [value, defs] = ink(paint, theme, box), lengths = dashes(dash, sw);
      return [...defs, node('path', {d, fill: 'none', stroke: value, 'stroke-width': f(sw),
        'stroke-dasharray': lengths ? lengths.map(f).join(' ') : null,
        'stroke-linecap': {b: null, r: 'round', s: 'square'}[dash === 'dot' ? 'r' : cap || 'b'],
        'stroke-linejoin': join === 'r' ? 'round' : null, 'stroke-miterlimit': 4})];
    }

    function outlineOf(key, w, h, rad, doc) {
      if (key === 'ellipse') return [oval(0, 0, w, h), false];
      const named = key === 'rect' || key === 'round' || !key ? null
        : ((doc.lib && doc.lib.shapes && doc.lib.shapes[key]) || shapes[key]);
      if (named) return [scaledPath(named.d, w / 100, h / 100), Boolean(named.e)];
      return [boxPath(0, 0, w, h, 'round', rad), false];
    }

    /* An event picture's drawing may still be on its way: `missing` is told, and nothing is drawn for now */
    const pieceOf = (key, doc) => {
      const piece = (doc.lib && doc.lib.art && doc.lib.art[key]) || art[key];
      if (piece && !piece.p && options.missing) options.missing(key);
      return piece && piece.p ? piece : null;
    };

    function work(piece, colours, theme) {
      const slots = piece.c.map((c, i) => colourOf((colours && colours[i]) || c, theme));
      const tint = v => (typeof v === 'number' ? slots[v] : v);
      return piece.p.map(([d, fill, stroke, sw, more]) => {
        const m = more || {}, line = tint(stroke) && sw;
        return node('path', {d, fill: tint(fill) || 'none', 'fill-rule': m.e ? 'evenodd' : null,
          stroke: line ? tint(stroke) : null, 'stroke-width': line ? sw : null,
          'stroke-linecap': line && m.cap === 'r' ? 'round' : null, 'stroke-linejoin': line ? 'round' : null,
          opacity: m.o < 1 ? m.o : null});
      });
    }

    function clipped(d, evenodd, children) {
      const id = newId();
      return [node('clipPath', {id}, [node('path', {d, 'clip-rule': evenodd ? 'evenodd' : null})]),
        node('g', {'clip-path': `url(#${id})`}, children)];
    }

    const faded = (alpha, children) => (alpha >= 1 ? children : [node('g', {opacity: alpha}, children)]);
    const picture = (href, x, y, w, h, more) => node('image', Object.assign({href, x: f(x), y: f(y), width: f(w),
      height: f(h), preserveAspectRatio: 'none'}, more));

    const kinds = {
      shape(item, doc) {
        const box = [0, 0, item.w, item.h], [d, e] = outlineOf(item.shape, item.w, item.h, item.rad || 0, doc);
        return [...filled(d, item.fill, doc.theme, box, e), ...stroked(d, item.stroke, item.sw, doc.theme, box, item.dash)];
      },

      path(item, doc) {
        const box = [0, 0, item.w, item.h], d = scaledPath(item.d, item.w / item.vb[0], item.h / item.vb[1]);
        return [...filled(d, item.fill, doc.theme, box, item.e),
          ...stroked(d, item.stroke, item.sw, doc.theme, box, item.dash, 'r', 'r')];
      },

      line(item, doc) {
        const [start, stop, ends] = lineEnds(item), box = [0, 0, item.w, item.h], y = f(item.h / 2);
        return [...(stop > start ? stroked(`M${f(start)} ${y}L${f(stop)} ${y}`, item.stroke, item.sw, doc.theme, box,
          item.dash, item.cap) : []), ...ends.flatMap(d => filled(d, item.stroke, doc.theme, box))];
      },

      frame(item, doc) {
        const {w, h} = item, out = [];
        item.lines.forEach(line => {
          const off = line.in + line.sw / 2;
          if (w - 2 * off > 0 && h - 2 * off > 0) {
            out.push(...stroked(boxPath(off, off, w - 2 * off, h - 2 * off, line.k, line.r), line.c, line.sw, doc.theme,
              [0, 0, w, h], line.dash));
          }
        });
        if (item.motif) {
          const found = {corner: pieceOf(item.motif.corner, doc), edge: pieceOf(item.motif.edge, doc)}, drawn = {};
          motifPlaces(item, found.corner && found.corner.vb, found.edge && found.edge.vb).forEach(spot => {
            if (!drawn[spot.art]) {
              drawn[spot.art] = newId();
              out.push(node('defs', {}, [node('g', {id: drawn[spot.art]}, work(found[spot.art], item.motif.c, doc.theme))]));
            }
            out.push(node('use', {href: `#${drawn[spot.art]}`, transform: `matrix(${spot.at.map(n =>
              Math.round(n * 1e5) / 1e5).join(' ')})`}));
          });
        }
        return out;
      },

      art(item, doc) {
        const piece = pieceOf(item.art, doc);
        if (!piece) return [];
        return [node('g', {transform: `scale(${item.w / piece.vb[0]} ${item.h / piece.vb[1]})`},
          work(piece, item.c, doc.theme))];
      },

      pattern(item, doc) {
        const piece = pieceOf(item.art, doc);
        if (!piece) return [];
        const [tw, th] = tiles(item, piece.vb), id = newId();
        return [node('pattern', {id, patternUnits: 'userSpaceOnUse', width: tw, height: th},
          [node('g', {transform: `scale(${tw / piece.vb[0]} ${th / piece.vb[1]})`}, work(piece, item.c, doc.theme))]),
        node('path', {d: boxPath(0, 0, item.w, item.h, 'round', item.rad || 0), fill: `url(#${id})`})];
      },

      image(item, doc) {
        const {w, h} = item, out = [], more = {};
        const logo = LOGOS.includes(item.src) ? (options.logos || {})[item.src] : null;
        const href = logo ? logo.url : LOGOS.includes(item.src) ? '' : options.assetUrl(item.src.slice(6));
        if (!href) return [];
        if (item.flt) {
          const m = filterMatrix(item.flt, c => colourOf(c, doc.theme)), id = newId();
          const rows = [0, 1, 2].map(i => `${m[i * 4]} ${m[i * 4 + 1]} ${m[i * 4 + 2]} 0 ${m[i * 4 + 3]}`);
          out.push(node('filter', {id, x: 0, y: 0, width: 1, height: 1, 'color-interpolation-filters': 'sRGB'},
            [node('feColorMatrix', {type: 'matrix', values: `${rows.join(' ')} 0 0 0 1 0`})]));
          more.filter = `url(#${id})`;
        }
        const [d, e] = outlineOf(item.mask, w, h, item.rad || 0, doc);
        if (logo) {
          const [iw, ih] = w / h <= logo.ar ? [w, w / logo.ar] : [h * logo.ar, h];
          out.push(picture(href, (w - iw) / 2, (h - ih) / 2, iw, ih, more));
        } else {
          const [cx, cy, cw, ch] = item.crop || [0, 0, 1, 1], iw = w / cw, ih = h / ch;
          out.push(...clipped(d, e, [picture(href, -cx * iw, -cy * ih, iw, ih, more)]));
        }
        if (item.sw) out.push(...stroked(d, item.stroke, item.sw, doc.theme, [0, 0, w, h], item.dash));
        return out;
      },

      qr(item, doc, context) {
        const rows = context.qr || [], side = Math.min(item.w, item.h), out = [];
        if (!rows.length) return out;
        const left = (item.w - side) / 2, top = (item.h - side) / 2, unit = side / (rows.length + 2 * item.pad);
        if (item.bg) out.push(...filled(boxPath(left, top, side, side, 'round', item.rad), item.bg, doc.theme));
        const [plain, rings] = qrPaths(rows, item.style), fill = colourOf(item.fg, doc.theme);
        out.push(node('g', {fill, transform: `translate(${f(left + item.pad * unit)} ${f(top + item.pad * unit)}) scale(${
          unit})`}, [node('path', {d: plain}), ...(rings ? [node('path', {d: rings, 'fill-rule': 'evenodd'})] : [])]));
        return out;
      },

      signs(item, doc, context) {
        return signs(item, context.people || []).map(part => node('g', {transform: `translate(${f(part.x)} ${f(part.y)})`},
          part.t === 'picture' ? [picture(part.image, 0, 0, part.w, part.h)]
            : part.t === 'line' ? kinds.line(part, doc) : kinds.text(part, doc, {values: {}})));
      },

      text(item, doc, context) {
        const block = text(item, context.values || {}, doc.theme), out = [];
        if (!block.lines.length && !block.glyphs.length) return out;
        const box = [block.left, block.top, block.width, block.height];
        if (item.box) {
          const p = item.box, x = block.left - p.px, y = block.top - p.py, w = block.width + 2 * p.px;
          const h = block.height + 2 * p.py;
          out.push(...filled(boxPath(x, y, w, h, 'round', p.r), p.c, doc.theme, [x, y, w, h]));
        }
        const s = item.shadow, edge = item.outline;
        if (s) {
          for (let n = s.n || 1; n > 0; n--) {
            out.push(node('g', {transform: `translate(${f(s.x * n)} ${f(s.y * n)})`, opacity: s.o / n < 1 ? s.o / n : null},
              letters(item, block, s.c, box, doc.theme, 0, true)));
          }
        }
        if (edge && !edge.hollow) out.push(...letters(item, block, edge.c, box, doc.theme, edge.w * 2, true));
        out.push(...(edge && edge.hollow ? letters(item, block, edge.c, box, doc.theme, edge.w, true)
          : letters(item, block, item.fill, box, doc.theme, 0, false)));
        return out;
      }
    };

    function letters(item, block, paint, box, theme, line, plain) {
      const size = block.size, spacing = item.ls / 1000 * size, out = [];
      const [straight, defs] = ink(paint, theme, box);
      const piece = (part, x, y, turn, back, spaced) => {
        const own = plain ? null : block.styles[part.level].colour, slant = item.i;
        const moves = turn || slant || back ? `translate(${f(x)} ${f(y)})` + (turn ? ` rotate(${f(turn)})` : '')
          + (slant ? ' skewX(-12)' : '') : null;
        let value = own ? colourOf(own, theme) : straight;
        if (!own && moves && typeof paint === 'object') {
          const undo = (slant ? 'skewX(12) ' : '') + (turn ? `rotate(${f(-turn)}) ` : '') + `translate(${f(-x)} ${f(-y)})`;
          const turned = ink(paint, theme, box, undo);
          value = turned[0];
          out.push(...turned[1]);
        }
        const look = `white-space:pre;font-family:${part.family};font-feature-settings:${part.spaced ? LATIN : FULL};`
          + 'font-kerning:normal;font-synthesis:none;text-rendering:geometricPrecision'
          + (spaced && part.spaced ? `;letter-spacing:${f(spaced)}px` : '');
        out.push(node('text', Object.assign({x: moves ? f(-back) : f(x), y: moves ? 0 : f(y), transform: moves,
          'font-size': f(size), style: look}, line ? {fill: 'none', stroke: value, 'stroke-width': f(line),
          'stroke-linejoin': 'round'} : {fill: value}), part.text));
      };
      block.lines.forEach(row => {
        row.parts.forEach(part => piece(part, row.x + part.x * size, row.y, 0, 0, spacing));
        if (item.u && !line) {
          out.push(node('path', {d: boxPath(row.x, row.y + 0.1 * size, row.w, 0.055 * size), fill: straight}));
        }
      });
      block.glyphs.forEach(g => piece(g.part, g.x, g.y, g.r, g.w / 2, 0));
      return [...defs, ...out];
    }

    function transform(item) {
      const {w, h} = item;
      let out = `translate(${f(item.x)} ${f(item.y)})`;
      if (item.r || item.fx || item.fy) {
        out += ` translate(${f(w / 2)} ${f(h / 2)})` + (item.r ? ` rotate(${f(item.r)})` : '')
          + (item.fx || item.fy ? ` scale(${item.fx ? -1 : 1} ${item.fy ? -1 : 1})` : '')
          + ` translate(${f(-w / 2)} ${f(-h / 2)})`;
      }
      return out;
    }

    /* One item as a <g data-id>; context: {values, people, qr} */
    function draw(item, doc, context) {
      return node('g', {transform: transform(item), 'data-id': item.id},
        faded(item.o === undefined ? 1 : item.o, kinds[item.t](item, doc, context || {})));
    }

    function background(doc) {
      const [w, h] = PAGES[doc.page];
      return node('g', {'data-page': 1}, filled(boxPath(0, 0, w, h), doc.bg, doc.theme, [0, 0, w, h]));
    }

    function page(doc, context) {
      return [background(doc), ...doc.items.filter(i => !i.hide).map(item => draw(item, doc, context))];
    }

    return {draw, background, page, text, transform, loadFonts, loadFace, addFonts, fontOf, colourOf, runs, table, listing};
  }

  const api = {create, dom, string, node, merged, fieldsIn, signs, lineEnds, motifPlaces, tiles, filterMatrix, qrPaths,
    gradientLine, boxPath, oval, scaledPath, PAGES, MERGE, LOGOS, SVG};
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.CertDraw = api;
}(typeof self !== 'undefined' ? self : this));
