/* Who signs an event's certificates (UPG-814): a chosen photo loses its paper at once and is
 * shown under the field, a signature can be drawn, and a person's name, title or signature
 * changed. The form to add somebody is sent as before, with the clean picture in its file field.
 */
(function (page) {
  'use strict';

  if (!page || !page.address || !window.SignaturePad) return;
  const {$, all, h} = page, form = $('[data-add-signer]'), LARGEST = 1024 * 1024;       // what the form itself may send

  if (form) {
    const field = $('input[type="file"]', form), draw = $('[data-draw-signature]', form);
    const under = h('div', {class: 'ci-sign__under', role: 'status'});
    let photo = null, turn = 0, busy = false, send = false;
    field.parentElement.after(under);

    /* The clean signature takes the place of the photo in the form, and is shown under it */
    const put = async blob => {
      const given = new DataTransfer(), src = await SignaturePad.address(blob);
      given.items.add(new File([blob], 'signature.png', {type: 'image/png'}));
      field.files = given.files;
      under.replaceChildren(h('img', {class: 'ci-sign__look', alt: 'The signature that will be added', src}));
      if (photo) under.append(h('button', {type: 'button', class: 'btn btn-sm btn-outline-primary', text: 'Rub out or change', on: {click: change}}));
    };
    const change = async () => { const made = await SignaturePad.open({file: photo}); if (made) put(made); };

    field.addEventListener('change', async () => {
      const mine = turn += 1;
      photo = field.files[0] || null;
      busy = Boolean(photo);
      send = false;
      under.replaceChildren(photo ? h('p', {class: 'ci-note', text: 'Taking the paper away…'}) : '');
      if (!photo) return;
      const {blob, said} = await SignaturePad.clean(photo);
      if (mine !== turn) return;
      if (blob) await put(blob); else under.replaceChildren(h('p', {class: 'ci-wrong', text: said}));
      busy = false;
      if (send && blob) form.requestSubmit();
      send = false;
    });
    /* A small photo can go as it is, for the server cleans it too; a large one waits for its clean picture */
    form.addEventListener('submit', e => {
      if (busy && photo.size > LARGEST) { e.preventDefault(); send = true; }
    });

    draw.hidden = false;
    draw.addEventListener('click', async () => {
      const made = await SignaturePad.open({draw: true});
      if (!made) return;
      turn += 1;
      photo = null;
      busy = false;
      put(made);
    });
  }

  const root = `/certificates/studio/signs/${page.address.split('/').pop()}`;
  all('[data-change-signer]').forEach(button => {
    button.hidden = false;
    button.addEventListener('click', async () => {
      const {changeSigner, name, title} = button.dataset, image = $('.ci-signature', button.closest('tr'));
      const done = await SignaturePad.person({title: 'Change who signs', name, role: title, image: image && image.src,
        save: async given => {
          const body = new FormData();
          body.append('name', given.name);
          body.append('title', given.title);
          if (given.blob) body.append('signature', given.blob, 'signature.png');
          try { await page.ask(`${root}/${changeSigner}`, body); } catch (error) { return error.message; }
          return '';
        }});
      if (done) location.reload();
    });
  });
}(window.CertificatePage));
