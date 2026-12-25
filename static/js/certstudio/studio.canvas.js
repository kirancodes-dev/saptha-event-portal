/* The certificate studio (UPG-801): the page as a picture. The same drawing as on the
 * screen becomes one SVG that holds its own fonts and pictures, and a canvas draws it at
 * any size. The colour pipette and the PNG download use it.
 */
(function (CS) {
  'use strict';

  const kept = new Map();                                // address → its content as text, fetched once

  function embedded(url) {
    if (url.startsWith('data:')) return Promise.resolve(url);
    if (!kept.has(url)) {
      kept.set(url, fetch(url, {credentials: 'same-origin'}).then(answer => {
        if (!answer.ok) throw new Error(`${answer.status} ${url}`);
        return answer.blob();
      }).then(CS.dataUrl));
      kept.get(url).catch(() => kept.delete(url));
    }
    return kept.get(url);
  }

  /* The fonts the drawing names, each with its letters inside */
  async function faces(svg) {
    const {table, listing} = CS.page.engine, all = [...Object.values(table), ...Object.values(listing.fallback)];
    const named = new Set(CS.$$('[style]', svg).map(one => one.style.fontFamily.replace(/["']/g, '')));
    const wanted = all.flatMap(font => [[font.family, font.url], [`${font.family}-b`, font.bold]])
      .filter(([family, url]) => url && named.has(family));
    const rules = await Promise.all(wanted.map(async ([family, url]) =>
      `@font-face { font-family: ${family}; src: url("${await embedded(url)}"); }`));
    const style = CS.svg('style', {});
    style.textContent = rules.join('\n');
    return style;
  }

  /* Every picture's address becomes the picture itself: an SVG used as an image may not load anything */
  const withPictures = svg => Promise.all(CS.$$('image', svg).map(async image => {
    image.setAttribute('href', await embedded(image.getAttribute('href')));
  }));

  /* context: {values, people, qr}; scale 1 is one pixel for one point */
  CS.canvasOf = async function (doc, context, scale) {
    const [w, h] = CS.doc.size(doc), wide = Math.round(w * scale), high = Math.round(h * scale);
    const svg = CS.svg('svg', {width: wide, height: high, viewBox: `0 0 ${w} ${h}`},
      ...CS.page.engine.page(doc, context).map(CertDraw.dom));
    await withPictures(svg);
    svg.prepend(await faces(svg));
    const text = new XMLSerializer().serializeToString(svg);
    const image = await CS.loadImage(await CS.dataUrl(new Blob([text], {type: 'image/svg+xml'})));
    if (image.decode) await image.decode().catch(() => {});
    CS.canvasFrom(image, 8, 8);                          // some browsers read the fonts only at the first drawing
    await new Promise(done => { setTimeout(done, 60); });
    return CS.canvasFrom(image, wide, high);
  };
}(CertStudio));
