import json
"""Project-owned static accessibility, Russian locale, and token checks."""
from html.parser import HTMLParser
from pathlib import Path
import re

root = Path(__file__).resolve().parent.parent
html = (root/'web/index.html').read_text()
css = (root/'web/style.css').read_text()
js = (root/'web/app.js').read_text()+'\n'+(root/'web/map.js').read_text()+'\n'+(root/'web/workflow.js').read_text()+'\n'+(root/'web/scenarios.js').read_text()+'\n'+(root/'web/emulator.js').read_text()


class Check(HTMLParser):
    ids = set()
    labels = set()
    controls = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if 'id' in a:
            assert a['id'] not in self.ids, 'Duplicate id '+a['id']
            self.ids.add(a['id'])
        if tag == 'html':
            assert a.get('lang') == 'ru'
        if tag == 'label':
            self.labels.add(a.get('for'))
        if tag in ('input', 'select'):
            self.controls.append(a)
        if tag == 'form':
            assert 'novalidate' in a
        if tag == 'dialog':
            assert 'aria-labelledby' in a


check = Check(); check.feed(html)
for a in check.controls:
    assert a.get('id') in check.labels or a.get('aria-label'), 'Missing label: '+str(a)
assert not re.search(r'\b(?:alert|confirm|prompt)\s*\(', js)
assert 'scrollbar-color:' in css and '::-webkit-scrollbar' in css
assert 'focus-visible' in css and 'prefers-reduced-motion' in css
assert 'role="status"' in html and 'role="alert"' in html
# The committed palette fixture makes token checks reproducible in clean builds.
palette = json.loads((root/'tests/ui-colors.json').read_text())
for key in ['primary', 'ink', 'muted', 'surface', 'background', 'line', 'secondary', 'success', 'danger']:
    value = re.search(r'--'+key+r':(#[0-9a-fA-F]{3,6})', css)[1].lower()
    if value == '#fff':
        value = '#ffffff'
    assert value == palette[key], 'Design token drift: '+key
print('UI: locale, labels, dialogs, forms, focus, motion, scrollbars and token values passed.')

# The portable calculator shares canonical styles and native form controls.
portable=(root/'geofactor/index.html').read_text()
assert '<html lang="ru">' in portable and 'novalidate' in portable
assert 'href="../web/style.css"' in portable
assert 'role="status"' in portable and 'role="alert"' in portable
assert not re.search(r'<(?:script|link)[^>]+(?:src|href)="https?://',portable)
assert 'aria-label' in (root/'geofactor/coordinate-input.js').read_text()
print('Portable UI: local assets, shared tokens, form and feedback passed.')
