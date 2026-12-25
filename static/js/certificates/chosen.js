/* The list of an event's certificates (UPG-805): ticking some or all of them, and what
 * the buttons above the list then work on.
 */
(function () {
  'use strict';

  const form = document.querySelector('[data-chosen]');
  if (!form) return;
  const every = form.querySelector('[data-all]'), here = document.querySelector('[data-all-here]');
  const ones = Array.from(document.querySelectorAll('[data-one]'));
  const says = form.querySelector('[data-chosen-says]'), first = says.textContent;
  const buttons = Array.from(form.querySelectorAll('[data-needs-some]'));

  function tell() {
    const n = ones.filter(box => box.checked).length;
    ones.forEach(box => { box.disabled = every.checked; });
    if (here) {
      here.disabled = every.checked;
      here.checked = n > 0 && n === ones.length;
      here.indeterminate = n > 0 && n < ones.length;
    }
    says.textContent = every.checked ? 'Everybody in this list, also on the other pages.'
      : n ? `${n} chosen on this page.` : first;
    buttons.forEach(button => { button.disabled = !every.checked && !n; });
  }

  if (here) here.addEventListener('change', () => { ones.forEach(box => { box.checked = here.checked; }); tell(); });
  [every, ...ones].forEach(box => box.addEventListener('change', tell));
  addEventListener('pageshow', tell);
  tell();
}());
