/* Event handlers from templates/admin/venues.html, moved out of on* attributes so the CSP
   needs no inline script (UPG-25). static/js/handlers.js binds them to the
   elements marked data-h-<event>="<key>"; `this` and `event` are as before. */
Object.assign(window.SE_H = window.SE_H || {}, {
  "admin/venues:1": function (event) { with (document) { with (this.form || {}) { with (this) {
    return confirm('Delete room ' + this.dataset.hA0 + '?');
  } } } },
  // The starter set says what it adds before it adds it (UPG-842)
  "admin/venues:2": function () {
    return confirm('Add a main campus, three buildings and a few usual rooms? Rooms you already have stay as they are.');
  },
});
