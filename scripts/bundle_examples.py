"""Include the credited original photographs in the portable package."""
from hashlib import sha1
from pathlib import Path
import shutil
import sys
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
COMMONS = 'https://upload.wikimedia.org/wikipedia/commons/'
PHOTOS = (
    ('Harry_Houdini.jpg', '0/0a/Harry_Houdini.jpg', '836ba72871e0755958dc17835cfe3be924ed6325'),
    ('Else_Lasker-Schueler_1907.jpg', '7/7e/ElseLaskerSch%C3%BCler1907.jpg',
     '489b26350992a64624ee473213df01445748bfc9'),
    ('Schwebebahn_Elberfeld.jpg',
     '0/02/Wuppertal%2C_Nordrhein-Westfalen_-_Schwebebahn_an_der_D%C3%B6ppersberger_'
     'Br%C3%BCcke_%28Zeno_Ansichtskarten%29.jpg', None),
)


def bundle_examples(package):
    examples = package / 'examples'
    shutil.copytree(ROOT / 'examples', examples, dirs_exist_ok=True)
    for filename, path, expected_hash in PHOTOS:
        request = Request(COMMONS + path,
                          headers={'User-Agent': 'RestoRenate build (github.com/muelli1975/RestoRenate)'})
        with urlopen(request, timeout=30) as response:
            data = response.read()
        digest = sha1(data).hexdigest()
        if expected_hash is not None and digest != expected_hash:
            raise ValueError(f'{filename} differs from the credited Commons original.')
        (examples / filename).write_bytes(data)
        print(f'Bundled {filename} (SHA-1 {digest})')


if __name__ == '__main__':
    bundle_examples(Path(sys.argv[1]))
