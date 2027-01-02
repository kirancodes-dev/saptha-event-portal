/* Moved unchanged from an inline <script> in templates/public/calendar.html so the CSP
   needs no inline script (UPG-25). */
var allEvents = JSON.parse(document.getElementById('cal-events-data').textContent);
var tooltip = document.getElementById('cal-tooltip');

var isMobile = window.innerWidth < 768;
var cal = new FullCalendar.Calendar(document.getElementById('calendar'), {
  initialView: isMobile ? 'listWeek' : 'dayGridMonth',
  headerToolbar: {
    left: 'prev,next today',
    center: 'title',
    right: 'dayGridMonth,timeGridWeek,listWeek'
  },
  views: {
    dayGridMonth: { buttonText: 'Month' },
    timeGridWeek: { buttonText: 'Week' },
    listWeek:     { buttonText: 'List' }
  },
  events: allEvents,
  height: 'auto',
  handleWindowResize: true,
  eventMouseEnter: function(info) {
    // Organisers typed the title, venue and category (BLK-19)
    var venueHtml = info.event.extendedProps.venue ? '<i class="fas fa-map-marker-alt me-1"></i>' + escapeHtml(info.event.extendedProps.venue) + '<br>' : '';
    var catHtml = info.event.extendedProps.category ? '<span class="badge bg-secondary">' + escapeHtml(info.event.extendedProps.category) + '</span>' : '';
    tooltip.innerHTML = '<strong style="color:#dcc199;">' + escapeHtml(info.event.title) + '</strong><br>' + venueHtml + catHtml;
    tooltip.style.display = 'block';
  },
  eventMouseLeave: function() { tooltip.style.display = 'none'; },
  eventClick: function(info) {
    if (info.event.url) {
      info.jsEvent.preventDefault();
      window.location.href = info.event.url;
    }
  },
  eventDidMount: function(info) {
    info.el.style.cursor = 'pointer';
  },
  // (the tooltip follows the mouse through the document listener below; FullCalendar
  // has no `mousemove` option, UPG-60)
});
// The arrows on the buttons are pictures without a name; each button has one of its own (UPG-184)
function quietArrows() {
  document.querySelectorAll('.fc-icon[role="img"]').forEach(function (icon) {
    icon.removeAttribute('role');
    icon.setAttribute('aria-hidden', 'true');
  });
}
cal.on('datesSet', quietArrows);
cal.render();
quietArrows();

document.addEventListener('mousemove', function(e) {
  if (tooltip.style.display !== 'none') {
    tooltip.style.left = (e.clientX + 14) + 'px';
    tooltip.style.top  = (e.clientY + 14) + 'px';
  }
});
