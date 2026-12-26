/* Event handlers from templates/public/calendar.html, moved out of on* attributes so the CSP
   needs no inline script (UPG-25). static/js/handlers.js binds them to the
   elements marked data-h-<event>="<key>"; `this` and `event` are as before. */
Object.assign(window.SE_H = window.SE_H || {}, {
  "public/calendar:1": function (event) { with (document) { with (this.form || {}) { with (this) {
    document.getElementById('calFilterForm').submit()
  } } } },
  "public/calendar:2": function (event) {
    // the cards behind the button, on a phone (UPG-718)
    this.setAttribute('aria-expanded', String(this.closest('.fold').classList.toggle('fold--open')));
  },
});
