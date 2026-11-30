"""Export report diagrams (TikZ) as cropped high-resolution PNGs for the demo video.

    python report/demo/render_diagrams.py            # -> report/demo/build/diag_<name>.png
"""
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
NAMES = ["overview", "arch", "seq", "burst", "detect", "humanize"]
DPI = 340


def render(name):
    BUILD.mkdir(exist_ok=True)
    job = f"d_{name}"
    cmd = ["pdflatex", "-interaction=nonstopmode", f"-jobname={job}", f"-output-directory={BUILD}",
           f"\\def\\DIAG{{{name}}}\\input{{diagram_wrap.tex}}"]
    r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
    pdf = BUILD / f"{job}.pdf"
    if not pdf.exists():
        print(r.stdout[-1500:])
        raise SystemExit(f"failed: {name}")
    stem = BUILD / f"tmp_{name}"
    subprocess.run(["pdftoppm", "-r", str(DPI), "-png", "-f", "1", "-l", "1", "-singlefile", str(pdf), str(stem)],
                   check=True, capture_output=True)
    im = Image.open(f"{stem}.png").convert("RGB")
    box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
    pad = 20
    im = im.crop((max(0, box[0] - pad), max(0, box[1] - pad), min(im.width, box[2] + pad), min(im.height, box[3] + pad)))
    out = BUILD / f"diag_{name}.png"
    im.save(out)
    Path(f"{stem}.png").unlink()
    print(f"  {out.name}  {im.size}")


if __name__ == "__main__":
    for n in (sys.argv[1:] or NAMES):
        render(n)
