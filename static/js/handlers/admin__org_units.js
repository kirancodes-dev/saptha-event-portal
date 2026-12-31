/* Event handlers from templates/admin/org_units.html, moved out of on* attributes so the CSP
   needs no inline script (UPG-25). static/js/handlers.js binds them to the
   elements marked data-h-<event>="<key>"; `this` and `event` are as before. */
Object.assign(window.SE_H = window.SE_H || {}, {
  "admin/org_units:1": function (event) { with (document) { with (this.form || {}) { with (this) {
    return confirm('Make the changes listed at the top of the page? Events with no department are put under the central office.');
  } } } },
  "admin/org_units:2": function (event) { with (document) { with (this.form || {}) { with (this) {
    return confirm('Take the role ' + this.dataset.what + ' away from ' + this.dataset.who + '? Their account stays; if this gave them the role, they get their earlier one back.');
  } } } },
  "admin/org_units:3": function (event) { with (document) { with (this.form || {}) { with (this) {
    handleScopeChange()
  } } } },
});
