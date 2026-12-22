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

function startTour() {
  currentTourStep = 0;
  document.getElementById('tour-overlay').style.display = 'block';
  document.getElementById('tour-tooltip').style.display = 'block';
  setTimeout(() => {
    document.getElementById('tour-overlay').style.opacity = '1';
    document.getElementById('tour-tooltip').style.opacity = '1';
  }, 50);
  showTourStep();
}

function exitTour() {
  document.getElementById('tour-overlay').style.opacity = '0';
  document.getElementById('tour-tooltip').style.opacity = '0';
  document.querySelectorAll('.tour-highlight').forEach(el => el.classList.remove('tour-highlight'));
  setTimeout(() => {
    document.getElementById('tour-overlay').style.display = 'none';
    document.getElementById('tour-tooltip').style.display = 'none';
  }, 300);
  localStorage.setItem('spoc-dashboard-tour-completed', 'true');
}

function showTourStep() {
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
    } else {
      currentTourStep++;
      showTourStep();
      return;
    }
  }
  
  // Handle tab switching for specific steps
  if (step.element === '.tab-btn[data-tab="logistics"]') {
    const tabEl = document.querySelector(`#detail-panel-${activeEventId} .tab-btn[data-tab="logistics"]`);
    if (tabEl) switchTab('logistics', tabEl);
  } else if (step.element === '.tab-btn[data-tab="certs"]') {
    const tabEl = document.querySelector(`#detail-panel-${activeEventId} .tab-btn[data-tab="certs"]`);
    if (tabEl) switchTab('certs', tabEl);
  }
  
  const el = document.querySelector(step.element);
  if (!el || el.offsetParent === null) {
    currentTourStep++;
    showTourStep();
    return;
  }
  
  document.querySelectorAll('.tour-highlight').forEach(x => x.classList.remove('tour-highlight'));
  el.classList.add('tour-highlight');
  
  document.getElementById('tour-title').textContent = step.title;
  document.getElementById('tour-content').textContent = step.content;
  
  document.getElementById('tour-btn-prev').style.visibility = currentTourStep === 0 ? 'hidden' : 'visible';
  document.getElementById('tour-btn-next').textContent = currentTourStep === tourSteps.length - 1 ? 'Finish' : 'Next';
  
  // Position tooltip
  const rect = el.getBoundingClientRect();
  const tooltip = document.getElementById('tour-tooltip');
  
  let top = rect.bottom + window.scrollY + 12;
  let left = rect.left + window.scrollX;
  
  if (left + 320 > window.innerWidth) {
    left = window.innerWidth - 340;
  }
  if (left < 10) left = 10;
  
  if (rect.bottom + 180 > window.innerHeight) {
    top = rect.top + window.scrollY - tooltip.offsetHeight - 12;
  }
  
  tooltip.style.top = top + 'px';
  tooltip.style.left = left + 'px';
  
  el.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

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
    showTourStep();
  }
}

document.addEventListener('DOMContentLoaded', () => {
  if (!localStorage.getItem('spoc-dashboard-tour-completed')) {
    setTimeout(startTour, 1500);
  }
});
