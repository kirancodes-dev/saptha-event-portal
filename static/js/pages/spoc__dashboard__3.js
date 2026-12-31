/* Moved unchanged from an inline <script> in templates/spoc/dashboard.html so the CSP
   needs no inline script (UPG-25). */
// ── EMAIL BROADCAST (BLAST) CONTROLS ──
function openBlastModal(eventId, eventTitle) {
  document.getElementById('blastForm').action = '/spoc/blast_email/' + eventId;
  document.getElementById('blastEventName').textContent = eventTitle;
  openModal('blastModal');
}
function closeBlastModal() {
  closeModal('blastModal');
  document.getElementById('blastForm').reset();
}
// Sending can't be undone: first say how many people get it (UPG-840)
document.getElementById('blastForm').addEventListener('submit', function (e) {
  const form = this;
  if (form.dataset.sure) { delete form.dataset.sure; return; }
  e.preventDefault();
  const send = function () { form.dataset.sure = '1'; form.requestSubmit(); };
  const data = {};
  ['subject', 'body', 'audience'].forEach(function (n) { data[n] = form.elements[n].value; });
  fetch('/spoc/blast_preview/' + form.action.split('/').pop(), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN || '' },
    body: JSON.stringify(data)
  })
  .then(function (resp) { if (!resp.ok) throw resp; return resp.json(); })
  .then(function (found) {
    if (found.posted_on) {
      if (confirm('This event sends no email to everybody. Post your message on the ' + found.posted_on + '?')) send();
    } else if (!found.people) {
      showToast('Nobody would get this email. Choose "Everyone who registered", or wait until somebody is confirmed.', 'warning');
    } else if (confirm('Send this email to ' + found.people + (found.people === 1 ? ' person' : ' people') + ' now? It can\'t be taken back.')) send();
  })
  .catch(function () { if (confirm('Send this email now? It can\'t be taken back.')) send(); });
});
function previewBlastEmail() {
  const form = document.getElementById('blastForm');
  const actionParts = form.action.split('/');
  const eventId = actionParts[actionParts.length - 1];
  const subject = form.querySelector('input[name="subject"]').value.trim();
  const body = form.querySelector('textarea[name="body"]').value.trim();
  
  if (!subject || !body) {
    showToast("Subject and Message body are required for preview.", "error");
    return;
  }
  
  fetch('/spoc/blast_preview/' + eventId, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': CSRF_TOKEN || ''
    },
    body: JSON.stringify({ subject: subject, body: body })
  })
  .then(resp => resp.json())
  .then(data => {
    if (data.html) {
      const iframe = document.getElementById('blastPreviewIframe');
      iframe.srcdoc = data.html;
      openModal('blastPreviewModal');
    } else {
      showToast("Error generating preview: " + (data.error || "unknown error"), "error");
    }
  })
  .catch(err => {
    showToast("Network error. Could not load preview.", "error");
  });
}

function generateAICopy() {
  const promptInput = document.getElementById('ai-copy-prompt');
  const prompt = promptInput.value.trim();
  const form = document.getElementById('blastForm');
  const actionParts = form.action.split('/');
  const eventId = actionParts[actionParts.length - 1];

  if (!prompt) {
    showToast("Say in a few words what the email is about.", "error");
    return;
  }

  const btn = document.querySelector('[data-h-click="spoc/dashboard:48"]');   // it has no onclick any more (UPG-840)
  const oldHtml = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i>';

  fetch('/spoc/marketing/copywriter', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': CSRF_TOKEN || ''
    },
    body: JSON.stringify({ prompt: prompt, event_id: eventId })
  })
  .then(resp => resp.json())
  .then(data => {
    if (data.subject && data.body) {
      document.getElementById('blast-subject-input').value = data.subject;
      document.getElementById('blast-body-input').value = data.body;
      promptInput.value = '';
      showToast("Written. Read it and change what you like before sending.", "success");
    } else {
      showToast("Error: " + (data.error || "failed to generate"), "error");
    }
  })
  .catch(err => {
    showToast("Network error.", "error");
  })
  .finally(() => {
    btn.disabled = false;
    btn.innerHTML = oldHtml;
  });
}
