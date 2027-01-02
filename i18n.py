# i18n.py — Internationalization support for SapthaEvent
# Python 3.9 compatible

from typing import Optional, Dict, Any
from flask import request, session, g
from markupsafe import Markup


# ---------------------------------------------------------------------------
# Supported languages
# ---------------------------------------------------------------------------
SUPPORTED_LOCALES: Dict[str, Dict[str, str]] = {
    'en': {'name': 'English',  'native': 'English',  'dir': 'ltr', 'flag': '🇬🇧'},
    # Kannada and Hindi for the student journey (UPG-173); event content stays
    # in the organiser's own language.
    'kn': {'name': 'Kannada',  'native': 'ಕನ್ನಡ',    'dir': 'ltr', 'flag': ''},
    'hi': {'name': 'Hindi',    'native': 'हिन्दी',    'dir': 'ltr', 'flag': ''},
}

# The templates of the student journey: every _t() key they use must exist in
# every language (tests/test_languages.py).
STUDENT_JOURNEY_TEMPLATES = (
    'public/registration_form.html',
    'public/event_details.html',
    'participant/ticket.html',
    'includes/site_footer.html',
)

# The registration form's own fields keep their English label unless the
# organiser changed it; these are shown in the visitor's language.
CORE_FIELD_KEYS = {
    ('full_name', 'Full Name'): 'field_full_name',
    ('email', 'Email Address'): 'field_email',
    ('phone', 'Phone Number'): 'field_phone',
    ('usn', 'USN / Roll Number'): 'field_usn',
    ('team_name', 'Team Name'): 'field_team_name',
}

DEFAULT_LOCALE = 'en'


# ---------------------------------------------------------------------------
# Locale resolution  (session → cookie → Accept-Language → default)
# ---------------------------------------------------------------------------
def get_locale() -> str:
    """Return the best locale for the current request."""
    # 1. Explicit session choice
    locale = session.get('locale')
    if locale and locale in SUPPORTED_LOCALES:
        return locale

    # 2. Persistent cookie
    locale = request.cookies.get('locale')
    if locale and locale in SUPPORTED_LOCALES:
        return locale

    # 3. Browser Accept-Language header
    best = request.accept_languages.best_match(SUPPORTED_LOCALES.keys())
    return best or DEFAULT_LOCALE


def get_translations(locale: Optional[str] = None) -> Dict[str, str]:
    """Return the translation dict for *locale* (defaults to current request locale)."""
    if locale is None:
        locale = get_locale()
    return TRANSLATIONS.get(locale, TRANSLATIONS[DEFAULT_LOCALE])


def t(key: str, locale: Optional[str] = None) -> str:
    """Shorthand: translate a single key."""
    translations = get_translations(locale)
    return translations.get(key, TRANSLATIONS[DEFAULT_LOCALE].get(key, key))


# ---------------------------------------------------------------------------
# Jinja2 helpers  — call  init_i18n(app)  once at startup
# ---------------------------------------------------------------------------
def field_label(field: Dict[str, Any], locale: Optional[str] = None) -> str:
    """A registration field's label in the visitor's language, when it is
    one of the form's own fields and the organiser kept its English label."""
    label = str((field or {}).get('label') or '')
    key = CORE_FIELD_KEYS.get((str((field or {}).get('id') or ''), label))
    return t(key, locale) if key else label


def spoken(key: str, locale: str):
    """A translated word for a page: with its language around it, so that a phone
    reading the page aloud says it in that language's voice and the organiser's own
    words in English (UPG-778). In English, and for a word not translated, just the word."""
    text = t(key, locale)
    if locale == DEFAULT_LOCALE or key not in TRANSLATIONS.get(locale, {}):
        return text
    return Markup('<span lang="{}">{}</span>').format(locale, text)


def spoken_label(field: Dict[str, Any], locale: str):
    """`field_label` for a page: a translated one with its language around it (UPG-778)."""
    key = CORE_FIELD_KEYS.get((str((field or {}).get('id') or ''), str((field or {}).get('label') or '')))
    return spoken(key, locale) if key else field_label(field, locale)


def init_i18n(app: Any) -> None:
    """Register i18n helpers on a Flask app."""
    from flask import redirect

    @app.route('/lang/<code>')
    def pick_language(code: str):
        """Remember the visitor's language and go back to the page (UPG-173)."""
        from services_accounts import is_safe_next
        nxt = request.args.get('next') or '/'
        if not is_safe_next(nxt):   # UPG-851
            nxt = '/'   # only a page on this site
        resp = redirect(nxt)
        if code in SUPPORTED_LOCALES:
            session['locale'] = code
            resp.set_cookie('locale', code, max_age=365 * 24 * 3600, samesite='Lax',
                            secure=request.is_secure, httponly=True)
        return resp

    @app.before_request
    def _set_locale() -> None:
        g.locale = get_locale()
        g.locale_dir = SUPPORTED_LOCALES[g.locale]['dir']
        g.translations = get_translations(g.locale)

    @app.context_processor
    def _inject_i18n() -> Dict[str, Any]:
        return {
            'current_locale': getattr(g, 'locale', DEFAULT_LOCALE),
            'locale_dir': getattr(g, 'locale_dir', 'ltr'),
            'supported_locales': SUPPORTED_LOCALES,
            '_t': lambda key: spoken(key, getattr(g, 'locale', DEFAULT_LOCALE)),
            '_t_plain': lambda key: t(key, getattr(g, 'locale', DEFAULT_LOCALE)),      # inside an attribute
            '_label': lambda field: spoken_label(field, getattr(g, 'locale', DEFAULT_LOCALE)),
            'translations': getattr(g, 'translations', TRANSLATIONS[DEFAULT_LOCALE]),
        }


# ---------------------------------------------------------------------------
# Translation dictionaries
# ---------------------------------------------------------------------------
TRANSLATIONS: Dict[str, Dict[str, str]] = {

    # ── English ───────────────────────────────────────────────────────────
    'en': {
        # Navbar
        'nav_home':           'Home',
        'nav_events':         'Events',
        'nav_login':          'Login',
        'nav_logout':         'Logout',
        'nav_dashboard':      'Dashboard',
        'nav_tickets':        'My Tickets',

        # Hero
        'hero_title':         'Saptha — The Grand College Fest',
        'hero_subtitle':      'Experience an extraordinary celebration of talent, culture, and innovation.',
        'hero_cta_explore':   'Explore Events',
        'hero_cta_login':     'Login / Register',

        # Events
        'events_title':       'Featured Events',
        'events_subtitle':    'Discover a world of competitions, performances, and workshops.',
        'events_filter_all':       'All',
        'events_filter_technical': 'Technical',
        'events_filter_cultural':  'Cultural',
        'events_filter_sports':    'Sports',

        # Registration
        'register_btn':       'Register Now',
        'fee_free':           'Free',
        'fee_paid':           'Paid',

        # How It Works
        'how_title':          'How It Works',
        'how_subtitle':       'Getting started is easy — follow these simple steps.',
        'how_step1':          'Create your account or log in.',
        'how_step2':          'Browse and choose your favourite events.',
        'how_step3':          'Register and pay (if applicable).',
        'how_step4':          'Show your e-ticket at the venue — enjoy!',

        # Footer
        'footer_about':       'About Saptha',
        'footer_links':       'Quick Links',
        'footer_contact':     'Contact Us',
        'footer_copyright':   '© 2026 SapthaEvent — SNPSU. All rights reserved.',

        # Login
        'login_title':        'Welcome Back',
        'login_email':        'Email Address',
        'login_password':     'Password',
        'login_submit':       'Sign In',
        'login_forgot':       'Forgot password?',

        # Common UI
        'common_loading':     'Loading…',
        'common_error':       'Something went wrong.',
        'common_success':     'Success!',
        'common_cancel':      'Cancel',
        'common_save':        'Save',
        'common_delete':      'Delete',
        'common_search':      'Search…',

        # Dashboard
        'dashboard_title':         'Dashboard',
        'dashboard_events':        'My Events',
        'dashboard_registrations': 'Registrations',
        'dashboard_analytics':     'Analytics',

        # Student journey (UPG-173)
        'lang_label': 'Language',
        'reg_back': 'Back',
        'reg_already_title': "You're already registered",
        'reg_view_tickets': 'View my tickets',
        'reg_date': 'Date',
        'reg_venue': 'Venue',
        'reg_entry_fee': 'Entry fee',
        'reg_team_size': 'Team size',
        'reg_people': 'people',
        'reg_register_by': 'Register by',
        'reg_privacy_note': 'Your details are used only to run this event.',
        'reg_form_title': 'Registration Form',
        'reg_required_note': 'Indicates a required question',
        'reg_participant_details': 'Participant details',
        'reg_participant_hint': 'Exactly as they should appear on your ticket and certificate.',
        'reg_own_hint': 'Filled in from your account. Check them: this is how they appear on your ticket and certificate.',
        'reg_email_own': 'You are signed in with this email. Your ticket goes here.',
        'reg_ticket': 'Ticket',
        'reg_details': 'Registration details',
        'reg_team': 'Team',
        'reg_stay': 'Accommodation',
        'reg_stay_needed': 'I need a place to stay',
        'reg_declaration': 'Declaration',
        'reg_consent': 'I have read the {link} and agree that SapthaEvent uses my details to run this event.',
        'reg_privacy_notice': 'privacy notice',
        'reg_whatsapp': 'Send me updates about this event on WhatsApp (reply STOP any time to stop).',
        'reg_check_note': 'Check your details before you submit; your ticket is emailed to you.',
        'reg_submit_free': 'Register now — free',
        'reg_submit_waitlist': 'Join the waitlist (event is full)',
        'reg_submit_pay': 'Continue to payment',
        'field_full_name': 'Full Name',
        'field_email': 'Email Address',
        'field_phone': 'Phone Number',
        'field_usn': 'USN / Roll Number',
        'field_team_name': 'Team Name',
        'ev_reg_fee': 'Registration fee',
        'ev_open_ticket': 'Open my ticket',
        'ev_pay_now': 'Finish the payment',
        'ticket_stay': 'Stay',
        'ticket_room': 'room',
        'footer_help': 'Help',
        'footer_about_page': 'About',
        'footer_whats_new': "What's new",
        'footer_privacy': 'Privacy notice',
        'footer_accessibility': 'Accessibility',
        'footer_terms': 'Terms',
    },

    # ── Hindi ─────────────────────────────────────────────────────────────
    'hi': {
        # Navbar
        'nav_home':           'होम',
        'nav_events':         'कार्यक्रम',
        'nav_login':          'लॉगिन',
        'nav_logout':         'लॉगआउट',
        'nav_dashboard':      'डैशबोर्ड',
        'nav_tickets':        'मेरे टिकट',

        # Hero
        'hero_title':         'सप्त — भव्य कॉलेज उत्सव',
        'hero_subtitle':      'प्रतिभा, संस्कृति और नवाचार के असाधारण उत्सव का अनुभव करें।',
        'hero_cta_explore':   'कार्यक्रम देखें',
        'hero_cta_login':     'लॉगिन / रजिस्टर',

        # Events
        'events_title':       'प्रमुख कार्यक्रम',
        'events_subtitle':    'प्रतियोगिताओं, प्रदर्शनों और कार्यशालाओं की दुनिया खोजें।',
        'events_filter_all':       'सभी',
        'events_filter_technical': 'तकनीकी',
        'events_filter_cultural':  'सांस्कृतिक',
        'events_filter_sports':    'खेलकूद',

        # Registration
        'register_btn':       'अभी पंजीकरण करें',
        'fee_free':           'निःशुल्क',
        'fee_paid':           'सशुल्क',

        # How It Works
        'how_title':          'यह कैसे काम करता है',
        'how_subtitle':       'शुरू करना आसान है — इन सरल चरणों का पालन करें।',
        'how_step1':          'अपना खाता बनाएं या लॉगिन करें।',
        'how_step2':          'अपने पसंदीदा कार्यक्रम ब्राउज़ करें और चुनें।',
        'how_step3':          'पंजीकरण करें और भुगतान करें (यदि लागू हो)।',
        'how_step4':          'स्थल पर अपना ई-टिकट दिखाएं — आनंद लें!',

        # Footer
        'footer_about':       'सप्त के बारे में',
        'footer_links':       'त्वरित लिंक',
        'footer_contact':     'संपर्क करें',
        'footer_copyright':   '© 2026 सप्तइवेंट — SNPSU. सभी अधिकार सुरक्षित।',

        # Login
        'login_title':        'वापसी पर स्वागत',
        'login_email':        'ईमेल पता',
        'login_password':     'पासवर्ड',
        'login_submit':       'साइन इन',
        'login_forgot':       'पासवर्ड भूल गए?',

        # Common UI
        'common_loading':     'लोड हो रहा है…',
        'common_error':       'कुछ गलत हो गया।',
        'common_success':     'सफलता!',
        'common_cancel':      'रद्द करें',
        'common_save':        'सहेजें',
        'common_delete':      'हटाएं',
        'common_search':      'खोजें…',

        # Dashboard
        'dashboard_title':         'डैशबोर्ड',
        'dashboard_events':        'मेरे कार्यक्रम',
        'dashboard_registrations': 'पंजीकरण',
        'dashboard_analytics':     'विश्लेषण',

        # Student journey (UPG-173)
        'lang_label': 'भाषा',
        'reg_back': 'वापस',
        'reg_already_title': 'आप पहले से पंजीकृत हैं',
        'reg_view_tickets': 'मेरे टिकट देखें',
        'reg_date': 'तारीख',
        'reg_venue': 'स्थान',
        'reg_entry_fee': 'प्रवेश शुल्क',
        'reg_team_size': 'टीम का आकार',
        'reg_people': 'लोग',
        'reg_register_by': 'पंजीकरण की अंतिम तिथि',
        'reg_privacy_note': 'आपकी जानकारी केवल इस कार्यक्रम को चलाने के लिए उपयोग की जाती है।',
        'reg_form_title': 'पंजीकरण फ़ॉर्म',
        'reg_required_note': 'अनिवार्य प्रश्न',
        'reg_participant_details': 'प्रतिभागी का विवरण',
        'reg_participant_hint': 'ठीक वैसे ही लिखें जैसे आपके टिकट और प्रमाणपत्र पर होना चाहिए।',
        'reg_own_hint': 'आपके खाते से भरा गया है। जाँच लें: टिकट और प्रमाणपत्र पर यही आएगा।',
        'reg_email_own': 'आपने इसी ईमेल से साइन इन किया है। आपका टिकट यहीं आएगा।',
        'reg_ticket': 'टिकट',
        'reg_details': 'पंजीकरण विवरण',
        'reg_team': 'टीम',
        'reg_stay': 'आवास',
        'reg_stay_needed': 'मुझे ठहरने की जगह चाहिए',
        'reg_declaration': 'घोषणा',
        'reg_consent': 'मैंने {link} पढ़ ली है और सहमत हूँ कि सप्तइवेंट इस कार्यक्रम को चलाने के लिए मेरी जानकारी का उपयोग करे।',
        'reg_privacy_notice': 'गोपनीयता सूचना',
        'reg_whatsapp': 'इस कार्यक्रम की जानकारी मुझे व्हाट्सऐप पर भेजें (बंद करने के लिए कभी भी STOP लिखकर जवाब दें)।',
        'reg_check_note': 'जमा करने से पहले अपना विवरण जाँच लें; आपका टिकट ईमेल से भेजा जाएगा।',
        'reg_submit_free': 'अभी पंजीकरण करें — निःशुल्क',
        'reg_submit_waitlist': 'प्रतीक्षा सूची में शामिल हों (कार्यक्रम भर गया है)',
        'reg_submit_pay': 'भुगतान के लिए आगे बढ़ें',
        'field_full_name': 'पूरा नाम',
        'field_email': 'ईमेल पता',
        'field_phone': 'फ़ोन नंबर',
        'field_usn': 'USN / रोल नंबर',
        'field_team_name': 'टीम का नाम',
        'ev_reg_fee': 'पंजीकरण शुल्क',
        'ev_open_ticket': 'मेरा टिकट खोलें',
        'ev_pay_now': 'भुगतान पूरा करें',
        'ticket_stay': 'ठहराव',
        'ticket_room': 'कमरा',
        'footer_help': 'सहायता',
        'footer_about_page': 'परिचय',
        'footer_whats_new': 'नया क्या है',
        'footer_privacy': 'गोपनीयता सूचना',
        'footer_accessibility': 'सुलभता',
        'footer_terms': 'नियम',
    },

    # ── Kannada ───────────────────────────────────────────────────────────
    'kn': {
        # Navbar
        'nav_home':           'ಮುಖಪುಟ',
        'nav_events':         'ಕಾರ್ಯಕ್ರಮಗಳು',
        'nav_login':          'ಲಾಗಿನ್',
        'nav_logout':         'ಲಾಗ್ಔಟ್',
        'nav_dashboard':      'ಡ್ಯಾಶ್‌ಬೋರ್ಡ್',
        'nav_tickets':        'ನನ್ನ ಟಿಕೆಟ್‌ಗಳು',

        # Hero
        'hero_title':         'ಸಪ್ತ — ಭವ್ಯ ಕಾಲೇಜು ಉತ್ಸವ',
        'hero_subtitle':      'ಪ್ರತಿಭೆ, ಸಂಸ್ಕೃತಿ ಮತ್ತು ನಾವೀನ್ಯತೆಯ ಅಸಾಧಾರಣ ಆಚರಣೆಯನ್ನು ಅನುಭವಿಸಿ.',
        'hero_cta_explore':   'ಕಾರ್ಯಕ್ರಮಗಳನ್ನು ಅನ್ವೇಷಿಸಿ',
        'hero_cta_login':     'ಲಾಗಿನ್ / ನೋಂದಣಿ',

        # Events
        'events_title':       'ವಿಶೇಷ ಕಾರ್ಯಕ್ರಮಗಳು',
        'events_subtitle':    'ಸ್ಪರ್ಧೆಗಳು, ಪ್ರದರ್ಶನಗಳು ಮತ್ತು ಕಾರ್ಯಾಗಾರಗಳ ಜಗತ್ತನ್ನು ಅನ್ವೇಷಿಸಿ.',
        'events_filter_all':       'ಎಲ್ಲಾ',
        'events_filter_technical': 'ತಾಂತ್ರಿಕ',
        'events_filter_cultural':  'ಸಾಂಸ್ಕೃತಿಕ',
        'events_filter_sports':    'ಕ್ರೀಡೆ',

        # Registration
        'register_btn':       'ಈಗ ನೋಂದಾಯಿಸಿ',
        'fee_free':           'ಉಚಿತ',
        'fee_paid':           'ಶುಲ್ಕ',

        # How It Works
        'how_title':          'ಇದು ಹೇಗೆ ಕೆಲಸ ಮಾಡುತ್ತದೆ',
        'how_subtitle':       'ಪ್ರಾರಂಭಿಸುವುದು ಸುಲಭ — ಈ ಸರಳ ಹಂತಗಳನ್ನು ಅನುಸರಿಸಿ.',
        'how_step1':          'ನಿಮ್ಮ ಖಾತೆಯನ್ನು ರಚಿಸಿ ಅಥವಾ ಲಾಗಿನ್ ಮಾಡಿ.',
        'how_step2':          'ನಿಮ್ಮ ಮೆಚ್ಚಿನ ಕಾರ್ಯಕ್ರಮಗಳನ್ನು ಬ್ರೌಸ್ ಮಾಡಿ ಮತ್ತು ಆರಿಸಿ.',
        'how_step3':          'ನೋಂದಾಯಿಸಿ ಮತ್ತು ಪಾವತಿಸಿ (ಅನ್ವಯಿಸಿದರೆ).',
        'how_step4':          'ಸ್ಥಳದಲ್ಲಿ ನಿಮ್ಮ ಇ-ಟಿಕೆಟ್ ತೋರಿಸಿ — ಆನಂದಿಸಿ!',

        # Footer
        'footer_about':       'ಸಪ್ತ ಕುರಿತು',
        'footer_links':       'ತ್ವರಿತ ಲಿಂಕ್‌ಗಳು',
        'footer_contact':     'ನಮ್ಮನ್ನು ಸಂಪರ್ಕಿಸಿ',
        'footer_copyright':   '© 2026 ಸಪ್ತಇವೆಂಟ್ — SNPSU. ಎಲ್ಲ ಹಕ್ಕುಗಳನ್ನು ಕಾಯ್ದಿರಿಸಲಾಗಿದೆ.',

        # Login
        'login_title':        'ಮರಳಿ ಸ್ವಾಗತ',
        'login_email':        'ಇಮೇಲ್ ವಿಳಾಸ',
        'login_password':     'ಗುಪ್ತಪದ',
        'login_submit':       'ಸೈನ್ ಇನ್',
        'login_forgot':       'ಗುಪ್ತಪದ ಮರೆತಿರಾ?',

        # Common UI
        'common_loading':     'ಲೋಡ್ ಆಗುತ್ತಿದೆ…',
        'common_error':       'ಏನೋ ತಪ್ಪಾಯಿತು.',
        'common_success':     'ಯಶಸ್ಸು!',
        'common_cancel':      'ರದ್ದುಮಾಡಿ',
        'common_save':        'ಉಳಿಸಿ',
        'common_delete':      'ಅಳಿಸಿ',
        'common_search':      'ಹುಡುಕಿ…',

        # Dashboard
        'dashboard_title':         'ಡ್ಯಾಶ್‌ಬೋರ್ಡ್',
        'dashboard_events':        'ನನ್ನ ಕಾರ್ಯಕ್ರಮಗಳು',
        'dashboard_registrations': 'ನೋಂದಣಿಗಳು',
        'dashboard_analytics':     'ವಿಶ್ಲೇಷಣೆ',

        # Student journey (UPG-173)
        'lang_label': 'ಭಾಷೆ',
        'reg_back': 'ಹಿಂದೆ',
        'reg_already_title': 'ನೀವು ಈಗಾಗಲೇ ನೋಂದಾಯಿಸಿದ್ದೀರಿ',
        'reg_view_tickets': 'ನನ್ನ ಟಿಕೆಟ್\u200cಗಳನ್ನು ನೋಡಿ',
        'reg_date': 'ದಿನಾಂಕ',
        'reg_venue': 'ಸ್ಥಳ',
        'reg_entry_fee': 'ಪ್ರವೇಶ ಶುಲ್ಕ',
        'reg_team_size': 'ತಂಡದ ಗಾತ್ರ',
        'reg_people': 'ಜನರು',
        'reg_register_by': 'ನೋಂದಣಿಯ ಕೊನೆಯ ದಿನ',
        'reg_privacy_note': 'ನಿಮ್ಮ ವಿವರಗಳನ್ನು ಈ ಕಾರ್ಯಕ್ರಮ ನಡೆಸಲು ಮಾತ್ರ ಬಳಸಲಾಗುತ್ತದೆ.',
        'reg_form_title': 'ನೋಂದಣಿ ಅರ್ಜಿ',
        'reg_required_note': 'ಕಡ್ಡಾಯ ಪ್ರಶ್ನೆ',
        'reg_participant_details': 'ಭಾಗವಹಿಸುವವರ ವಿವರಗಳು',
        'reg_participant_hint': 'ನಿಮ್ಮ ಟಿಕೆಟ್ ಮತ್ತು ಪ್ರಮಾಣಪತ್ರದಲ್ಲಿ ಇರಬೇಕಾದಂತೆಯೇ ಬರೆಯಿರಿ.',
        'reg_own_hint': 'ನಿಮ್ಮ ಖಾತೆಯಿಂದ ತುಂಬಲಾಗಿದೆ. ಪರಿಶೀಲಿಸಿ: ಟಿಕೆಟ್ ಮತ್ತು ಪ್ರಮಾಣಪತ್ರದಲ್ಲಿ ಹೀಗೆಯೇ ಬರುತ್ತದೆ.',
        'reg_email_own': 'ನೀವು ಈ ಇಮೇಲ್‌ನಿಂದ ಸೈನ್ ಇನ್ ಆಗಿದ್ದೀರಿ. ನಿಮ್ಮ ಟಿಕೆಟ್ ಇಲ್ಲಿಗೆ ಬರುತ್ತದೆ.',
        'reg_ticket': 'ಟಿಕೆಟ್',
        'reg_details': 'ನೋಂದಣಿ ವಿವರಗಳು',
        'reg_team': 'ತಂಡ',
        'reg_stay': 'ವಸತಿ',
        'reg_stay_needed': 'ನನಗೆ ತಂಗಲು ಸ್ಥಳ ಬೇಕು',
        'reg_declaration': 'ಘೋಷಣೆ',
        'reg_consent': 'ನಾನು {link} ಓದಿದ್ದೇನೆ ಮತ್ತು ಈ ಕಾರ್ಯಕ್ರಮ ನಡೆಸಲು ಸಪ್ತಇವೆಂಟ್ ನನ್ನ ವಿವರಗಳನ್ನು ಬಳಸುವುದಕ್ಕೆ ಒಪ್ಪುತ್ತೇನೆ.',
        'reg_privacy_notice': 'ಗೌಪ್ಯತಾ ಸೂಚನೆಯನ್ನು',
        'reg_whatsapp': 'ಈ ಕಾರ್ಯಕ್ರಮದ ಮಾಹಿತಿಯನ್ನು ನನಗೆ ವಾಟ್ಸಾಪ್\u200cನಲ್ಲಿ ಕಳುಹಿಸಿ (ನಿಲ್ಲಿಸಲು ಯಾವಾಗ ಬೇಕಾದರೂ STOP ಎಂದು ಉತ್ತರಿಸಿ).',
        'reg_check_note': 'ಸಲ್ಲಿಸುವ ಮೊದಲು ನಿಮ್ಮ ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಿ; ನಿಮ್ಮ ಟಿಕೆಟ್ ಇಮೇಲ್\u200cನಲ್ಲಿ ಬರುತ್ತದೆ.',
        'reg_submit_free': 'ಈಗ ನೋಂದಾಯಿಸಿ — ಉಚಿತ',
        'reg_submit_waitlist': 'ಕಾಯುವ ಪಟ್ಟಿಗೆ ಸೇರಿ (ಕಾರ್ಯಕ್ರಮ ಭರ್ತಿಯಾಗಿದೆ)',
        'reg_submit_pay': 'ಪಾವತಿಗೆ ಮುಂದುವರಿಯಿರಿ',
        'field_full_name': 'ಪೂರ್ಣ ಹೆಸರು',
        'field_email': 'ಇಮೇಲ್ ವಿಳಾಸ',
        'field_phone': 'ದೂರವಾಣಿ ಸಂಖ್ಯೆ',
        'field_usn': 'USN / ಕ್ರಮ ಸಂಖ್ಯೆ',
        'field_team_name': 'ತಂಡದ ಹೆಸರು',
        'ev_reg_fee': 'ನೋಂದಣಿ ಶುಲ್ಕ',
        'ev_open_ticket': 'ನನ್ನ ಟಿಕೆಟ್ ತೆರೆಯಿರಿ',
        'ev_pay_now': 'ಪಾವತಿಯನ್ನು ಪೂರ್ಣಗೊಳಿಸಿ',
        'ticket_stay': 'ವಸತಿ',
        'ticket_room': 'ಕೊಠಡಿ',
        'footer_help': 'ಸಹಾಯ',
        'footer_about_page': 'ಪರಿಚಯ',
        'footer_whats_new': 'ಹೊಸತೇನು',
        'footer_privacy': 'ಗೌಪ್ಯತಾ ಸೂಚನೆ',
        'footer_accessibility': 'ಪ್ರವೇಶಿಸುವಿಕೆ',
        'footer_terms': 'ನಿಯಮಗಳು',
    },
}
