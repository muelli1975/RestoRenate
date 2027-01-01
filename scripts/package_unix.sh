#!/usr/bin/env bash
set -euo pipefail

root=$1
case $(uname -s):$(uname -m) in
    Linux:x86_64)
        platform=x86_64-unknown-linux-gnu
        python_sha=6a9e62dad033790aef722dbd370e0ce76ce17b73627ba3ae679f537049350b39
        ;;
    Darwin:arm64)
        platform=aarch64-apple-darwin
        python_sha=2f11b8aa3726bdbd87dd9eb76568412faddf4f47e26913fa45d6a2e424972acd
        ;;
    *) exit 1 ;;
esac

mkdir -p "$root/_internal" "$root/runtime" "$root/tools"
rm -f -- "$root/README.md" "$root/README_DE_EN.txt"
cp Start.sh "$root/"
cp -r assets vendor licenses "$root/"
cp src/restorenate/*.py constraints-comfy-unix.txt download_manifest.json method_downloads.json assistant_downloads.json exiftool_restorenate.config "$root/_internal/"

stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
curl -fLS --retry 3 "https://github.com/astral-sh/python-build-standalone/releases/download/20261110/cpython-3.12.16%2B20261110-$platform-install_only_stripped.tar.gz" -o "$stage/python.tar.gz"
printf '%s  %s\n' "$python_sha" "$stage/python.tar.gz" | shasum -a 256 -c -
tar -xzf "$stage/python.tar.gz" -C "$root/runtime"
python="$root/runtime/python/bin/python3.12"
"$python" -I -m pip --isolated --disable-pip-version-check install \
    --no-cache-dir --only-binary=:all: --index-url https://pypi.org/simple -r requirements-unix.txt
"$python" -I -B -m pip --isolated --disable-pip-version-check check
"$python" -I -c 'import tkinter, customtkinter, numpy, onnxruntime; from PIL import Image'

exiftool_sha=668ea3acececb7235fbd0f4900e72d5f12c9b07e5c778fd36cb1e9b5828fd65a
if ! curl -fLS --connect-timeout 12 --max-time 90 --retry 1 https://exiftool.org/old_versions/Image-ExifTool-13.59.tar.gz -o "$stage/exiftool.tar.gz"; then
    # The author's Git tag contains the same exiftool executable and Perl library.
    exiftool_sha=87d3317882fdae9cb4dcfe57a96a378d0132ffc02c731315bf128b19ddcf7aac
    curl -fLS --retry 3 https://github.com/exiftool/exiftool/archive/refs/tags/13.59.tar.gz -o "$stage/exiftool.tar.gz"
fi
printf '%s  %s\n' "$exiftool_sha" "$stage/exiftool.tar.gz" | shasum -a 256 -c -
mkdir "$root/tools/exiftool"
tar -xzf "$stage/exiftool.tar.gz" -C "$root/tools/exiftool" --strip-components=1
test "$("$root/tools/exiftool/exiftool" -ver)" = 13.59

comfy_commit=$("$python" -I -c 'import ast; from pathlib import Path; tree = ast.parse(Path("src/restorenate/portable_setup.py").read_bytes()); print(next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "COMFY_COMMIT" for target in node.targets)))')
git init --quiet "$stage/comfy"
git -C "$stage/comfy" fetch --quiet --depth=1 https://github.com/Comfy-Org/ComfyUI.git "$comfy_commit"
mkdir "$root/vendor/ComfyUI"
git -C "$stage/comfy" archive --format=tar "$comfy_commit" | tar -xf - -C "$root/vendor/ComfyUI"

"$python" -I scripts/bundle_examples.py "$root"
"$python" -I scripts/bundle_upscalers.py "$root"

"$python" -I scripts/package_notices.py "$root"

mkdir -p "$root/_internal/tools"
git clone --quiet --depth=1 --branch b13171 https://github.com/ggml-org/llama.cpp.git "$stage/llama"
git -C "$stage/llama" rev-parse HEAD > "$root/_internal/tools/llama-source-commit.txt"
cmake -S "$stage/llama" -B "$stage/llama/build" -DCMAKE_BUILD_TYPE=Release \
    -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_METAL=OFF \
    -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_TOOLS=ON \
    -DLLAMA_BUILD_SERVER=ON -DLLAMA_CURL=OFF
cmake --build "$stage/llama/build" --config Release --target llama-server --parallel 3
cp "$stage/llama/build/bin/llama-server" "$root/_internal/tools/"
cp "$stage/llama/LICENSE" "$root/licenses/llama.cpp-LICENSE.txt"
"$root/_internal/tools/llama-server" --version

chmod +x "$root/Start.sh"
if [[ $(uname -s) == Darwin ]]; then
    bundle="$root/RestoRenate.app/Contents"
    mkdir -p "$bundle/MacOS" "$bundle/Resources"
    cp scripts/macos/Info.plist "$bundle/"
    printf '%s\n' '#!/bin/bash' 'exec "$(dirname -- "$0")/../../../Start.sh"' > "$bundle/MacOS/RestoRenate"
    chmod +x "$bundle/MacOS/RestoRenate"
    "$python" -I -c 'from PIL import Image; import sys; Image.open(sys.argv[1]).save(sys.argv[2])' scripts/macos/restorenate.png "$bundle/Resources/RestoRenate.icns"
    codesign --force --sign - "$root/RestoRenate.app"
fi
python3 scripts/portable_layout.py "$root" --install
