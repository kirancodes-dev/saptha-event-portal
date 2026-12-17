/*
 * The certificate designer (UPG-532), on Fabric.js 5.3.0 (static/vendor/fabric).
 *
 * The organiser lays out the certificate on an A4 page: text and headings,
 * logos and pictures (crop, erase, black and white, brightness...), shapes and
 * border frames, shadows and outlines, layers, merge and split, undo and redo.
 * Placeholders (Name, Team, USN, College) mark where each person's details go.
 *
 * Save sends three things to the server: the page as one A4 JPEG without the
 * placeholders, where each placeholder sits, and the editable layout so the
 * design opens again as it was left. From there, certificates are issued in
 * bulk the usual way (services_certificate_design and services_certificate).
 */
(function () {
  'use strict';
  var root = document.getElementById('cdz');
  if (!root || !window.fabric) return;

  var EVENT_ID = root.dataset.event;
  var PEOPLE = JSON.parse(document.getElementById('cdz-people').textContent || '[]');
  var SAMPLES = JSON.parse(document.getElementById('cdz-samples').textContent || '{}');
  var LABELS = JSON.parse(document.getElementById('cdz-labels').textContent || '{}');
  var A4 = { landscape: [1123, 794], portrait: [794, 1123] };
  var EXPORT_LONG_SIDE = 3508;          // A4 at 300 dpi
  var PLACEHOLDER_FONT = 'Noto Sans';   // what certificate_pdf prints the names in
  var EXTRA = ['seField', 'seName', 'selectable', 'evented', 'lockMovementX', 'lockMovementY', 'visible'];

  var orientation = 'landscape';
  var stage = root.querySelector('[data-stage]');
  var canvas = new fabric.Canvas('cdz-canvas', { preserveObjectStacking: true, backgroundColor: '#ffffff' });
  var status = root.querySelector('[data-status]');
  var history = [], future = [], restoring = false;
  var cropFrame = null, cropTarget = null, eraseTarget = null;
  var previewIndex = -1;

  function $(sel, scope) { return (scope || root).querySelector(sel); }
  function $$(sel, scope) { return Array.prototype.slice.call((scope || root).querySelectorAll(sel)); }
  function say(text) { if (status) status.textContent = text; }
  function size() { return A4[orientation]; }
  function active() { return canvas.getActiveObject(); }

  // ── Page size and zoom ─────────────────────────────────────────────────
  function fit() {
    var page = size();
    var room = Math.max(stage.clientWidth - 24, 200);
    var zoom = Math.min(room / page[0], 1.2);
    canvas.setDimensions({ width: Math.round(page[0] * zoom), height: Math.round(page[1] * zoom) });
    canvas.setZoom(zoom);
    canvas.requestRenderAll();
  }
  window.addEventListener('resize', fit);

  // ── History (undo / redo) ─────────────────────────────────────────────
  function snapshot() { return JSON.stringify({ o: orientation, c: canvas.toJSON(EXTRA) }); }
  function record() {
    if (restoring) return;
    history.push(snapshot());
    if (history.length > 60) history.shift();
    future = [];
    layers();
  }
  function restore(state, done) {
    restoring = true;
    var data = JSON.parse(state);
    orientation = data.o || 'landscape';
    $('[data-orientation-label]').textContent = orientation === 'landscape' ? 'Landscape' : 'Portrait';
    fit();
    canvas.loadFromJSON(data.c, function () {
      canvas.requestRenderAll();
      restoring = false;
      layers();
      if (done) done();
    });
  }
  canvas.on('object:added', record);
  canvas.on('object:modified', record);
  canvas.on('object:removed', record);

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
    return obj;
  }

  function text(value, opts) {
    return new fabric.Textbox(value, Object.assign({
      width: 520, fontSize: 24, fontFamily: 'Georgia', fill: '#1f2a44', textAlign: 'center', seName: 'Text'
    }, opts || {}));
  }

  function placeholder(field, opts) {
    var label = LABELS[field] || field;
    return text(SAMPLES[field] || label, Object.assign({
      seField: field, seName: label + ' placeholder', fontFamily: PLACEHOLDER_FONT,
      fontSize: field === 'name' ? 44 : 20, fontWeight: field === 'name' ? 'bold' : 'normal',
      width: field === 'name' ? 640 : 480, backgroundColor: 'rgba(37,99,235,0.08)',
      lockRotation: true, lockScalingFlip: true, hasRotatingPoint: false
    }, opts || {}));
  }

  function addPlaceholder(field) {
    var existing = canvas.getObjects().filter(function (o) { return o.seField === field; })[0];
    if (existing) { canvas.setActiveObject(existing); canvas.requestRenderAll(); say((LABELS[field] || field) + ' is already on the certificate.'); return; }
    place(placeholder(field), field === 'name' ? { top: size()[1] * 0.45 } : undefined);
  }

  function shape(kind) {
    var page = size();
    if (kind === 'rect') return place(new fabric.Rect({ width: 220, height: 120, fill: '#c9a227', rx: 6, ry: 6, seName: 'Rectangle' }));
    if (kind === 'circle') return place(new fabric.Circle({ radius: 60, fill: '#1f3a6e', seName: 'Circle' }));
    if (kind === 'line') return place(new fabric.Line([0, 0, 300, 0], { stroke: '#1f2a44', strokeWidth: 2, seName: 'Line' }));
    if (kind === 'frame') return place(new fabric.Rect({ width: page[0] - 60, height: page[1] - 60, fill: 'transparent',
      stroke: '#1f3a6e', strokeWidth: 10, rx: 4, ry: 4, seName: 'Border frame' }), { left: 30, top: 30 });
    if (kind === 'seal') {
      var ring = new fabric.Circle({ radius: 56, fill: '#c9a227', stroke: '#8a6d12', strokeWidth: 4, originX: 'center', originY: 'center' });
      var label = new fabric.Text('SEAL', { fontSize: 22, fontFamily: 'Georgia', fontWeight: 'bold', fill: '#fff', originX: 'center', originY: 'center' });
      return place(new fabric.Group([ring, label], { seName: 'Seal' }));
    }
  }

  function readFile(input, then) {
    var file = input.files && input.files[0];
    input.value = '';
    if (!file) return;
    if (file.size > 6 * 1024 * 1024) { say('That picture is over 6 MB. Use a smaller one.'); return; }
    var reader = new FileReader();
    reader.onload = function () { then(String(reader.result)); };
    reader.readAsDataURL(file);
  }

  function addImage(url) {
    fabric.Image.fromURL(url, function (img) {
      var page = size();
      var scale = Math.min(1, (page[0] * 0.3) / img.width, (page[1] * 0.3) / img.height);
      img.set({ scaleX: scale, scaleY: scale, seName: 'Picture' });
      place(img);
    });
  }

  function setBackgroundImage(url) {
    fabric.Image.fromURL(url, function (img) {
      var page = size();
      img.set({ scaleX: page[0] / img.width, scaleY: page[1] / img.height, left: 0, top: 0, seName: 'Page picture' });
      canvas.setBackgroundImage(img, function () { canvas.requestRenderAll(); record(); });
    });
  }

  // ── Starting layouts ──────────────────────────────────────────────────
  function template(name) {
    restoring = true;   // one undo step for the whole layout
    canvas.getObjects().slice().forEach(function (o) { canvas.remove(o); });
    canvas.setBackgroundImage(null, function () {});
    var page = size(), w = page[0], h = page[1];
    var add = function (o, at) { place(o, at); };
    canvas.backgroundColor = '#ffffff';
    if (name === 'classic') {
      canvas.backgroundColor = '#fffdf6';
      add(new fabric.Rect({ width: w - 40, height: h - 40, fill: 'transparent', stroke: '#1f3a6e', strokeWidth: 14, seName: 'Outer border' }), { left: 20, top: 20 });
      add(new fabric.Rect({ width: w - 84, height: h - 84, fill: 'transparent', stroke: '#c9a227', strokeWidth: 3, seName: 'Inner border' }), { left: 42, top: 42 });
      add(text('CERTIFICATE', { fontSize: 54, fontWeight: 'bold', charSpacing: 300, width: w - 200, fill: '#1f3a6e', seName: 'Title' }), { left: 100, top: h * 0.14 });
      add(text('OF PARTICIPATION', { fontSize: 22, charSpacing: 400, width: w - 200, fill: '#c9a227', seName: 'Subtitle' }), { left: 100, top: h * 0.25 });
      add(text('This is to certify that', { fontSize: 20, fontStyle: 'italic', width: w - 200, seName: 'Line' }), { left: 100, top: h * 0.34 });
      add(placeholder('name', { width: w * 0.6 }), { left: w * 0.2, top: h * 0.42 });
      add(new fabric.Line([0, 0, w * 0.5, 0], { stroke: '#c9a227', strokeWidth: 2, seName: 'Rule' }), { left: w * 0.25, top: h * 0.54 });
      add(text('has taken part in the event', { fontSize: 20, width: w - 200, seName: 'Line' }), { left: 100, top: h * 0.58 });
      add(new fabric.Line([0, 0, 200, 0], { stroke: '#1f2a44', strokeWidth: 1.5, seName: 'Signature line' }), { left: w * 0.14, top: h * 0.80 });
      add(text('Coordinator', { fontSize: 16, width: 200, seName: 'Signature name' }), { left: w * 0.14, top: h * 0.81 });
      add(new fabric.Line([0, 0, 200, 0], { stroke: '#1f2a44', strokeWidth: 1.5, seName: 'Signature line' }), { left: w * 0.68, top: h * 0.80 });
      add(text('Principal', { fontSize: 16, width: 200, seName: 'Signature name' }), { left: w * 0.68, top: h * 0.81 });
    } else if (name === 'modern') {
      add(new fabric.Rect({ width: w * 0.18, height: h, fill: '#1f3a6e', seName: 'Side band' }), { left: 0, top: 0 });
      add(new fabric.Rect({ width: 8, height: h, fill: '#c9a227', seName: 'Gold stripe' }), { left: w * 0.18, top: 0 });
      add(text('Certificate', { fontSize: 58, fontFamily: 'Trebuchet MS', fontWeight: 'bold', textAlign: 'left', width: w * 0.66, fill: '#1f3a6e', seName: 'Title' }), { left: w * 0.24, top: h * 0.15 });
      add(text('of achievement', { fontSize: 24, fontFamily: 'Trebuchet MS', textAlign: 'left', width: w * 0.66, fill: '#6b7280', seName: 'Subtitle' }), { left: w * 0.24, top: h * 0.27 });
      add(placeholder('name', { width: w * 0.66, textAlign: 'left' }), { left: w * 0.24, top: h * 0.42 });
      add(text('for taking part with distinction.', { fontSize: 20, fontFamily: 'Trebuchet MS', textAlign: 'left', width: w * 0.66, seName: 'Line' }), { left: w * 0.24, top: h * 0.56 });
      add(new fabric.Line([0, 0, 220, 0], { stroke: '#1f2a44', strokeWidth: 1.5, seName: 'Signature line' }), { left: w * 0.24, top: h * 0.80 });
      add(text('Organiser', { fontSize: 16, fontFamily: 'Trebuchet MS', textAlign: 'left', width: 220, seName: 'Signature name' }), { left: w * 0.24, top: h * 0.81 });
    } else if (name === 'minimal') {
      add(text('Certificate of Participation', { fontSize: 40, width: w - 200, seName: 'Title' }), { left: 100, top: h * 0.2 });
      add(placeholder('name', { width: w * 0.6 }), { left: w * 0.2, top: h * 0.42 });
      add(new fabric.Line([0, 0, w * 0.4, 0], { stroke: '#9ca3af', strokeWidth: 1, seName: 'Rule' }), { left: w * 0.3, top: h * 0.53 });
    }
    canvas.discardActiveObject();
    canvas.requestRenderAll();
    restoring = false;
    record();
  }

  // ── The panel for what is selected ────────────────────────────────────
  function kind(o) {
    if (!o) return 'none';
    if (o.type === 'textbox' || o.type === 'i-text' || o.type === 'text') return 'text';
    if (o.type === 'image') return 'image';
    return 'shape';
  }
  function toHex(color) {
    if (!color || typeof color !== 'string') return '#000000';
    if (/^#[0-9a-f]{6}$/i.test(color)) return color;
    if (/^#[0-9a-f]{3}$/i.test(color)) return '#' + color.slice(1).split('').map(function (c) { return c + c; }).join('');
    var m = color.match(/\d+(\.\d+)?/g);
    if (!m || m.length < 3) return '#000000';
    return '#' + m.slice(0, 3).map(function (n) { return ('0' + Math.round(+n).toString(16)).slice(-2); }).join('');
  }
  function panel() {
    var o = active();
    var k = kind(o);
    $$('[data-when]').forEach(function (el) {
      var w = el.dataset.when;
      el.hidden = !(w === k || (w === 'any' && o) || (w === 'none' && !o) || (w === 'placeholder' && o && o.seField));
    });
    if (!o) { layers(); return; }
    $$('[data-prop]').forEach(function (input) {
      var v = o.get(input.dataset.prop);
      if (input.type === 'color') input.value = toHex(v);
      else if (v !== undefined && v !== null) input.value = v;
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
    layers();
  }
  canvas.on('selection:created', panel);
  canvas.on('selection:updated', panel);
  canvas.on('selection:cleared', panel);

  function change(prop, value) {
    var o = active();
    if (!o) return;
    if (o.seField && prop === 'fontFamily') return;
    if (['fontSize', 'strokeWidth', 'rx', 'charSpacing', 'opacity'].indexOf(prop) !== -1) value = parseFloat(value) || 0;
    if (prop === 'underline') value = value === 'true' || value === true;
    o.set(prop, value);
    if (prop === 'rx') o.set('ry', value);
    o.setCoords();
    canvas.requestRenderAll();
    record();
  }

  // ── Shadow ────────────────────────────────────────────────────────────
  function shadowFromPanel() {
    var o = active();
    if (!o) return;
    if (!$('[data-shadow]').checked) { o.set('shadow', null); }
    else {
      var off = parseFloat($('[data-shadow-prop="offset"]').value) || 0;
      o.set('shadow', new fabric.Shadow({ color: $('[data-shadow-prop="color"]').value + '66',
        blur: parseFloat($('[data-shadow-prop="blur"]').value) || 0, offsetX: off, offsetY: off }));
    }
    $('[data-shadow-opts]').hidden = !o.shadow;
    canvas.requestRenderAll();
    record();
  }

  // ── Picture looks (filters) ───────────────────────────────────────────
  function findFilter(o, name) {
    return ((o && o.filters) || []).filter(function (f) { return f && f.type === name; })[0];
  }
  function setFilter(name, on, key, value) {
    var o = active();
    if (!o || o.type !== 'image') return;
    o.filters = (o.filters || []).filter(function (f) { return f && f.type !== name; });
    if (on) {
      var opts = {};
      if (key) opts[key] = parseFloat(value);
      o.filters.push(new fabric.Image.filters[name](opts));
    }
    o.applyFilters();
    canvas.requestRenderAll();
    record();
  }

  // ── Crop ──────────────────────────────────────────────────────────────
  function startCrop() {
    var o = active();
    if (!o || o.type !== 'image') return;
    if (o.angle) { say('Straighten the picture (rotation 0) before cropping.'); return; }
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
    var el = o.getElement();
    o.set({ cropX: 0, cropY: 0, width: el.naturalWidth || el.width, height: el.naturalHeight || el.height });
    o.setCoords();
    canvas.requestRenderAll();
    record();
  }

  // ── Erase (paints holes in the selected picture) ──────────────────────
  function toggleErase(btn) {
    if (eraseTarget) { stopErase(); return; }
    var o = active();
    if (!o || o.type !== 'image') { say('Select a picture first, then Erase.'); return; }
    eraseTarget = o;
    canvas.isDrawingMode = true;
    canvas.freeDrawingBrush = new fabric.PencilBrush(canvas);
    canvas.freeDrawingBrush.width = parseFloat($('[data-eraser-size]').value) || 24;
    canvas.freeDrawingBrush.color = 'rgba(220,38,38,0.5)';
    btn.setAttribute('aria-pressed', 'true');
    btn.classList.add('active');
    $('[data-erase-size]').hidden = false;
    say('Paint over the parts of the picture to remove. Press Erase again when done.');
  }
  function stopErase() {
    canvas.isDrawingMode = false;
    eraseTarget = null;
    var btn = $('[data-act="erase"]');
    btn.setAttribute('aria-pressed', 'false');
    btn.classList.remove('active');
    $('[data-erase-size]').hidden = true;
    say('');
  }
  canvas.on('path:created', function (e) {
    if (!eraseTarget) return;
    var path = e.path;
    restoring = true;
    canvas.remove(path);
    restoring = false;
    path.set({ absolutePositioned: true, stroke: '#000', fill: null });
    var clip = eraseTarget.clipPath;
    if (clip && clip.inverted && clip.type === 'group') {
      clip.addWithUpdate(path);
    } else {
      eraseTarget.clipPath = new fabric.Group([path], { absolutePositioned: true, inverted: true });
    }
    eraseTarget.set('dirty', true);
    canvas.requestRenderAll();
    record();
  });
  function resetErase() {
    var o = active();
    if (!o || o.type !== 'image') return;
    o.clipPath = null;
    o.set('dirty', true);
    canvas.requestRenderAll();
    record();
  }

  // ── Arrange ───────────────────────────────────────────────────────────
  function centre(axis) {
    var o = active();
    if (!o) return;
    var page = size();
    if (axis === 'h') o.set('left', (page[0] - o.getScaledWidth()) / 2);
    else o.set('top', (page[1] - o.getScaledHeight()) / 2);
    o.setCoords();
    canvas.requestRenderAll();
    record();
  }
  function duplicate() {
    var o = active();
    if (!o || o.seField) { if (o && o.seField) say('Each placeholder goes on the certificate once.'); return; }
    o.clone(function (copy) {
      copy.set({ left: o.left + 20, top: o.top + 20 });
      canvas.add(copy);
      canvas.setActiveObject(copy);
      canvas.requestRenderAll();
    }, EXTRA);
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
    if (!o || o.type !== 'activeSelection') { say('Select two or more items (Shift+click), then Merge.'); return; }
    if (o.getObjects().some(function (i) { return i.seField; })) { say('Placeholders stay on their own, so they can be placed exactly.'); return; }
    var group = o.toGroup();
    group.set('seName', 'Merged items');
    canvas.requestRenderAll();
    record();
  }
  function split() {
    var o = active();
    if (!o || o.type !== 'group') return;
    o.toActiveSelection();
    canvas.requestRenderAll();
    record();
  }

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
      name.addEventListener('click', function () { canvas.setActiveObject(o); canvas.requestRenderAll(); panel(); });
      li.appendChild(name);
      [['▲', 'Bring forward', function () { canvas.bringForward(o); }],
       ['▼', 'Send backward', function () { canvas.sendBackwards(o); }],
       [o.visible === false ? '◌' : '●', o.visible === false ? 'Show' : 'Hide', function () { o.set('visible', o.visible === false); }],
       [o.lockMovementX ? '🔒' : '🔓', o.lockMovementX ? 'Unlock' : 'Lock', function () {
         var lock = !o.lockMovementX;
         o.set({ lockMovementX: lock, lockMovementY: lock, lockScalingX: lock, lockScalingY: lock, lockRotation: lock, hasControls: !lock });
       }]].forEach(function (b) {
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
  var originals = null;
  function showPerson(i) {
    if (!PEOPLE.length) { say('Nobody has registered yet, so the preview uses sample details.'); return; }
    previewIndex = (i + PEOPLE.length) % PEOPLE.length;
    var person = PEOPLE[previewIndex];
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
    $('[data-person-label]').textContent = (previewIndex + 1) + ' of ' + PEOPLE.length + ': ' + (person.name || '');
    canvas.requestRenderAll();
  }
  function togglePreview(btn) {
    var on = btn.getAttribute('aria-pressed') !== 'true';
    btn.setAttribute('aria-pressed', String(on));
    $('[data-preview-bar]').hidden = !on;
    if (on) {
      originals = new Map();
      restoring = true;
      showPerson(0);
    } else if (originals) {
      originals.forEach(function (v, o) { o.set({ text: v.text, fontSize: v.fontSize }); });
      originals = null;
      restoring = false;
      canvas.requestRenderAll();
    }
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
  function pageImage() {
    var hidden = [];
    canvas.discardActiveObject();
    canvas.getObjects().forEach(function (o) { if (o.seField && o.visible !== false) { o.visible = false; hidden.push(o); } });
    var page = size();
    var multiplier = (orientation === 'landscape' ? EXPORT_LONG_SIDE / page[0] : EXPORT_LONG_SIDE / page[1]) / canvas.getZoom();
    var url = canvas.toDataURL({ format: 'jpeg', quality: 0.9, multiplier: multiplier });
    hidden.forEach(function (o) { o.visible = true; });
    canvas.requestRenderAll();
    return url;
  }
  function save(btn) {
    if (eraseTarget) stopErase();
    if (cropFrame) endCrop(false);
    var previewBtn = $('[data-act="preview"]');
    if (previewBtn.getAttribute('aria-pressed') === 'true') togglePreview(previewBtn);
    var placed = boxes();
    if (!placed.name) { say('Add the Name placeholder first: it marks where each person\'s name goes.'); return; }
    btn.disabled = true;
    say('Saving…');
    var body = JSON.stringify({ page: pageImage(), boxes: placed, canvasWidth: size()[0],
      layout: { orientation: orientation, canvas: canvas.toJSON(EXTRA) } });
    fetch('/certificates/events/' + encodeURIComponent(EVENT_ID) + '/designer', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: body
    }).then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (res.ok && res.d.ok) { say('Saved. Taking you to issue the certificates…'); window.location.href = res.d.next; }
        else { say(res.d.error || 'Could not save. Try again.'); btn.disabled = false; }
      })
      .catch(function () { say('Could not reach the server. Your design is still here; try Save again.'); btn.disabled = false; });
  }

  // ── Wiring ────────────────────────────────────────────────────────────
  root.addEventListener('click', function (e) {
    var b = e.target.closest('[data-act]');
    if (b && b.dataset.act) {
      var act = b.dataset.act;
      if (act === 'text') place(text('Your text here'));
      else if (act === 'heading') place(text('Heading', { fontSize: 44, fontWeight: 'bold', fill: '#1f3a6e', seName: 'Heading' }));
      else if (act === 'placeholder') addPlaceholder(b.dataset.field);
      else if (['rect', 'circle', 'line', 'frame', 'seal'].indexOf(act) !== -1) shape(act);
      else if (act === 'template') { if (!canvas.getObjects().length || window.confirm('Replace what is on the page with this layout?')) template(b.dataset.template); }
      else if (act === 'orientation') {
        orientation = orientation === 'landscape' ? 'portrait' : 'landscape';
        $('[data-orientation-label]').textContent = orientation === 'landscape' ? 'Landscape' : 'Portrait';
        fit();
        record();
      }
      else if (act === 'undo') { if (history.length > 1) { future.push(history.pop()); restore(history[history.length - 1]); } }
      else if (act === 'redo') { if (future.length) { var s = future.pop(); history.push(s); restore(s); } }
      else if (act === 'preview') togglePreview(b);
      else if (act === 'prev-person') showPerson(previewIndex - 1);
      else if (act === 'next-person') showPerson(previewIndex + 1);
      else if (act === 'save') save(b);
      else if (act === 'crop') startCrop();
      else if (act === 'crop-apply') endCrop(true);
      else if (act === 'crop-cancel') endCrop(false);
      else if (act === 'crop-reset') resetCrop();
      else if (act === 'erase') toggleErase(b);
      else if (act === 'erase-reset') resetErase();
      else if (act === 'center-h') centre('h');
      else if (act === 'center-v') centre('v');
      else if (act === 'duplicate') duplicate();
      else if (act === 'group') merge();
      else if (act === 'ungroup') split();
      else if (act === 'delete') remove();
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
  $('[data-prop-page="background"]').addEventListener('input', function () {
    canvas.backgroundColor = this.value;
    canvas.requestRenderAll();
  });
  $('[data-prop-page="background"]').addEventListener('change', record);
  $$('[data-act-file]').forEach(function (input) {
    input.addEventListener('change', function () {
      readFile(input, input.dataset.actFile === 'background' ? setBackgroundImage : addImage);
    });
  });
  $('[data-shadow]').addEventListener('change', shadowFromPanel);
  $$('[data-shadow-prop]').forEach(function (i) { i.addEventListener('change', shadowFromPanel); });
  $$('[data-filter]').forEach(function (b) { b.addEventListener('change', function () { setFilter(b.dataset.filter, b.checked); }); });
  $$('[data-filter-range]').forEach(function (r) {
    r.addEventListener('change', function () { setFilter(r.dataset.filterRange, parseFloat(r.value) !== 0, r.dataset.filterKey, r.value); });
  });
  $('[data-eraser-size]').addEventListener('input', function () {
    if (canvas.freeDrawingBrush) canvas.freeDrawingBrush.width = parseFloat(this.value) || 24;
  });

  document.addEventListener('keydown', function (e) {
    var o = active();
    var typing = /^(INPUT|SELECT|TEXTAREA)$/.test((e.target || {}).tagName || '') || (o && o.isEditing);
    if (typing) return;
    var mod = e.ctrlKey || e.metaKey;
    if (mod && e.key.toLowerCase() === 'z') { e.preventDefault(); $('[data-act="' + (e.shiftKey ? 'redo' : 'undo') + '"]').click(); }
    else if (mod && e.key.toLowerCase() === 'd') { e.preventDefault(); duplicate(); }
    else if ((e.key === 'Delete' || e.key === 'Backspace') && o) { e.preventDefault(); remove(); }
    else if (o && /^Arrow/.test(e.key)) {
      e.preventDefault();
      var step = e.shiftKey ? 10 : 1;
      if (e.key === 'ArrowLeft') o.left -= step;
      if (e.key === 'ArrowRight') o.left += step;
      if (e.key === 'ArrowUp') o.top -= step;
      if (e.key === 'ArrowDown') o.top += step;
      o.setCoords();
      canvas.requestRenderAll();
      record();
    }
  });

  // ── Start: the saved layout, or the classic one ───────────────────────
  fit();
  if (root.dataset.hasLayout) {
    fetch('/certificates/events/' + encodeURIComponent(EVENT_ID) + '/designer/layout.json', { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('none'); return r.json(); })
      .then(function (layout) {
        restore(JSON.stringify({ o: layout.orientation || 'landscape', c: layout.canvas || {} }), function () {
          history = [snapshot()];
        });
      })
      .catch(function () { template('classic'); });
  } else {
    template('classic');
  }
  window.SE_Designer = { canvas: canvas, boxes: boxes, template: template };
})();
