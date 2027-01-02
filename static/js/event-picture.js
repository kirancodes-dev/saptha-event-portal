/* The event's picture on the create and edit forms (UPG-867): a picture chosen on the
   phone is made smaller here, sent, and its address put into the form. */
(function () {
  'use strict';
  var box = document.querySelector('[data-event-picture]');
  if (!box) return;
  var file = box.querySelector('[data-picture-file]');
  var says = box.querySelector('[data-picture-says]');
  var shown = box.querySelector('[data-picture-shown]');
  var image = shown.querySelector('img');
  var address = box.querySelector('[name="banner_url"]');
  var form = address.form;
  var LONG = 1600;
  var asked = 0;
  var sending = null;

  function say(text, bad) {
    says.textContent = text;
    says.classList.toggle('text-danger', !!bad);
  }

  function show(url) {
    shown.hidden = !url;
    if (url) image.src = url; else image.removeAttribute('src');
  }

  function usable(url) { return /^(https:\/\/|\/static\/)/i.test(url); }

  // A phone's photo is many MB; 1600 px is all the page shows. Where the browser can't, it goes as it is.
  function smaller(picked) {
    if (!window.createImageBitmap || picked.size < 400000) return Promise.resolve(picked);
    return createImageBitmap(picked, { imageOrientation: 'from-image' }).then(function (bitmap) {
      var k = Math.min(1, LONG / Math.max(bitmap.width, bitmap.height));
      var canvas = document.createElement('canvas');
      canvas.width = Math.round(bitmap.width * k);
      canvas.height = Math.round(bitmap.height * k);
      var pen = canvas.getContext('2d');
      pen.fillStyle = '#fff';
      pen.fillRect(0, 0, canvas.width, canvas.height);
      pen.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      return new Promise(function (done) { canvas.toBlob(function (blob) { done(blob || picked); }, 'image/jpeg', 0.88); });
    }).catch(function () { return picked; });
  }

  function changed() {
    address.dispatchEvent(new Event('input', { bubbles: true }));
  }

  file.addEventListener('change', function () {
    var picked = file.files[0];
    if (!picked) return;
    var mine = ++asked;
    say('Sending the picture…');
    sending = smaller(picked).then(function (blob) {
      var data = new FormData();
      data.append('picture', blob, 'picture');
      return fetch('/spoc/event-picture', {
        method: 'POST', body: data, credentials: 'same-origin',
        headers: { 'X-CSRFToken': (document.querySelector('meta[name="csrf-token"]') || {}).content || '', 'Accept': 'application/json' }
      });
    }).then(function (answer) {
      return answer.json().catch(function () { return {}; });
    }).then(function (answer) {
      if (mine !== asked) return;
      if (!answer.success) throw new Error(answer.error || '');
      address.value = answer.url;
      show(answer.url);
      say('The picture is here. It is kept when you save the event.');
      changed();
    }).catch(function (problem) {
      if (mine !== asked) return;
      file.value = '';
      say((problem && problem.name === 'Error' && problem.message) || "The picture didn't arrive. Check your connection and choose it again.", true);
    }).then(function () { if (mine === asked) sending = null; });
  });

  box.querySelector('[data-picture-remove]').addEventListener('click', function () {
    asked++;
    sending = null;
    file.value = '';
    address.value = '';
    show('');
    say('The picture is taken off. Save the event to keep it that way.');
    changed();
    file.focus();
  });

  address.addEventListener('change', function () {
    var url = address.value.trim();
    asked++;
    sending = null;
    say(url && !usable(url) ? 'The address must start with https://' : '', true);
    show(usable(url) ? url : '');
  });
  image.addEventListener('error', function () {
    if (!image.getAttribute('src')) return;
    shown.hidden = true;
    say("No picture was found at that address.", true);
  });

  // Saving while the picture is still on its way waits for it, then goes on with the same button.
  form.addEventListener('submit', function (event) {
    if (!sending || event.defaultPrevented) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    var button = event.submitter;
    say('One moment: the picture is still being sent…');
    sending.then(function () { if (form.requestSubmit) form.requestSubmit(button); else form.submit(); });
  }, true);
})();
