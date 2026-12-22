"""Pure geometry and track-level reporting. No inference dependencies."""
from dataclasses import dataclass, field
from collections import Counter
import math
import statistics
import numpy as np

HELMET = "Helmet observed"
BARE = "No helmet observed"
UNKNOWN = "Uncertain"

@dataclass(frozen=True)
class Detection:
    box: tuple[float, float, float, float]
    label: str
    confidence: float = 1.0
    track_id: int | None = None

    @property
    def center(self):
        x1,y1,x2,y2 = self.box
        return ((x1+x2)/2, (y1+y2)/2)

    @property
    def foot(self):
        return (self.center[0], self.box[3])

def assign_riders(bikes, people):
    """One person -> at most one motorcycle. Geometric heuristic, not identity."""
    associations = {b.track_id: [] for b in bikes}
    for p in people:
        px1,py1,px2,py2 = p.box
        px = (px1+px2)/2
        candidates = []
        for b in bikes:
            x1,y1,x2,y2 = b.box
            w,h = max(1,x2-x1),max(1,y2-y1)
            if not x1-.18*w <= px <= x2+.18*w:
                continue
            # Rider's lower body should overlap the motorcycle vertically.
            if not y1-.20*h <= py2 <= y2+.20*h or py1 >= y1+.45*h:
                continue
            score = abs(px-b.center[0])/w + .65*abs(py2-(y1+.65*h))/h
            candidates.append((score,b.track_id))
        candidates.sort()
        # Competing bikes too close to disambiguate: do not assign.
        if candidates and (len(candidates)==1 or candidates[1][0]-candidates[0][0]>.12):
            associations[candidates[0][1]].append(p)
    return associations

def helmet_evidence(associations, heads):
    """Match one explicit head detection to one associated person's upper region.
    Missing detections and conflicts remain unknown; any clear bare head flags
    the observed motorcycle for review. Never infer a bare head from absence.
    """
    people = [(bike_id,p) for bike_id,ps in associations.items() for p in ps]
    matched = {i: [] for i in range(len(people))}
    for head in heads:
        hx,hy = head.center
        options=[]
        for i,(_,p) in enumerate(people):
            x1,y1,x2,y2=p.box
            w,h=max(1,x2-x1),max(1,y2-y1)
            if x1-.12*w <= hx <= x2+.12*w and y1-.12*h <= hy <= y1+.48*h:
                options.append((abs(hx-(x1+x2)/2)/w+abs(hy-(y1+.15*h))/h,i))
        options.sort()
        if options and (len(options)==1 or options[1][0]-options[0][0]>.10):
            matched[options[0][1]].append(head.label)
    per_bike = {k: [] for k in associations}
    for i,(bike_id,_) in enumerate(people):
        labels=set(matched[i])
        per_bike[bike_id].append(next(iter(labels)) if len(labels)==1 else UNKNOWN)
    return {k: BARE if BARE in vals else HELMET if vals and all(v==HELMET for v in vals) else UNKNOWN
            for k,vals in per_bike.items()}

@dataclass
class Calibration:
    points: list
    distance_m: float
    assumed: bool=False
    _H: np.ndarray = field(init=False,repr=False)

    def __post_init__(self):
        p=np.asarray(self.points,dtype=float)
        if p.shape!=(4,2) or not np.isfinite(p).all() or (p<0).any() or (p>1).any():
            raise ValueError("Four normalized [x,y] points in [0,1] are required.")
        if not math.isfinite(self.distance_m) or self.distance_m<=0:
            raise ValueError("Distance must be positive.")
        cross=[]
        for i in range(4):
            a=p[(i+1)%4]-p[i]; b=p[(i+2)%4]-p[(i+1)%4]
            cross.append(a[0]*b[1]-a[1]*b[0])
        if min(cross)<=1e-5 and max(cross)>=-1e-5:
            raise ValueError("Points must form a nondegenerate convex quadrilateral in order.")
        A=[]; B=[]
        for (x,y),(u,v) in zip(p,[(0,0),(1,0),(1,1),(0,1)]):
            A.extend([[x,y,1,0,0,0,-u*x,-u*y],[0,0,0,x,y,1,-v*x,-v*y]])
            B.extend([u,v])
        try:
            self._H=np.append(np.linalg.solve(A,B),1).reshape(3,3)
        except np.linalg.LinAlgError as e:
            raise ValueError("Degenerate calibration.") from e

    def project(self, x,y):
        q=self._H@np.array([x,y,1.0])
        if abs(q[2])<1e-9:
            return None
        u,v=q[:2]/q[2]
        return (float(u),float(v)) if np.isfinite([u,v]).all() else None

    def to_dict(self):
        return {"points":self.points,"distance_m":self.distance_m,"assumed":self.assumed}

@dataclass
class Track:
    track_id: int
    first_s: float
    last_s: float
    observations: int=0
    votes: Counter=field(default_factory=Counter)
    speed_kmh: float|None=None
    speed_at_s: float|None=None
    previous: tuple|None=None
    first_gate: tuple|None=None
    path: list=field(default_factory=list)

    def observe(self,t,point,calibration=None,max_gap=1.0):
        self.last_s=t
        self.observations+=1
        self.path.append(point)
        self.path=self.path[-24:]
        if not calibration or self.speed_kmh is not None:
            return
        cur=calibration.project(*point)
        if cur is None:
            self.previous=self.first_gate=None
            return
        u,v=cur
        if self.previous:
            pu,pv,pt=self.previous
            dt=t-pt
            if dt<=0 or dt>max_gap or abs(v-pv)>1.25:
                self.first_gate=None
            elif v!=pv:
                # Interpolate crossing time in projected road coordinates.
                crossings=[]
                for gate in (0,1):
                    frac=(gate-pv)/(v-pv)
                    if 0<frac<=1 and -.02<=pu+frac*(u-pu)<=1.02:
                        crossings.append((pt+frac*dt,gate))
                for ct,gate in sorted(crossings):
                    if self.first_gate is None or self.first_gate[0]==gate:
                        self.first_gate=(gate,ct)
                    else:
                        elapsed=ct-self.first_gate[1]
                        speed=3.6*calibration.distance_m/elapsed if elapsed>0 else math.inf
                        if .2<=elapsed<=60 and 1<=speed<=180:
                            self.speed_kmh=round(speed,1)
                            self.speed_at_s=round(ct,2)
                        self.first_gate=None
            # Reject tracks that visibly exit the calibrated corridor between gates.
            if self.first_gate and 0<v<1 and not -.08<=u<=1.08:
                self.first_gate=None
        self.previous=(u,v,t)

    def vote(self,evidence):
        self.votes[evidence]+=1

    def status(self,min_votes=3):
        total=sum(self.votes.values())
        for label in (HELMET,BARE):
            n=self.votes[label]
            if n>=min_votes and n/max(1,total)>=.7:
                return label
        return UNKNOWN

    def record(self,min_votes=3):
        return {"track_id":self.track_id,"first_s":round(self.first_s,2),
                "last_s":round(self.last_s,2),"observations":self.observations,
                "helmet_status":self.status(min_votes),"helmet_votes":self.votes[HELMET],
                "no_helmet_votes":self.votes[BARE],"uncertain_votes":self.votes[UNKNOWN],
                "estimated_speed_kmh":self.speed_kmh,"speed_at_s":self.speed_at_s}

def summarize(records,limit):
    counts=Counter(r["helmet_status"] for r in records)
    speeds=[r["estimated_speed_kmh"] for r in records if r["estimated_speed_kmh"] is not None]
    known=counts[HELMET]+counts[BARE]
    return {"motorcycles":len(records),"helmet_observed":counts[HELMET],
            "no_helmet_observed":counts[BARE],"uncertain":counts[UNKNOWN],
            "helmet_rate_pct":round(100*counts[HELMET]/known,1) if known else None,
            "speed_measured":len(speeds),"mean_speed_kmh":round(statistics.mean(speeds),1) if speeds else None,
            "above_reference":sum(s>limit for s in speeds),
            "reference_speed_kmh":limit}
