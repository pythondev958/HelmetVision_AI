"""Choose the endpoints of two parallel road gates on a fixed-camera video."""
import argparse,json, math
from pathlib import Path
import cv2
from helmetvision.core import Calibration

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("video")
    ap.add_argument("--distance-m",type=float,required=True,help="Known distance along the lane between the gates")
    ap.add_argument("--assumed",action="store_true",help="Demonstration distance, not a measured distance")
    ap.add_argument("--output",default="calibration.json")
    a=ap.parse_args()
    if not math.isfinite(a.distance_m) or a.distance_m<=0: ap.error("distance must be positive")
    cap=cv2.VideoCapture(a.video)
    ok,frame=cap.read(); cap.release()
    if not ok: raise SystemExit("Cannot read the video.")
    h,w=frame.shape[:2]; scale=min(1,1200/w,700/h)
    frame=cv2.resize(frame,(round(w*scale),round(h*scale)))
    h,w=frame.shape[:2]
    points=[]; title="HelmetVision | Calibrate"
    def click(event,x,y,*_):
        if event==cv2.EVENT_LBUTTONDOWN and len(points)<4:
            points.append([x,y])
    cv2.namedWindow(title,cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(title,click)
    labels=["Far left","Far right","Near right","Near left"]
    print("Click far-left, far-right, near-right, near-left ON THE ROAD PLANE; Enter save, R reset, Esc quit.")
    try:
        while True:
            canvas=frame.copy()
            for i,(x,y) in enumerate(points):
                cv2.circle(canvas,(x,y),5,(0,255,220),-1)
                cv2.putText(canvas,labels[i],(x+7,max(18,y-8)),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,255,220),2)
                if i: cv2.line(canvas,tuple(points[i-1]),(x,y),(0,255,220),2)
            if len(points)==4: cv2.line(canvas,tuple(points[3]),tuple(points[0]),(0,255,220),2)
            cv2.rectangle(canvas,(0,0),(w,35),(20,25,28),-1)
            msg=f"Click {labels[len(points)]}" if len(points)<4 else "Enter: save | R: reset"
            cv2.putText(canvas,msg,(12,24),cv2.FONT_HERSHEY_SIMPLEX,.65,(255,255,255),1,cv2.LINE_AA)
            cv2.imshow(title,canvas)
            key=cv2.waitKey(25)&0xff
            if key==27 or cv2.getWindowProperty(title,cv2.WND_PROP_VISIBLE)<1: return
            if key in (ord("r"),ord("R")): points.clear()
            if key in (10,13) and len(points)==4:
                try: c=Calibration([[x/w,y/h] for x,y in points],a.distance_m,a.assumed)
                except ValueError as e: print(e); points.clear(); continue
                data=c.to_dict(); data["video_name"]=Path(a.video).name
                Path(a.output).write_text(json.dumps(data,indent=2),encoding="utf-8")
                print("Saved:",a.output); return
    finally: cv2.destroyAllWindows()
if __name__=="__main__": main()
