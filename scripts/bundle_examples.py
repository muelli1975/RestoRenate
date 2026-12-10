"""Include the credited original photograph in the portable package."""
from hashlib import file_digest
from pathlib import Path
import shutil
import sys
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def bundle_examples(package):
    examples = package / 'examples'
    shutil.copytree(ROOT / 'examples', examples, dirs_exist_ok=True)
    houdini = examples / 'Harry_Houdini.jpg'
    request = Request('https://upload.wikimedia.org/wikipedia/commons/0/0a/Harry_Houdini.jpg',
                      headers={'User-Agent': 'RestoRenate build (github.com/muelli1975/RestoRenate)'})
    with urlopen(request, timeout=30) as response, houdini.open('wb') as target:
        shutil.copyfileobj(response, target)
    with houdini.open('rb') as photo:
        if file_digest(photo, 'sha1').hexdigest() != '836ba72871e0755958dc17835cfe3be924ed6325':
            raise ValueError('The Houdini photograph differs from the credited Commons original.')


if __name__ == '__main__':
    bundle_examples(Path(sys.argv[1]))
