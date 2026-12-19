"""Live CPU test of the pinned runtime and shipped model definitions."""
from pathlib import Path
import sys
from threading import Event
from unittest.mock import patch
package = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(package / '_internal' if (package / '_internal').is_dir() else package))
from portable_setup import Setup
from assistant_backend import AssistantPreload, generate

if __name__ == '__main__':
    cancel = Event()
    setup = Setup()
    key = sys.argv[1]
    context = dict(method='Fibo2-Edit', image_1_available=True, image_2_available=False,
                   current_prompt='', request='Mach den Hintergrund blau und behalte die rote Jacke.')
    selection = AssistantPreload(key, 'CPU')
    selection.download(setup)
    assert not setup.remaining_downloads(selection.files())
    with patch.object(setup, 'stream', side_effect=AssertionError('Assistant tried to download again')):
        draft = generate(setup, key, '', False, context, cancel)
    print(key, draft, flush=True)
    assert 'blue' in draft.lower() and 'red' in draft.lower()
    context.update(current_prompt=draft, previous_request=context['request'],
                   request='Ändere die Hintergrundfarbe zu Grün. Die rote Jacke soll bleiben.')
    updated = generate(setup, key, '', False, context, cancel)
    print(key, updated, flush=True)
    assert 'green' in updated.lower() and 'red' in updated.lower()
