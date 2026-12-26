/* The certificate studio (UPG-801): the mouse, the pen and the finger on the page.
 *
 * Choosing, moving, sizing, turning, a box around several, moving the page and
 * pinching it. One gesture runs at a time; each is an object with move(e, …) and
 * done(), called once a frame, and each is one step of undo.
 */
(function (CS) {
  'use strict';

  const START = {mouse: 3, pen: 4, touch: 8}, REACH = {mouse: 9, pen: 14, touch: 22}, PRESS = 520, SNAP = 7;
  const touches = new Map();
  let stage, gesture = null, waiting = 0, last = null, space = false, press = 0, lastTap = null;

  CS.pointer = {
    start() {
      stage = CS.$('[data-stage]');
      stage.addEventListener('pointerdown', down);
      stage.addEventListener('pointermove', move);
      stage.addEventListener('pointerup', up);
      stage.addEventListener('pointercancel', gone);
      stage.addEventListener('pointerleave', () => hover(null));
      stage.addEventListener('dblclick', e => { if (e.button === 0) open(e); });
      stage.addEventListener('wheel', wheel, {passive: false});
      stage.addEventListener('contextmenu', menu);
      document.addEventListener('keydown', e => {
        if (e.code === 'Space' && !CS.keys.typing(e.target) && !e.target.closest('button, a, [role="menuitem"]')) {
          space = true;
          stage.classList.add('is-hand');
          e.preventDefault();
        }
        if (gesture && gesture.keys) again(e);
      });
      document.addEventListener('keyup', e => {
        if (e.code === 'Space') { space = false; stage.classList.remove('is-hand'); }
        if (gesture && gesture.keys) again(e);
      });
      window.addEventListener('blur', () => { space = false; stage.classList.remove('is-hand'); });
    },
    active: () => Boolean(gesture),
    stop() { if (gesture && gesture.stop) gesture.stop(); finish(); }
  };

  const local = e => { const box = stage.getBoundingClientRect(); return [e.clientX - box.left, e.clientY - box.top]; };
  const onPage = e => !e.target.closest('[data-toolbar], [data-quick], [data-editing], [data-stage-free]');

  // ── Which gesture ─────────────────────────────────────────────────────────

  function down(e) {
    if (!onPage(e)) return;
    if (e.pointerType === 'touch') {
      touches.set(e.pointerId, [e.clientX, e.clientY]);
      if (touches.size === 2) { CS.pointer.stop(); clearTimeout(press); gesture = pinch(); return; }
    }
    if (gesture || (e.button !== 0 && e.button !== 1)) return;
    CS.emit('ground', e);
    stage.focus({preventScroll: true});                  // the keys work on the page from now on
    stage.setPointerCapture(e.pointerId);
    if (e.button === 1 || space) { e.preventDefault(); gesture = pan(e); return; }
    if (CS.mode) { gesture = CS.mode.down(e); return; }
    const grip = handleAt(e);
    if (grip) { gesture = grip.key === 'turn' ? turning(e) : sizing(e, grip.key); return; }
    gesture = pressed(e);
    if (e.pointerType === 'touch') press = setTimeout(() => { if (gesture && !gesture.on) { finish(); menu(e); } }, PRESS);
  }

  function move(e) {
    if (touches.has(e.pointerId)) touches.set(e.pointerId, [e.clientX, e.clientY]);
    if (!gesture) { if (e.pointerType !== 'touch') hover(e); return; }
    last = {clientX: e.clientX, clientY: e.clientY, shiftKey: e.shiftKey, altKey: e.altKey, ctrlKey: e.ctrlKey || e.metaKey,
      pointerType: e.pointerType, pressure: e.pressure};
    if (gesture.every) gesture.every(e);
    if (!waiting) waiting = requestAnimationFrame(tick);
  }

  function tick() {
    waiting = 0;
    if (!gesture || !last) return;
    gesture.move(last);
    CS.page.flush();
  }

  function again(e) {
    if (!last || !['Shift', 'Alt'].includes(e.key)) return;
    e.preventDefault();
    last = Object.assign({}, last, {shiftKey: e.shiftKey, altKey: e.altKey});
    if (!waiting) waiting = requestAnimationFrame(tick);
  }

  function up(e) {
    touches.delete(e.pointerId);
    clearTimeout(press);
    if (!gesture) return;
    if (gesture.fingers) { if (touches.size < 2) finish(); return; }
    if (waiting) { cancelAnimationFrame(waiting); tick(); }
    const ended = gesture;
    finish();
    if (ended.done) ended.done(e);
  }

  function gone(e) {
    touches.delete(e.pointerId);
    clearTimeout(press);
    if (gesture && gesture.stop) gesture.stop();
    finish();
  }

  function finish() {
    gesture = null;
    last = null;
    if (waiting) cancelAnimationFrame(waiting);
    waiting = 0;
    Object.assign(CS.marks, {busy: false, guides: [], gaps: [], label: null, marquee: null});
    CS.marks.ask();
  }

  function handleAt(e) {
    const [x, y] = local(e), reach = REACH[e.pointerType] || 9, box = CS.marks.frame();
    let best = null;
    CS.marks.handles().forEach(grip => {
      const far = Math.hypot(grip.x - x, grip.y - y);
      if (far <= (grip.key === 'turn' ? Math.max(13, reach) : reach) && (!best || far < best.far)) best = Object.assign({far}, grip);
    });
    if (best && best.key !== 'turn' && e.pointerType === 'touch') {
      // On a small item the middle moves it, though a handle is near
      const [mx, my] = CS.page.toStage(box.x + box.w / 2, box.y + box.h / 2);
      if (Math.hypot(mx - x, my - y) < best.far) return null;
    }
    return best;
  }

  function hover(e) {
    if (!e || !onPage(e)) { if (CS.marks.hover) { CS.marks.hover = null; CS.marks.ask(); } return; }
    if (CS.mode) { stage.style.cursor = CS.mode.cursor ? CS.mode.cursor(e) : 'crosshair'; return; }
    const grip = handleAt(e), over = grip ? null : CS.page.hit(e.clientX, e.clientY)[0] || null;
    stage.style.cursor = space ? '' : grip ? grip.cursor : over ? 'move' : '';
    if (CS.marks.hover !== over) { CS.marks.hover = over; CS.marks.ask(); }
  }

  // ── Choosing ──────────────────────────────────────────────────────────────

  /* What a click on this item chooses: its whole group, or only itself inside an opened group */
  function chosenBy(id) {
    const item = CS.doc.item(CS.state.doc, id);
    if (!item.g) return {ids: [id], inside: null};
    if (CS.state.inside === item.g) return {ids: [id], inside: item.g};
    return {ids: CS.doc.whole(CS.state.doc, [id]), inside: null};
  }

  /* What a press means, the likeliest first. A finger reaches wide, so that a thin line can be caught; but
   * what lies right under it goes before a neighbour, unless that one is far smaller and so easily missed. */
  function under(e) {
    const near = CS.page.hit(e.clientX, e.clientY, e.pointerType === 'touch' ? 12 : 5);
    const right = CS.page.hit(e.clientX, e.clientY, 0.5), first = right[0];
    if (!first || first === near[0]) return near;
    const room = id => { const item = CS.doc.item(CS.state.doc, id); return item.w * Math.max(item.h, 1); };
    const small = near.slice(0, near.indexOf(first)).filter(id => room(id) * 8 < room(first));
    return [...new Set([...small, ...right, ...near])];
  }

  /* A press on the page: a click chooses, a drag moves what is under it, or draws a box around several */
  function pressed(e) {
    const state = CS.state, touch = e.pointerType === 'touch', many = e.shiftKey || e.ctrlKey || e.metaKey;
    const stack = under(e);
    let id = stack[0] || null, wasChosen = false;
    if (id && e.altKey && !many && stack.length > 1) {                   // alt chooses the one under
      const at = stack.findIndex(one => state.chosen.includes(one));
      id = stack[(at + 1) % stack.length];
    }
    // What is chosen already can be dragged, even where something else lies on it
    const held = stack.find(one => state.chosen.includes(one));
    if (held && !many && !e.altKey) { id = held; wasChosen = true; }
    const from = [e.clientX, e.clientY];
    let run = null, picked = false;
    const choose = () => {
      picked = true;
      if (!id) { if (!many) state.pick([]); return; }
      const next = chosenBy(id);
      if (many) {
        const all = next.ids.every(one => state.chosen.includes(one));
        state.pick(all ? state.chosen.filter(one => !next.ids.includes(one)) : [...state.chosen, ...next.ids], state.inside);
      } else if (!wasChosen) state.pick(next.ids, next.inside);
    };
    if (id && !touch && !many && !wasChosen) choose();

    return {
      get on() { return Boolean(run); },
      get keys() { return run && run.keys; },
      move(now) {
        if (!run) {
          if (Math.hypot(now.clientX - from[0], now.clientY - from[1]) < START[e.pointerType] || 0) return;
          clearTimeout(press);
          if (id && (!touch || wasChosen) && !many) run = moving(e, now.altKey && !picked);
          else if (id && many && !touch) { choose(); run = moving(e, false); }
          else if (touch) run = pan(e);
          else run = marquee(e, many);
        }
        if (run) run.move(now);
      },
      stop() { if (run && run.stop) run.stop(); },
      done(end) {
        if (run) { if (run.done) run.done(end); return; }
        if (touch && lastTap && Date.now() - lastTap.at < 350 && Math.hypot(lastTap.x - from[0], lastTap.y - from[1]) < 24) {
          lastTap = null;
          open(e);
          return;
        }
        if (touch) lastTap = {at: Date.now(), x: from[0], y: from[1]};
        if (!picked) {
          // A click on one of several chosen ones leaves only that one
          const top = stack[0];
          if (wasChosen && !many && state.chosen.length > 1 && top) {
            const next = chosenBy(top);
            if (next.ids.length < state.chosen.length || !state.chosen.includes(top)) state.pick(next.ids, next.inside);
          } else if (wasChosen && !many && top && top !== id) {
            const next = chosenBy(top);
            state.pick(next.ids, next.inside);
          } else choose();
        }
      }
    };
  }

  /* Double click: into a group, into a text, or the crop of a picture */
  function open(e) {
    if (!onPage(e) || CS.mode) return;
    const id = under(e)[0], item = id && CS.doc.item(CS.state.doc, id);
    if (!item) return;
    if (item.g && CS.state.inside !== item.g && CS.doc.whole(CS.state.doc, [id]).length > 1) {
      CS.state.pick([id], item.g);
      return;
    }
    CS.state.pick([id], item.g);
    if (item.lock) { CS.say('This item is locked. Unlock it to change it.', ['Unlock', () => CS.act.lock(false)]); return; }
    if (item.t === 'text') CS.text.open(item.id, e);
    else if (item.t === 'image' && item.src.startsWith('asset:')) CS.pictures.crop(item.id);
  }

  function marquee(e, many) {
    const from = local(e), kept = many ? CS.state.chosen.slice() : [], inside = CS.state.inside;
    return {
      move(now) {
        const [x, y] = local(now), box = {x: Math.min(x, from[0]), y: Math.min(y, from[1]), w: Math.abs(x - from[0]),
          h: Math.abs(y - from[1])};
        CS.marks.marquee = box;
        CS.marks.busy = true;
        const zoom = CS.page.zoom, area = {x: (box.x - CS.page.left) / zoom, y: (box.y - CS.page.top) / zoom, w: box.w / zoom,
          h: box.h / zoom};
        const [pw, ph] = CS.doc.size(CS.state.doc);
        const hit = CS.state.doc.items.filter(item => {
          if (item.hide || item.lock || (inside && item.g !== inside)) return false;
          const around = CS.geo.bounds(item);
          // Something as large as the page is meant only when the box goes all around it
          const whole = around.w > pw * 0.85 && around.h > ph * 0.85;
          return whole ? area.x <= around.x && area.y <= around.y && area.x + area.w >= around.x + around.w
            && area.y + area.h >= around.y + around.h : CS.geo.meets(area, around);
        }).map(item => item.id);
        CS.state.pick([...kept, ...(inside ? hit : CS.doc.whole(CS.state.doc, hit))], inside);
        CS.marks.ask();
      }
    };
  }

  // ── Moving, sizing, turning ───────────────────────────────────────────────

  const millimetres = n => CS.round(CS.mm(n), 1);
  const othersOf = ids => CS.state.doc.items.filter(i => !i.hide && !ids.includes(i.id)).map(CS.geo.bounds)
    .filter(b => b.w > 0 && b.h > 0);
  const lines = ids => {
    const size = CS.doc.size(CS.state.doc);
    return CS.geo.snapLines(othersOf(ids), size, CS.points(10), CS.grid.stops(size));
  };
  const locked = () => CS.say('This item is locked. Unlock it to move it.', ['Unlock', () => CS.act.lock(false)]);

  /* Starts from the place of the press, so that nothing jumps when the drag is noticed */
  function moving(e, copies) {
    if (!CS.state.free().length) { locked(); return {move() {}}; }
    const from = CS.page.toPage(e.clientX, e.clientY);
    CS.state.begin();
    if (copies) {
      const fresh = CS.doc.fresh(CS.state.picked());
      CS.state.live(d => CS.doc.add(d, fresh));
      CS.state.pick(fresh.map(i => i.id));
    }
    const start = CS.state.free(), ids = start.map(i => i.id), box = CS.geo.union(start), snaps = lines(ids);
    const one = start.length === 1 ? start[0] : null, known = CS.state.doc;
    return {
      keys: true,
      move(now) {
        const [x, y] = CS.page.toPage(now.clientX, now.clientY);
        let dx = x - from[0], dy = y - from[1], snap = {guides: [], gaps: []};
        if (now.shiftKey) { if (Math.abs(dx) > Math.abs(dy)) dy = 0; else dx = 0; }
        if (CS.settings.snap && !now.altKey) {
          snap = CS.geo.snapMove(Object.assign({}, box, {x: box.x + dx, y: box.y + dy}), snaps, SNAP / CS.page.zoom);
          if (!now.shiftKey || dx) dx += snap.dx;
          if (!now.shiftKey || dy) dy += snap.dy;
        }
        CS.state.live(() => CS.doc.edit(known, ids, item => ({x: CS.geo.two(item.x + dx), y: CS.geo.two(item.y + dy)})));
        const at = Object.assign({}, one || box, {x: (one || box).x + dx, y: (one || box).y + dy});
        Object.assign(CS.marks, {busy: true, guides: snap.guides, gaps: snap.gaps,
          label: {text: `${millimetres(box.x + dx)}, ${millimetres(box.y + dy)} mm`, box: at}});
        edge(now);
      },
      stop: CS.state.cancel,
      done() { CS.state.end(copies ? 'Copied' : 'Moved'); }
    };
  }

  /* The page follows when something is dragged against the edge of the window */
  function edge(now) {
    const box = stage.getBoundingClientRect(), near = 18;
    const push = (at, low, high) => (at < low + near ? 8 : at > high - near ? -8 : 0);
    const dx = push(now.clientX, box.left, box.right), dy = push(now.clientY, box.top, box.bottom);
    if ((dx || dy) && !CS.page.fitted) CS.page.panBy(dx, dy);
  }

  function sizing(e, key) {
    const picked = CS.state.free();
    if (!picked.length) { locked(); return {move() {}}; }
    const from = CS.page.toPage(e.clientX, e.clientY), box = CS.marks.frame(), item = picked.length === 1 ? picked[0] : null;
    const ids = picked.map(i => i.id), snaps = lines(ids), corner = key.length === 2;
    CS.state.begin();
    return {
      keys: true,
      move(now) {
        const [x, y] = CS.page.toPage(now.clientX, now.clientY);
        let dx = x - from[0], dy = y - from[1], snap = {guides: [], gaps: []};
        if (item && item.t === 'line') { stretchLine(item, key, x, y, now, snaps); return; }
        const keep = corner && (!item || !['shape', 'frame', 'pattern', 'path'].includes(item.t) !== now.shiftKey);
        const how = {keep, middle: now.altKey};
        let to = CS.geo.resized(box, key, dx, dy, how);
        if (CS.settings.snap && !box.r && !now.altKey) {
          snap = CS.geo.snapEdges(to, key, snaps, SNAP / CS.page.zoom);
          if (keep && snap.dx && snap.dy) snap.dy = 0;
          if (snap.dx || snap.dy) { dx += snap.dx; dy += snap.dy; to = CS.geo.resized(box, key, ...along(box, key, dx, dy, snap, keep), how); }
        }
        CS.state.live(d => CS.doc.edit(d, ids, one => (item ? CS.size.fit(one, to, key, now.altKey) : CS.geo.scaledWith(one, box, to))));
        if (item && item.t === 'qr') to = CS.state.one();
        Object.assign(CS.marks, {busy: true, guides: snap.guides, gaps: [],
          label: {text: `${millimetres(to.w)} × ${millimetres(to.h)} mm`, box: Object.assign({r: box.r}, to)}});
      },
      stop: CS.state.cancel,
      done() { CS.state.end('Sized'); }
    };
  }

  /* With kept proportions the side that snapped leads, and the other follows */
  function along(box, key, dx, dy, snap, keep) {
    if (!keep) return [dx, dy];
    if (snap.dx) return [dx, (key.includes('s') ? 1 : -1) * (key.includes('e') ? 1 : -1) * dx * box.h / box.w * 0.999];
    return [(key.includes('s') ? 1 : -1) * (key.includes('e') ? 1 : -1) * dy * box.w / box.h * 0.999, dy];
  }

  /* An end of a line goes where it is dragged; the other end stays */
  function stretchLine(item, key, x, y, now, snaps) {
    if (CS.settings.snap && !now.altKey && !now.shiftKey) {        // the grid holds the end that moves
      const {dx, dy} = CS.geo.snapEdges({x, y, w: 0, h: 0}, 'se', {xs: [], ys: [], grid: snaps.grid}, SNAP / CS.page.zoom);
      x += dx;
      y += dy;
    }
    const cx = item.x + item.w / 2, cy = item.y + item.h / 2, side = key === 'w' ? 1 : -1;
    const [ox, oy] = CS.geo.turn(side * item.w / 2, 0, item.r || 0), fixed = [cx + ox, cy + oy];
    let way = Math.atan2(y - fixed[1], x - fixed[0]) * 180 / Math.PI, long = Math.max(4, Math.hypot(x - fixed[0], y - fixed[1]));
    const step = now.shiftKey ? 15 : 90, straight = Math.round(way / step) * step;
    if (now.shiftKey || (CS.settings.snap && !now.altKey && Math.abs(way - straight) < 2)) {
      long = Math.max(4, long * Math.cos((way - straight) * Math.PI / 180));
      way = straight;
    }
    const [mx, my] = CS.geo.turn(long / 2, 0, way), r = CS.geo.angle(key === 'w' ? way + 180 : way);
    const to = {x: CS.geo.two(fixed[0] + mx - long / 2), y: CS.geo.two(fixed[1] + my - item.h / 2), w: CS.geo.two(long),
      r: r || undefined};
    CS.state.live(d => CS.doc.edit(d, [item.id], () => to));
    Object.assign(CS.marks, {busy: true, label: {text: `${millimetres(long)} mm, ${r}°`,
      box: Object.assign({}, item, to, {r})}});
  }

  function turning(e) {
    const picked = CS.state.free();
    if (!picked.length) { locked(); return {move() {}}; }
    const box = CS.marks.frame(), cx = box.x + box.w / 2, cy = box.y + box.h / 2, ids = picked.map(i => i.id);
    const way = now => { const [x, y] = CS.page.toPage(now.clientX, now.clientY); return Math.atan2(y - cy, x - cx) * 180 / Math.PI; };
    const from = way(e);
    CS.state.begin();
    return {
      keys: true,
      move(now) {
        let to = (box.r || 0) + way(now) - from;
        const near = Math.round(to / 45) * 45;
        if (now.shiftKey) to = Math.round(to / 15) * 15;
        else if (CS.settings.snap && !now.altKey && Math.abs(to - near) < 3) to = near;
        const by = to - (box.r || 0);
        CS.state.live(d => CS.doc.edit(d, ids, item => CS.geo.turnedAbout(item, cx, cy, by)));
        Object.assign(CS.marks, {busy: true, label: {text: `${CS.round(CS.geo.angle(to), 1)}°`, box}});
      },
      stop: CS.state.cancel,
      done() { CS.state.end('Turned'); }
    };
  }

  // ── The page itself ───────────────────────────────────────────────────────

  function pan(e) {
    let at = [e.clientX, e.clientY];
    stage.classList.add('is-grabbing');
    return {
      move(now) { CS.page.panBy(now.clientX - at[0], now.clientY - at[1]); at = [now.clientX, now.clientY]; },
      stop() { stage.classList.remove('is-grabbing'); },
      done() { stage.classList.remove('is-grabbing'); }
    };
  }

  function pinch() {
    const spread = () => {
      const [a, b] = Array.from(touches.values());
      return {far: Math.max(10, Math.hypot(a[0] - b[0], a[1] - b[1])), x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2};
    };
    let was = spread();
    return {
      fingers: true,
      move() {
        if (touches.size < 2) return;
        const now = spread();
        CS.page.panBy(now.x - was.x, now.y - was.y);
        CS.page.zoomBy(now.far / was.far, now.x, now.y);
        was = now;
      }
    };
  }

  function wheel(e) {
    if (e.target.closest('[data-toolbar], [data-stage-free]')) return;
    e.preventDefault();
    const step = e.deltaMode === 1 ? 16 : 1;
    if (e.ctrlKey || e.metaKey) CS.page.zoomBy(Math.exp(-CS.clamp(e.deltaY * step, -80, 80) * 0.006), e.clientX, e.clientY);
    else if (e.shiftKey && !e.deltaX) CS.page.panBy(-e.deltaY * step, 0);
    else CS.page.panBy(-e.deltaX * step, -e.deltaY * step);
  }

  function menu(e) {
    if (!onPage(e) || CS.mode) return;
    if (e.preventDefault) e.preventDefault();
    const id = CS.page.hit(e.clientX, e.clientY, 8)[0];
    if (id && !CS.state.chosen.includes(id)) { const next = chosenBy(id); CS.state.pick(next.ids, next.inside); }
    if (!id) CS.state.pick([]);
    CS.menu.open(e.clientX, e.clientY);
  }
}(CertStudio));
