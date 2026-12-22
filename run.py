"""Process a local traffic video with YOLO + ByteTrack and export a road-safety report."""
import argparse
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import subprocess
import time
from functools import lru_cache

ROOT=Path(__file__).resolve().parent
from helmetvision.core import (Detection, Track, Calibration, assign_riders, helmet_evidence,
    summarize, HELMET, BARE, UNKNOWN)

def parse():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True,help="Local MP4/AVI/MOV video, fixed camera for speed")
    p.add_argument("--scene-model",default="yolov8n.pt",help="Official COCO scene detector (person 0, motorcycle 3)")
    p.add_argument("--helmet-model",default=str(ROOT/"models/HelmetDetection.onnx"))
    p.add_argument("--calibration",help="Video-specific calibration JSON from calibrate.py")
    p.add_argument("--reference-speed",type=float,default=50,help="Illustrative speed reference, NOT a legal limit")
    p.add_argument("--device",default="cpu")
    p.add_argument("--imgsz",type=int,default=640)
    p.add_argument("--helmet-imgsz",type=int,default=768)
    p.add_argument("--conf",type=float,default=.30)
    p.add_argument("--helmet-conf",type=float,default=.45)
    p.add_argument("--stride",type=int,default=2,help="Process every Nth source frame")
    p.add_argument("--helmet-every",type=int,default=2,help="Run helmet detector every Nth processed frame")
    p.add_argument("--min-votes",type=int,default=3)
    p.add_argument("--max-seconds",type=float,help="Optional source-video time limit")
    p.add_argument("--max-width",type=int,default=1280)
    p.add_argument("--out",default=str(ROOT/"outputs"))
    p.add_argument("--preview",action="store_true")
    p.add_argument("--hud-position",choices=["top","bottom"],default="top",help="Position of the embedded video analytics panel")
    a=p.parse_args()
    if not all(x>0 for x in [a.stride,a.helmet_every,a.min_votes,a.imgsz,a.helmet_imgsz,a.max_width]): p.error("Sizes and intervals must be positive")
    if not all(0<x<=1 for x in [a.conf,a.helmet_conf]): p.error("Confidence must be between 0 and 1")
    if not math.isfinite(a.reference_speed) or a.reference_speed<=0: p.error("Reference speed must be positive")
    if a.max_seconds is not None and (not math.isfinite(a.max_seconds) or a.max_seconds<=0): p.error("Max seconds must be positive")
    if not Path(a.source).is_file(): p.error("Pass an existing local video path")
    if not Path(a.helmet_model).is_file() or Path(a.helmet_model).suffix.lower()!=".onnx":
        p.error("Download the helmet ONNX using python tools/download_model.py or see models/README.md")
    return a

def detections(result):
    boxes=result.boxes
    if boxes is None or len(boxes)==0: return []
    ids=boxes.id.int().cpu().tolist() if boxes.id is not None else [None]*len(boxes)
    return [(tuple(xy),int(c),float(s),i) for xy,c,s,i in zip(
        boxes.xyxy.cpu().tolist(),boxes.cls.cpu().tolist(),boxes.conf.cpu().tolist(),ids)]

def main():
    a=parse()
    import cv2
    import numpy as np
    import imageio_ffmpeg
    from ultralytics import YOLO
    cal=None
    if a.calibration:
        payload=json.loads(Path(a.calibration).read_text(encoding="utf-8"))
        if payload.get("video_name") and payload["video_name"]!=Path(a.source).name:
            raise SystemExit("Calibration filename differs from source. Recalibrate for this clip.")
        cal=Calibration(payload["points"],float(payload["distance_m"]),bool(payload.get("assumed",False)))
    cap=cv2.VideoCapture(a.source)
    fps=cap.get(cv2.CAP_PROP_FPS)
    if not cap.isOpened() or not math.isfinite(fps) or fps<=0:
        cap.release(); raise SystemExit("Cannot open video or determine valid FPS.")
    total=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"Source: {Path(a.source).name} | {fps:.2f} FPS | CPU-friendly stride {a.stride}")
    print("Speed:", "assumed-distance demonstration" if cal and cal.assumed else "calibrated estimate" if cal else "disabled (no calibration)")
    scene=YOLO(a.scene_model, task="detect")
    helmet=YOLO(a.helmet_model,task="detect")
    # No third-party model checkpoint deserialization; external detector is ONNX.
    out=Path(a.out)/datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    out.mkdir(parents=True,exist_ok=False)
    raw=out/"_intermediate.avi"
    final=out/"annotated.mp4"
    tracks={}; writer=None; idx=-1; processed=0; started=time.perf_counter(); last_t=0.0
    colors={HELMET:(150,219,64),BARE:(80,125,255),UNKNOWN:(0,198,255)}
    interrupted=False
    try:
        while True:
            ok,frame=cap.read()
            if not ok: break
            idx+=1
            t=idx/fps
            if a.max_seconds is not None and t>=a.max_seconds: break
            if idx%a.stride: continue
            h,w=frame.shape[:2]
            target_w=min(w,a.max_width)
            target_w=max(2,target_w//2*2)
            target_h=max(2,round(h*target_w/w)//2*2)
            if (w,h)!=(target_w,target_h): frame=cv2.resize(frame,(target_w,target_h))
            h,w=frame.shape[:2]
            if writer is None:
                writer=cv2.VideoWriter(str(raw),cv2.VideoWriter_fourcc(*"MJPG"),fps/a.stride,(w,h))
                if not writer.isOpened(): raise RuntimeError("OpenCV video writer could not open.")
            # process original frame, then annotate
            result=scene.track(frame,persist=True,tracker="bytetrack.yaml",
                               classes=[0,3],conf=a.conf,imgsz=a.imgsz,device=a.device,verbose=False)[0]
            scene_dets=detections(result)
            bikes=[Detection(x,"motorcycle",s,i) for x,c,s,i in scene_dets if c==3 and i is not None]
            people=[Detection(x,"person",s,i) for x,c,s,i in scene_dets if c==0]
            associates=assign_riders(bikes,people)
            for b in bikes:
                track=tracks.setdefault(b.track_id,Track(b.track_id,t,t))
                track.observe(t,(b.foot[0]/w,b.foot[1]/h),cal)
            heads=[]
            if bikes and processed%a.helmet_every==0:
                hr=helmet.predict(frame,conf=a.helmet_conf,imgsz=a.helmet_imgsz,
                                  classes=[1,3],device=a.device,verbose=False)[0]
                heads=[Detection(x,HELMET if c==1 else BARE,s) for x,c,s,i in detections(hr) if c in (1,3)]
                for bike_id,evidence in helmet_evidence(associates,heads).items():
                    tracks[bike_id].vote(evidence)
            # Gate overlay (road surface only)
            if cal:
                pts=np.array([(int(x*w),int(y*h)) for x,y in cal.points],np.int32)
                overlay=frame.copy()
                cv2.fillConvexPoly(overlay,pts,(180,110,20))
                cv2.addWeighted(overlay,.12,frame,.88,0,frame)
                cv2.polylines(frame,[pts],True,(218,175,76),1,cv2.LINE_AA)
                for k,(i,j) in enumerate([(0,1),(3,2)]):
                    cv2.line(frame,tuple(pts[i]),tuple(pts[j]),(255,204,94),3,cv2.LINE_AA)
                    x,y=pts[i]; cv2.putText(frame,f"GATE {k+1}",(x,max(19,y-8)),cv2.FONT_HERSHEY_SIMPLEX,.5,(255,225,160),2,cv2.LINE_AA)
            for b in bikes:
                tr=tracks[b.track_id]; status=tr.status(a.min_votes); color=colors[status]
                x1,y1,x2,y2=map(int,b.box)
                cv2.rectangle(frame,(x1,y1),(x2,y2),color,max(2,round(w/500)))
                if len(tr.path)>1:
                    cv2.polylines(frame,[np.array([(int(x*w),int(y*h)) for x,y in tr.path],np.int32)],
                                  False,color,2,cv2.LINE_AA)
                text=f"#{b.track_id} | "+{HELMET:"HELMET",BARE:"NO HELMET",UNKNOWN:"UNCERTAIN"}[status]
                if tr.speed_kmh is not None:
                    speed_tag="demo" if cal and cal.assumed else "est."
                    text+=f" | {tr.speed_kmh:.0f} km/h {speed_tag}"
                draw_label(cv2,frame,text,x1,y1,color)
            # Head boxes show detector evidence, not enforcement decisions.
            for head in heads:
                x1,y1,x2,y2=map(int,head.box)
                cv2.rectangle(frame,(x1,y1),(x2,y2),colors[head.label],1)
            confirmed=[tr.record(a.min_votes) for tr in tracks.values() if tr.observations>=3]
            stats=summarize(confirmed,a.reference_speed)
            draw_hud(frame,stats,t,cal,a.hud_position)
            writer.write(frame)
            processed+=1; last_t=t
            if processed%30==0:
                print(f"Frame {idx+1}/{total or '?'} | {stats['motorcycles']} tracks | {processed/max(.01,time.perf_counter()-started):.1f} processed fps",flush=True)
            if a.preview:
                # Fit the preview to a normal desktop without changing the exported video.
                preview_scale=min(1.0,1050/w,780/h)
                preview_frame=cv2.resize(frame,(max(1,round(w*preview_scale)),max(1,round(h*preview_scale)))) if preview_scale<1 else frame
                cv2.imshow("HelmetVision AI - review",preview_frame)
                if cv2.waitKey(1)&255 in (ord("q"),27): interrupted=True; break
    except KeyboardInterrupt:
        interrupted=True
        print("Stopping; exporting processed portion.")
    finally:
        cap.release()
        if writer: writer.release()
        if a.preview: cv2.destroyAllWindows()
    if not processed: raise SystemExit("No frames processed.")
    # Encode H.264 for Chromium/Edge/Safari and LinkedIn.
    try:
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-y","-hide_banner","-loglevel","error",
                        "-i",str(raw),"-c:v","libx264","-preset","fast","-crf","23",
                        "-pix_fmt","yuv420p","-movflags","+faststart",str(final)],check=True)
        raw.unlink()
    except (OSError,subprocess.CalledProcessError) as err:
        print(f"MP4 transcoding failed: {err}. Intermediate video kept: {raw}")
        final.unlink(missing_ok=True)
    records=sorted((tr.record(a.min_votes) for tr in tracks.values() if tr.observations>=3),key=lambda r:r["first_s"])
    report={"schema_version":1,"mode":"processed_video","source_name":Path(a.source).name,
            "generated_at":datetime.now(timezone.utc).isoformat(),"duration_s":round(last_t+a.stride/fps,2),
            "source_fps":round(fps,3),"processed_frames":processed,
            "processing_fps":round(processed/max(.01,time.perf_counter()-started),2),
            "speed_mode":"assumed_distance" if cal and cal.assumed else "measured_distance" if cal else "disabled",
            "calibration":cal.to_dict() if cal else None,"partial":interrupted,
            "summary":summarize(records,a.reference_speed),"tracks":records,
            "models":{"scene":Path(a.scene_model).name,"helmet":Path(a.helmet_model).name,"tracker":"ByteTrack"}}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    fields=["track_id","first_s","last_s","observations","helmet_status","helmet_votes","no_helmet_votes",
            "uncertain_votes","estimated_speed_kmh","speed_at_s"]
    with (out/"tracks.csv").open("w",newline="",encoding="utf-8") as f:
        cw=csv.DictWriter(f,fieldnames=fields);cw.writeheader();cw.writerows(records)
    print(json.dumps(report["summary"],indent=2))
    print(f"Finished: {out}\nReview report/video before sharing. Track counts and speeds are estimates, not enforcement evidence.")

def draw_label(cv2,frame,text,x,y,color):
    w=frame.shape[1]
    scale=max(.43,min(1.1,w/1050))
    thickness=max(1,round(scale*1.5))
    pad=max(4,round(w/180))
    (tw,th),_=cv2.getTextSize(text,cv2.FONT_HERSHEY_SIMPLEX,scale,thickness)
    # Long speed/status labels must fit inside the frame.
    if tw+2*pad>w:
        scale*=max(.1,(w-2*pad)/max(1,tw))
        thickness=max(1,round(scale*1.5))
        (tw,th),_=cv2.getTextSize(text,cv2.FONT_HERSHEY_SIMPLEX,scale,thickness)
    h=frame.shape[0]
    x=max(0,min(x,w-tw-2*pad)); y=max(th+2*pad,min(h-1,y))
    cv2.rectangle(frame,(x,max(0,y-th-2*pad)),(min(w-1,x+tw+2*pad),y),color,-1)
    cv2.putText(frame,text,(x+pad,y-pad),cv2.FONT_HERSHEY_SIMPLEX,scale,(15,24,30),thickness,cv2.LINE_AA)

@lru_cache(maxsize=32)
def _hud_font(size,bold=False):
    """Use local system fonts; Pillow is already a YOLO dependency."""
    from PIL import ImageFont
    candidates=(
        ["C:/Windows/Fonts/segoeuib.ttf","C:/Windows/Fonts/arialbd.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf","DejaVuSans-Bold.ttf"]
        if bold else
        ["C:/Windows/Fonts/segoeui.ttf","C:/Windows/Fonts/arial.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf","DejaVuSans.ttf"]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path,size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _hud_image(stats,t,cal):
    """Render a high-contrast 1000 x 236 analytics panel in RGB.

    All values come from the existing per-frame track summary. The speed bar
    differentiates a measured road distance, an assumed demonstration
    distance, and an uncalibrated source. No speed is invented.
    """
    from PIL import Image,ImageDraw
    image=Image.new("RGB",(1000,236),(12,22,30))
    d=ImageDraw.Draw(image)
    white=(238,246,249)
    muted=(156,176,187)
    green=(99,225,164)
    amber=(248,209,105)
    coral=(255,132,115)
    cyan=(111,205,245)

    def label(x,y,value,size,color=white,bold=False,max_width=None,align="left"):
        value=str(value)
        font=_hud_font(size,bold)
        if max_width:
            while size>10 and d.textlength(value,font=font)>max_width:
                size-=1
                font=_hud_font(size,bold)
        box=d.textbbox((0,0),value,font=font)
        if align=="right":
            x-=d.textlength(value,font=font)
        d.text((int(x),int(y-box[1])),value,font=font,fill=color)

    # Title and source-video time (not processing time).
    d.rounded_rectangle((20,14,25,49),radius=2,fill=green)
    label(38,12,"HELMETVISION AI",35,white,True,max_width=602)
    label(38,53,"MOTORCYCLE SAFETY ANALYTICS",14,muted,True,max_width=652)
    label(977,19,"VIDEO ANALYSIS",15,green,True,align="right")
    label(977,45,f"CLIP  {t:05.1f}s",18,muted,True,align="right")
    d.line((20,77,980,77),fill=(49,68,79),width=1)

    # Four equal cards. Numbers stay readable when scaled to a mobile feed.
    items=[
        ("TRACKS",stats["motorcycles"],white),
        ("HELMET",stats["helmet_observed"],green),
        ("NO HELMET",stats["no_helmet_observed"],coral),
        ("UNCERTAIN",stats["uncertain"],amber),
    ]
    card_w=231
    for i,(name,value,color) in enumerate(items):
        x=20+i*243
        d.rounded_rectangle((x,86,x+card_w,171),radius=9,fill=(23,38,48),outline=(48,67,78),width=1)
        d.rounded_rectangle((x+9,96,x+13,161),radius=2,fill=color)
        label(x+22,98,name,17,color,True,max_width=card_w-35)
        label(x+22,122,value,37,white,True,max_width=card_w-35)

    # Speed values and mode label are explicit, including assumed distance.
    d.rounded_rectangle((20,180,980,224),radius=8,fill=(19,33,43))
    if cal is None:
        label(32,187,"SPEED",15,cyan,True)
        label(32,203,"Calibration needed",15,muted,False)
        label(968,195,"YOLOv8  /  BYTETRACK  /  ONNX",15,muted,True,align="right",max_width=535)
    else:
        speed=stats["mean_speed_kmh"]
        mode="DEMO SPEED / ASSUMED DISTANCE" if cal.assumed else "CALIBRATED SPEED ESTIMATE"
        label(32,186,mode,13,amber if cal.assumed else cyan,True,max_width=440)
        label(32,202,"Awaiting both gates" if speed is None else f"Avg {speed:.1f} km/h",18,white,True,max_width=425)
        label(500,187,"SPEED SAMPLES",13,muted,True,max_width=210)
        label(500,202,f'{stats["speed_measured"]} / {stats["motorcycles"]}',17,white,True,max_width=210)
        label(968,187,f'ABOVE {stats["reference_speed_kmh"]:g} km/h REF.',13,muted,True,align="right",max_width=244)
        label(968,202,str(stats["above_reference"]) if stats["speed_measured"] else "No samples",17,white,True,align="right",max_width=244)
    return image


def draw_hud(frame,stats,t,cal,position="top"):
    """Embed the panel in the exported video, preserving its dimensions."""
    import numpy as np
    from PIL import Image
    h,w=frame.shape[:2]
    # Adaptive panel: around 14% of tall portrait video, at most 28% of landscape.
    band=max(1,min(round(w*.236),round(h*.28),h))
    panel=_hud_image(stats,t,cal)
    panel=panel.resize((w,band),Image.Resampling.LANCZOS)
    # Pillow produces RGB; OpenCV writes BGR. A solid panel gives readable text.
    bgr=np.asarray(panel)[:,:,::-1]
    if position=="bottom":
        frame[h-band:h,:,:]=bgr
    else:
        frame[:band,:,:]=bgr


if __name__=="__main__": main()
