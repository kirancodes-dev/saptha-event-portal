# The certificate studio (UPG-800 to UPG-808, UPG-814 to UPG-819, UPG-824)

A certificate design is a small JSON document: a page, a theme and a list of
items. Two engines draw it, and draw it the same:

| | |
|---|---|
| `document.py` | what a design may hold; `clean(raw)` rebuilds a design from a browser with only that |
| `layout.py` | where everything goes (lines, shrinking, curves, borders, signatures) |
| `pdf.py` | draws it as a one-page vector PDF |
| `static/js/certstudio/draw.js` | the same sums as `layout.py`, drawn as SVG in the browser |
| `importing/` | reads a PowerPoint, PDF or SVG file into items of `document.py`, and finds a place for the QR code (see "A design from a file") |
| `checks.py` | what is wrong with a design before it is used: a code too small to scan, words that don't fit, a signature nobody can see |
| `artwork/`, `templates/` | the drawings and the templates, written in Python; the files in `static/certstudio/` are made from them |
| `shelves.py` | where each template stands in the picker: its category (shelf), topic and style |
| `fonts.py`, `logos.py`, `library.py`, `svgpath.py` | fonts, the logo's three versions, shapes and artwork, SVG paths |
| `build.py` | writes the files of `static/certstudio/`; run `python -m certstudio.build` after changing artwork, templates or fonts |

Change `layout.py` and `draw.js` together. `tests/test_certificate_studio_engine.py`
compares them in a real browser.

Everything is original work: no artwork, template or code is copied from a design site.

## The document

```json
{"v": 2, "page": "landscape", "bg": "@5",
 "theme": {"c": ["#0c1240", "#c9a020", "#1a1a1a", "#5b6275", "#ffffff", "#f6f1e3"],
           "f": {"head": "playfair", "body": "montserrat", "script": "greatvibes"}},
 "items": [{"id": "name", "t": "text", "x": 150, "y": 230, "w": 542, "h": 70, "text": "{{name}}", …}]}
```

- Lengths are points. The page is 842 × 595 (`landscape`) or 595 × 842 (`portrait`), from the top left.
- **Colour**: `"#rrggbb"` or a theme colour `"@1"` main, `"@2"` accent, `"@3"` text, `"@4"` soft text,
  `"@5"` paper, `"@6"` tint. Use theme colours, so a design can be recoloured with one click.
- **Paint** (`fill`, `stroke`, `bg`, line colours): a colour, `null` for none, or a gradient
  `{"g": "linear", "a": 20, "s": [[0, "#8a6a1a"], [0.5, "@2"], [1, "#7a5a10"]]}`; `a` in degrees, 0 left to right,
  90 top to bottom; `"radial"` runs from the middle out.
- **Font**: `"@head"`, `"@body"`, `"@script"`, a key of `fonts.CATEGORIES` (111 free fonts in seven groups: Elegant, Simple,
  Bold, Script, Historic, Technical, Indian), or `up-<id>` for a font somebody uploaded. The files, where each came from and
  the licences: `static/fonts/certificate/README.md`. The browser loads only the fonts a page shows. Letters a font doesn't
  have, such as Kannada or Hindi in a Latin font, are drawn in Noto by themselves, the same on the screen and in print.
- Items are drawn in order, the last on top.

Every item: `id`, `t` (kind), `x y w h`, and if needed `r` (degrees, clockwise), `o` (opacity 0…1), `fx`/`fy` (mirrored),
`lock`, `hide`, `g` (group id), `nm` (name shown in the layers).

| Kind | Settings |
|---|---|
| `text` | `text`, `font`, `size`, `fill`, `al` l/c/r, `va` t/m/b, `lh` line height (1.25), `ls` letter spacing in thousandths of the size, `b` `i` `u`, `case` upper/lower/title, `one` (keep on one line), `curve` −100…100, `merge` {`b`, `c`, `font`} how details look, `shadow` {`x y c o n`}, `outline` {`w c hollow`}, `box` {`c px py r`} a panel behind it |
| `shape` | `shape` rect/ellipse/a name from shapes.json, `fill`, `stroke`, `sw`, `dash` solid/dash/dot/long, `rad` corner radius (rect) |
| `path` | `d`, `vb` [w, h], `fill`, `stroke`, `sw`, `e` (even-odd): a drawing of the design's own |
| `line` | `stroke`, `sw`, `dash`, `cap` b/r/s, `a`/`b` its ends: none/arrow/dot/bar/diamond. Runs along the middle of its box; turn it with `r` |
| `frame` | `lines` [{`in` from the edge, `sw`, `c`, `k` square/round/cut/scoop/notch/step, `r` corner size, `dash`}], `motif` {`corner`, `edge`: artwork ids, `size`, `es` edge height, `in`, `c` colours} |
| `art` | `art` an artwork's id, `c` colours for its slots (null keeps its own) |
| `pattern` | `art`, `size` tile width, `c`, `rad`: the artwork repeated over the box |
| `image` | `src` `logo` (for light paper) / `logo-light` (dark paper) / `crest` (the shield) / `asset:<id>`, `crop` [x, y, w, h] as fractions, `mask` a shape's name, `rad`, `flt` {`light contrast colour warmth` −100…100, `tint`, `by`}, `stroke` `sw` |
| `qr` | `fg`, `bg` (null for none), `pad` in squares, `style` square/round/dots, `rad` |
| `signs` | all the event's 1 to 3 signatories side by side (`n`: 0), or one of them (`n`: 1, 2, 3); `line` `lw`, `font size c b` for names, `font2 size2 c2` for titles, `gap`, `al` |

### Details in a text

`{{name}}` and the others in `document.MERGE`: name, title, title_first, title_rest, phrase, event, date, position, team, usn, college,
designation, role, hours, points, topic, grade, course, note, department, venue, university, issued_on, number, link. `[held at {{venue}}]` is left out
when the venue is empty. `**strong**` is bold. `title` is e.g. "Certificate of Participation", `phrase` e.g. "for
participating in". `title_first` and `[{{title_rest}}]` are the title for two lines: "Certificate" and "of Participation"
("Special Mention" gives "Certificate" and "of Special Mention"). A text always fits its box: it is made smaller step by step until it does, so give the name a wide box.

## Shapes and artwork

`shapes.json`: `{"id": "star5", "n": "Star", "k": "star award", "cat": "Stars", "d": "M50 0L…Z", "e": 1}`, drawn in a
100 × 100 box.

`art/<file>.json`: `{"id": "rose-corner", "n": "Rose corner", "k": "flower floral corner", "cat": "Corners",
"vb": [120, 120], "c": ["#0c1240", "#c9a020"], "p": [["M0 0L…Z", 0, null, 0], ["M…", null, 1, 1.5, {"o": 0.6, "cap": "r"}]]}`

- A part is `[path, fill, stroke, stroke width, more?]`; fill and stroke are a colour slot (a number), `"#hex"` or null.
- Paths use absolute M, L, C and Z only (`svgpath.plain` turns any path into that).
- At most 6 colour slots; the first is the main colour.
- **Corners** are drawn for the top left corner of the page (the corner itself at 0, 0) and mirrored to the other three.
- **Edges** are one tile of a top border: outside at y = 0, and they join left to right.
- **Patterns** are one tile that joins on all four sides.

**Event pictures** (334 from `artwork/event_pictures.py`, 68 icons from `icons_events.py`) aren't
in those lists, which every page loads. `pictures.json` names them; the drawing itself is `pictures/<id>.json`, fetched when
a design that uses it is drawn.

Stickers (`artwork/stickers.py`), medals and trophies (`artwork/awards.py`) and the rest are shown in the editor in
categories, together with the organiser's own logos, stickers, signatures and pictures (`studio.sets.js`).

## Templates

`templates/index.json` has the `shelves` (name, icon, a line about it, topics), the `styles` and the `templates`: `{"id", "n" name,
"cat" category, "shelf", "topic", "style", "k" search words, "page", "for" [kinds], "c" theme colours}`; `templates/<id>.json` is `{"id", "n", …, "doc": document}`; `thumbs/<id>.webp` its picture, made
with the example details, or those in its `show`. A template has the
name, the event, the QR code, the certificate number and the signatures; no words that only fit one event; and room for
three signatories and a long name (`checks.py` tells). `tests/test_certificate_studio_library.py` keeps them apart: no two
may be alike but for their colours. "More like this" in the gallery compares colours, words, page and category (`CS.alike` in
`studio.gallery.js`).

The templates for kinds of event are tables: one line for each event in `templates/event_<shelf>.py` (its picture, who gets it,
arrangement, words, style, fonts and colours), drawn by the arrangements of `_events.py`. To add one, add a line, draw its picture if there is none,
and run the build; it stops and says so when a template has no topic. An older template's topic is in the table of `shelves.py`.

Templates can also be drawn elsewhere: `docs/certificate-template-prompt.txt` is a prompt for another assistant that asks for
SVG files. In them a box named `qr-place`, `signatures-place` or `logo-place` marks where those go, and `{{name}}` and the
other details are written as words. Each file opens through "Your own design".

## A design from a file

| File | What can be changed afterwards |
|---|---|
| PowerPoint (`.pptx`) | everything: words, shapes, lines, pictures, background |
| PDF | words, shapes and pictures; a drawing too intricate to take apart comes in as one picture. Letters turned into outlines can be moved, not retyped |
| SVG | words, shapes, gradients and pictures; what our format can't say comes in as a picture |
| JPG, PNG, WebP | it becomes the page behind new words |
| A design kept as a file (`.json`) | everything, with its pictures and fonts |

Files come from outside, so nothing in them is trusted: nothing they point to is opened, sizes and counts have limits, and
`document.clean` has the last word. PDFs are read in `services_pdf_read.py`, one at a time. `importing/code.py` puts the QR code
on the clearest place, away from the words, the edge and the room to sign; if the file has a code of its own, ours takes its
place. `services_certificate_import.py` is what the studio calls.

## Where a design is kept

`services_certificate_studio.py`: a design is a record in `certificate_designs` with `rev`, which grows by one with
every save, so that two people editing the same design never overwrite each other. Saving never changes a certificate.
"Use this design" freezes the document (its shapes and artwork inside it) in private storage under its SHA-256, and the
event points to that. A certificate keeps the fingerprint it was issued with, so it looks the same for ever.

## The studio's addresses (`routes_certificate_studio.py`, all under `/certificates`)

JSON unless said otherwise; a POST needs the `X-CSRFToken` header; an error is `{"ok": false, "error": "what to do"}`.

| Address | |
|---|---|
| GET `/studio` | page: my designs, the university's, and the templates |
| GET `/events/<event>/designer?kind=&design=&template=&new=1` | page: the editor for an event (`kind`: all, winner, …), opened on the design that kind uses unless one is named |
| GET `/events/<event>/designer/<kind>.webp` | the picture of the design the event uses for a kind |
| GET `/studio/d/new?template=&page=`, `/studio/d/<design>` | page: the editor for a design without an event |
| POST `/studio/designs` `{name, doc, event?, kind?, about?}` | a new design → `{ok, id, rev}` |
| GET `/studio/designs?event=` | `{ok, designs: [{id, name, page, by, mine, shared, updated, rev, thumb, url}]}` |
| GET `/studio/designs/<id>` | `{ok, id, name, rev, doc, mine, shared, can_edit}` |
| POST `/studio/designs/<id>` `{rev, doc?, name?, force?, keep?}` | saves → `{ok, rev}`; 409 `{ok: false, conflict: true, by, at, rev}` when somebody saved since; `keep: true` also keeps a version |
| POST `/studio/designs/<id>/copy` `{name?, event?}`, `/delete`, `/share` `{on}` | |
| GET `/studio/designs/<id>/versions`, `…/versions/<n>`, POST `…/versions/<n>/restore` | `{ok, versions: [{n, at, by}]}`, one version's `doc`; the last 30 are kept |
| GET `/studio/designs/<id>/thumb.webp` | its picture |
| POST `/studio/check` `{doc, event?, kind?}` | `{ok, problems: [{level: "stop"\|"warn", item, text}]}` |
| POST `/studio/use` `{design, event, kinds: ["all"] or [kind, …], rev}` | the event uses it → `{ok, problems}`; 422 with `problems` when one stops it |
| POST `/studio/unuse` `{event, kind}` | back to the design before it in line |
| POST `/studio/proof.pdf` `{doc, event?, kind?, values?, paper?: "a4"\|"letter", margin?}` | the PDF; `margin` leaves the blank edge most printers need |
| POST `/studio/import` (form: `file`, `step` look/take, `page?`, `words?`, `code?` keep) | what is in a file, then its design; nothing is kept until `take` |
| POST `/studio/file` `{doc, name}` | the design as a file to keep, with its pictures and fonts |
| POST `/studio/signature` (form: `file`, `strength?`) | a PNG of the signature without its paper |
| POST `/studio/signs/<event>` (form: `name`, `title`, `signature`), `…/<sig>`, `…/<sig>/delete`, `…/order` `{ids}` | adds, changes, removes and orders who signs → `{ok, signs}` |
| POST `/studio/assets` (form: `file`, `use?`) | `{ok, asset: {id, url, w, h, name, use}}`; JPG, PNG or WebP; `use` is its folder: picture, logo, sticker or signature |
| GET `/studio/assets`, GET `/studio/assets/<id>`, POST `/studio/assets/<id>` `{use?, name?}`, POST `/studio/assets/<id>/delete` | the last two only for one's own |
| POST `/studio/fonts` (form: `file`), GET `/studio/fonts/<id>.ttf`, POST `/studio/fonts/<id>/delete` | the organiser's own fonts |
| GET `/studio/logo/<logo\|logo-light\|crest>.png` | |

Signed out: 401 `{"ok": false, "signed_out": true}`. Send `Accept: application/json` with a form upload.

The editor's page carries `<script type="application/json" id="studio-data">`:

```
{design: {id, name, rev, doc, mine, shared, can_edit} | null (id null and rev 0: not saved yet), event: {id, title, type, url} | null, kind, kinds: [{key, title, uses}],
 values: {name: …}, people: [{label, values}], signs: [{name, title, image, ar}], qr: ["0101…"], fields: [[key, label, example]],
 logos: {logo: {url, ar}, …}, files: {fonts, shapes, art: [...], templates, template: "/static/certstudio/templates/", thumbs},
 ownFonts: [...], urls: {designs, check, use, unuse, proof, assets, fonts, open, new, back, studio}, limits: {…},
 template, page, me, can_share, csrf}
```

## Printing many

`services_certificate_studio.render` prints one certificate from the frozen design. A picture is packed for the PDF once
and reused (`pdf._packed`), so a certificate with the logo takes about 4 ms and 180 KB; the time a big run takes is
storage and email, not drawing. Any page can draw a design in the browser with `studio.drawing(event)` and `draw.js`.
