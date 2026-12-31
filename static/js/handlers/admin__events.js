/* Handlers for templates/admin/events.html (UPG-75), bound by static/js/handlers.js. */
Object.assign(window.SE_H = window.SE_H || {}, {
  'admin/events:confirm-delete': function () {
    return confirm('Delete this event and all its registrations? This cannot be undone.');
  },
  // UPG-842: cancelling writes to everyone registered, so it asks; the other moves can be undone
  'admin/events:move': function () {
    return this.elements.target_state.value !== 'cancelled' ||
      confirm('Cancel ' + this.dataset.title + '? Everyone registered is told that it is cancelled, and its rooms are freed.');
  },
  'admin/events:hand-over': function () {
    const to = this.elements.spoc_email.value;
    return !to || confirm('Hand ' + this.dataset.title + ' to ' + to + '? They run it from now on.');
  },
  // The question of the button that was pressed, once the form is filled in
  'admin/events:ask': function (event) {
    const said = event.submitter && event.submitter.dataset.ask;
    return !said || confirm(said);
  },
});
