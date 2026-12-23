/* Event handlers from templates/base_classic.html, moved out of on* attributes so the CSP
   needs no inline script (UPG-25). static/js/handlers.js binds them to the
   elements marked data-h-<event>="<key>"; `this` and `event` are as before. */
Object.assign(window.SE_H = window.SE_H || {}, {
  "base_classic:1": function (event) { with (document) { with (this.form || {}) { with (this) {
    toggleTheme()
  } } } },
  "base_classic:fold": function () {
    // the rest of a long list or section, on a phone (UPG-755)
    this.setAttribute('aria-expanded', String(this.closest('.fold').classList.toggle('fold--open')));
  },
});

// A link to a folded section (/admin/users#roster) opens it, so the person lands on its form (UPG-783)
(function () {
  function openLinked() {
    var id = location.hash.slice(1);
    var el = id && document.getElementById(id);
    if (el && el.tagName === 'DETAILS' && !el.open) el.open = true;
  }
  window.addEventListener('hashchange', openLinked);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', openLinked);
  else openLinked();
})();
