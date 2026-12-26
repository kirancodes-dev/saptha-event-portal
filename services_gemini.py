"""
services_gemini.py — the one place that names Google Gemini's model (UPG-329).

Google closes older models to new keys (gemini-2.5-flash answers 404 to keys
made since late 2026), so every feature that asks Gemini goes through ask():
the model GEMINI_MODEL names, or the default below.
"""
import os

DEFAULT_MODEL = 'gemini-3.8-flash'
TIMEOUT_MS = 40_000     # a page's request may take 60 s in all (gunicorn's limit)


def model() -> str:
    return (os.environ.get('GEMINI_MODEL') or '').strip() or DEFAULT_MODEL


def is_older(name: str) -> bool:
    """Gemini 1 and 2 models, which don't know Gemini 3's thinking levels."""
    return str(name).startswith(('gemini-1', 'gemini-2'))


def ask(client, prompt: str, **config):
    """Gemini's reply to the prompt. Gemini 3 thinks before every answer:
    a little is enough here and keeps the page quick."""
    name = model()
    config.setdefault('http_options', {'timeout': TIMEOUT_MS})
    if not is_older(name):
        config.setdefault('thinking_config', {'thinking_level': 'low'})
    return client.models.generate_content(model=name, contents=prompt, config=config)
