/* Moved unchanged from an inline <script> in templates/spoc/dashboard.html so the CSP
   needs no inline script (UPG-25). */
const tourSteps = [
  {
    element: '[data-home-next]',
    title: 'Home',
    content: 'Your events, soonest first, with the next step for each. Numbers, charts, announcements and recent activity are folded underneath. Create a new event, or jump to one, from the ⋮ menu.'
  },
  {
    element: '#event-search',
    title: 'Search',
    content: 'Type a title, category or venue and the list narrows as you type.'
  },
  {
    element: '.filter-pill-btn[data-filter="active"]',
    title: 'Event Filters',
    content: 'The list starts with the events still to run. Tap Ended or All to see the rest.'
  },
  {
    element: '.sidebar-event-card',
    title: 'Open an event',
    content: 'Tap an event to open it. All events at the top takes you back to this list.'
  },
  {
    element: '#tour-stats-row',
    title: 'This event in numbers',
    content: 'Registrations, people checked in, money collected and staff for this event. They update by themselves.',
    tab: 'overview',   // they are on the first tab, which Back has to open again (UPG-643)
    requiresEvent: true
  },
  {
    element: '#tour-tabs-nav',
    title: 'The event\'s tabs',
    content: 'Registrations, the event day, messages, judging and certificates, and settings each have a tab.',
    requiresEvent: true
  },
  {
    element: '.tab-btn[data-tab="logistics"]',
    title: 'Event day',
    content: 'Check people in with their QR ticket, see the venue and run rounds on the day.',
    requiresEvent: true
  },
  {
    element: '.tab-btn[data-tab="certs"]',
    title: 'Judging and certificates',
    content: 'Add judges, see their scores, design the certificate and send certificates when the event is over.',
    requiresEvent: true
  },
  {
    element: '#theme-toggle',
    title: 'Light or dark',
    content: 'Switch between light and dark pages here.'
  }
];

let currentTourStep = 0;
let shownTourStep = 0;        // the last step that was put on the screen
let tourOpenedEvent = false;  // the tour itself opened an event to show its tabs

function startTour() {
  currentTourStep = 0;
  tourOpenedEvent = false;
  document.body.classList.add('tour-on');
  document.getElementById('tour-overlay').style.display = 'block';
  document.getElementById('tour-tooltip').style.display = 'block';
  setTimeout(() => {
    document.getElementById('tour-overlay').style.opacity = '1';
    document.getElementById('tour-tooltip').style.opacity = '1';
  }, 50);
  showTourStep();
}

function exitTour() {
  document.body.classList.remove('tour-on');
  document.getElementById('tour-overlay').style.opacity = '0';
  document.getElementById('tour-tooltip').style.opacity = '0';
  document.querySelectorAll('.tour-highlight').forEach(el => el.classList.remove('tour-highlight', 'tour-highlight--bare'));
  setTimeout(() => {
    document.getElementById('tour-overlay').style.display = 'none';
    document.getElementById('tour-tooltip').style.display = 'none';
  }, 300);
  localStorage.setItem('spoc-dashboard-tour-completed', 'true');
}

// A step with nothing on the screen is passed over, onwards or, for Back,
// backwards; with nothing earlier to show, the tour stays where it is (UPG-643).
function skipTourStep(back) {
  currentTourStep += back ? -1 : 1;
  if (currentTourStep < 0) {
    currentTourStep = shownTourStep;
    return;
  }
  showTourStep(back);
}

function seeThrough(colour) { return /^(transparent|rgba\(.*, 0\))$/.test(colour); }

// The colour a step's words were chosen for: the nearest box behind them that has one (UPG-717)
function colourBehind(el) {
  for (let box = el.parentElement; box; box = box.parentElement) {
    const colour = getComputedStyle(box).backgroundColor;
    if (!seeThrough(colour)) return colour;
  }
  return '';
}

function showTourStep(back) {
  const step = tourSteps[currentTourStep];
  if (!step) {
    exitTour();
    return;
  }
  
  // If step requires active event, make sure one is selected
  if (step.requiresEvent && !activeEventId) {
    const firstCard = document.querySelector('.sidebar-event-card');
    if (firstCard) {
      const firstEventId = firstCard.id.replace('card-', '');
      selectEvent(firstEventId);
      tourOpenedEvent = true;
    } else {
      skipTourStep(back);
      return;
    }
  }
  if (!step.requiresEvent && back && tourOpenedEvent) {
    selectGlobalOverview();   // Back past the event the tour opened: to the list again
    tourOpenedEvent = false;
  }
  
  // The event's panel may still be on its way (UPG-833)
  const coming = step.requiresEvent && document.querySelector('#detail-panel-' + CSS.escape(activeEventId) + '[data-panel-from]');
  if (coming) {
    withPanel(activeEventId, () => showTourStep(back), exitTour);
    return;
  }

  // An event's step is looked for inside the open event: every other event's
  // panel is on the page too, hidden (UPG-627).
  const scope = step.requiresEvent ? document.getElementById('detail-panel-' + activeEventId) : document;
  const tabButton = scope && step.tab && scope.querySelector(`.tab-btn[data-tab="${step.tab}"]`);
  if (tabButton) switchTab(step.tab, tabButton);
  const el = scope && scope.querySelector(step.element);
  if (!el || el.offsetParent === null) {
    skipTourStep(back);
    return;
  }
  shownTourStep = currentTourStep;
  
  // A tab opens only when its own step is shown
  if (step.requiresEvent && el.dataset.tab) switchTab(el.dataset.tab, el);

  document.querySelectorAll('.tour-highlight').forEach(x => x.classList.remove('tour-highlight', 'tour-highlight--bare'));
  el.classList.add('tour-highlight');
  const own = getComputedStyle(el);   // after the line above, which ends any change of colour under way
  const bare = own.backgroundImage === 'none' && seeThrough(own.backgroundColor);
  el.classList.toggle('tour-highlight--bare', bare);
  if (bare) el.style.setProperty('--tour-behind', colourBehind(el));
  
  document.getElementById('tour-title').textContent = step.title;
  document.getElementById('tour-content').textContent = step.content;
  
  document.getElementById('tour-btn-prev').style.visibility = currentTourStep === 0 ? 'hidden' : 'visible';
  document.getElementById('tour-btn-next').textContent = currentTourStep === tourSteps.length - 1 ? 'Finish' : 'Next';
  
  // What it points at first: the middle of it, or the top of something long
  const tooltip = document.getElementById('tour-tooltip');
  const long = el.offsetHeight + tooltip.offsetHeight + 24 > window.innerHeight;
  el.scrollIntoView({ behavior: 'instant', block: long ? 'start' : 'center' });
  placeTourStep(el);
}

// The step's message, below what it points at, above it, or over the end of a
// long list: always inside the screen, buttons and all (UPG-645).
function placeTourStep(el) {
  const tooltip = document.getElementById('tour-tooltip');
  const rect = el.getBoundingClientRect();
  const height = tooltip.offsetHeight;
  const most = window.innerHeight - height - 24;
  let top = rect.bottom + 12;
  if (top > most) top = rect.top - height - 12;
  if (top < 12) top = most;
  tooltip.style.top = Math.max(12, top) + 'px';
  tooltip.style.left = Math.max(10, Math.min(rect.left, document.documentElement.clientWidth - tooltip.offsetWidth - 10)) + 'px';
}

window.addEventListener('resize', () => {
  const el = document.querySelector('.tour-highlight');
  if (el) placeTourStep(el);
});

function nextTourStep() {
  if (currentTourStep < tourSteps.length - 1) {
    currentTourStep++;
    showTourStep();
  } else {
    exitTour();
    if (window.showToast) {
      showToast('Tour completed! Let us know if you need anything else.', 'success', 3000);
    }
  }
}

function prevTourStep() {
  if (currentTourStep > 0) {
    currentTourStep--;
    showTourStep(true);
  }
}

document.addEventListener('DOMContentLoaded', () => {
  if (!localStorage.getItem('spoc-dashboard-tour-completed')) {
    // Never over an event someone has opened to work on (UPG-627)
    setTimeout(() => { if (!activeEventId) startTour(); }, 1500);
  }
});
