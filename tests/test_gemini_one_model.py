"""
tests/test_gemini_one_model.py — UPG-329: every feature that asks Gemini asks
the one model services_gemini names (GEMINI_MODEL, or its default), with
settings that suit it. Checked against a stand-in client (no network).
"""
import json
import re
import subprocess

import pytest
from google import genai
from google.genai import types

import services_gemini
from tests.test_integration_flow import _login, _unique, _user
from tests.test_no_html_injection import ROOT

HOME = {'services_gemini.py', 'services_hackathon_eval.py'}   # scoring makes its own call, with the same model (UPG-328)


# 1. No code outside the shared setting names a Gemini model or calls one by itself
def test_no_other_code_names_a_gemini_model():
    files = subprocess.run(['git', '-C', ROOT, 'ls-files', '-co', '--exclude-standard', '*.py', 'templates/*.html'],
                           capture_output=True, text=True, check=True).stdout.split('\n')
    named, asks = [], 0
    for path in files:
        if not path or path.startswith('tests/') or path in HOME:
            continue
        with open(f'{ROOT}/{path}', encoding='utf-8') as fh:
            text = fh.read()
        named += [f'{path}: {m.group(0)}' for m in re.finditer(r'gemini[- ]\d[\w.]*|\.generate_content\(', text, re.I)]
        asks += len(re.findall(r'services_gemini\.ask\(', text))
    assert not named
    assert asks == 14     # each feature's call: chatbot, helpers, matching, summaries, forms, judging, feedback, SPOC, copilot


@pytest.fixture
def gemini(monkeypatch):
    """What was sent to Gemini; `answer` is its reply."""
    seen = {'sent': [], 'answer': '{}'}

    class Models:
        def generate_content(self, model, contents, config=None):
            types.GenerateContentConfig.model_validate(config or {})       # the library accepts the settings
            seen['sent'].append((model, config or {}))
            return type('R', (), {'text': seen['answer']})()

    class Client:
        def __init__(self, **_kwargs):
            self.models = Models()
    monkeypatch.setattr(genai, 'Client', Client)
    monkeypatch.setenv('GEMINI_API_KEY', 'gm-test')
    seen['client'] = Client()
    return seen


@pytest.mark.parametrize('named, asked, thinks', [
    (None, services_gemini.DEFAULT_MODEL, True), ('  ', services_gemini.DEFAULT_MODEL, True),
    (' gemini-3.8-pro ', 'gemini-3.8-pro', True), ('gemini-2.5-flash', 'gemini-2.5-flash', False)])
def test_the_request_suits_the_model(gemini, monkeypatch, named, asked, thinks):
    monkeypatch.delenv('GEMINI_MODEL', raising=False)
    if named is not None:
        monkeypatch.setenv('GEMINI_MODEL', named)
    services_gemini.ask(gemini['client'], 'Hello', response_mime_type='application/json')
    model, config = gemini['sent'][0]
    assert model == asked and config['response_mime_type'] == 'application/json'
    assert config['http_options']['timeout'] < 60_000                     # answers before the server gives up on the page
    assert (config.get('thinking_config') == {'thinking_level': 'low'}) is thinks


# 2. With GEMINI_MODEL set, the chatbot, a SPOC's writing helper and the copilot ask that model
def test_the_features_ask_the_model_that_is_set(real_app, gemini, monkeypatch):
    app, db = real_app
    import chatbot_routes
    from services_copilot import AICopilotService
    monkeypatch.setenv('GEMINI_MODEL', 'gemini-9-test')
    monkeypatch.setitem(app.config, 'GEMINI_API_KEY', 'gm-test')
    monkeypatch.setattr(chatbot_routes, '_client', gemini['client'])

    gemini['answer'] = 'Two events are open.'
    said = app.test_client().post('/chatbot/ask', json={'message': 'Which events are open?'}).get_json()['reply']
    assert said == 'Two events are open.'

    spoc = f"{_unique('geminispoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC', name='Gemini Spoc')
    gemini['answer'] = json.dumps({'description': 'A day of making.', 'rules': 'Be kind.'})
    wrote = _login(app, spoc, 'ClubSPOC').post('/spoc/marketing/event_writer', json={'title': 'Makers Day'}).get_json()
    assert wrote == {'description': 'A day of making.', 'rules': 'Be kind.'}

    gemini['answer'] = json.dumps({'title': 'Robo Day', 'category': 'Technical'})
    assert AICopilotService.generate_event_proposal('A robotics day for 200 students')['ai_model'] == 'gemini-9-test'
    assert [model for model, _config in gemini['sent']] == ['gemini-9-test'] * 3
    db.collection('users').document(spoc).delete()
