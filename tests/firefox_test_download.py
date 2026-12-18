"""Check the unmodified Firefox download verdict without opening the test package."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import time

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service

temp = Path(os.environ['RUNNER_TEMP'])
folder = temp / 'test-download'
folder.mkdir(exist_ok=True)
artifact = os.environ['ARTIFACT_ID']
expected = os.environ['ARTIFACT_DIGEST'].removeprefix('sha256:').lower()
repo = os.environ['GITHUB_REPOSITORY']
options = Options()
options.binary_location = str(temp / 'mozilla' / 'firefox.exe')
options.set_preference('remote.prefs.recommended', False)
options.set_preference('browser.download.folderList', 2)
options.set_preference('browser.download.dir', str(folder))
options.set_preference('browser.download.useDownloadDir', True)
service = Service(executable_path=shutil.which('geckodriver'), service_args=['--allow-system-access'])
with webdriver.Firefox(options=options, service=service) as browser:
    browser.set_page_load_timeout(55)
    with browser.context('chrome'):
        protection = browser.execute_script("""
            return ['malware.enabled', 'downloads.enabled', 'downloads.remote.enabled',
                    'downloads.remote.block_dangerous'].every(
                k => Services.prefs.getBoolPref('browser.safebrowsing.' + k, false));
        """)
        if not protection:
            raise RuntimeError('Firefox download protection is inactive')
    browser.get(f"https://github.com/{repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}")
    link = browser.execute_script("""
        const a = document.createElement('a');
        a.href = arguments[0]; a.textContent = 'Windows test download';
        Object.assign(a.style, {position:'fixed', top:'15px', left:'15px', zIndex:2147483647});
        document.body.appendChild(a); return a;
    """, f'https://nightly.link/{repo}/actions/artifacts/{artifact}.zip')
    try:
        link.click()
    except TimeoutException:
        pass
    with browser.context('chrome'):
        deadline = time.monotonic() + 540
        while time.monotonic() < deadline:
            result = browser.execute_async_script("""
                const done = arguments[arguments.length - 1];
                const {Downloads} = ChromeUtils.importESModule('resource://gre/modules/Downloads.sys.mjs');
                Downloads.getList(Downloads.PUBLIC).then(l => l.getAll()).then(items => {
                    const d = items.at(-1);
                    done(d && d.stopped ? {success:d.succeeded, name:PathUtils.filename(d.target.path),
                         verdict:d.error?.reputationCheckVerdict || null,
                         blocked:!!d.error?.becauseBlockedByReputationCheck} : null);
                }).catch(e => done({error:e.name}));
            """)
            if result:
                break
            time.sleep(2)
        else:
            raise TimeoutError('No completed Firefox download')
    print('Firefox', browser.capabilities['browserVersion'], json.dumps(result), flush=True)
    if not result.get('success'):
        raise RuntimeError('Firefox did not accept the test download')
    with (folder / result['name']).open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError('Downloaded bytes differ from the artifact produced by the build')
    print('Verified artifact', artifact, actual)
