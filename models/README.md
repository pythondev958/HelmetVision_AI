# Model sources

- Scene: official Ultralytics `yolov8n.pt` (COCO classes 0 person, 3 motorcycle). Ultralytics downloads it on first use.
- Helmet: external research model by Rayyanafie: https://github.com/Rayyanafie/Motorcycle-Helmet-Compliance-Detection-System
  - File: `HelmetDetection.onnx`, YOLOv8, 768x768; published map 0 Rider, 1 Helmet, 2 Plate, 3 NoHelmet. This project uses only classes 1 and 3.
  - Obtain via the upstream file page's download option: https://github.com/Rayyanafie/Motorcycle-Helmet-Compliance-Detection-System/blob/main/HelmetDetection.onnx
  - Upstream explicitly limits the model to educational/research use. We do not distribute the weights or grant rights to use or redistribute them. Check dataset/model permissions before further use, including public/commercial distribution.
  - No third-party pickle checkpoint is automatically loaded. ONNX is required for the external detector. Download from the cited author, verify provenance, and run in an isolated environment if appropriate.
- Official Ultralytics licensing: https://www.ultralytics.com/license . Project source should be open under AGPL-3.0-compatible terms; the third-party model retains its own restrictions.
