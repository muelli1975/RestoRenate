"""Include the credited original photographs in the portable package."""
from hashlib import sha1
from pathlib import Path
import shutil
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
COMMONS = 'https://upload.wikimedia.org/wikipedia/commons/'
PHOTOS = (
    ('Harry_Houdini.jpg', '0/0a/Harry_Houdini.jpg', '836ba72871e0755958dc17835cfe3be924ed6325'),
    ('Else_Lasker-Schueler_1907.jpg', '7/7e/ElseLaskerSch%C3%BCler1907.jpg',
     '489b26350992a64624ee473213df01445748bfc9'),
    ('Schwebebahn_Elberfeld.jpg',
     '0/02/Wuppertal,_Nordrhein-Westfalen_-_Schwebebahn_an_der_D%C3%B6ppersberger_'
     'Br%C3%BCcke_(Zeno_Ansichtskarten).jpg', '4b0fb674f993df998b84510146bfc1dd9c03e7c1'),
    ('Parkpop_Den_Haag_1981.jpg',
     '7/75/Punkers_in_het_Zuiderpark_in_Den_Haag_tijdens_Parkpop,_Bestanddeelnr_931-5795.jpg',
     '3342686e235f1a1649e30245ae8a3caabf696004'),
    ('Walter_Hasenclever_1917.jpg', '4/48/Walter_Hasenclever_by_Hugo_Erfurth,_1917.jpg',
     '58ce9bf39661068d326b6ff784d73e9edf375881'),
    ('Castiglione_Scherzo_di_Follia.jpg', 'd/d4/Scherzo_di_Follia_MET_DP160060.jpg',
     '0b6b34ae7f8259570f3e4ce1e062230db776e6ac'),
    ('Frida_Kahlo_1932.jpg', 'c/c0/Guillermo_Kahlo,_Frida_Kahlo,_1932.jpg',
     '9a963e9eba981401b18e6257fb9bc3fac217f3ad'),
)


def read_photo(request):
    for attempt in range(4):
        try:
            with urlopen(request, timeout=30) as response:
                return response.read()
        except HTTPError as error:
            if error.code not in (429, 503) or attempt == 3:
                raise
            delay = error.headers.get('Retry-After', '')
            seconds = int(delay) if delay.isdigit() else 15 * (attempt + 1)
            if seconds > 120:
                raise
            time.sleep(max(seconds, 5))


def bundle_examples(package):
    examples = package / 'test'
    shutil.copytree(ROOT / 'examples', examples, dirs_exist_ok=True)
    for filename, path, expected_hash in PHOTOS:
        request = Request(COMMONS + path,
                          headers={'User-Agent': 'RestoRenate build (github.com/muelli1975/RestoRenate)'})
        data = read_photo(request)
        digest = sha1(data).hexdigest()
        if digest != expected_hash:
            raise ValueError(f'{filename} differs from the credited Commons original.')
        (examples / filename).write_bytes(data)
        print(f'Bundled {filename} (SHA-1 {digest})')


if __name__ == '__main__':
    bundle_examples(Path(sys.argv[1]))
