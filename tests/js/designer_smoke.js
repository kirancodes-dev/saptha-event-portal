/*
 * tests/js/designer_smoke.js — drives the certificate designer (UPG-532) in
 * jsdom with node-canvas: the classic layout, a picture cropped, made black
 * and white and given a shadow, a Team placeholder, two shapes merged and the
 * merge undone, the layers list, the preview with each person's name, and
 * Save. Since UPG-543..556 also: a logo's white box removed, the eraser and
 * restore brush, the logo's colours used on the design, align and spread,
 * every template, the QR code moved, and the QR box in what Save sends.
 * Writes what Save would send. Run by tests/test_certificate_designer.py
 * when NODE_PATH has jsdom and canvas (npm i jsdom@22 canvas@3).
 *   node tests/js/designer_smoke.js page.html payload.json
 */
const fs = require('fs');
const { JSDOM } = require('jsdom');
const REPO = require('path').resolve(__dirname, '../..');
let html = fs.readFileSync(process.argv[2], 'utf8');
// keep only the designer's scripts; inline them so jsdom runs them
html = html.replace(/<script\b[^>]*src="[^"]*"[^>]*><\/script>/g, '');
const dom = new JSDOM(html, { runScripts: 'outside-only', resources: 'usable', pretendToBeVisual: true, url: 'http://localhost/' });
const w = dom.window;
// the stage needs a width to fit the page into
w.HTMLElement.prototype.getBoundingClientRect = function () { return { width: 1200, height: 800, top: 0, left: 0, right: 1200, bottom: 800 }; };
Object.defineProperty(w.HTMLElement.prototype, 'clientWidth', { get() { return 1200; } });
let saved = null;
w.fetch = (url, opts) => { if (opts && opts.method === 'POST') { saved = opts.body; return Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, next: '/x' }) }); } return Promise.reject(new Error('no')); };
w.confirm = () => true;
w.eval(fs.readFileSync(REPO + '/static/vendor/fabric/fabric-5.3.0.min.js', 'utf8'));
w.eval(fs.readFileSync(REPO + '/static/js/pages/certificates__designer.js', 'utf8'));
const D = w.SE_Designer;
const c = D.canvas;
console.log('objects after classic', c.getObjects().length, 'zoom', c.getZoom().toFixed(3), c.width, c.height);
// a picture: 200x100 red png, crop, filters, erase-like clip, shadow; merge two shapes; layers
const { createCanvas } = require('canvas');
const pic = createCanvas(200, 100); const g = pic.getContext('2d'); g.fillStyle = '#c00'; g.fillRect(0, 0, 200, 100);
const url = pic.toDataURL('image/png');
w.fabric.Image.fromURL(url, function (img) {
  img.set({ left: 50, top: 50, seName: 'Logo' }); c.add(img); c.setActiveObject(img);
  const q = s => w.document.querySelector(s);
  q('[data-act="crop"]').click();
  const frame = c.getActiveObject(); frame.set({ left: 70, top: 60, width: 100, height: 50 });
  q('[data-act="crop-apply"]').click();
  console.log('cropped', img.width, img.height, img.cropX, img.cropY);
  q('[data-filter="Grayscale"]').checked = true; q('[data-filter="Grayscale"]').dispatchEvent(new w.Event('change'));
  console.log('filters', img.filters.map(f => f.type));
  q('[data-shadow]').checked = true; q('[data-shadow]').dispatchEvent(new w.Event('change'));
  console.log('shadow', !!img.shadow);
  // add team placeholder via menu, a rect and circle, merge them
  w.document.querySelector('[data-act="placeholder"][data-field="team"]').click();
  w.document.querySelector('[data-act="rect"]').click(); const r = c.getActiveObject();
  w.document.querySelector('[data-act="circle"]').click(); const ci = c.getActiveObject();
  const sel = new w.fabric.ActiveSelection([r, ci], { canvas: c }); c.setActiveObject(sel);
  q('[data-act="group"]').click(); console.log('merged', c.getActiveObject().type);
  q('[data-act="undo"]').click();
  setTimeout(() => {
    console.log('after undo objects', c.getObjects().length);
    console.log('layers', w.document.querySelectorAll('[data-layers] li').length);
    q('[data-act="preview"]').click();
    console.log('preview label', q('[data-person-label]').textContent);
    q('[data-act="preview"]').click();
    cleanup(() => {
      q('[data-act="save"]').click();
    setTimeout(() => {
      if (!saved) { console.log('NO SAVE', q('[data-status]').textContent); process.exit(1); }
      fs.writeFileSync(process.argv[3], saved);
      const p = JSON.parse(saved); console.log('boxes', JSON.stringify(p.boxes)); console.log('page', p.page.slice(0, 30), p.page.length);
      console.log('qrBox', JSON.stringify(p.qrBox));
      console.log('status', q('[data-status]').textContent);
      console.log('issue link', q('[data-issue-link]').getAttribute('href'), q('[data-issue-link]').classList.contains('disabled'));
      process.exit(0);
    }, 300);
    });
  }, 300);
});

// UPG-543..556: logo clean-up, colours, arrange, templates and the QR code
function cleanup(done) {
  const q = s => w.document.querySelector(s);
  const alpha = (img, x, y) => img._seWork.getContext('2d').getImageData(x, y, 1, 1).data[3];
  const logo = createCanvas(120, 80); const lg = logo.getContext('2d');
  lg.fillStyle = '#ffffff'; lg.fillRect(0, 0, 120, 80);
  lg.fillStyle = '#1d4ed8'; lg.fillRect(30, 20, 40, 40);
  lg.fillStyle = '#e0a800'; lg.fillRect(74, 20, 16, 40);
  w.fabric.Image.fromURL(logo.toDataURL('image/png'), function (img) {
    img.set({ left: 420, top: 520, seName: 'Club logo' }); c.add(img); c.setActiveObject(img); c.fire('selection:created', { selected: [img] });
    q('[data-act="remove-bg"]').click();
    console.log('bg removed', alpha(img, 2, 2) === 0, alpha(img, 50, 40) === 255);
    console.log('logo colours', JSON.stringify(D.logoColours(img)));
    console.log('palette chips', w.document.querySelectorAll('[data-logo-palette] .cdz-chip').length);
    // the restore brush paints the corner back, the eraser takes the middle out
    q('[data-act="restore"]').click();
    console.log('tool', D.tool(), 'bar shown', !q('[data-brush-bar]').hidden);
    const p0 = img.getPointByOrigin('left', 'top');
    D.brushStroke([[p0.x + 3, p0.y + 3], [p0.x + 6, p0.y + 6]]);
    console.log('restored corner', alpha(img, 3, 3) > 0);
    q('[data-act="erase"]').click();
    D.brushStroke([[p0.x + 50, p0.y + 40], [p0.x + 52, p0.y + 40]]);
    console.log('erased middle', alpha(img, 50, 40) < 255);
    q('[data-act="tool-done"]').click();
    console.log('tool after done', D.tool());
    // the logo's colours on the design
    q('[data-act="theme-from-logo"]').click();
    const heading = c.getObjects().find(o => o.seRole === 'primary' && o.type === 'textbox');
    console.log('theme primary', heading ? heading.fill : 'none', 'brand', JSON.stringify(D.brand()));
    // align and spread three shapes
    const shapes = ['rect', 'circle', 'star'].map(k => { q('[data-act="' + k + '"]').click(); return c.getActiveObject(); });
    shapes[0].set({ left: 100, top: 100 }); shapes[1].set({ left: 300, top: 200 }); shapes[2].set({ left: 700, top: 300 });
    shapes.forEach(s => s.setCoords());
    c.setActiveObject(new w.fabric.ActiveSelection(shapes, { canvas: c }));
    q('[data-act="align"][data-how="top"]').click();
    c.discardActiveObject();
    console.log('aligned tops', shapes.map(s => Math.round(s.getBoundingRect(true, true).top)).join(','));
    c.setActiveObject(new w.fabric.ActiveSelection(shapes, { canvas: c }));
    q('[data-act="distribute"][data-axis="h"]').click();
    c.discardActiveObject();
    const b = shapes.map(s => s.getBoundingRect(true, true));
    console.log('spread gaps', Math.round(b[1].left - (b[0].left + b[0].width)), Math.round(b[2].left - (b[1].left + b[1].width)));
    shapes.forEach(s => c.remove(s));
    // every template builds and keeps the Name placeholder and the QR code
    const counts = D.templates.filter(t => t !== 'blank').map(t => {
      D.template(t);
      const objs = c.getObjects();
      return t + ':' + (objs.some(o => o.seField === 'name') ? 'name' : '-') + (objs.some(o => o.seQr) ? '+qr' : '');
    });
    console.log('templates', counts.join(' '));
    q('[data-act="undo"]').click();
    setTimeout(() => {
      D.template('classic');
      w.document.querySelector('[data-act="placeholder"][data-field="team"]').click();
      const qr = c.getObjects().find(o => o.seQr);
      qr.set({ left: 60, top: 600 }); qr.setCoords();
      console.log('qr moved', JSON.stringify(D.qrBox()));
      done();
    }, 200);
  });
}
