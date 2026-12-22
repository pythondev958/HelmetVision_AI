"""Opt-in download of the public research-model ONNX (not a pickle checkpoint)."""
from pathlib import Path
from urllib.request import urlopen, Request
import hashlib
import shutil

ROOT=Path(__file__).resolve().parents[1]
URL="https://raw.githubusercontent.com/Rayyanafie/Motorcycle-Helmet-Compliance-Detection-System/main/HelmetDetection.onnx"
target=ROOT/"models"/"HelmetDetection.onnx"
if target.is_file():
    print(f"Already exists: {target}")
    raise SystemExit(0)
print("Research-only external ONNX; review models/README.md and upstream terms first.")
if input("Download model from the cited repository? [y/N] ").strip().lower()!="y":
    raise SystemExit("Cancelled.")
tmp=target.with_suffix(".download")
try:
    with urlopen(Request(URL,headers={"User-Agent":"HelmetVision-Research-POC"}),timeout=60) as source, tmp.open("wb") as output:
        shutil.copyfileobj(source,output)
    with tmp.open("rb") as f:
        header=f.read(256)
    if tmp.stat().st_size<100_000 or header.startswith((b"version https://git-lfs",b"<",b"{")):
        raise RuntimeError("Response is not a complete ONNX file. Use the manual download link in models/README.md.")
    with tmp.open("rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest()
    tmp.replace(target)
    print(f"Saved {target}\nSHA-256 (recorded, not independently verified): {digest}")
finally:
    tmp.unlink(missing_ok=True)
