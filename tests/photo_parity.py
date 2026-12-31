"""Compare pixel results and metadata across two verified portable installations."""
from pathlib import Path
from hashlib import sha256
import json
import subprocess
import sys

root = Path(sys.argv[1]).resolve()
internal = root/"_internal"
sys.path.insert(0,str(internal))
def offline(event,args):
    if event in ("socket.connect","socket.getaddrinfo"):
        raise AssertionError("The photo comparison is offline")
sys.addaudithook(offline)

from PIL import Image, ImageDraw, ImageCms
from io import BytesIO
from comparison import compose_comparison
from export_metadata import APP_VERSION
from imaging import exiftool_executable, open_photo
from language import configure_language
from looks import Look, apply_look
from portable_paths import ROOT
from restoration import export_look_variant

assert ROOT.resolve()==root and APP_VERSION==sys.argv[2]
work = Path("photo-comparison").resolve()
work.mkdir(exist_ok=True)
original = work/"Archivfoto Müller.jpg"
reference = work/"1.7.json"
if APP_VERSION=="1.7":
    assert not original.exists()
    with Image.new("RGB",(576,392),"#182547") as chart:
        painter = ImageDraw.Draw(chart)
        for i in range(256):
            painter.line((i*2,0,i*2,391),(i,255-i,(i*17)%256),width=2)
        painter.ellipse((250,66,550,340),fill="#eb8a29")
        exif = Image.Exif()
        exif[271], exif[315], exif[274] = "Archiv 1994", "Photo Test", 6
        chart.save(original, quality=94, exif=exif, dpi=(300,300))
tool = exiftool_executable(root)
assert tool
directory = work/APP_VERSION
directory.mkdir()
def pixels(image):
    return [image.mode,list(image.size),sha256(image.tobytes()).hexdigest()]
result = dict(input=sha256(original.read_bytes()).hexdigest())
look = Look("portra160nc",55)
photo,dpi = open_photo(original)
assert photo.size==(392,576)
with photo, apply_look(photo,look) as preview:
    result.update(photo=pixels(photo),preview=pixels(preview),dpi=dpi)
    assert result["photo"]!=result["preview"]
    for language in ("de","en"):
        configure_language(language)
        with compose_comparison(photo,preview,.47) as side_by_side:
            result[language]=pixels(side_by_side)
    assert result["de"]!=result["en"]
    with apply_look(photo,Look(look.key,0)) as restored:
        assert pixels(restored)==result["photo"]
    for fmt in ("TIFF","JPEG 95 · 4:4:4","WebP verlustfrei"):
        folder = directory/fmt.split()[0]
        record = {}
        parent = dict(prompt="Korn bewahren · keep the texture",seed=42)
        saved,_ = export_look_variant(original,original,None,0,folder,fmt,tool,look,parent,record,lambda:False)
        tags = json.loads(subprocess.check_output([tool,"-config",internal/"exiftool_restorenate.config",
                    "-j","-Make","-Artist","-Orientation#","-XResolution","-YResolution",
                    "-XMP-restorenate:Settings",saved],timeout=45))[0]
        del tags["SourceFile"]
        settings = json.loads(tags.pop("Settings"))
        assert tags["Make"]=="Archiv 1994" and tags["Artist"]=="Photo Test" and tags["Orientation"]==1,tags
        assert settings.pop("version")==APP_VERSION
        assert settings["luts"]==[look.record()] and settings["prompt"]==parent["prompt"] and settings["seed"]==42
        with Image.open(saved) as output:
            rgb=output.convert("RGB")
            assert rgb.size==photo.size
            if not fmt.startswith("JPEG"):
                assert pixels(rgb)==pixels(preview)
            profile = ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(BytesIO(output.info["icc_profile"])))
            assert "srgb" in profile.lower()
            result[fmt]=dict(path=saved.name,pixels=pixels(rgb),tags=tags,settings=settings,icc=profile)
assert result["input"]==sha256(original.read_bytes()).hexdigest()
dest = work/(APP_VERSION+".json")
dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
if APP_VERSION!="1.7":
    previous = json.loads(reference.read_text(encoding="utf-8"))
    actual = json.loads(dest.read_text(encoding="utf-8"))
    assert previous==actual, [(k,v,actual.get(k)) for k,v in previous.items() if v!=actual.get(k)]
    print("MATCH 1.7", APP_VERSION, "all photo pixels, captions and settings except the version")
print("PHOTO",APP_VERSION,dest.read_text(encoding="utf-8"),flush=True)
