/* The certificate studio (UPG-818): ready sets. Logos for clubs, stickers with words and
 * stamps: artwork and words that belong together, put on the page as one group. Every word,
 * colour and picture in them can be changed. Their letters are measured when a set is made,
 * so its fonts are loaded first (CS.sets.ready).
 */
(function (CS) {
  'use strict';

  const two = CS.geo.two, SIDE = 150, MID = SIDE / 2;

  const art = (id, x, y, w, more) => { const [vw, vh] = CS.library.art[id].vb; return CS.make.art(id, Object.assign({x: two(x), y: two(y), w: two(w), h: two(w * vh / vw)}, more)); };
  const shape = (key, x, y, w, h, more) => CS.make.shape(key, Object.assign({x, y, w, h}, more));
  const disc = (r, more) => shape('ellipse', MID - r, MID - r, 2 * r, 2 * r, more);
  const words = (text, x, y, w, h, more) => CS.make.text(text, Object.assign({x, y, w, h, one: 1, lh: 1.1}, more));

  /* The colour of the design that can be read best on `ground`: `first` when it is good enough */
  const clear = (ground, first, ...others) => {
    const sharp = c => CS.tint.contrast(CS.real(c), CS.real(ground));
    return sharp(first) >= 4.5 ? first : [first, ...others].sort((a, b) => sharp(b) - sharp(a))[0];
  };

  // ── Logos for clubs ───────────────────────────────────────────────────────

  /* In every one: the club's name, a picture and the year */
  const year = () => String(new Date().getFullYear());

  const BASES = {
    ring: (name, icon) => [disc(75, {fill: '@1'}), disc(70.5, {fill: null, stroke: '@2', sw: 1.2}), disc(46, {fill: '@5', stroke: '@2', sw: 1.6}),
      art(icon, MID - 28, MID - 28, 56, {c: ['@1', '@2']}),
      CS.make.round(name, MID, MID, 53, {font: 'montserrat', size: 15, fill: '@5'}),
      CS.make.round(year(), MID, MID, 64, {under: true, font: 'montserrat', size: 12, fill: clear('@1', '@2', '@5'), ls: 160}),
      ...[-1, 1].map(side => shape('star5', MID + side * 56.5 - 4, MID + 20, 8, 8, {fill: '@2'}))],
    seal: (name, icon) => [shape('seal28', 0, 0, SIDE, SIDE, {fill: '@2'}), disc(64, {fill: '@1'}), disc(61, {fill: null, stroke: '@5', sw: 0.9}),
      art(icon, MID - 25, MID - 24, 50, {c: ['@5', '@2']}),
      CS.make.round(name, MID, MID, 44, {font: 'josefin', size: 14.5, fill: '@5', ls: 90}),
      CS.make.round(`Since ${year()}`, MID, MID, 55, {under: true, font: 'josefin', size: 10.5, fill: clear('@1', '@2', '@5')})],
    light: (name, icon) => [disc(74, {fill: '@5', stroke: '@1', sw: 2.4}), disc(69, {fill: null, stroke: '@2', sw: 1, dash: 'dot'}), disc(45, {fill: '@1'}),
      art(icon, MID - 26, MID - 26, 52, {c: ['@5', '@2']}),
      CS.make.round(name, MID, MID, 51.5, {font: 'marcellus', size: 16, fill: '@1', ls: 80}),
      CS.make.round(year(), MID, MID, 62.5, {under: true, font: 'marcellus', size: 12.5, fill: '@1', ls: 160})],
    shield: (name, icon) => [shape('shield-ears', 7.5, 0, 135, SIDE, {fill: '@1'}), shape('shield-ears', 12.5, 5.5, 125, 139, {fill: null, stroke: '@2', sw: 1.4}),
      art(icon, MID - 27, 19, 54, {c: ['@5', '@2']}), shape('ribbon', -12, 79, 174, 30, {fill: '@2'}),
      words(name, 24, 81, 102, 20, {font: 'oswald', size: 13, b: 1, ls: 50, fill: clear('@2', '@1', '@5'), case: 'upper'}),
      words(year(), 45, 113, 60, 15, {font: 'oswald', size: 11.5, ls: 160, fill: '@5'})],
    hexagon: (name, icon) => [shape('hexagon-soft', 0, 0, SIDE, SIDE, {fill: '@1'}), shape('hexagon-soft', 5, 5, 140, 140, {fill: null, stroke: '@2', sw: 1.4}),
      art(icon, MID - 25, 21, 50, {c: ['@5', '@2']}), words(name, 18, 76, 114, 24, {font: 'rajdhani', size: 17.5, b: 1, ls: 30, fill: '@5', case: 'upper'}),
      CS.make.line({x: 51, y: 97, w: 48, h: 8, sw: 1.4, stroke: '@2'}), words(year(), 45, 105, 60, 14, {font: 'rajdhani', size: 12, b: 1, ls: 200, fill: clear('@1', '@2', '@5')})]
  };

  const CLUBS = [['Coding Club', 'code', 'hexagon', 'computer programming technology'], ['Robotics Club', 'robot', 'ring', 'technology machine'],
    ['AI Club', 'chip', 'hexagon', 'artificial intelligence technology data'], ['Cyber Club', 'lock', 'shield', 'security technology hacking'],
    ['Gaming Club', 'gamepad', 'hexagon', 'esports video games'], ['Startup Club', 'rocket', 'ring', 'business entrepreneurship innovation ecell'],
    ['Science Club', 'atom', 'light', 'physics chemistry research'], ['Astronomy Club', 'telescope', 'ring', 'space stars science'],
    ['Music Club', 'music', 'light', 'band singing'], ['Dance Club', 'dancer', 'seal', 'culture stage bharatanatyam'], ['Drama Club', 'masks', 'light', 'theatre acting stage'],
    ['Photography Club', 'camera', 'ring', 'pictures media'], ['Film Club', 'film', 'light', 'cinema video media'], ['Arts Club', 'palette', 'ring', 'painting drawing craft'],
    ['Cultural Club', 'lamp', 'seal', 'culture tradition festival'], ['Literary Club', 'quill', 'light', 'writing poetry reading'],
    ['Debate Society', 'megaphone', 'shield', 'speaking discussion'], ['Quiz Club', 'question', 'hexagon', 'knowledge trivia'],
    ['Sports Club', 'football', 'shield', 'games team athletics'], ['Cricket Club', 'cricket', 'shield', 'sports team'], ['Chess Club', 'chess', 'light', 'games board sports'],
    ['Yoga Club', 'yoga', 'seal', 'health fitness meditation'], ['Eco Club', 'sapling', 'light', 'nature green environment'],
    ['Service Club', 'heart-hand', 'ring', 'volunteer social help'], ['Health Club', 'stethoscope', 'seal', 'medical nursing doctor'], ['Law Society', 'scales', 'shield', 'justice moot court']];

  // ── Stickers with words ───────────────────────────────────────────────────

  /* Where the words stand on each empty sticker, in parts of its size */
  const ROOM = {burst: [0.21, 0.29, 0.58, 0.42], round: [0.17, 0.3, 0.66, 0.4], flower: [0.25, 0.33, 0.5, 0.34], bubble: [0.11, 0.15, 0.78, 0.5],
    ribbon: [0.18, 0.21, 0.64, 0.46], ticket: [0.15, 0.24, 0.7, 0.5], shield: [0.23, 0.26, 0.54, 0.36]};
  const RED = '#e8394a', YELLOW = '#ffc928', PURPLE = '#7a4fd6', BLUE = '#2566d8', TEAL = '#0d8578', INK = '#22304f', GREEN = '#24803f', PINK = '#d4347a', WHITE = '#ffffff';

  function sticker(text, kind, back, fill, font, r, lines) {
    const id = `sticker-blank-${kind}`, [vw, vh] = CS.library.art[id].vb, w = 120 * Math.sqrt(vw / vh), h = w * vh / vw, [x, y, wide, high] = ROOM[kind];
    const edge = fill === WHITE ? YELLOW : fill, item = art(id, 0, 0, w, {c: CS.library.art[id].c.map((own, n) => (n ? edge : back)), r});
    const room = {x: two(x * w), y: two(y * h), w: two(wide * w), h: two(high * h)};
    // Turned about the middle of the whole sticker, so that the words stay where they are on it
    const dx = room.x + room.w / 2 - w / 2, dy = room.y + room.h / 2 - h / 2, [tx, ty] = CS.geo.turn(dx, dy, r || 0);
    return [item, CS.make.text(text, Object.assign(room, {x: two(room.x + tx - dx), y: two(room.y + ty - dy), font, size: 60, fill, lh: 1.05, r}, lines ? {} : {one: 1},
      font.startsWith('baloo') ? {b: 1} : {}))];
  }

  const STICKERS = [['Winner!', 'burst', RED, WHITE, 'lobster', -8, 'first champion'], ['1st place', 'round', YELLOW, INK, 'righteous', -6, 'first winner gold', 1],
    ['2nd place', 'round', '#c3ccda', INK, 'righteous', -6, 'second runner up silver', 1], ['3rd place', 'round', '#d98f56', INK, 'righteous', -6, 'third bronze', 1],
    ['Champion', 'ribbon', RED, WHITE, 'bungee', 0, 'winner first'], ['Runner-up', 'ribbon', BLUE, WHITE, 'righteous', 0, 'second'],
    ['Finalist', 'ticket', BLUE, WHITE, 'righteous', -4, 'final round'], ['Top 10', 'burst', PURPLE, YELLOW, 'bungee', -8, 'ten best rank', 1],
    ['Well done!', 'bubble', YELLOW, INK, 'pacifico', -4, 'good job congratulations'], ['Bravo!', 'burst', PINK, WHITE, 'pacifico', -8, 'congratulations good'],
    ['Super!', 'bubble', RED, WHITE, 'lobster', -5, 'great good wow'], ['Wow!', 'burst', YELLOW, RED, 'bungee', -10, 'great surprise'],
    ['Star player', 'shield', INK, YELLOW, 'righteous', 0, 'sport best match', 1], ['Best team', 'shield', GREEN, WHITE, 'righteous', 0, 'group sport winners', 1],
    ['Best speaker', 'round', PURPLE, WHITE, 'righteous', -5, 'debate talk voice', 1], ['Best project', 'flower', TEAL, WHITE, 'righteous', -5, 'work idea expo', 1],
    ['Thank you', 'ribbon', PINK, WHITE, 'bungee', 0, 'thanks gratitude'], ['Volunteer', 'ticket', GREEN, WHITE, 'righteous', -4, 'help service'],
    ['Proud of you', 'flower', PINK, WHITE, 'pacifico', -6, 'love parents good', 1], ['Congratulations', 'ribbon', PURPLE, WHITE, 'lobster', 0, 'well done winner'],
    ['Participant', 'ticket', RED, WHITE, 'righteous', -4, 'taking part'], ['100%', 'burst', TEAL, WHITE, 'bungee', -8, 'full marks topper'],
    ['ಅಭಿನಂದನೆಗಳು', 'ribbon', RED, YELLOW, 'balootamma', 0, 'kannada congratulations abhinandanegalu'], ['ಧನ್ಯವಾದ', 'bubble', YELLOW, RED, 'balootamma', -4, 'kannada thank you dhanyavada'],
    ['शाबाश!', 'burst', '#c4501b', WHITE, 'baloo', -8, 'hindi well done shabash bravo'], ['धन्यवाद', 'ribbon', GREEN, WHITE, 'baloo', 0, 'hindi thank you dhanyavad']];

  // ── Stamps ────────────────────────────────────────────────────────────────

  const stamp = (top, middle, low) => [disc(74, {fill: null, stroke: '@1', sw: 3}), disc(69, {fill: null, stroke: '@1', sw: 1}), disc(47, {fill: null, stroke: '@1', sw: 1}),
    CS.make.round(top, MID, MID, 52.5, {font: 'montserrat', size: 13.5, fill: '@1'}), CS.make.round(low, MID, MID, 63, {under: true, font: 'montserrat', size: 11, fill: '@1'}),
    shape('rect', 6, 61, 138, 28, {fill: '@5', stroke: '@1', sw: 2}), words(middle, 11, 64, 128, 22, {font: 'oswald', size: 19, b: 1, ls: 100, fill: '@1', case: 'upper'})];
  const STAMPS = [['Verified', 'Certificate', 'official checked true'], ['Original', 'Certificate', 'official real genuine'], ['Approved', 'Department', 'official accepted'],
    ['Merit', 'Award of', 'excellence best']];

  // ── All of them ───────────────────────────────────────────────────────────

  const FONTS = {ring: ['montserrat'], seal: ['josefin'], light: ['marcellus'], shield: ['oswald'], hexagon: ['rajdhani'], stamp: ['montserrat', 'oswald']};

  const set = (kind, n, k, fonts, make) => ({id: `set:${kind}-${n}`, kind, n, k, fonts, items() {
    const g = CS.uid();
    return make().map(item => Object.assign(item, {g}));
  }});

  const all = [...CLUBS.map(([name, icon, base, k]) => set('club', name, `${k} club logo emblem`, FONTS[base], () => BASES[base](name, `icon-${icon}`))),
    ...STICKERS.map(([text, kind, back, fill, font, r, k, lines]) => set('sticker', text, `${k} sticker words`, [font], () => sticker(text, kind, back, fill, font, r, lines))),
    ...STAMPS.map(([middle, top, k]) => set('stamp', middle, `${k} stamp seal`, FONTS.stamp, () => stamp(top, middle, year())))];

  CS.sets = {
    of: kind => all.filter(one => one.kind === kind),
    /* The letters of a set can be measured once its fonts are here, heavy ones too */
    ready: one => Promise.all(one.fonts.flatMap(key => { const face = CS.page.engine.fontOf(key, CS.state.doc.theme); return [CS.page.engine.loadFace(face, false), CS.page.engine.loadFace(face, true)]; }))
      .then(() => { one.here = true; }).catch(() => {}),
    picture(one) {
      const items = one.items(), box = CS.geo.union(items.filter(i => !i.curve)), side = Math.max(box.w, box.h) + 6;
      return CS.picture(items, {x: box.x + box.w / 2 - side / 2, y: box.y + box.h / 2 - side / 2, w: side, h: side});
    }
  };
}(CertStudio));
