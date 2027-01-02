"""The organiser's console as it is once every event on it was opened: a later
event's panel is fetched when its event is opened (UPG-833)."""
import re

_LATER = re.compile(r'<div id="detail-panel-[^"]+"[^>]* data-panel-from="([^"]+)"[^>]*>.*?</div>', re.S)


def every_event_opened(client, html):
    def panel(match):
        answer = client.get(match.group(1))
        assert answer.status_code == 200, match.group(1)
        return answer.get_data(as_text=True)
    return _LATER.sub(panel, html)
