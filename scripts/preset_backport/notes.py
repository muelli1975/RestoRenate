"""Correct the superseded settings-location paragraph after the public archive update."""
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from release_assets import api

repository = os.environ['GITHUB_REPOSITORY']
for tag in ('v1.0', 'v1.1', 'v1.2', 'v1.3'):
    endpoint = f'repos/{repository}/releases/tags/{tag}'
    for attempt in range(120):
        release = json.loads(api(endpoint))
        body = release['body']
        if '5247b739975108a5de98d96a81dcd53d71e9ff24' in body:
            break
        time.sleep(15)
    else:
        raise RuntimeError(f'{tag} has not yet been updated')
    revised = body.replace('speichern Einstellungen und eigene Presets als', 'speichern persönliche Einstellungen als')
    revised = revised.replace('store settings and custom presets in', 'store personal settings in')
    if revised != body:
        result = json.loads(api(f"repos/{repository}/releases/{release['id']}", 'PATCH', body=revised))
        assert result['body'] == revised
