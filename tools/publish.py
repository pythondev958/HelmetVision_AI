"""Copy reviewed local results into the static dashboard. Does not upload anywhere."""
import argparse,json,shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("run_dir",help="Timestamped outputs folder")
p.add_argument("--include-video",action="store_true",help="Only if footage and model-output publication are permitted and privacy reviewed")
a=p.parse_args()
source=Path(a.run_dir); dest=ROOT/"dashboard"/"data"
report=json.loads((source/"report.json").read_text(encoding="utf-8"))
if report.get("mode")!="processed_video": raise SystemExit("Expected a processed-video report.")
if a.include_video and not (source/"annotated.mp4").is_file(): raise SystemExit("Annotated H.264 MP4 missing.")
print("Confirm rights to publish the model outputs and footage, and inspect for identifiable people/plates.")
if input("Copy reviewed results into public dashboard? [y/N] ").strip().lower()!="y": raise SystemExit("Cancelled.")
for name in ["report.json","tracks.csv"]: shutil.copy2(source/name,dest/name)
if a.include_video: shutil.copy2(source/"annotated.mp4",dest/"annotated.mp4")
else: (dest/"annotated.mp4").unlink(missing_ok=True)
print("Copied locally. For GitHub publication, explicitly git add -f dashboard/data/report.json dashboard/data/tracks.csv (and annotated.mp4 if permitted).")
