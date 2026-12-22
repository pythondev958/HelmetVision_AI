# HelmetVision AI
### Motorcycle road-safety intelligence | YOLOv8 + ByteTrack + calibrated speed

A computer-vision research proof of concept by **Omar Rasheed**. It turns a fixed-camera road video into an annotated MP4, JSON report, CSV track log, and a responsive static analytics dashboard. The aim is safer roads and evidence-based awareness, not automated policing.

## What it does
- Detects motorcycles and people with the official lightweight COCO YOLOv8n detector.
- Tracks motorcycles using ByteTrack; counts confirmed track IDs only once per clip.
- Associates people with motorcycles using spatial constraints. A separately trained motorcycle helmet detector supplies explicit helmet/no-helmet evidence.
- Aggregates repeated helmet observations. Missing or conflicting evidence is **Uncertain**, not an automatic no-helmet finding.
- Estimates speed in either direction when a tracked motorcycle crosses two calibrated road-plane gates; reports average speed between gates.
- Displays colored track overlays, gate lines, paths, IDs, and an annotated H.264 MP4; exports a report and CSV for dashboard review.
- Runs locally on CPU; no paid LLM API, Streamlit, online inference, or server subscription.

## Windows quick start (PowerShell)

Extract this ZIP to `D:\Personal\github_projects\HelmetVision_AI`. Open the folder in VS Code or PowerShell. Python 3.11 or 3.12 (64-bit) is recommended.

```powershell
cd D:\Personal\github_projects\HelmetVision_AI
py -3.11 -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
# CPU-only PyTorch wheels; avoids installing large CUDA libraries
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

If Python 3.11 is not installed, use `py -3.12` or your installed Python 3.11/3.12 executable. The dependencies need internet on first install. On a laptop, start with a short 10-second clip; processing can be slower than playback. No live-FPS claim is made.

## Step 1 — Get pretrained weights (no training necessary)

The official COCO checkpoint `yolov8n.pt` downloads automatically on the first inference run via Ultralytics.

The complementary, separately trained helmet detector is published by Rayyanafie as **HelmetDetection.onnx**. The author states it is for educational/research use only. Read [model documentation and licensing](models/README.md) first. To obtain the model:

```powershell
python tools/download_model.py
```

This asks for confirmation and downloads the research ONNX file from its upstream repository. If it fails, open the [upstream ONNX file page](https://github.com/Rayyanafie/Motorcycle-Helmet-Compliance-Detection-System/blob/main/HelmetDetection.onnx), use Download raw file, and save it as `models\HelmetDetection.onnx`. The helper records a SHA-256 of downloaded bytes but does not verify a publisher signature or preapproved hash. We leave these external model weights out of the ZIP; the supplied download links were checked, but model execution was not verified in the authoring environment.

The upstream model documents class IDs `0 Rider, 1 Helmet, 2 Plate, 3 NoHelmet`. We use only 1 and 3. No plate detection, recognition, OCR, or person identity storage is performed by the project (the underlying trained model has a plate class which is excluded from returned results). The model uses a 768-pixel input. If substituting another ONNX model, change its class ID mapping and input size accordingly; a construction hard-hat model is not an appropriate substitute.

## Step 2 — Get a traffic video

Preferred: record your own permitted footage from a stationary camera with an unobstructed view of passing motorcycles, or use stock footage you have rights to use. A side or angled fixed viewpoint with visible riders is ideal. Avoid shaky/moving clips for speed. Stock pages worth trying:

1. [Busy city intersection with motorbike traffic — Pexels](https://www.pexels.com/video/busy-city-intersection-with-motorbike-traffic-31343455/) (10 seconds, portrait).
2. [Street traffic in Bohicon, Benin — Pixabay](https://pixabay.com/videos/road-street-motorcycle-167796/) (landscape, motorcycles mixed with traffic).

Download from the original page and rename the video `traffic.mp4`. Put it in `inputs\traffic.mp4`. The source pages were found, but actual footage, fixed-camera suitability and model detection quality have not been tested here. Inspect the clip and confirm license/consent before using it publicly. Raw traffic footage is not included.

## Step 3 — Test detection first (no speed)

```powershell
python run.py --source inputs/traffic.mp4 --max-seconds 10 --preview
```

Press Q or Esc in the preview to stop and save the processed portion. Omit `--preview` for unattended processing. Default uses every second source frame and a helmet pass every second processed frame. For faster testing: `--stride 3 --imgsz 512 --helmet-every 3`. For small/distant riders, use a closer camera, lower stride, and increase scene `--imgsz` if the hardware permits. Use `--helmet-every 1` to gather more helmet evidence on brief tracks. An explicit helmet/no-helmet confidence threshold is 0.45; tune it responsibly.

Each run creates a new timestamped directory under `outputs`:
- `annotated.mp4` (H.264, browser and LinkedIn compatible)
- `report.json`
- `tracks.csv`

If encoding fails, the intermediate AVI remains for troubleshooting. The pipeline does not generate actual speed values without calibration. This is intentional.

## Step 4 — Enable speed estimation

Measure the actual road distance between two parallel markings on the same road plane, e.g. between surveyed lines. Use a fixed, non-panning camera, ideally a straight lane with negligible elevation changes. For measured 12 meters, for example:

```powershell
python calibrate.py inputs/traffic.mp4 --distance-m 12
```

Click four **road surface** points in this exact order:
1. far gate left endpoint
2. far gate right endpoint
3. near gate right endpoint
4. near gate left endpoint

The two gates should span the same lane and be physically parallel, not arbitrary pixel lines. Click **Enter** to save, R to reset, Esc to cancel. Then run:

```powershell
python run.py --source inputs/traffic.mp4 --calibration calibration.json --reference-speed 50 --preview
```

If using stock footage with unknown distance, a numerical demonstration is allowed only if clearly marked as assumed. For a hypothetical 10-meter separation:

```powershell
python calibrate.py inputs/traffic.mp4 --distance-m 10 --assumed
python run.py --source inputs/traffic.mp4 --calibration calibration.json --reference-speed 50
```

**Do not describe assumed-distance km/h as actual vehicle speeds.** Stock video may be edited, time-lapsed or variable-frame-rate. Calibrating with a measured distance still produces an estimate, not certified speed data. Reference speed is a user-defined review threshold, not a legal speed limit.

## Step 5 — Open the dashboard

In a second PowerShell window (inside the project folder):

```powershell
python -m http.server 8000 --directory dashboard
```

Open **http://localhost:8000**. It starts with an explicitly labeled illustrative sample report and a schematic — not actual model results. Click **Import report** and select your real `outputs\<run>\report.json`, then **Open video** to select the matching annotated MP4. Review track-level evidence, filter by helmet status, sort by speed, seek to a track's timestamp, and download CSV. Local uploads through these controls stay in your browser.

The dashboard is HTML/CSS/JavaScript, intentionally dependency-free. It runs on Vercel without a React build or a Python server. Inference remains local; the website does not accept or process new traffic videos on a server.

## Step 6 — Publish your reviewed POC

1. Review the real video, report, helmet observations, and speed assumptions. Do not publish unresolved or inaccurate results as validated findings. Inspect frames for identifiable faces/plates and only use footage permitted for public sharing; automatic anonymization is not provided.
2. Create a public GitHub repo named `HelmetVision_AI`; do not upload raw clips, the venv, private records, or external weights. The project is distributed as an educational source-code POC (AGPL-3.0-or-later for the original source; upstream model retains separate terms).
3. Optional: copy reviewed outputs into the dashboard. Keep only reports you have permission to share; this command does not upload anything.

```powershell
python tools/publish.py outputs/YOUR_RUN_DIRECTORY
# Optional video only after rights and privacy review:
# python tools/publish.py outputs/YOUR_RUN_DIRECTORY --include-video
```

4. Git commands (replace the placeholder with your real repository URL):
```powershell
git init
git add .
# Optional reviewed report (intentionally ignored by default):
# git add -f dashboard/data/report.json dashboard/data/tracks.csv
# Optional reviewed short video:
# git add -f dashboard/data/annotated.mp4
git commit -m "Build HelmetVision AI road safety research POC"
git branch -M main
git remote add origin https://github.com/pythondev958/HelmetVision_AI.git
git push -u origin main
```

5. In Vercel, choose **Add New Project**, import your GitHub repo, set **Root Directory** to `dashboard`, Framework Preset **Other**, leave build command empty, and use the default static output (root). Deploy. The sample dashboard works immediately; actual data appears only if reviewed exports were added to GitHub. If Vercel settings request an output directory explicitly, set it to `.`.
6. Post a short screen recording of the actual pipeline and dashboard on LinkedIn. Use the suggested draft in [LINKEDIN.md](LINKEDIN.md) **only after testing**. If using sample data, disclose that.

## Architecture

```mermaid
flowchart LR
    A[Fixed camera video] --> B[YOLOv8n + ByteTrack]
    A --> C[Pretrained helmet ONNX]
    B --> D[Motorcycle and rider association]
    C --> D
    D --> E[Temporal vote]
    B --> F[Road-plane gate crossing]
    G[Known distance + source FPS] --> F
    E --> H[Track report and overlays]
    F --> H
    H --> I[MP4 / JSON / CSV]
    I --> J[Static dashboard]
```

## How speed works

A planar homography maps the four gate endpoints to a normalized corridor. The bottom center of each tracked motorcycle box approximates its road contact point. When the center crosses each gate, the code interpolates the crossing time using original frame indices and source FPS. If both gates are crossed by the same track in sequence:

`estimated_speed_kmh = 3.6 * distance_between_gates_m / elapsed_seconds`

Crossings work in both directions. Observations separated by a long tracking gap, outside the calibrated corridor, or implausible speed values are rejected. Speed is calculated once per track. It is longitudinal average speed between the gates, not instantaneous radar speed; lateral motion, calibration error, missed detections, occlusion, unstable bounding boxes, track ID switches and edited frame timing reduce accuracy. Use constant-frame-rate footage, validate with known physical measurements, and do not use the prototype for enforcement.

## Limitations & verification

- Counts are confirmed **track IDs**, not a guaranteed unique-vehicle census. ID switches may split tracks.
- Helmet association is heuristic and estimates observed riders; nearby pedestrians, crowded scenes, hidden pillion riders, small heads, and model errors can cause misclassification. Missing evidence stays uncertain. The project makes no assertion that every actual rider is visible.
- Helmet classification uses at least three agreeing frame-level observations and at least 70% of all recorded evidence (including uncertain votes) by default. Helmet percentage is computed among classified motorcycle tracks; coverage is shown separately.
- Calibration is video-specific. Source FPS is used rather than processing speed. Variable-frame-rate or altered footage needs independent timestamp validation.
- Tests cover geometry, rider/head assignment, uncertainty, gate crossings, gaps, and report summary. The project code passed pure-core tests and syntax checks in the authoring environment; actual YOLO/ONNX inference, real-video quality, browser rendering, and Vercel deployment require local verification. No benchmark, accuracy, or production-readiness claim is made.
- External helmet model is for educational/research use only; seek relevant permission before using publicly or commercially, including model-output publication where applicable. The third-party weights are not distributed here. See [models/README.md](models/README.md).
- No facial recognition, license plate recognition, automatic citations, or enforcement.

## Source structure

```text
HelmetVision_AI/
  run.py                 # local inference, tracking, video/CSV/JSON exports
  calibrate.py           # interactive four-point road calibration
  helmetvision/core.py   # geometric association, voting and speed estimates
  tools/download_model.py
  tools/publish.py
  tests/test_core.py
  dashboard/             # static responsive dashboard (Vercel root)
  models/                # attribution and required external checkpoint
  inputs/                # user-provided permitted traffic footage
  outputs/               # timestamped run results (ignored)
  requirements.txt
  README.md
  LINKEDIN.md
```

GitHub: https://github.com/pythondev958  
Portfolio: https://omar-portfolio-xi-nine.vercel.app/

## License

Original project source: GNU Affero General Public License v3.0 or later (SPDX AGPL-3.0-or-later). Third-party models, libraries, and videos are subject to their respective licenses. See https://www.gnu.org/licenses/agpl-3.0.html and the model references.
