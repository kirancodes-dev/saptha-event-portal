/*
 * The certificate designer (UPG-532, rebuilt in UPG-543..556), on Fabric.js
 * 5.3.0 (static/vendor/fabric).
 *
 * The organiser lays out the certificate on an A4 page, from a template or a
 * blank page: text in English, Kannada or Hindi, logos and pictures, shapes,
 * borders, gradients and edge shading, and placeholders (Name, Team, USN,
 * College, Event, Date) that are filled in for each person. Logos can be
 * cleaned up in place: an eraser and a restore brush (size and softness), one
 * click to remove a plain background, a tap to remove one colour, and the
 * logo's own colours picked out to use on the rest of the design.
 *
 * Save sends the page as one A4 JPEG without the placeholders and the QR code,
 * where each placeholder and the QR code sit, and the editable layout so the
 * design opens again as it was left (the last 10 saves are kept). From there,
 * certificates are issued in bulk the usual way (services_certificate_design,
 * services_certificates, certificate_pdf).
 */
(function () {
  'use strict';
  var root = document.getElementById('cdz');
  if (!root || !window.fabric) return;

  var EVENT_ID = root.dataset.event;
  var BASE = '/certificates/events/' + encodeURIComponent(EVENT_ID);
  var PEOPLE = JSON.parse(document.getElementById('cdz-people').textContent || '[]');
  var SAMPLES = JSON.parse(document.getElementById('cdz-samples').textContent || '{}');
  var LABELS = JSON.parse(document.getElementById('cdz-labels').textContent || '{}');
  var A4 = { landscape: [1123, 794], portrait: [794, 1123] };
  var PAGE_POINTS = { landscape: 842, portrait: 595 };       // A4 width in points, as certificate_pdf
  var EXPORT_LONG_SIDE = 3508;          // A4 at 300 dpi
  var PLACEHOLDER_FONT = 'Noto Sans';   // what certificate_pdf prints the names in
  var MAX_WORK = 2000;                  // longest side of a picture being cleaned up
  var PRINT_MARGIN_PT = 17;             // 6 mm, as services_certificate_design.PRINT_MARGIN
  var QR_SIZE_PT = 62, QR_MARGIN_PT = 24;
  var EXTRA = ['seField', 'seName', 'seRole', 'seKind', 'seQr', 'seQrSide', 'seOriginal', 'selectable', 'evented',
    'lockMovementX', 'lockMovementY', 'lockScalingX', 'lockScalingY', 'lockRotation', 'hasControls', 'visible'];
  var NAVY = '#1f3a6e', GOLD = '#c9a227', INK = '#1f2a44';
  var STORE = 'se-cdz-' + EVENT_ID;

  // Bigger handles, easy to grab with a finger on an iPad (UPG-554)
  fabric.Object.prototype.set({ transparentCorners: false, cornerColor: '#2563eb', cornerStrokeColor: '#ffffff',
    borderColor: '#2563eb', cornerSize: 11, touchCornerSize: 30, padding: 2, borderScaleFactor: 1.5 });

  var orientation = 'landscape';
  var stage = root.querySelector('[data-stage]');
  var canvas = new fabric.Canvas('cdz-canvas', { preserveObjectStacking: true, backgroundColor: '#ffffff',
    allowTouchScrolling: false, stopContextMenu: true, fireRightClick: false });
  var status = root.querySelector('[data-status]');
  var history = [], future = [], restoring = false;
  var cropFrame = null, cropTarget = null;
  var previewIndex = -1, originals = null;
  var zoomLevel = null;                 // null: fit the page to the screen
  var snapOn = true, guidesOn = false, guides = [], bare = false;
  var brand = [];                       // the design's own colours (UPG-545)
  var clipboard = null;
  var changed = false, loaded = false;

  function $(sel, scope) { return (scope || root).querySelector(sel); }
  function $$(sel, scope) { return Array.prototype.slice.call((scope || root).querySelectorAll(sel)); }
  function say(text) { if (status) status.textContent = text; }
  function size() { return A4[orientation]; }
  function active() { return canvas.getActiveObject(); }
  function clamp(v, lo, hi) { return Math.min(Math.max(v, lo), hi); }
  function store(key, value) { try { if (value === null) window.localStorage.removeItem(key); else window.localStorage.setItem(key, value); return true; } catch (e) { return false; } }
  function stored(key) { try { return window.localStorage.getItem(key); } catch (e) { return null; } }
  function ptToPx(pt) { return pt / PAGE_POINTS[orientation] * size()[0]; }
  function each(fn) {            // every object, inside groups too
    (function walk(list) { list.forEach(function (o) { fn(o); if (o.type === 'group') walk(o.getObjects()); }); })(canvas.getObjects());
  }

  // ── Colours ───────────────────────────────────────────────────────────
  function toHex(color) {
    if (color && typeof color === 'object' && color.colorStops) color = color.colorStops[0] && color.colorStops[0].color;
    if (!color || typeof color !== 'string') return '#000000';
    if (/^#[0-9a-f]{6}$/i.test(color)) return color.toLowerCase();
    if (/^#[0-9a-f]{3}$/i.test(color)) return '#' + color.slice(1).split('').map(function (c) { return c + c; }).join('').toLowerCase();
    var m = color.match(/\d+(\.\d+)?/g);
    if (!m || m.length < 3) return '#000000';
    return '#' + m.slice(0, 3).map(function (n) { return ('0' + Math.round(+n).toString(16)).slice(-2); }).join('');
  }
  function rgb(hex) { var h = toHex(hex); return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]; }
  function hexOf(r, g, b) { return '#' + [r, g, b].map(function (n) { return ('0' + Math.round(clamp(n, 0, 255)).toString(16)).slice(-2); }).join(''); }
  function rgba(hex, a) { var c = rgb(hex); return 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + a + ')'; }
  function light(hex) { var c = rgb(hex); return (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255; }
  function dist(a, b) { var x = rgb(a), y = rgb(b); return Math.sqrt(Math.pow(x[0] - y[0], 2) + Math.pow(x[1] - y[1], 2) + Math.pow(x[2] - y[2], 2)); }
  function satur(hex) { var c = rgb(hex); var mx = Math.max.apply(null, c), mn = Math.min.apply(null, c); return mx ? (mx - mn) / mx : 0; }

  // ── Fonts: Noto Sans (as printed), Kannada and Devanagari (UPG-550) ───
  // The fonts certificate_pdf prints with, loaded on this page only (the site's
  // own CSS declares just its three UI families: test_assets_and_fonts).
  var FONT_FILES = { 'Noto Sans': 'NotoSans', 'Noto Sans Kannada': 'NotoSansKannada', 'Noto Sans Devanagari': 'NotoSansDevanagari' };
  var fontsAsked = {};
  function loadFaces(names) {
    if (!window.FontFace || !document.fonts || !document.fonts.add) return Promise.resolve();
    return Promise.all(names.reduce(function (all, n) {
      return all.concat([['400', 'Regular'], ['700', 'Bold']].map(function (w) {
        var face = new window.FontFace(n, 'url(/static/fonts/certificate/' + FONT_FILES[n] + '-' + w[1] + '.ttf)', { weight: w[0], display: 'swap' });
        document.fonts.add(face);
        return face.load();
      }));
    }, []));
  }
  function ensureFonts(all) {
    var wanted = {};
    if (all) Object.keys(FONT_FILES).forEach(function (n) { if (!fontsAsked[n]) wanted[n] = 1; });
    each(function (o) { if (o.fontFamily && FONT_FILES[o.fontFamily] && !fontsAsked[o.fontFamily]) wanted[o.fontFamily] = 1; });
    var names = Object.keys(wanted);
    if (!names.length) return;
    names.forEach(function (n) { fontsAsked[n] = 1; });
    loadFaces(names).then(function () {
      names.forEach(function (n) { fabric.util.clearFabricFontCache(n); });
      each(function (o) { if (o.initDimensions && names.indexOf(o.fontFamily) !== -1) { o.initDimensions(); o.setCoords(); } });
      canvas.requestRenderAll();
    }).catch(function () {});
  }

  // ── Page size, zoom and pan (UPG-554) ─────────────────────────────────
  function fitZoom() {
    var page = size();
    var room = Math.max(stage.clientWidth - 32, 200);
    var tall = Math.max((window.innerHeight || 900) - 190, 360);   // the whole page in view, portrait too
    return Math.min(room / page[0], tall / page[1], 1.2);
  }
  function applyZoom() {
    var page = size();
    var zoom = zoomLevel || fitZoom();
    canvas.setDimensions({ width: Math.round(page[0] * zoom), height: Math.round(page[1] * zoom) });
    canvas.setZoom(zoom);
    var label = $('[data-zoom-label]');
    if (label) label.textContent = zoomLevel ? Math.round(zoom * 100) + '%' : 'Fit';
    canvas.requestRenderAll();
  }
  function fit() { applyZoom(); }
  function zoomTo(z) { zoomLevel = z === null ? null : clamp(z, 0.2, 4); applyZoom(); }
  function zoomBy(f) { zoomTo((zoomLevel || fitZoom()) * f); }
  window.addEventListener('resize', function () { if (!zoomLevel) fit(); });

  stage.addEventListener('wheel', function (e) {
    if (!(e.ctrlKey || e.metaKey)) return;
    e.preventDefault();
    zoomBy(e.deltaY < 0 ? 1.1 : 1 / 1.1);
  }, { passive: false });

  // Space + drag, or two fingers, moves around a zoomed-in page; pinch zooms
  var spaceDown = false, pan = null, pinch = null;
  function startPan(x, y) { pan = { x: x, y: y, l: stage.scrollLeft, t: stage.scrollTop }; }
  function movePan(x, y) { if (pan) { stage.scrollLeft = pan.l - (x - pan.x); stage.scrollTop = pan.t - (y - pan.y); } }
  stage.addEventListener('mousedown', function (e) {
    if (!spaceDown) return;
    e.stopPropagation(); e.preventDefault();
    startPan(e.clientX, e.clientY);
  }, true);
  window.addEventListener('mousemove', function (e) { if (pan && !pinch) movePan(e.clientX, e.clientY); });
  window.addEventListener('mouseup', function () { pan = null; });
  function touchGap(t) { return Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY); }
  function touchMid(t) { return { x: (t[0].clientX + t[1].clientX) / 2, y: (t[0].clientY + t[1].clientY) / 2 }; }
  stage.addEventListener('touchstart', function (e) {
    if (e.touches.length !== 2) return;
    e.stopPropagation(); e.preventDefault();
    var mid = touchMid(e.touches);
    pinch = { d: touchGap(e.touches), z: zoomLevel || fitZoom() };
    startPan(mid.x, mid.y);
  }, { capture: true, passive: false });
  stage.addEventListener('touchmove', function (e) {
    if (!pinch || e.touches.length !== 2) return;
    e.stopPropagation(); e.preventDefault();
    zoomTo(pinch.z * touchGap(e.touches) / (pinch.d || 1));
    var mid = touchMid(e.touches);
    movePan(mid.x, mid.y);
  }, { capture: true, passive: false });
  stage.addEventListener('touchend', function (e) { if (e.touches.length < 2) { pinch = null; pan = null; } }, true);

  // ── History (undo / redo) and the copy kept in this browser (UPG-555) ─
  function snapshot() { return JSON.stringify({ o: orientation, c: canvas.toJSON(EXTRA), b: brand }); }
  var autoTimer = null, autoWarned = false;
  function autosave() {
    clearTimeout(autoTimer);
    autoTimer = setTimeout(function () {
      if (!changed) return;
      if (!store(STORE, JSON.stringify({ at: Date.now(), state: snapshot() })) && !autoWarned) {
        autoWarned = true;
        say('This design is too big to keep a copy in this browser. Save it to keep it.');
      }
    }, 1200);
  }
  function record() {
    if (restoring) return;
    history.push(snapshot());
    if (history.length > 40) history.shift();
    future = [];
    if (loaded) { changed = true; autosave(); }
    layers();
  }
  function restore(state, done) {
    restoring = true;
    var data = JSON.parse(state);
    orientation = data.o || 'landscape';
    if (Array.isArray(data.b)) { brand = data.b.slice(0, 16); swatches(); }
    $('[data-orientation-label]').textContent = orientation === 'landscape' ? 'Landscape' : 'Portrait';
    fit();
    canvas.loadFromJSON(data.c, function () {
      canvas.getObjects().forEach(function (o) { if (o.seQr) qrControls(o); });
      canvas.requestRenderAll();
      restoring = false;
      ensureFonts();
      layers();
      panel();
      if (done) done();
    });
  }
  function undo() { if (history.length > 1) { future.push(history.pop()); restore(history[history.length - 1], afterUndo); } }
  function redo() { if (future.length) { var s = future.pop(); history.push(s); restore(s, afterUndo); } }
  function afterUndo() { if (loaded) { changed = true; autosave(); } }
  canvas.on('object:added', record);
  canvas.on('object:modified', record);
  canvas.on('object:removed', record);
  window.addEventListener('beforeunload', function (e) {
    if (!changed) return;
    e.preventDefault();
    e.returnValue = '';
  });

  // ── Adding things ─────────────────────────────────────────────────────
  function place(obj, opts) {
    var page = size();
    obj.set(Object.assign({ left: page[0] / 2, top: page[1] / 2, originX: 'left', originY: 'top' }, opts || {}));
    if (!opts || opts.left === undefined) {
      obj.set({ left: (page[0] - obj.getScaledWidth()) / 2, top: (page[1] - obj.getScaledHeight()) / 2 });
    }
    canvas.add(obj);
    canvas.setActiveObject(obj);
    canvas.requestRenderAll();
    ensureFonts();
    return obj;
  }
  function at(o, left, top) { o.set({ left: left, top: top, originX: 'left', originY: 'top' }); return o; }

  function text(value, opts) {
    return new fabric.Textbox(value, Object.assign({
      width: 520, fontSize: 24, fontFamily: 'Georgia', fill: INK, textAlign: 'center', seName: 'Text'
    }, opts || {}));
  }

  function placeholder(field, opts) {
    var label = LABELS[field] || field;
    var big = field === 'name';
    return text(SAMPLES[field] || label, Object.assign({
      seField: field, seName: label + ' placeholder', fontFamily: PLACEHOLDER_FONT,
      fontSize: big ? 44 : field === 'event' ? 26 : 20, fontWeight: big || field === 'event' ? 'bold' : 'normal',
      width: big ? 640 : 480, backgroundColor: 'rgba(37,99,235,0.08)',
      lockRotation: true, lockScalingFlip: true, hasRotatingPoint: false
    }, opts || {}));
  }

  function addPlaceholder(field) {
    var existing = canvas.getObjects().filter(function (o) { return o.seField === field; })[0];
    if (existing) { canvas.setActiveObject(existing); canvas.requestRenderAll(); say((LABELS[field] || field) + ' is already on the certificate.'); return; }
    place(placeholder(field), field === 'name' ? { top: size()[1] * 0.45 } : undefined);
  }

  // The verification QR code and certificate number (UPG-553). Every
  // certificate has one; this marks where it goes. Without it, it goes in the
  // bottom-right corner.
  function qrMarker(side) {
    var s = side, ink = '#1f2a44', parts = [new fabric.Rect({ left: 0, top: 0, width: s, height: s, fill: '#ffffff', stroke: ink, strokeWidth: 1 })];
    [[0, 0], [0.62, 0], [0, 0.62]].forEach(function (p) {
      parts.push(new fabric.Rect({ left: (p[0] + 0.07) * s, top: (p[1] + 0.07) * s, width: 0.24 * s, height: 0.24 * s, fill: '#ffffff', stroke: ink, strokeWidth: 0.045 * s }));
      parts.push(new fabric.Rect({ left: (p[0] + 0.135) * s, top: (p[1] + 0.135) * s, width: 0.11 * s, height: 0.11 * s, fill: ink }));
    });
    var seed = 7, cell = 0.86 / 7;
    for (var r = 0; r < 7; r++) for (var c = 0; c < 7; c++) {
      seed = (seed * 37 + 11) % 101;
      if ((r < 3 && c < 3) || (r < 3 && c > 3) || (r > 3 && c < 3) || seed % 3 === 0) continue;
      parts.push(new fabric.Rect({ left: (0.07 + c * cell) * s, top: (0.07 + r * cell) * s, width: cell * 0.85 * s, height: cell * 0.85 * s, fill: ink }));
    }
    parts.push(new fabric.Text('No. 0001', { left: s / 2, top: s + 0.05 * s, originX: 'center', fontSize: 0.13 * s, fontFamily: PLACEHOLDER_FONT, fill: '#333a4d' }));
    var g = new fabric.Group(parts, { seQr: true, seQrSide: s, seName: 'Verification QR and number' });
    qrControls(g);
    return g;
  }
  function qrControls(g) {
    g.set({ lockRotation: true, lockScalingFlip: true, hasRotatingPoint: false });
    g.setControlsVisibility({ mt: false, mb: false, ml: false, mr: false, mtr: false });
  }
  function defaultQrSpot() {      // the bottom-right corner, as certificate_pdf.qr_box
    var page = size(), s = ptToPx(QR_SIZE_PT);
    var pageHpt = PAGE_POINTS[orientation] * page[1] / page[0];
    return { side: s, left: page[0] - ptToPx(QR_MARGIN_PT + QR_SIZE_PT), top: ptToPx(pageHpt - QR_MARGIN_PT - 10 - QR_SIZE_PT) };
  }
  function qrItem() { return canvas.getObjects().filter(function (o) { return o.seQr; })[0]; }
  function defaultQr() { var d = defaultQrSpot(); return at(qrMarker(d.side), d.left, d.top); }
  function addQr() {
    var q = qrItem();
    if (q) { canvas.setActiveObject(q); canvas.requestRenderAll(); say('The QR code is already on the certificate: drag it where you want it.'); return; }
    var d = defaultQrSpot();
    place(qrMarker(d.side), { left: d.left, top: d.top });
  }
  canvas.on('object:scaling', function (e) {      // the QR stays readable and on the page
    var o = e.target;
    if (!o || !o.seQr) return;
    var w = size()[0], side = o.seQrSide * o.scaleX;
    var s = clamp(side, w * 0.05, w * 0.17) / o.seQrSide;
    o.set({ scaleX: s, scaleY: s });
  });

  // Shapes (UPG-551)
  function starPoints(n, outer, inner) {
    var pts = [];
    for (var i = 0; i < n * 2; i++) {
      var r = i % 2 ? inner : outer, a = Math.PI * i / n - Math.PI / 2;
      pts.push({ x: outer + r * Math.cos(a), y: outer + r * Math.sin(a) });
    }
    return pts;
  }
  function ribbon(w, h, fill, extra) {
    var n = h * 0.35;
    return new fabric.Polygon([{ x: 0, y: 0 }, { x: w, y: 0 }, { x: w - n, y: h / 2 }, { x: w, y: h }, { x: 0, y: h }, { x: n, y: h / 2 }],
      Object.assign({ fill: fill, seName: 'Ribbon' }, extra || {}));
  }
  function badge(r, a, b) {
    var tails = [
      new fabric.Polygon([{ x: 0, y: 0 }, { x: r * 0.55, y: 0 }, { x: r * 0.55, y: r * 1.1 }, { x: r * 0.27, y: r * 0.85 }, { x: 0, y: r * 1.1 }], { left: r * 0.45, top: r * 1.3, fill: b, angle: 12 }),
      new fabric.Polygon([{ x: 0, y: 0 }, { x: r * 0.55, y: 0 }, { x: r * 0.55, y: r * 1.1 }, { x: r * 0.27, y: r * 0.85 }, { x: 0, y: r * 1.1 }], { left: r * 1.05, top: r * 1.4, fill: b, angle: -12 })
    ];
    var burst = new fabric.Polygon(starPoints(18, r, r * 0.86), { left: 0, top: 0, fill: a });
    var ring = new fabric.Circle({ radius: r * 0.7, left: r * 0.3, top: r * 0.3, fill: b, stroke: '#ffffff', strokeWidth: r * 0.04 });
    var star = new fabric.Polygon(starPoints(5, r * 0.32, r * 0.13), { left: r * 0.68, top: r * 0.66, fill: '#ffffff' });
    return new fabric.Group(tails.concat([burst, ring, star]), { seName: 'Award badge' });
  }
  function corners(w, h, color) {
    var L = Math.min(w, h) * 0.12, inset = 34, pieces = [];
    [[inset, inset, 0], [w - inset, inset, 90], [w - inset, h - inset, 180], [inset, h - inset, 270]].forEach(function (c) {
      pieces.push(new fabric.Polyline([{ x: 0, y: L }, { x: 0, y: 0 }, { x: L, y: 0 }], { left: c[0], top: c[1], angle: c[2], fill: '', stroke: color, strokeWidth: 4, originX: 'left', originY: 'top' }));
      pieces.push(new fabric.Rect({ left: c[0], top: c[1], width: 10, height: 10, angle: c[2] + 45, fill: color, originX: 'center', originY: 'center' }));
    });
    return new fabric.Group(pieces, { seName: 'Corner ornaments', seRole: 'accent' });
  }
  function divider(len, color) {
    return new fabric.Group([
      new fabric.Line([0, 7, len / 2 - 14, 7], { stroke: color, strokeWidth: 1.5 }),
      new fabric.Rect({ left: len / 2, top: 7, width: 10, height: 10, angle: 45, fill: color, originX: 'center', originY: 'center' }),
      new fabric.Line([len / 2 + 14, 7, len, 7], { stroke: color, strokeWidth: 1.5 })
    ], { seName: 'Divider', seRole: 'accent' });
  }
  function shape(kind) {
    var page = size();
    if (kind === 'rect') return place(new fabric.Rect({ width: 220, height: 120, fill: GOLD, rx: 6, ry: 6, seName: 'Rectangle' }));
    if (kind === 'circle') return place(new fabric.Circle({ radius: 60, fill: NAVY, seName: 'Circle' }));
    if (kind === 'line') return place(new fabric.Line([0, 0, 300, 0], { stroke: INK, strokeWidth: 2, seName: 'Line' }));
    if (kind === 'frame') return place(new fabric.Rect({ width: page[0] - 60, height: page[1] - 60, fill: 'transparent',
      stroke: NAVY, strokeWidth: 10, rx: 4, ry: 4, seName: 'Border frame' }), { left: 30, top: 30 });
    if (kind === 'seal') {
      var ring = new fabric.Circle({ radius: 56, fill: GOLD, stroke: '#8a6d12', strokeWidth: 4, originX: 'center', originY: 'center' });
      var label = new fabric.Text('SEAL', { fontSize: 22, fontFamily: 'Georgia', fontWeight: 'bold', fill: '#fff', originX: 'center', originY: 'center' });
      return place(new fabric.Group([ring, label], { seName: 'Seal' }));
    }
    if (kind === 'star') return place(new fabric.Polygon(starPoints(5, 60, 25), { fill: GOLD, seName: 'Star' }));
    if (kind === 'triangle') return place(new fabric.Triangle({ width: 130, height: 110, fill: NAVY, seName: 'Triangle' }));
    if (kind === 'ribbon') return place(ribbon(420, 70, NAVY));
    if (kind === 'badge') return place(badge(60, GOLD, NAVY));
    if (kind === 'corners') return place(corners(page[0], page[1], GOLD), { left: 0, top: 0 });
    if (kind === 'divider') return place(divider(320, GOLD));
  }

  // Edge shading: a soft darker edge round the page (UPG-551)
  function vignetteFill(w, h, color, strength) {
    return new fabric.Gradient({ type: 'radial', gradientUnits: 'pixels',
      coords: { x1: w / 2, y1: h / 2, r1: Math.min(w, h) * 0.42, x2: w / 2, y2: h / 2, r2: Math.max(w, h) * 0.72 },
      colorStops: [{ offset: 0, color: rgba(color, 0) }, { offset: 1, color: rgba(color, strength) }] });
  }
  function vignetteItem() { return canvas.getObjects().filter(function (o) { return o.seKind === 'vignette'; })[0]; }
  function edgeShading() {
    var page = size(), color = $('[data-vignette-color]').value, strength = parseFloat($('[data-vignette-strength]').value) || 0.35;
    var v = vignetteItem();
    if (!v) {
      v = new fabric.Rect({ left: 0, top: 0, width: page[0], height: page[1], seKind: 'vignette', seName: 'Edge shading', strokeWidth: 0 });
      restoring = true; canvas.add(v); restoring = false;
      canvas.sendToBack(v);
    }
    v.set({ width: page[0], height: page[1], fill: vignetteFill(page[0], page[1], color, strength), dirty: true });
    canvas.requestRenderAll();
    record();
  }

  // Pictures
  function readFile(file, then) {
    if (!file) return;
    if (!/^image\//.test(file.type || '')) { say('That is not a picture. Use a PNG, JPG, WebP or SVG file.'); return; }
    if (file.size > 6 * 1024 * 1024) { say('That picture is over 6 MB. Use a smaller one.'); return; }
    var reader = new FileReader();
    reader.onload = function () { then(String(reader.result), file.type); };
    reader.readAsDataURL(file);
  }
  function smaller(url, type, then) {      // big photos are shrunk so the saved design stays small
    var im = new Image();
    im.onload = function () {
      var long = Math.max(im.naturalWidth || im.width, im.naturalHeight || im.height);
      if (!long || long <= MAX_WORK || /svg/.test(type)) { then(url); return; }
      var f = MAX_WORK / long, c = document.createElement('canvas');
      c.width = Math.round((im.naturalWidth || im.width) * f); c.height = Math.round((im.naturalHeight || im.height) * f);
      c.getContext('2d').drawImage(im, 0, 0, c.width, c.height);
      then(/jpe?g/.test(type) ? c.toDataURL('image/jpeg', 0.9) : c.toDataURL('image/png'));
    };
    im.onerror = function () { then(url); };
    im.src = url;
  }
  function addImage(url, type) {
    smaller(url, type || '', function (src) {
      fabric.Image.fromURL(src, function (img) {
        if (!img || !img.width) { say('That picture could not be opened.'); return; }
        var page = size();
        var scale = Math.min(1, (page[0] * 0.3) / img.width, (page[1] * 0.3) / img.height);
        img.set({ scaleX: scale, scaleY: scale, seName: 'Picture' });
        place(img);
        if (!stored('se-cdz-tip-logo')) {
          store('se-cdz-tip-logo', '1');
          say('Tip: if the logo has a white or coloured box round it, press Remove background on the right.');
        }
      });
    });
  }
  function setBackgroundImage(url, type) {
    smaller(url, type || '', function (src) {
      fabric.Image.fromURL(src, function (img) {
        var page = size();
        img.set({ scaleX: page[0] / img.width, scaleY: page[1] / img.height, left: 0, top: 0, seName: 'Page picture' });
        canvas.setBackgroundImage(img, function () { canvas.requestRenderAll(); record(); });
      });
    });
  }

  // ── Templates (UPG-547) ───────────────────────────────────────────────
  // Each builds its items for a page w × h, so all work landscape or portrait.
  // seRole 'primary' / 'accent' marks what "Use logo colours" recolours.
  function line(x, y, len, color, width, extra) {
    return at(new fabric.Line([0, 0, len, 0], Object.assign({ stroke: color, strokeWidth: width, seName: 'Line' }, extra || {})), x, y);
  }
  function signatures(w, h, names, opts) {
    var o = Object.assign({ y: 0.80, font: 'Georgia', color: INK, width: 200 }, opts || {}), out = [];
    var spots = names.length === 1 ? [0.5] : names.length === 2 ? [0.24, 0.76] : [0.2, 0.5, 0.8];
    names.forEach(function (n, i) {
      var x = w * spots[i] - o.width / 2;
      out.push(line(x, h * o.y, o.width, o.color, 1.5, { seName: 'Signature line' }));
      out.push(at(text(n, { fontSize: 16, width: o.width, fontFamily: o.font, fill: o.color, seName: 'Signature name' }), x, h * o.y + 8));
    });
    return out;
  }
  function wide(w) { return Math.min(w * 0.7, 820); }
  var TEMPLATES = {
    classic: { name: 'Classic', build: function (w, h) {
      return { bg: '#fffdf6', items: [
        at(new fabric.Rect({ width: w - 40, height: h - 40, fill: 'transparent', stroke: NAVY, strokeWidth: 14, seName: 'Outer border', seRole: 'primary' }), 20, 20),
        at(new fabric.Rect({ width: w - 84, height: h - 84, fill: 'transparent', stroke: GOLD, strokeWidth: 3, seName: 'Inner border', seRole: 'accent' }), 42, 42),
        at(text('CERTIFICATE', { fontSize: 54, fontWeight: 'bold', charSpacing: 300, width: w - 200, fill: NAVY, seName: 'Title', seRole: 'primary' }), 100, h * 0.14),
        at(text('OF PARTICIPATION', { fontSize: 22, charSpacing: 400, width: w - 200, fill: GOLD, seName: 'Subtitle', seRole: 'accent' }), 100, h * 0.25),
        at(text('This is to certify that', { fontSize: 20, fontStyle: 'italic', width: w - 200, seName: 'Line' }), 100, h * 0.34),
        at(placeholder('name', { width: w * 0.6 }), w * 0.2, h * 0.42),
        line(w * 0.25, h * 0.54, w * 0.5, GOLD, 2, { seName: 'Rule', seRole: 'accent' }),
        at(text('has taken part in the event', { fontSize: 20, width: w - 200, seName: 'Line' }), 100, h * 0.58)
      ].concat(signatures(w, h, ['Coordinator', 'Principal'])).concat([defaultQr()]) };
    } },
    modern: { name: 'Modern', build: function (w, h) {
      var x = w * 0.24, tw = w * 0.66, f = 'Trebuchet MS';
      return { bg: '#ffffff', items: [
        at(new fabric.Rect({ width: w * 0.18, height: h, fill: NAVY, seName: 'Side band', seRole: 'primary' }), 0, 0),
        at(new fabric.Rect({ width: 8, height: h, fill: GOLD, seName: 'Gold stripe', seRole: 'accent' }), w * 0.18, 0),
        at(text('Certificate', { fontSize: 58, fontFamily: f, fontWeight: 'bold', textAlign: 'left', width: tw, fill: NAVY, seName: 'Title', seRole: 'primary' }), x, h * 0.14),
        at(text('of achievement', { fontSize: 24, fontFamily: f, textAlign: 'left', width: tw, fill: '#6b7280', seName: 'Subtitle' }), x, h * 0.26),
        at(placeholder('name', { width: tw, textAlign: 'left' }), x, h * 0.40),
        at(text('for taking part with distinction in', { fontSize: 20, fontFamily: f, textAlign: 'left', width: tw, seName: 'Line' }), x, h * 0.53),
        at(placeholder('event', { width: tw, textAlign: 'left' }), x, h * 0.59),
        at(placeholder('date', { width: tw * 0.6, textAlign: 'left', fontSize: 16 }), x, h * 0.67),
        line(x, h * 0.82, 220, INK, 1.5, { seName: 'Signature line' }),
        at(text('Organiser', { fontSize: 16, fontFamily: f, textAlign: 'left', width: 220, seName: 'Signature name' }), x, h * 0.82 + 8),
        defaultQr()
      ] };
    } },
    minimal: { name: 'Minimal', build: function (w, h) {
      return { bg: '#ffffff', items: [
        at(text('Certificate of Participation', { fontSize: 40, width: w - 200, seName: 'Title' }), 100, h * 0.2),
        at(placeholder('name', { width: w * 0.6 }), w * 0.2, h * 0.42),
        line(w * 0.3, h * 0.53, w * 0.4, '#9ca3af', 1, { seName: 'Rule' }),
        at(placeholder('event', { width: w * 0.6, fontWeight: 'normal', fontSize: 20 }), w * 0.2, h * 0.57),
        at(placeholder('date', { width: w * 0.4, fontSize: 15, fill: '#6b7280' }), w * 0.3, h * 0.64),
        defaultQr()
      ] };
    } },
    royal: { name: 'Royal', build: function (w, h) {
      var maroon = '#7a1f2b', f = 'Palatino Linotype';
      return { bg: '#fbf7ee', items: [
        at(new fabric.Rect({ width: w - 36, height: h - 36, fill: 'transparent', stroke: maroon, strokeWidth: 18, seName: 'Outer border', seRole: 'primary' }), 18, 18),
        at(new fabric.Rect({ width: w - 92, height: h - 92, fill: 'transparent', stroke: GOLD, strokeWidth: 2, seName: 'Inner border', seRole: 'accent' }), 46, 46),
        at(corners(w, h, GOLD), 0, 0),
        at(text('Certificate of Merit', { fontSize: 52, fontFamily: f, fontStyle: 'italic', fontWeight: 'bold', width: w - 220, fill: maroon, seName: 'Title', seRole: 'primary' }), 110, h * 0.13),
        at(divider(wide(w) * 0.5, GOLD), (w - wide(w) * 0.5) / 2, h * 0.25),
        at(text('proudly presented to', { fontSize: 20, fontFamily: f, fontStyle: 'italic', width: w - 220, seName: 'Line' }), 110, h * 0.32),
        at(placeholder('name', { width: w * 0.62 }), w * 0.19, h * 0.40),
        at(text('for outstanding participation in', { fontSize: 19, fontFamily: f, width: w - 220, seName: 'Line' }), 110, h * 0.52),
        at(placeholder('event', { width: w * 0.62 }), w * 0.19, h * 0.58),
        at(placeholder('date', { width: w * 0.4, fontSize: 15 }), w * 0.3, h * 0.66),
        at(badge(46, GOLD, maroon), w / 2 - 46, h * 0.72)
      ].concat(signatures(w, h, ['Coordinator', 'Principal'], { y: 0.82, font: f })).concat([defaultQr()]) };
    } },
    ribbon: { name: 'Ribbon', build: function (w, h) {
      var rw = Math.min(w * 0.72, 760);
      return { bg: '#ffffff', items: [
        at(new fabric.Rect({ width: w, height: 14, fill: NAVY, seName: 'Top edge', seRole: 'primary' }), 0, 0),
        at(new fabric.Rect({ width: w, height: 14, fill: NAVY, seName: 'Bottom edge', seRole: 'primary' }), 0, h - 14),
        at(ribbon(rw, 86, NAVY, { seRole: 'primary' }), (w - rw) / 2, h * 0.12),
        at(text('CERTIFICATE OF PARTICIPATION', { fontSize: 30, fontFamily: 'Trebuchet MS', fontWeight: 'bold', charSpacing: 120, width: rw - 120, fill: '#ffffff', seName: 'Title' }), (w - rw) / 2 + 60, h * 0.12 + 25),
        at(text('This certificate is awarded to', { fontSize: 20, width: w - 200, seName: 'Line' }), 100, h * 0.32),
        at(placeholder('name', { width: w * 0.6 }), w * 0.2, h * 0.40),
        line(w * 0.3, h * 0.52, w * 0.4, GOLD, 3, { seName: 'Rule', seRole: 'accent' }),
        at(placeholder('event', { width: w * 0.6 }), w * 0.2, h * 0.56),
        at(placeholder('date', { width: w * 0.4, fontSize: 15 }), w * 0.3, h * 0.64)
      ].concat(signatures(w, h, ['Coordinator', 'Head of Department'])).concat([defaultQr()]) };
    } },
    elegant: { name: 'Elegant', build: function (w, h) {
      var bg = new fabric.Gradient({ type: 'linear', gradientUnits: 'pixels', coords: { x1: 0, y1: 0, x2: w, y2: h },
        colorStops: [{ offset: 0, color: '#ffffff' }, { offset: 1, color: '#eaf0fb' }] });
      return { bg: bg, items: [
        at(new fabric.Circle({ radius: h * 0.42, fill: NAVY, opacity: 0.92, seName: 'Corner circle', seRole: 'primary' }), -h * 0.42, -h * 0.42),
        at(new fabric.Circle({ radius: h * 0.30, fill: GOLD, opacity: 0.85, seName: 'Corner circle', seRole: 'accent' }), w - h * 0.30, h - h * 0.30),
        at(text('Certificate', { fontSize: 60, fontFamily: 'Georgia', fontStyle: 'italic', width: w - 260, fill: NAVY, seName: 'Title', seRole: 'primary' }), 130, h * 0.14),
        at(text('OF APPRECIATION', { fontSize: 20, charSpacing: 500, width: w - 260, fill: GOLD, seName: 'Subtitle', seRole: 'accent' }), 130, h * 0.26),
        at(placeholder('name', { width: w * 0.6 }), w * 0.2, h * 0.40),
        at(placeholder('event', { width: w * 0.6, fontWeight: 'normal', fontSize: 22 }), w * 0.2, h * 0.53),
        at(placeholder('date', { width: w * 0.4, fontSize: 15 }), w * 0.3, h * 0.61)
      ].concat(signatures(w, h, ['Coordinator', 'Principal'], { y: 0.80 })).concat([defaultQr()]) };
    } },
    tech: { name: 'Hackathon', build: function (w, h) {
      var cyan = '#22d3ee', mono = 'Courier New', items = [];
      for (var i = 1; i < 6; i++) items.push(line(0, h * i / 6, w, 'rgba(34,211,238,0.12)', 1, { seName: 'Grid line' }));
      items = items.concat([
        at(new fabric.Rect({ width: w - 60, height: h - 60, fill: 'transparent', stroke: cyan, strokeWidth: 2, seName: 'Frame', seRole: 'accent' }), 30, 30),
        at(text('< CERTIFICATE />', { fontSize: 50, fontFamily: mono, fontWeight: 'bold', width: w - 200, fill: '#ffffff', seName: 'Title' }), 100, h * 0.14),
        at(text('of participation', { fontSize: 22, fontFamily: mono, width: w - 200, fill: cyan, seName: 'Subtitle', seRole: 'accent' }), 100, h * 0.26),
        at(placeholder('name', { width: w * 0.6, fill: '#ffffff', backgroundColor: 'rgba(34,211,238,0.15)' }), w * 0.2, h * 0.40),
        at(placeholder('event', { width: w * 0.6, fill: cyan, backgroundColor: 'rgba(34,211,238,0.15)' }), w * 0.2, h * 0.54),
        at(placeholder('date', { width: w * 0.4, fontSize: 15, fill: '#cbd5e1', backgroundColor: 'rgba(34,211,238,0.15)' }), w * 0.3, h * 0.62)
      ]).concat(signatures(w, h, ['Organiser', 'Mentor'], { color: '#e2e8f0', font: mono })).concat([defaultQr()]);
      return { bg: '#0f172a', items: items };
    } },
    sports: { name: 'Sports', build: function (w, h) {
      var red = '#b91c1c';
      return { bg: '#ffffff', items: [
        new fabric.Polygon([{ x: 0, y: 0 }, { x: w * 0.30, y: 0 }, { x: 0, y: h * 0.45 }], { left: 0, top: 0, fill: red, seName: 'Stripe', seRole: 'primary' }),
        new fabric.Polygon([{ x: 0, y: 0 }, { x: w * 0.36, y: 0 }, { x: 0, y: h * 0.54 }], { left: 0, top: 0, fill: GOLD, opacity: 0.9, seName: 'Stripe', seRole: 'accent' }),
        new fabric.Polygon([{ x: w * 0.30, y: 0 }, { x: w * 0.30, y: h * 0.45 }, { x: 0, y: h * 0.45 }], { left: w * 0.70, top: h * 0.55, fill: red, seName: 'Stripe', seRole: 'primary' }),
        at(text('CERTIFICATE', { fontSize: 62, fontFamily: 'Trebuchet MS', fontWeight: 'bold', fontStyle: 'italic', charSpacing: 80, width: w - 240, fill: red, seName: 'Title', seRole: 'primary' }), 120, h * 0.14),
        at(text('OF PARTICIPATION', { fontSize: 22, fontFamily: 'Trebuchet MS', fontWeight: 'bold', charSpacing: 300, width: w - 240, fill: INK, seName: 'Subtitle' }), 120, h * 0.27),
        at(placeholder('name', { width: w * 0.6 }), w * 0.2, h * 0.40),
        at(placeholder('team', { width: w * 0.5 }), w * 0.25, h * 0.51),
        at(placeholder('event', { width: w * 0.6 }), w * 0.2, h * 0.58),
        at(placeholder('date', { width: w * 0.4, fontSize: 15 }), w * 0.3, h * 0.66)
      ].concat(signatures(w, h, ['Physical Director', 'Principal'], { font: 'Trebuchet MS' })).concat([defaultQr()]) };
    } },
    cultural: { name: 'Kannada', build: function (w, h) {
      var saffron = '#c2410c';
      return { bg: '#fff8ef', items: [
        at(new fabric.Rect({ width: w - 40, height: h - 40, fill: 'transparent', stroke: saffron, strokeWidth: 10, seName: 'Border', seRole: 'primary' }), 20, 20),
        at(new fabric.Rect({ width: w - 70, height: h - 70, fill: 'transparent', stroke: '#15803d', strokeWidth: 2, seName: 'Inner border', seRole: 'accent' }), 35, 35),
        at(text('ಪ್ರಮಾಣ ಪತ್ರ', { fontSize: 50, fontFamily: 'Noto Sans Kannada', fontWeight: 'bold', width: w - 200, fill: saffron, seName: 'Kannada title', seRole: 'primary' }), 100, h * 0.11),
        at(text('Certificate of Appreciation', { fontSize: 24, fontFamily: 'Georgia', fontStyle: 'italic', width: w - 200, fill: '#15803d', seName: 'Title', seRole: 'accent' }), 100, h * 0.25),
        at(placeholder('name', { width: w * 0.6 }), w * 0.2, h * 0.38),
        at(text('for taking part in', { fontSize: 19, width: w - 200, seName: 'Line' }), 100, h * 0.50),
        at(placeholder('event', { width: w * 0.6 }), w * 0.2, h * 0.56),
        at(placeholder('date', { width: w * 0.4, fontSize: 15 }), w * 0.3, h * 0.64)
      ].concat(signatures(w, h, ['Coordinator', 'Principal'])).concat([defaultQr()]) };
    } },
    award: { name: 'Award', build: function (w, h) {
      var top = h * 0.24;
      return { bg: '#ffffff', items: [
        at(new fabric.Rect({ width: w, height: top, fill: NAVY, seName: 'Top band', seRole: 'primary' }), 0, 0),
        at(new fabric.Rect({ width: w, height: 6, fill: GOLD, seName: 'Gold line', seRole: 'accent' }), 0, top),
        at(text('CERTIFICATE OF ACHIEVEMENT', { fontSize: 34, fontWeight: 'bold', charSpacing: 150, width: w - 160, fill: '#ffffff', seName: 'Title' }), 80, top * 0.36),
        at(badge(50, GOLD, NAVY), w / 2 - 50, top - 30),
        at(placeholder('name', { width: w * 0.6 }), w * 0.2, h * 0.46),
        at(placeholder('event', { width: w * 0.6, fontWeight: 'normal', fontSize: 22 }), w * 0.2, h * 0.58),
        at(placeholder('date', { width: w * 0.4, fontSize: 15 }), w * 0.3, h * 0.65)
      ].concat(signatures(w, h, ['Coordinator', 'Principal'], { y: 0.82 })).concat([defaultQr()]) };
    } },
    blank: { name: 'Blank page', build: function () { return { bg: '#ffffff', items: [] }; } }
  };

  function template(name) {
    var t = TEMPLATES[name] || TEMPLATES.blank;
    restoring = true;   // one undo step for the whole layout
    canvas.discardActiveObject();
    canvas.getObjects().slice().forEach(function (o) { canvas.remove(o); });
    canvas.setBackgroundImage(null, function () {});
    var page = size(), out = t.build(page[0], page[1]);
    canvas.backgroundColor = out.bg;
    out.items.forEach(function (o) { canvas.add(o); });
    canvas.requestRenderAll();
    restoring = false;
    ensureFonts();
    record();
    panel();
  }

  function thumbs() {           // little pictures of each template, drawn on the spot
    var page = size(), tw = 168, th = Math.round(tw * page[1] / page[0]);
    $$('[data-thumb]').forEach(function (img) {
      var t = TEMPLATES[img.dataset.thumb];
      if (!t) return;
      try {
        var el = document.createElement('canvas');
        var sc = new fabric.StaticCanvas(el, { width: tw, height: th, enableRetinaScaling: false, renderOnAddRemove: false });
        sc.setZoom(tw / page[0]);
        var out = t.build(page[0], page[1]);
        sc.backgroundColor = out.bg;
        out.items.forEach(function (o) { sc.add(o); });
        sc.renderAll();
        img.src = sc.toDataURL({ format: 'png' });
        sc.dispose();
      } catch (e) { /* a missing picture is fine: the name is there */ }
    });
  }

  // ── Logo clean-up (UPG-543, UPG-544) ──────────────────────────────────
  // A picture being cleaned up is drawn from its own canvas (img._seWork);
  // the brush and the background remover change that canvas's pixels. The
  // picture as first added is kept as seOriginal, so the restore brush can
  // paint it back and Restore all can undo every change.
  var tool = null;                // 'erase' | 'restore' | 'tap' | 'pick' | null
  var toolTarget = null, pickFor = null, stroke = null, cursor = null, filterFrame = 0;

  function loadImage(src, then) {
    var im = new Image();
    im.onload = function () { then(im); };
    im.onerror = function () { then(null); };
    im.src = src;
  }
  function copyOf(el, w, h) {
    var c = document.createElement('canvas');
    c.width = w; c.height = h;
    c.getContext('2d').drawImage(el, 0, 0, w, h);
    return c;
  }
  function workOf(img, done) {
    if (img._seWork && img._seOrig) { done(img._seWork); return; }
    var el = img._originalElement || img.getElement();
    var nw = el.naturalWidth || el.width, nh = el.naturalHeight || el.height;
    if (!nw || !nh) { say('This picture has not loaded yet. Try again in a moment.'); return; }
    var f = Math.min(1, MAX_WORK / Math.max(nw, nh));
    var work = copyOf(el, Math.max(1, Math.round(nw * f)), Math.max(1, Math.round(nh * f)));
    if (f < 1) {
      img.set({ width: img.width * f, height: img.height * f, cropX: (img.cropX || 0) * f, cropY: (img.cropY || 0) * f,
        scaleX: img.scaleX / f, scaleY: img.scaleY / f });
    }
    function finish(orig) {
      img._seOrig = orig;
      img._seWork = work;
      img.setElement(work, { width: img.width, height: img.height });
      img.set({ objectCaching: false });
      done(work);
    }
    if (img.seOriginal) {
      loadImage(img.seOriginal, function (im) { finish(im ? copyOf(im, work.width, work.height) : copyOf(work, work.width, work.height)); });
    } else {
      var orig = copyOf(work, work.width, work.height);
      img.seOriginal = orig.toDataURL('image/png');
      finish(orig);
    }
  }
  function refresh(img, final) {
    img._sePalette = null;
    if (img.filters && img.filters.length) {
      if (final) img.applyFilters();
      else if (!filterFrame) filterFrame = window.requestAnimationFrame(function () { filterFrame = 0; img.applyFilters(); canvas.requestRenderAll(); });
    }
    img.set('dirty', true);
    canvas.requestRenderAll();
  }
  function imagePoint(img, x, y) {        // a point on the page as a pixel of the picture
    var inv = fabric.util.invertTransform(img.calcTransformMatrix());
    var p = fabric.util.transformPoint(new fabric.Point(x, y), inv);
    return { x: p.x + img.width / 2 + (img.cropX || 0), y: p.y + img.height / 2 + (img.cropY || 0) };
  }
  function brushSize() { return parseFloat($('[data-eraser-size]').value) || 40; }
  function brushSoft() { return clamp(parseFloat($('[data-brush-soft]').value), 0, 1) || 0; }
  function dab(img, work, px, py, r, mode) {
    var ctx = work.getContext('2d');
    var hard = clamp(1 - brushSoft(), 0.02, 1);
    if (mode === 'erase') {
      ctx.save();
      ctx.globalCompositeOperation = 'destination-out';
      var g = ctx.createRadialGradient(px, py, 0, px, py, r);
      g.addColorStop(0, 'rgba(0,0,0,1)'); g.addColorStop(hard, 'rgba(0,0,0,1)'); g.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.arc(px, py, r, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
    } else {
      var d = Math.ceil(r * 2) + 2, tmp = document.createElement('canvas');
      tmp.width = d; tmp.height = d;
      var t = tmp.getContext('2d'), ox = px - d / 2, oy = py - d / 2;
      var g2 = t.createRadialGradient(d / 2, d / 2, 0, d / 2, d / 2, r);
      g2.addColorStop(0, 'rgba(0,0,0,1)'); g2.addColorStop(hard, 'rgba(0,0,0,1)'); g2.addColorStop(1, 'rgba(0,0,0,0)');
      t.fillStyle = g2;
      t.fillRect(0, 0, d, d);
      t.globalCompositeOperation = 'source-in';
      t.drawImage(img._seOrig, -ox, -oy);
      ctx.drawImage(tmp, ox, oy);
    }
  }
  function paintAt(x, y) {          // x, y on the page
    var img = toolTarget;
    if (!img || !img._seWork) return;
    var p = imagePoint(img, x, y);
    var r = brushSize() / 2 / (canvas.getZoom() * Math.abs(img.scaleX || 1));
    var last = stroke && stroke.last;
    var steps = last ? Math.max(1, Math.ceil(Math.hypot(p.x - last.x, p.y - last.y) / Math.max(1, r / 3))) : 1;
    for (var i = 1; i <= steps; i++) {
      var q = last ? { x: last.x + (p.x - last.x) * i / steps, y: last.y + (p.y - last.y) * i / steps } : p;
      dab(img, img._seWork, q.x, q.y, r, tool);
    }
    if (stroke) stroke.last = p;
    refresh(img, false);
  }
  function brushStroke(points) {     // for tests and scripts: a stroke along page points
    if (tool !== 'erase' && tool !== 'restore') return;
    stroke = { last: null };
    points.forEach(function (pt) { paintAt(pt[0], pt[1]); });
    endStroke();
  }
  function endStroke() {
    if (!stroke) return;
    stroke = null;
    if (toolTarget) { refresh(toolTarget, true); record(); }
  }

  // Remove a plain background: everything joined to the picture's edges that
  // is close to the edge colour goes; pixels near the cut-off fade, so edges
  // stay smooth. "Inside letters too" also removes that colour where it is
  // closed in (inside an O, between letters).
  function edgeColour(d, w, h) {
    var counts = {}, best = null, opaque = 0, total = 0;
    function look(x, y) {
      var i = (y * w + x) * 4;
      total++;
      if (d[i + 3] < 200) return;
      opaque++;
      var k = (d[i] >> 3) + ',' + (d[i + 1] >> 3) + ',' + (d[i + 2] >> 3);
      var c = counts[k] || (counts[k] = { n: 0, r: 0, g: 0, b: 0 });
      c.n++; c.r += d[i]; c.g += d[i + 1]; c.b += d[i + 2];
      if (!best || c.n > best.n) best = c;
    }
    for (var x = 0; x < w; x++) { look(x, 0); look(x, h - 1); }
    for (var y = 1; y < h - 1; y++) { look(0, y); look(w - 1, y); }
    if (!best || opaque < total * 0.3) return null;
    return [best.r / best.n, best.g / best.n, best.b / best.n];
  }
  function keyOut(data, w, h, seeds, bg, tol, everywhere) {
    var d = data.data, hard = tol * 0.55, changed = 0;
    function distAt(i) { var a = d[i] - bg[0], b = d[i + 1] - bg[1], c = d[i + 2] - bg[2]; return Math.sqrt(a * a + b * b + c * c); }
    function clear(i, dd) {
      var a = d[i + 3];
      if (!a) return;
      var na = dd <= hard ? 0 : Math.round(a * (dd - hard) / Math.max(1, tol - hard));
      if (na < a) { d[i + 3] = na; changed++; }
    }
    if (everywhere) {
      for (var j = 0; j < d.length; j += 4) { var dj = distAt(j); if (dj <= tol) clear(j, dj); }
      return changed;
    }
    var seen = new Uint8Array(w * h), stack = [];
    seeds.forEach(function (p) { var k = p[1] * w + p[0]; if (!seen[k]) { seen[k] = 1; stack.push(k); } });
    while (stack.length) {
      var k = stack.pop(), i = k * 4;
      if (d[i + 3] === 0) {              // already see-through: carry on through it
      } else {
        var dd = distAt(i);
        if (dd > tol) continue;
        clear(i, dd);
      }
      var x = k % w, y = (k - x) / w;
      if (x > 0 && !seen[k - 1]) { seen[k - 1] = 1; stack.push(k - 1); }
      if (x < w - 1 && !seen[k + 1]) { seen[k + 1] = 1; stack.push(k + 1); }
      if (y > 0 && !seen[k - w]) { seen[k - w] = 1; stack.push(k - w); }
      if (y < h - 1 && !seen[k + w]) { seen[k + w] = 1; stack.push(k + w); }
    }
    return changed;
  }
  function tolerance() { return (parseFloat($('[data-bg-tolerance]').value) || 30) * 1.6; }
  function removeBackground() {
    var img = active();
    if (!img || img.type !== 'image') { say('Select the logo first, then press Remove background.'); return; }
    workOf(img, function (work) {
      var w = work.width, h = work.height, ctx = work.getContext('2d');
      var data = ctx.getImageData(0, 0, w, h);
      var bg = edgeColour(data.data, w, h);
      if (!bg) { say('This picture has no plain background at its edges. Use the eraser for what is left.'); return; }
      var seeds = [];
      for (var x = 0; x < w; x++) { seeds.push([x, 0]); seeds.push([x, h - 1]); }
      for (var y = 0; y < h; y++) { seeds.push([0, y]); seeds.push([w - 1, y]); }
      var n = keyOut(data, w, h, seeds, bg, tolerance(), $('[data-bg-inside]').checked);
      ctx.putImageData(data, 0, 0);
      refresh(img, true);
      record();
      panel();
      say(n ? 'Background removed. If bits are left, raise "How much" and press again, or use the eraser.'
            : 'Nothing matched the edge colour. Raise "How much" and try again.');
    });
  }
  function tapRemove(x, y) {
    var img = toolTarget;
    if (!img || !img._seWork) return;
    var p = imagePoint(img, x, y), work = img._seWork;
    var px = Math.floor(p.x), py = Math.floor(p.y);
    if (px < 0 || py < 0 || px >= work.width || py >= work.height) { say('Tap on the picture, on the colour to remove.'); return; }
    var ctx = work.getContext('2d'), data = ctx.getImageData(0, 0, work.width, work.height), i = (py * work.width + px) * 4;
    if (data.data[i + 3] === 0) { say('That spot is already see-through.'); return; }
    var n = keyOut(data, work.width, work.height, [[px, py]], [data.data[i], data.data[i + 1], data.data[i + 2]], tolerance(), $('[data-bg-inside]').checked);
    ctx.putImageData(data, 0, 0);
    refresh(img, true);
    record();
    say(n ? 'Removed. Tap another colour, or press Done.' : 'Nothing changed there.');
  }
  function restoreAll() {
    var o = active();
    if (!o || o.type !== 'image') return;
    o.clipPath = null;              // the older erase (UPG-532)
    if (!o.seOriginal) { o.set('dirty', true); canvas.requestRenderAll(); record(); return; }
    loadImage(o.seOriginal, function (im) {
      if (!im) return;
      var fresh = copyOf(im, im.naturalWidth || im.width, im.naturalHeight || im.height);
      o._seWork = fresh;
      o._seOrig = copyOf(im, fresh.width, fresh.height);
      o.setElement(fresh, { width: o.width, height: o.height });
      refresh(o, true);
      record();
      panel();
      say('The picture is back as it was added.');
    });
  }

  // Tool modes: the brush, tap-to-remove and the colour picker take the
  // pointer from the canvas while they are on.
  function setTool(name, btn) {
    if (tool === name || !name) { stopTool(); return; }
    stopTool();
    if (name === 'pick') {
      var o = active();
      pickFor = { obj: o || null, prop: (btn && btn.dataset.pickProp) || '' };
      tool = 'pick';
      say('Click any colour on the certificate, such as in your logo, to use it.');
    } else {
      var img = active();
      if (!img || img.type !== 'image') { say('Select a picture first.'); return; }
      tool = name;
      toolTarget = img;
      workOf(img, function () { canvas.requestRenderAll(); });
      say(name === 'erase' ? 'Drag over what to remove. Use Size and Softness for neat edges.'
        : name === 'restore' ? 'Drag over parts to bring back.' : 'Tap a colour on the picture to remove it.');
    }
    canvas.selection = false;
    canvas.defaultCursor = canvas.hoverCursor = name === 'pick' || name === 'tap' ? 'crosshair' : 'none';
    $$('[data-tool-btn]').forEach(function (b) {
      var on = b.dataset.act === name || (b.dataset.act === 'eyedropper' && name === 'pick') || (b.dataset.act === 'tap-remove' && name === 'tap');
      b.setAttribute('aria-pressed', String(on)); b.classList.toggle('active', on);
    });
    var bar = $('[data-brush-bar]');
    bar.hidden = false;
    $('[data-brush-title]').textContent = { erase: 'Eraser', restore: 'Restore brush', tap: 'Tap a colour to remove', pick: 'Pick a colour' }[name];
    $$('[data-brush-only]', bar).forEach(function (el) { el.hidden = !(name === 'erase' || name === 'restore'); });
    $('[data-erase-size]').hidden = !(name === 'erase' || name === 'restore');
  }
  function stopTool() {
    if (!tool) return;
    endStroke();
    tool = null; toolTarget = null; pickFor = null; cursor = null;
    canvas.selection = true;
    canvas.defaultCursor = 'default'; canvas.hoverCursor = 'move';
    $$('[data-tool-btn]').forEach(function (b) { b.setAttribute('aria-pressed', 'false'); b.classList.remove('active'); });
    $('[data-brush-bar]').hidden = true;
    $('[data-erase-size]').hidden = true;
    canvas.requestRenderAll();
    say('');
  }
  function scenePoint(e) { return canvas.getPointer(e); }
  function toolDown(e) {
    if (!tool) return;
    e.stopPropagation();
    if (e.cancelable) e.preventDefault();
    var p = scenePoint(e);
    if (tool === 'pick') { pickColour(e); return; }
    if (tool === 'tap') { tapRemove(p.x, p.y); return; }
    if (!toolTarget || !toolTarget._seWork) return;
    stroke = { last: null };
    paintAt(p.x, p.y);
  }
  function toolMove(e) {
    if (!tool) return;
    if (tool === 'erase' || tool === 'restore') {
      var p = scenePoint(e);
      cursor = p;
      if (stroke) { if (e.cancelable) e.preventDefault(); paintAt(p.x, p.y); }
      else canvas.requestRenderAll();
    }
  }
  canvas.wrapperEl.addEventListener('mousedown', toolDown, true);
  canvas.wrapperEl.addEventListener('touchstart', function (e) { if (e.touches.length === 1) toolDown(e); }, { capture: true, passive: false });
  canvas.wrapperEl.addEventListener('mousemove', toolMove, true);
  canvas.wrapperEl.addEventListener('touchmove', function (e) { if (tool && e.touches.length === 1) { e.stopPropagation(); toolMove(e); } }, { capture: true, passive: false });
  canvas.wrapperEl.addEventListener('mouseleave', function () { if (cursor) { cursor = null; canvas.requestRenderAll(); } });
  window.addEventListener('mouseup', endStroke);
  window.addEventListener('touchend', endStroke);

  // ── Colours: the picker, the logo's colours, the design's own colours (UPG-545)
  function pickColour(e) {
    var el = canvas.lowerCanvasEl, r = el.getBoundingClientRect();
    var pt = e.touches && e.touches[0] ? e.touches[0] : (e.changedTouches && e.changedTouches[0]) || e;
    var x = Math.floor((pt.clientX - r.left) * el.width / (r.width || el.width));
    var y = Math.floor((pt.clientY - r.top) * el.height / (r.height || el.height));
    bare = true;
    canvas.renderAll();
    var px = canvas.contextContainer.getImageData(clamp(x, 0, el.width - 1), clamp(y, 0, el.height - 1), 1, 1).data;
    bare = false;
    var hex = hexOf(px[0], px[1], px[2]);
    var target = pickFor;
    stopTool();
    useColour(hex, target && target.obj, target && target.prop);
    addBrand(hex);
    say('Picked ' + hex + '. It is in your colours now.');
  }
  function useColour(hex, o, prop) {     // a colour on what is selected, or on the page
    if (o === undefined) o = active();
    if (!o) {
      canvas.backgroundColor = hex;
      $('[data-prop-page="background"]').value = hex;
      canvas.requestRenderAll(); record(); return;
    }
    var items = o.type === 'activeSelection' ? o.getObjects() : [o];
    items.forEach(function (i) {
      if (prop) { i.set(prop, hex); }
      else if (i.type === 'image') { setFilterOn(i, 'BlendColor', true, { color: hex, mode: 'tint', alpha: 1 }); }
      else if (i.type === 'line' || ((!i.fill || i.fill === 'transparent') && i.stroke)) { i.set('stroke', hex); }
      else if (i.type === 'group') { i.getObjects().forEach(function (k) { if (k.fill && k.fill !== 'transparent' && k.fill !== '#ffffff') k.set('fill', hex); }); }
      else { i.set('fill', hex); }
      i.set('dirty', true);
    });
    canvas.requestRenderAll();
    record();
    panel();
  }
  function logoColours(img) {
    if (img._sePalette) return img._sePalette;
    var el = img._originalElement || img.getElement();
    var nw = el.naturalWidth || el.width, nh = el.naturalHeight || el.height;
    if (!nw || !nh) return [];
    var f = Math.min(1, 96 / Math.max(nw, nh)), c;
    try { c = copyOf(el, Math.max(1, Math.round(nw * f)), Math.max(1, Math.round(nh * f))); } catch (e) { return []; }
    var d;
    try { d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; } catch (e) { return []; }
    var buckets = {};
    for (var i = 0; i < d.length; i += 4) {
      if (d[i + 3] < 200) continue;
      if (d[i] > 238 && d[i + 1] > 238 && d[i + 2] > 238) continue;      // white paper, not a brand colour
      var k = (d[i] >> 4) + ',' + (d[i + 1] >> 4) + ',' + (d[i + 2] >> 4);
      var b = buckets[k] || (buckets[k] = { n: 0, r: 0, g: 0, b: 0 });
      b.n++; b.r += d[i]; b.g += d[i + 1]; b.b += d[i + 2];
    }
    var list = Object.keys(buckets).map(function (k) { var b = buckets[k]; return { n: b.n, hex: hexOf(b.r / b.n, b.g / b.n, b.b / b.n) }; })
      .sort(function (a, b) { return b.n - a.n; });
    var out = [];
    list.forEach(function (c2) { if (out.length < 6 && out.every(function (h) { return dist(h, c2.hex) > 56; })) out.push(c2.hex); });
    img._sePalette = out;
    return out;
  }
  function themeColours(list) {     // a main colour and an accent from a set of colours
    var usable = list.filter(function (h) { return light(h) < 0.93; });
    if (!usable.length) return null;
    var main = usable.slice().sort(function (a, b) {
      var sa = satur(a) > 0.25 ? 0 : 1, sb = satur(b) > 0.25 ? 0 : 1;
      return sa - sb || light(a) - light(b);
    })[0];
    if (light(main) > 0.6) main = usable.slice().sort(function (a, b) { return light(a) - light(b); })[0];
    var accent = usable.filter(function (h) { return h !== main; }).sort(function (a, b) { return dist(b, main) - dist(a, main); })[0] || main;
    return { primary: main, accent: accent };
  }
  function applyTheme(t) {
    if (!t) { say('Those colours are too light to use for text and borders.'); return; }
    var n = 0;
    each(function (o) {
      var c = o.seRole === 'primary' ? t.primary : o.seRole === 'accent' ? t.accent : null;
      if (!c) return;
      n++;
      if (o.type === 'group') {
        o.getObjects().forEach(function (k) {
          if (k.stroke && k.strokeWidth) k.set('stroke', c);
          if (k.fill && k.fill !== 'transparent' && k.fill !== '' && typeof k.fill === 'string') k.set('fill', c);
        });
      } else {
        if (o.fill && o.fill.colorStops) { o.fill.colorStops[0].color = c; }
        else if (o.fill && o.fill !== 'transparent' && o.type !== 'line') o.set('fill', c);
        if (o.stroke && o.strokeWidth && (o.type === 'line' || !o.fill || o.fill === 'transparent')) o.set('stroke', c);
      }
      o.set('dirty', true);
    });
    canvas.requestRenderAll();
    record();
    say(n ? 'Your colours are on the design: ' + t.primary + ' for the main parts, ' + t.accent + ' for the accents.'
          : 'This design has no template parts to recolour. Select an item and click a colour instead.');
  }
  function addBrand(hex) {
    hex = toHex(hex);
    if (brand.indexOf(hex) !== -1) return;
    brand.unshift(hex);
    brand = brand.slice(0, 16);
    swatches();
  }
  function swatches() {
    $$('[data-swatches]').forEach(function (box) {
      box.textContent = '';
      if (!brand.length) {
        var p = document.createElement('span');
        p.className = 'small text-muted';
        p.textContent = 'No colours yet: pick them from your logo.';
        box.appendChild(p);
        return;
      }
      brand.forEach(function (hex) { box.appendChild(chip(hex, 'Use ' + hex, function () { useColour(hex); })); });
    });
  }
  function chip(hex, label, onClick) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'cdz-chip';
    b.style.background = hex;
    b.title = label;
    b.setAttribute('aria-label', label);
    b.addEventListener('click', onClick);
    return b;
  }
  function showLogoColours(img) {
    var box = $('[data-logo-palette]');
    if (!box) return;
    box.textContent = '';
    var list = img ? logoColours(img) : [];
    list.forEach(function (hex) {
      box.appendChild(chip(hex, 'Add ' + hex + ' to your colours', function () { addBrand(hex); say(hex + ' is in your colours. Click it there to use it.'); }));
    });
    $('[data-act="theme-from-logo"]').disabled = !list.length;
  }

  // ── The panel for what is selected ────────────────────────────────────
  function kind(o) {
    if (!o) return 'none';
    if (o.type === 'activeSelection') return 'multi';
    if (o.type === 'textbox' || o.type === 'i-text' || o.type === 'text') return 'text';
    if (o.type === 'image') return 'image';
    if (o.seQr) return 'qr';
    return 'shape';
  }
  function panel() {
    var o = active();
    var k = kind(o);
    $$('[data-when]').forEach(function (el) {
      var w = el.dataset.when.split(' ');
      el.hidden = !w.some(function (x) {
        return x === k || (x === 'any' && o) || (x === 'none' && !o) || (x === 'single' && o && k !== 'multi')
          || (x === 'placeholder' && o && o.seField) || (x === 'fillable' && (k === 'shape' || k === 'text'));
      });
    });
    if (o && o.type === 'image') showLogoColours(o);
    if (!o) { layers(); return; }
    $$('[data-prop]').forEach(function (input) {
      var v = o.get(input.dataset.prop);
      if (input.type === 'color') input.value = toHex(v);
      else if (v !== undefined && v !== null && typeof v !== 'object') input.value = v;
    });
    var font = $('[data-prop="fontFamily"]');
    if (font) font.disabled = !!o.seField;
    $('[data-shadow]').checked = !!o.shadow;
    $('[data-shadow-opts]').hidden = !o.shadow;
    $$('[data-filter]').forEach(function (b) { b.checked = !!findFilter(o, b.dataset.filter); });
    $$('[data-filter-range]').forEach(function (r) {
      var f = findFilter(o, r.dataset.filterRange);
      r.value = f ? f[r.dataset.filterKey] : 0;
    });
    var tint = findFilter(o, 'BlendColor');
    $('[data-tint]').checked = !!tint;
    if (tint) $('[data-tint-color]').value = toHex(tint.color);
    var grad = o.fill && typeof o.fill === 'object' && o.fill.colorStops;
    $('[data-fill-mode]').value = grad ? 'gradient' : 'solid';
    $('[data-grad-opts]').hidden = !grad;
    if (grad) {
      $('[data-grad-1]').value = toHex(o.fill.colorStops[0].color);
      $('[data-grad-2]').value = toHex(o.fill.colorStops[o.fill.colorStops.length - 1].color);
    }
    $('[data-act="lock"]').textContent = o.lockMovementX ? 'Unlock' : 'Lock';
    layers();
  }
  canvas.on('selection:created', panel);
  canvas.on('selection:updated', panel);
  canvas.on('selection:cleared', panel);

  function change(prop, value) {
    var o = active();
    if (!o) return;
    var items = o.type === 'activeSelection' ? o.getObjects() : [o];
    if (['fontSize', 'strokeWidth', 'rx', 'charSpacing', 'opacity', 'lineHeight'].indexOf(prop) !== -1) value = parseFloat(value) || 0;
    if (prop === 'underline') value = value === 'true' || value === true;
    items.forEach(function (i) {
      if (i.seField && prop === 'fontFamily') return;
      i.set(prop, value);
      if (prop === 'rx') i.set('ry', value);
      if (prop === 'fontFamily') ensureFonts();
      i.setCoords();
    });
    canvas.requestRenderAll();
    record();
  }

  // Gradients on shapes and on the page (UPG-551)
  var DIRS = { across: { x1: 0, y1: 0, x2: 1, y2: 0 }, down: { x1: 0, y1: 0, x2: 0, y2: 1 }, diagonal: { x1: 0, y1: 0, x2: 1, y2: 1 } };
  function gradient(a, b, dir, w, h) {
    if (dir === 'round') {
      return new fabric.Gradient({ type: 'radial', gradientUnits: w ? 'pixels' : 'percentage',
        coords: w ? { x1: w / 2, y1: h / 2, r1: 0, x2: w / 2, y2: h / 2, r2: Math.max(w, h) * 0.6 } : { x1: 0.5, y1: 0.5, r1: 0, x2: 0.5, y2: 0.5, r2: 0.6 },
        colorStops: [{ offset: 0, color: a }, { offset: 1, color: b }] });
    }
    var c = DIRS[dir] || DIRS.across;
    return new fabric.Gradient({ type: 'linear', gradientUnits: w ? 'pixels' : 'percentage',
      coords: w ? { x1: c.x1 * w, y1: c.y1 * h, x2: c.x2 * w, y2: c.y2 * h } : c,
      colorStops: [{ offset: 0, color: a }, { offset: 1, color: b }] });
  }
  function fillFromPanel() {
    var o = active();
    if (!o) return;
    var mode = $('[data-fill-mode]').value;
    $('[data-grad-opts]').hidden = mode !== 'gradient';
    var items = o.type === 'activeSelection' ? o.getObjects() : [o];
    items.forEach(function (i) {
      if (mode === 'gradient') i.set('fill', gradient($('[data-grad-1]').value, $('[data-grad-2]').value, $('[data-grad-dir]').value));
      else i.set('fill', $('[data-grad-1]').value);
      i.set('dirty', true);
    });
    canvas.requestRenderAll();
    record();
  }
  function pageFill() {
    var page = size(), a = $('[data-prop-page="background"]').value;
    if ($('[data-page-grad]').checked) canvas.backgroundColor = gradient(a, $('[data-page-grad-2]').value, $('[data-page-grad-dir]').value, page[0], page[1]);
    else canvas.backgroundColor = a;
    $('[data-page-grad-opts]').hidden = !$('[data-page-grad]').checked;
    canvas.requestRenderAll();
  }

  // ── Shadow ────────────────────────────────────────────────────────────
  function shadowFromPanel() {
    var o = active();
    if (!o) return;
    var items = o.type === 'activeSelection' ? o.getObjects() : [o];
    var on = $('[data-shadow]').checked;
    var off = parseFloat($('[data-shadow-prop="offset"]').value) || 0;
    items.forEach(function (i) {
      i.set('shadow', on ? new fabric.Shadow({ color: $('[data-shadow-prop="color"]').value + '66',
        blur: parseFloat($('[data-shadow-prop="blur"]').value) || 0, offsetX: off, offsetY: off }) : null);
    });
    $('[data-shadow-opts]').hidden = !on;
    canvas.requestRenderAll();
    record();
  }

  // ── Picture looks (filters) ───────────────────────────────────────────
  function findFilter(o, name) {
    return ((o && o.filters) || []).filter(function (f) { return f && f.type === name; })[0];
  }
  function setFilterOn(o, name, on, opts) {
    if (!o || o.type !== 'image') return;
    o.filters = (o.filters || []).filter(function (f) { return f && f.type !== name; });
    if (on) o.filters.push(new fabric.Image.filters[name](opts || {}));
    o.applyFilters();
  }
  function setFilter(name, on, key, value) {
    var o = active();
    if (!o || o.type !== 'image') return;
    var opts = {};
    if (key) opts[key] = parseFloat(value);
    setFilterOn(o, name, on, opts);
    canvas.requestRenderAll();
    record();
  }

  // ── Crop ──────────────────────────────────────────────────────────────
  function startCrop() {
    var o = active();
    if (!o || o.type !== 'image') return;
    if (o.angle) { say('Straighten the picture (rotation 0) before cropping.'); return; }
    stopTool();
    cropTarget = o;
    cropFrame = new fabric.Rect({ left: o.left, top: o.top, width: o.getScaledWidth(), height: o.getScaledHeight(),
      fill: 'rgba(255,255,255,0.15)', stroke: '#dc2626', strokeDashArray: [8, 6], strokeWidth: 2,
      lockRotation: true, hasRotatingPoint: false, excludeFromExport: true, seName: 'Crop box' });
    restoring = true;   // the frame is not part of the design
    canvas.add(cropFrame);
    restoring = false;
    canvas.setActiveObject(cropFrame);
    $('[data-crop-bar]').hidden = false;
  }
  function endCrop(apply) {
    if (!cropFrame) return;
    var o = cropTarget, f = cropFrame;
    if (apply) {
      var fw = f.getScaledWidth(), fh = f.getScaledHeight();
      var left = Math.max(f.left, o.left), top = Math.max(f.top, o.top);
      var right = Math.min(f.left + fw, o.left + o.getScaledWidth());
      var bottom = Math.min(f.top + fh, o.top + o.getScaledHeight());
      if (right > left && bottom > top) {
        o.set({
          cropX: (o.cropX || 0) + (left - o.left) / o.scaleX,
          cropY: (o.cropY || 0) + (top - o.top) / o.scaleY,
          width: (right - left) / o.scaleX, height: (bottom - top) / o.scaleY, left: left, top: top
        });
        o.setCoords();
      }
    }
    restoring = true;
    canvas.remove(f);
    restoring = false;
    cropFrame = cropTarget = null;
    $('[data-crop-bar]').hidden = true;
    canvas.setActiveObject(o);
    canvas.requestRenderAll();
    if (apply) record();
  }
  function resetCrop() {
    var o = active();
    if (!o || o.type !== 'image') return;
    var el = o._originalElement || o.getElement();
    o.set({ cropX: 0, cropY: 0, width: el.naturalWidth || el.width, height: el.naturalHeight || el.height });
    o.setCoords();
    canvas.requestRenderAll();
    record();
  }

  // ── Arrange: align, spread out, order, lock (UPG-549) ─────────────────
  function picked() {        // the selected items, each with its own place on the page
    var o = active();
    if (!o) return null;
    if (o.type !== 'activeSelection') return [o];
    var items = o.getObjects();
    canvas.discardActiveObject();
    return items;
  }
  function reselect(items) {
    if (items.length > 1) canvas.setActiveObject(new fabric.ActiveSelection(items, { canvas: canvas }));
    else if (items[0]) canvas.setActiveObject(items[0]);
    canvas.requestRenderAll();
  }
  function box(o) { return o.getBoundingRect(true, true); }
  function alignItems(how) {
    var items = picked();
    if (!items) return;
    var page = size(), b;
    if (items.length === 1) b = { left: 0, top: 0, width: page[0], height: page[1] };
    else {
      var l = Infinity, t = Infinity, r = -Infinity, btm = -Infinity;
      items.forEach(function (i) { var x = box(i); l = Math.min(l, x.left); t = Math.min(t, x.top); r = Math.max(r, x.left + x.width); btm = Math.max(btm, x.top + x.height); });
      b = { left: l, top: t, width: r - l, height: btm - t };
    }
    items.forEach(function (i) {
      var x = box(i), dx = 0, dy = 0;
      if (how === 'left') dx = b.left - x.left;
      if (how === 'center') dx = b.left + b.width / 2 - (x.left + x.width / 2);
      if (how === 'right') dx = b.left + b.width - (x.left + x.width);
      if (how === 'top') dy = b.top - x.top;
      if (how === 'middle') dy = b.top + b.height / 2 - (x.top + x.height / 2);
      if (how === 'bottom') dy = b.top + b.height - (x.top + x.height);
      i.set({ left: i.left + dx, top: i.top + dy });
      i.setCoords();
    });
    reselect(items);
    record();
  }
  function distribute(axis) {
    var items = picked();
    if (!items) return;
    if (items.length < 3) { reselect(items); say('Select three or more items to spread them out evenly.'); return; }
    var pos = axis === 'h' ? 'left' : 'top', len = axis === 'h' ? 'width' : 'height';
    var sorted = items.slice().sort(function (a, b) { return box(a)[pos] - box(b)[pos]; });
    var first = box(sorted[0]), last = box(sorted[sorted.length - 1]);
    var used = sorted.reduce(function (s, i) { return s + box(i)[len]; }, 0);
    var gap = (last[pos] + last[len] - first[pos] - used) / (sorted.length - 1);
    var cursorAt = first[pos] + first[len] + gap;
    sorted.slice(1, -1).forEach(function (i) {
      var x = box(i);
      i.set(pos, i[pos] + (cursorAt - x[pos]));
      i.setCoords();
      cursorAt += x[len] + gap;
    });
    reselect(items);
    record();
  }
  function centre(axis) { alignItems(axis === 'h' ? 'center' : 'middle'); }
  function order(how) {
    var o = active();
    if (!o) return;
    var items = o.type === 'activeSelection' ? o.getObjects() : [o];
    items.forEach(function (i) {
      if (how === 'front') canvas.bringToFront(i);
      else if (how === 'back') { canvas.sendToBack(i); var v = vignetteItem(); if (v && v !== i) canvas.sendToBack(v); }
      else if (how === 'forward') canvas.bringForward(i);
      else canvas.sendBackwards(i);
    });
    canvas.requestRenderAll();
    record();
  }
  function setLock(o, lock) {
    o.set({ lockMovementX: lock, lockMovementY: lock, lockScalingX: lock, lockScalingY: lock, lockRotation: lock, hasControls: !lock });
  }
  function toggleLock() {
    var o = active();
    if (!o) return;
    var items = o.type === 'activeSelection' ? o.getObjects() : [o];
    var lock = !items[0].lockMovementX;
    items.forEach(function (i) { setLock(i, lock); if (i.seQr) qrControls(i); });
    canvas.requestRenderAll();
    record();
    panel();
    say(lock ? 'Locked: it stays where it is. Unlock it to move it again.' : 'Unlocked.');
  }
  function duplicate() {
    var o = active();
    if (!o) return;
    if (o.seField || o.seQr) { say('The placeholders and the QR code go on the certificate once each.'); return; }
    o.clone(function (copy) { paste(copy, 20); }, EXTRA);
  }
  function paste(copy, offset) {
    canvas.discardActiveObject();
    copy.set({ left: copy.left + offset, top: copy.top + offset, evented: true });
    if (copy.type === 'activeSelection') {
      copy.canvas = canvas;
      var added = [];
      copy.forEachObject(function (i) { if (!i.seField && !i.seQr) { canvas.add(i); added.push(i); } });
      reselect(added);
    } else {
      canvas.add(copy);
      canvas.setActiveObject(copy);
    }
    canvas.requestRenderAll();
  }
  function copySel(cut) {
    var o = active();
    if (!o) return;
    o.clone(function (c) { clipboard = c; }, EXTRA);
    if (cut) remove();
    say(cut ? 'Cut. Press Ctrl+V to put it back.' : 'Copied. Press Ctrl+V to paste.');
  }
  function pasteClip() {
    if (!clipboard) return;
    clipboard.clone(function (c) { paste(c, 24); clipboard.set({ left: clipboard.left + 24, top: clipboard.top + 24 }); }, EXTRA);
  }
  function selectAll() {
    canvas.discardActiveObject();
    var items = canvas.getObjects().filter(function (o) { return o.visible !== false && !o.lockMovementX && o.selectable !== false && !o.excludeFromExport; });
    reselect(items);
  }
  function remove() {
    var o = active();
    if (!o) return;
    var items = o.type === 'activeSelection' ? o.getObjects() : [o];
    canvas.discardActiveObject();
    items.forEach(function (i) { canvas.remove(i); });
    canvas.requestRenderAll();
  }
  function merge() {
    var o = active();
    if (!o || o.type !== 'activeSelection') { say('Select two or more items (Shift+click), then Group.'); return; }
    if (o.getObjects().some(function (i) { return i.seField || i.seQr; })) { say('Placeholders and the QR code stay on their own, so they can be placed exactly.'); return; }
    var group = o.toGroup();
    group.set('seName', 'Group');
    canvas.requestRenderAll();
    record();
  }
  function split() {
    var o = active();
    if (!o || o.type !== 'group' || o.seQr) return;
    o.toActiveSelection();
    canvas.requestRenderAll();
    record();
  }

  // ── Snapping and guides (UPG-549, UPG-556) ────────────────────────────
  canvas.on('object:moving', function (e) {
    var o = e.target;
    guides = [];
    if (!snapOn || !o || (e.e && e.e.altKey)) return;
    var page = size(), near = 6 / canvas.getZoom(), b = box(o);
    var xs = [0, page[0] / 2, page[0]], ys = [0, page[1] / 2, page[1]];
    if (guidesOn) { var m = ptToPx(PRINT_MARGIN_PT); xs.push(m, page[0] - m); ys.push(m, page[1] - m); }
    var members = o.type === 'activeSelection' ? o.getObjects() : [o];
    canvas.getObjects().forEach(function (i) {
      if (members.indexOf(i) !== -1 || i.visible === false || i.excludeFromExport || i.seKind === 'vignette') return;
      var x = box(i);
      xs.push(x.left, x.left + x.width / 2, x.left + x.width);
      ys.push(x.top, x.top + x.height / 2, x.top + x.height);
    });
    function snap(edges, lines) {
      var best = null;
      edges.forEach(function (edge) { lines.forEach(function (l) { var d = l - edge; if (Math.abs(d) <= near && (!best || Math.abs(d) < Math.abs(best.d))) best = { d: d, at: l }; }); });
      return best;
    }
    var sx = snap([b.left, b.left + b.width / 2, b.left + b.width], xs);
    var sy = snap([b.top, b.top + b.height / 2, b.top + b.height], ys);
    if (sx) { o.set('left', o.left + sx.d); guides.push({ x: sx.at }); }
    if (sy) { o.set('top', o.top + sy.d); guides.push({ y: sy.at }); }
    if (sx || sy) o.setCoords();
  });
  canvas.on('mouse:up', function () { if (guides.length) { guides = []; canvas.requestRenderAll(); } });
  canvas.on('after:render', function (e) {
    if (bare || (e && e.ctx && e.ctx !== canvas.contextContainer)) return;
    var ctx = canvas.contextContainer, page = size(), vt = canvas.viewportTransform, z = canvas.getZoom();
    ctx.save();
    ctx.transform(vt[0], vt[1], vt[2], vt[3], vt[4], vt[5]);
    if (guidesOn) {
      var m = ptToPx(PRINT_MARGIN_PT);
      ctx.strokeStyle = 'rgba(220,38,38,0.7)'; ctx.lineWidth = 1 / z; ctx.setLineDash([6 / z, 4 / z]);
      ctx.strokeRect(m, m, page[0] - 2 * m, page[1] - 2 * m);
    }
    if (guides.length) {
      ctx.strokeStyle = '#ec4899'; ctx.lineWidth = 1 / z; ctx.setLineDash([]);
      guides.forEach(function (g) {
        ctx.beginPath();
        if (g.x !== undefined) { ctx.moveTo(g.x, 0); ctx.lineTo(g.x, page[1]); } else { ctx.moveTo(0, g.y); ctx.lineTo(page[0], g.y); }
        ctx.stroke();
      });
    }
    if (cursor && (tool === 'erase' || tool === 'restore')) {
      var r = brushSize() / 2 / z;
      ctx.setLineDash([]);
      ctx.lineWidth = 1.5 / z; ctx.strokeStyle = '#ffffff';
      ctx.beginPath(); ctx.arc(cursor.x, cursor.y, r, 0, Math.PI * 2); ctx.stroke();
      ctx.lineWidth = 1 / z; ctx.strokeStyle = tool === 'erase' ? '#dc2626' : '#16a34a';
      ctx.beginPath(); ctx.arc(cursor.x, cursor.y, r, 0, Math.PI * 2); ctx.stroke();
      if (brushSoft() > 0.05) {
        ctx.setLineDash([3 / z, 3 / z]);
        ctx.beginPath(); ctx.arc(cursor.x, cursor.y, r * clamp(1 - brushSoft(), 0.05, 1), 0, Math.PI * 2); ctx.stroke();
      }
    }
    ctx.restore();
  });

  // ── Layers ────────────────────────────────────────────────────────────
  function layerName(o) {
    if (o.seName) return o.seName;
    if (o.text) return o.text.slice(0, 30);
    return o.type;
  }
  function layers() {
    var list = $('[data-layers]');
    if (!list || restoring) return;
    var current = active();
    var objs = canvas.getObjects().filter(function (o) { return !o.excludeFromExport; });
    list.textContent = '';
    objs.slice().reverse().forEach(function (o) {
      var li = document.createElement('li');
      if (current === o || (current && current.type === 'activeSelection' && current.contains(o))) li.className = 'is-active';
      var name = document.createElement('button');
      name.type = 'button';
      name.className = 'cdz-layer-name';
      name.textContent = (o.visible === false ? '(hidden) ' : '') + layerName(o);
      name.title = 'Select. Double-click to rename.';
      name.addEventListener('click', function (e) {
        if (e.shiftKey && current && current !== o) {
          var items = current.type === 'activeSelection' ? current.getObjects().concat([o]) : [current, o];
          canvas.discardActiveObject();
          reselect(items);
        } else { canvas.setActiveObject(o); canvas.requestRenderAll(); }
        panel();
      });
      name.addEventListener('dblclick', function () {
        var n = window.prompt('Name this layer', layerName(o));
        if (n) { o.set('seName', String(n).slice(0, 60)); record(); }
      });
      li.appendChild(name);
      [['▲', 'Bring forward', function () { canvas.bringForward(o); }],
       ['▼', 'Send backward', function () { canvas.sendBackwards(o); }],
       [o.visible === false ? '◌' : '●', o.visible === false ? 'Show' : 'Hide', function () { o.set('visible', o.visible === false); }],
       [o.lockMovementX ? '🔒' : '🔓', o.lockMovementX ? 'Unlock' : 'Lock', function () { setLock(o, !o.lockMovementX); if (o.seQr) qrControls(o); }]].forEach(function (b) {
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'cdz-mini';
        btn.textContent = b[0];
        btn.title = b[1];
        btn.setAttribute('aria-label', b[1] + ': ' + layerName(o));
        btn.addEventListener('click', function () { b[2](); canvas.requestRenderAll(); record(); });
        li.appendChild(btn);
      });
      list.appendChild(li);
    });
  }

  // ── Preview with each person's details ────────────────────────────────
  function showPerson(i) {
    var people = PEOPLE.length ? PEOPLE : [SAMPLES];
    previewIndex = (i + people.length) % people.length;
    var person = people[previewIndex];
    canvas.getObjects().forEach(function (o) {
      if (!o.seField) return;
      if (!originals.has(o)) originals.set(o, { text: o.text, fontSize: o.fontSize });
      var base = originals.get(o);
      o.set({ text: String(person[o.seField] || ''), fontSize: base.fontSize });
      // Too wide for the box: shrink, as the printed certificate does
      while (o.fontSize > 8 && o.textLines && o.textLines.length > 1 && o.fontSize > base.fontSize * 0.6) {
        o.set('fontSize', o.fontSize - 1);
      }
    });
    $('[data-person-label]').textContent = PEOPLE.length
      ? (previewIndex + 1) + ' of ' + PEOPLE.length + ': ' + (person.name || '')
      : 'Nobody has registered yet, so this shows sample details.';
    canvas.requestRenderAll();
  }
  function togglePreview(btn) {
    var on = btn.getAttribute('aria-pressed') !== 'true';
    btn.setAttribute('aria-pressed', String(on));
    $('[data-preview-bar]').hidden = !on;
    if (on) {
      stopTool();
      originals = new Map();
      restoring = true;
      showPerson(0);
      step(2);
    } else if (originals) {
      originals.forEach(function (v, o) { o.set({ text: v.text, fontSize: v.fontSize }); });
      originals = null;
      restoring = false;
      canvas.requestRenderAll();
    }
  }
  function endPreview() {
    var b = $('[data-act="preview"]');
    if (b.getAttribute('aria-pressed') === 'true') togglePreview(b);
  }

  // ── Steps: design, check with names, save, issue (UPG-546) ────────────
  function step(n, done) {
    $$('[data-step]').forEach(function (li) {
      var k = +li.dataset.step;
      if (k < n || (done && k === n)) li.classList.add('is-done');
      if (k === n) li.classList.add('is-current'); else li.classList.remove('is-current');
    });
  }

  // ── Save ──────────────────────────────────────────────────────────────
  function boxes() {
    var out = {};
    canvas.getObjects().forEach(function (o) {
      if (!o.seField) return;
      out[o.seField] = {
        left: o.left, top: o.top, width: o.getScaledWidth(), height: o.getScaledHeight(),
        fontSize: o.fontSize * (o.scaleY || 1), fill: toHex(o.fill), textAlign: o.textAlign, fontWeight: String(o.fontWeight)
      };
    });
    return out;
  }
  function qrBox() {
    var q = qrItem();
    if (!q || q.visible === false) return null;
    var page = size(), b = box(q), side = q.seQrSide * q.scaleX;
    return { x: +(b.left / page[0] * 100).toFixed(2), y: +(b.top / page[1] * 100).toFixed(2), size: +(side / page[0] * 100).toFixed(2) };
  }
  function render(opts) {          // the page as an image: for saving (no placeholders) or a proof
    var hidden = [];
    canvas.discardActiveObject();
    if (opts.forPrint) {
      canvas.getObjects().forEach(function (o) { if ((o.seField || o.seQr) && o.visible !== false) { o.visible = false; hidden.push(o); } });
    }
    var page = size();
    var multiplier = (orientation === 'landscape' ? EXPORT_LONG_SIDE / page[0] : EXPORT_LONG_SIDE / page[1]) / canvas.getZoom();
    var bg = canvas.backgroundColor;
    if (opts.forPrint || opts.format === 'jpeg') {
      if (!bg || bg === 'transparent') canvas.backgroundColor = '#ffffff';
    }
    bare = true;
    var url = canvas.toDataURL({ format: opts.format || 'jpeg', quality: 0.9, multiplier: multiplier });
    bare = false;
    canvas.backgroundColor = bg;
    hidden.forEach(function (o) { o.visible = true; });
    canvas.requestRenderAll();
    return url;
  }
  function pageImage() { return render({ forPrint: true }); }
  function save(btn) {
    stopTool();
    if (cropFrame) endCrop(false);
    endPreview();
    var placed = boxes();
    if (!placed.name) { say('Add the Name placeholder first (under Fields): it marks where each person\'s name goes.'); return; }
    btn.disabled = true;
    say('Saving…');
    var body = JSON.stringify({ page: pageImage(), boxes: placed, canvasWidth: size()[0], qrBox: qrBox(), qrCorner: 'br',
      layout: { orientation: orientation, canvas: canvas.toJSON(EXTRA), brand: brand } });
    fetch(BASE + '/designer', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: body
    }).then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        btn.disabled = false;
        if (res.ok && res.d.ok) {
          changed = false;
          store(STORE, null);
          var now = new Date();
          say('Saved at ' + now.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) + '. Next, issue the certificates.');
          var issue = $('[data-issue-link]');
          issue.href = res.d.next;
          issue.classList.remove('disabled');
          issue.removeAttribute('aria-disabled');
          var printed = $('[data-printed-link]');
          printed.href = BASE + '/preview.png?at=' + now.getTime();
          printed.hidden = false;
          step(4);
          versionsLoaded = false;
        } else { say(res.d.error || 'Could not save. Try again.'); }
      })
      .catch(function () { say('Could not reach the server. Your design is still here; try Save again.'); btn.disabled = false; });
  }

  // ── Saved versions (UPG-555) ──────────────────────────────────────────
  var versionsLoaded = false;
  function loadVersions() {
    if (versionsLoaded) return;
    var list = $('[data-versions]');
    list.textContent = '';
    var wait = document.createElement('li');
    wait.className = 'dropdown-item-text small text-muted';
    wait.textContent = 'Loading…';
    list.appendChild(wait);
    fetch(BASE + '/designer/versions.json', { credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        versionsLoaded = true;
        list.textContent = '';
        var items = (d && d.versions) || [];
        if (!items.length) {
          var none = document.createElement('li');
          none.className = 'dropdown-item-text small text-muted';
          none.textContent = 'Nothing saved yet. Each Save is kept here (the last 10).';
          list.appendChild(none);
          return;
        }
        items.forEach(function (v, i) {
          var li = document.createElement('li');
          var b = document.createElement('button');
          b.type = 'button';
          b.className = 'dropdown-item small';
          var when = v.saved_at ? new Date(v.saved_at) : null;
          b.textContent = (when && !isNaN(when) ? when.toLocaleString([], { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : 'Saved')
            + (v.saved_by ? ' · ' + v.saved_by : '') + (i === 0 ? ' (latest)' : '');
          b.addEventListener('click', function () { openVersion(v.id); });
          li.appendChild(b);
          list.appendChild(li);
        });
      })
      .catch(function () { versionsLoaded = false; list.textContent = ''; say('Could not load the saved versions.'); });
  }
  function openVersion(id) {
    fetch(BASE + '/designer/layout.json?version=' + encodeURIComponent(id), { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('none'); return r.json(); })
      .then(function (layout) {
        restore(JSON.stringify({ o: layout.orientation || 'landscape', c: layout.canvas || {}, b: layout.brand || brand }), function () {
          record();
          say('Opened that saved version. Undo goes back to what you had; Save keeps it.');
        });
      })
      .catch(function () { say('That version could not be opened.'); });
  }

  // ── Export: a picture or a PDF proof (UPG-556) ────────────────────────
  function download(url, name) {
    var a = document.createElement('a');
    a.href = url; a.download = name; a.rel = 'noopener';
    document.body.appendChild(a);
    a.click();
    a.remove();
  }
  function exportPng() {
    download(render({ format: 'png' }), 'certificate.png');
    say('Downloaded certificate.png at print quality (300 dpi). Placeholders show ' + (originals ? 'this person\'s details.' : 'sample details.'));
  }
  function exportPdf(paper, margin) {
    say('Making the PDF…');
    fetch(BASE + '/designer/proof.pdf', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ page: render({ format: 'jpeg' }), paper: paper, margin: !!margin })
    }).then(function (r) {
      if (!r.ok) return r.json().then(function (d) { throw new Error(d.error || 'failed'); });
      return r.blob();
    }).then(function (blob) {
      var url = URL.createObjectURL(blob);
      download(url, 'certificate-proof-' + paper + '.pdf');
      setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
      say('Downloaded the PDF proof. Print it at 100% (actual size) to check it.');
    }).catch(function (err) { say(err && err.message && err.message !== 'failed' ? err.message : 'Could not make the PDF. Try again.'); });
  }

  // ── Help, first-time hints, the copy kept in this browser ─────────────
  function help() {
    var d = $('[data-help]');
    if (d.showModal) { if (!d.open) d.showModal(); } else d.setAttribute('open', '');
  }
  function hints() {
    var h = $('[data-hints]');
    if (h && !stored('se-cdz-hints-v1')) h.hidden = false;
  }
  function offerRestore() {
    var raw = stored(STORE), saved;
    if (!raw) return;
    try { saved = JSON.parse(raw); } catch (e) { store(STORE, null); return; }
    var savedAt = Date.parse(root.dataset.savedAt || '') || 0;
    if (!saved || !saved.state || saved.at <= savedAt || saved.state === history[history.length - 1]) { store(STORE, null); return; }
    var bar = $('[data-restore]');
    $('[data-restore-when]').textContent = new Date(saved.at).toLocaleString([], { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
    bar.hidden = false;
    $('[data-act="restore-local"]').onclick = function () { bar.hidden = true; restore(saved.state, function () { record(); say('Your unsaved changes are back. Save to keep them.'); }); };
    $('[data-act="discard-local"]').onclick = function () { bar.hidden = true; store(STORE, null); };
  }

  // ── Wiring ────────────────────────────────────────────────────────────
  function showTab(name) {
    $$('[data-tab]').forEach(function (t) { var on = t.dataset.tab === name; t.setAttribute('aria-selected', String(on)); t.classList.toggle('active', on); });
    $$('[data-tab-panel]').forEach(function (p) { p.hidden = p.dataset.tabPanel !== name; });
    if (name === 'templates') thumbs();
    if (name === 'text') ensureFonts(true);
  }
  function flipOrientation() {
    orientation = orientation === 'landscape' ? 'portrait' : 'landscape';
    $('[data-orientation-label]').textContent = orientation === 'landscape' ? 'Landscape' : 'Portrait';
    var v = vignetteItem(), page = size();
    if (v) v.set({ width: page[0], height: page[1], fill: vignetteFill(page[0], page[1], $('[data-vignette-color]').value, parseFloat($('[data-vignette-strength]').value) || 0.35) });
    if (canvas.backgroundColor && canvas.backgroundColor.colorStops) pageFill();
    fit();
    if (!$('[data-tab-panel="templates"]').hidden) thumbs();
    record();
  }
  var ACTS = {
    text: function () { place(text('Your text here')); },
    heading: function () { place(text('Heading', { fontSize: 44, fontWeight: 'bold', fill: NAVY, seName: 'Heading', seRole: 'primary' })); },
    subheading: function () { place(text('SUBHEADING', { fontSize: 22, charSpacing: 300, fill: GOLD, seName: 'Subheading', seRole: 'accent' })); },
    'text-kn': function () { place(text('ಪ್ರಮಾಣ ಪತ್ರ', { fontSize: 44, fontFamily: 'Noto Sans Kannada', fontWeight: 'bold', fill: NAVY, seName: 'Kannada text' })); },
    'text-hi': function () { place(text('प्रमाण पत्र', { fontSize: 44, fontFamily: 'Noto Sans Devanagari', fontWeight: 'bold', fill: NAVY, seName: 'Hindi text' })); },
    signature: function () {
      var page = size(), x = page[0] / 2 - 110, y = page[1] * 0.78;
      var items = [line(x, y, 220, INK, 1.5, { seName: 'Signature line' }),
        at(text('Name', { fontSize: 17, width: 220, fontWeight: 'bold', seName: 'Signature name' }), x, y + 8),
        at(text('Designation', { fontSize: 14, width: 220, fill: '#4b5563', seName: 'Signature title' }), x, y + 32)];
      canvas.discardActiveObject();
      items.forEach(function (i) { canvas.add(i); });
      reselect(items);
      say('Drag the signature block into place. Add a picture of the signature from Logos & pictures.');
    },
    placeholder: function (b) { addPlaceholder(b.dataset.field); },
    qr: addQr,
    template: function (b) {
      var had = canvas.getObjects().length > 0;
      template(b.dataset.template);
      if (had) say('Started from the ' + (TEMPLATES[b.dataset.template] || {}).name + ' template. Undo (Ctrl+Z) brings back what you had.');
    },
    orientation: flipOrientation,
    undo: undo, redo: redo,
    preview: function (b) { togglePreview(b); },
    'prev-person': function () { showPerson(previewIndex - 1); },
    'next-person': function () { showPerson(previewIndex + 1); },
    save: function (b) { save(b); },
    crop: startCrop,
    'crop-apply': function () { endCrop(true); },
    'crop-cancel': function () { endCrop(false); },
    'crop-reset': resetCrop,
    erase: function (b) { setTool('erase', b); },
    restore: function (b) { setTool('restore', b); },
    'tap-remove': function (b) { setTool('tap', b); },
    eyedropper: function (b) { setTool('pick', b); },
    'tool-done': stopTool,
    'erase-reset': restoreAll,
    'remove-bg': removeBackground,
    'theme-from-logo': function () {
      var o = active();
      var list = o && o.type === 'image' ? logoColours(o) : [];
      list.forEach(addBrand);
      applyTheme(themeColours(list));
    },
    'theme-apply': function () { applyTheme(themeColours(brand)); },
    'add-colour': function () { addBrand($('[data-new-colour]').value); },
    'center-h': function () { centre('h'); },
    'center-v': function () { centre('v'); },
    align: function (b) { alignItems(b.dataset.how); },
    distribute: function (b) { distribute(b.dataset.axis); },
    front: function () { order('front'); }, back: function () { order('back'); },
    forward: function () { order('forward'); }, backward: function () { order('backward'); },
    lock: toggleLock,
    duplicate: duplicate,
    group: merge, ungroup: split,
    delete: remove,
    vignette: edgeShading,
    'zoom-in': function () { zoomBy(1.2); },
    'zoom-out': function () { zoomBy(1 / 1.2); },
    'zoom-fit': function () { zoomTo(null); },
    snap: function (b) { snapOn = !snapOn; b.setAttribute('aria-pressed', String(snapOn)); say(snapOn ? 'Snapping on: items line up with the page and each other. Hold Alt to move freely.' : 'Snapping off.'); },
    guides: function (b) { guidesOn = !guidesOn; b.setAttribute('aria-pressed', String(guidesOn)); canvas.requestRenderAll(); say(guidesOn ? 'The red dashed line is the print-safe edge: keep text inside it. It is not printed.' : ''); },
    versions: loadVersions,
    'export-png': exportPng,
    'export-pdf': function (b) { exportPdf(b.dataset.paper, b.dataset.margin === '1'); },
    help: help,
    'help-close': function () { var d = $('[data-help]'); if (d.close) d.close(); else d.removeAttribute('open'); },
    'hints-close': function () { $('[data-hints]').hidden = true; store('se-cdz-hints-v1', '1'); },
    tab: function (b) { showTab(b.dataset.tab); }
  };
  ['rect', 'circle', 'triangle', 'star', 'line', 'divider', 'frame', 'corners', 'ribbon', 'badge', 'seal'].forEach(function (k) {
    ACTS[k] = function () { shape(k); };
  });
  root.addEventListener('click', function (e) {
    var b = e.target.closest('[data-act]');
    if (b && b.dataset.act && ACTS[b.dataset.act]) {
      if (b.dataset.act !== 'save' && b.dataset.act !== 'preview' && b.dataset.act.indexOf('person') === -1 && b.dataset.act.indexOf('export') === -1
          && ['help', 'help-close', 'hints-close', 'tab', 'versions', 'zoom-in', 'zoom-out', 'zoom-fit', 'snap', 'guides'].indexOf(b.dataset.act) === -1) endPreview();
      ACTS[b.dataset.act](b);
      return;
    }
    var t = e.target.closest('[data-toggle-prop]');
    if (t && active()) {
      var on = String(active().get(t.dataset.toggleProp)) === t.dataset.on;
      change(t.dataset.toggleProp, on ? t.dataset.off : t.dataset.on);
      return;
    }
    var sp = e.target.closest('[data-set-prop]');
    if (sp) change(sp.dataset.setProp, sp.dataset.value);
  });
  $$('[data-prop]').forEach(function (input) {
    input.addEventListener(input.type === 'range' || input.type === 'color' ? 'input' : 'change', function () { change(input.dataset.prop, input.value); });
  });
  $('[data-prop-page="background"]').addEventListener('input', pageFill);
  $('[data-prop-page="background"]').addEventListener('change', record);
  $$('[data-page-grad], [data-page-grad-2], [data-page-grad-dir]').forEach(function (el) {
    el.addEventListener('input', pageFill); el.addEventListener('change', function () { pageFill(); record(); });
  });
  $$('[data-fill-mode], [data-grad-1], [data-grad-2], [data-grad-dir]').forEach(function (el) { el.addEventListener('change', fillFromPanel); });
  $$('[data-vignette-color], [data-vignette-strength]').forEach(function (el) { el.addEventListener('change', function () { if (vignetteItem()) edgeShading(); }); });
  $$('[data-act-file]').forEach(function (input) {
    input.addEventListener('change', function () {
      var file = input.files && input.files[0];
      input.value = '';
      readFile(file, input.dataset.actFile === 'background' ? setBackgroundImage : addImage);
    });
  });
  stage.addEventListener('dragover', function (e) { e.preventDefault(); stage.classList.add('is-drop'); });
  stage.addEventListener('dragleave', function () { stage.classList.remove('is-drop'); });
  stage.addEventListener('drop', function (e) {
    e.preventDefault();
    stage.classList.remove('is-drop');
    var file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    readFile(file, addImage);
  });
  document.addEventListener('paste', function (e) {
    var t = e.target || {};
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(t.tagName || '') || (active() && active().isEditing)) return;
    var items = (e.clipboardData && e.clipboardData.files) || [];
    if (items[0] && /^image\//.test(items[0].type)) { e.preventDefault(); readFile(items[0], addImage); }
  });
  $('[data-shadow]').addEventListener('change', shadowFromPanel);
  $$('[data-shadow-prop]').forEach(function (i) { i.addEventListener('change', shadowFromPanel); });
  $$('[data-filter]').forEach(function (b) { b.addEventListener('change', function () { setFilter(b.dataset.filter, b.checked); }); });
  $$('[data-filter-range]').forEach(function (r) {
    r.addEventListener('change', function () { setFilter(r.dataset.filterRange, parseFloat(r.value) !== 0, r.dataset.filterKey, r.value); });
  });
  function tintFromPanel() {
    var o = active();
    if (!o || o.type !== 'image') return;
    setFilterOn(o, 'BlendColor', $('[data-tint]').checked, { color: $('[data-tint-color]').value, mode: 'tint', alpha: 1 });
    canvas.requestRenderAll();
    record();
  }
  $('[data-tint]').addEventListener('change', tintFromPanel);
  $('[data-tint-color]').addEventListener('change', function () { if ($('[data-tint]').checked) tintFromPanel(); });
  $('[data-eraser-size]').addEventListener('input', function () { canvas.requestRenderAll(); });

  document.addEventListener('keydown', function (e) {
    var o = active();
    var typing = /^(INPUT|SELECT|TEXTAREA)$/.test((e.target || {}).tagName || '') || (o && o.isEditing);
    if (e.key === ' ' && !typing) { if (!spaceDown) { spaceDown = true; stage.classList.add('is-panning'); } e.preventDefault(); return; }
    if (typing) return;
    var mod = e.ctrlKey || e.metaKey, k = (e.key || '').toLowerCase();
    var go = function (fn) { e.preventDefault(); fn(); };
    if (e.key === 'Escape') { if (tool) stopTool(); else if (cropFrame) endCrop(false); else { canvas.discardActiveObject(); canvas.requestRenderAll(); } }
    else if (mod && k === 'z') go(e.shiftKey ? redo : undo);
    else if (mod && k === 'y') go(redo);
    else if (mod && k === 's') go(function () { save($('[data-act="save"]')); });
    else if (mod && k === 'c') go(function () { copySel(false); });
    else if (mod && k === 'x') go(function () { copySel(true); });
    else if (mod && k === 'v') { if (clipboard) go(pasteClip); }
    else if (mod && k === 'a') go(selectAll);
    else if (mod && k === 'd') go(duplicate);
    else if (mod && k === 'g') go(e.shiftKey ? split : merge);
    else if (mod && k === 'l') go(toggleLock);
    else if (mod && (k === '=' || k === '+')) go(function () { zoomBy(1.2); });
    else if (mod && k === '-') go(function () { zoomBy(1 / 1.2); });
    else if (mod && k === '0') go(function () { zoomTo(null); });
    else if (!mod && (e.key === ']' || e.key === '}')) go(function () { order(e.shiftKey || e.key === '}' ? 'front' : 'forward'); });
    else if (!mod && (e.key === '[' || e.key === '{')) go(function () { order(e.shiftKey || e.key === '{' ? 'back' : 'backward'); });
    else if (!mod && e.key === '?') go(help);
    else if (!mod && k === 'e' && o && o.type === 'image') go(function () { setTool('erase'); });
    else if ((e.key === 'Delete' || e.key === 'Backspace') && o) go(remove);
    else if (o && /^Arrow/.test(e.key) && !o.lockMovementX) {
      e.preventDefault();
      var stepPx = e.shiftKey ? 10 : 1;
      [o].forEach(function (i) {
        if (e.key === 'ArrowLeft') i.left -= stepPx;
        if (e.key === 'ArrowRight') i.left += stepPx;
        if (e.key === 'ArrowUp') i.top -= stepPx;
        if (e.key === 'ArrowDown') i.top += stepPx;
        i.setCoords();
      });
      canvas.requestRenderAll();
      record();
    }
  });
  document.addEventListener('keyup', function (e) { if (e.key === ' ') { spaceDown = false; pan = null; stage.classList.remove('is-panning'); } });

  // ── Start: the saved layout, or the classic one ───────────────────────
  function started() {
    history = [snapshot()];
    loaded = true;
    swatches();
    offerRestore();
    hints();
  }
  fit();
  showTab(root.dataset.hasLayout ? 'text' : 'templates');
  if (root.dataset.hasLayout) {
    fetch(BASE + '/designer/layout.json', { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('none'); return r.json(); })
      .then(function (layout) {
        restore(JSON.stringify({ o: layout.orientation || 'landscape', c: layout.canvas || {}, b: layout.brand || [] }), started);
      })
      .catch(function () { template('classic'); started(); });
  } else {
    template('classic');
    started();
  }
  window.SE_Designer = {
    canvas: canvas, boxes: boxes, qrBox: qrBox, template: template, templates: Object.keys(TEMPLATES),
    brushStroke: brushStroke, setTool: setTool, stopTool: stopTool, tool: function () { return tool; },
    removeBackground: removeBackground, logoColours: logoColours, themeColours: themeColours, applyTheme: applyTheme,
    brand: function () { return brand.slice(); }, addBrand: addBrand, align: alignItems, distribute: distribute,
    zoomTo: zoomTo, render: render, workOf: workOf
  };
})();
