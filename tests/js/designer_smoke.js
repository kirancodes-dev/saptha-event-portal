/*
 * tests/js/designer_smoke.js — drives the certificate designer (UPG-532) in
 * jsdom with node-canvas: the classic layout, a picture cropped, made black
 * and white and given a shadow, a Team placeholder, two shapes merged and the
 * merge undone, the layers list, the preview with each person's name, and
 * Save. Writes what Save would send. Run by tests/test_certificate_designer.py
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
    q('[data-act="save"]').click();
    setTimeout(() => {
      if (!saved) { console.log('NO SAVE', q('[data-status]').textContent); process.exit(1); }
      fs.writeFileSync(process.argv[3], saved);
      const p = JSON.parse(saved); console.log('boxes', JSON.stringify(p.boxes)); console.log('page', p.page.slice(0, 30), p.page.length);
      process.exit(0);
    }, 300);
  }, 300);
});
