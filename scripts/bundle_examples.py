"""Copy the credited test photographs and their sources into a portable package."""
from pathlib import Path
import shutil
import sys


def bundle_examples(package):
    source = Path(__file__).resolve().parents[1] / 'examples'
    shutil.copytree(source, package / 'test', dirs_exist_ok=True)


if __name__ == '__main__':
    bundle_examples(Path(sys.argv[1]))
