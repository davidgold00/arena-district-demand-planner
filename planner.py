"""Equal-capacity replay for preannounced Rangers game-day staffing windows."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo
import numpy as np
from acquire import PDF, PERIODS, mta_url, espn_url

NY=ZoneInfo("America/New_York")
STATIONS={'164','318'}
TARGET=.10
PATTERN=r'\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\.\s+(\w{3})\s+(\d{1,2})\s+(\d{1,2}:\d{2})\s+(AM|PM)\s+(.+?)(?=\s{3,}(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\.|\n)'

def parse_pdf(txt,s):
    rows=re.findall(PATTERN,txt)
    if len(rows)!=82: raise ValueError("Expected 82 scheduled games")
    home=[]
    for mo,day,t,amp,opp in rows:
        if opp.strip().startswith("AT "): continue
        start=dt.datetime.strptime(f'{2000+s+(mo in ["Jan","Feb","Mar","Apr"])} {mo} {day} {t} {amp}',"%Y %b %d %I:%M %p")
        home.append({"scheduled":start.isoformat(timespec="minutes"),"opponent":opp.strip(),"season":s})
    if len(home)!=41 or len({g["scheduled"][:10] for g in home})!=41: raise ValueError("Unexpected home schedule")
    return sorted(home,key=lambda g:g["scheduled"])

def calendar(root):
    output=[]
    for s,(url,page) in PDF.items():
        pdf=root/f'nhl{s}.pdf'
        txt=subprocess.check_output(['pdftotext','-f',str(page),'-l',str(page),'-layout',str(pdf),'-'],stderr=subprocess.DEVNULL,text=True)
        actual=json.loads((root/f'espn{2001+s}.json').read_text())["events"]
        if len(actual)!=82:raise ValueError("Incomplete cross-check schedule")
        matches={}
        for e in actual:
            if e["competitions"][0]["venue"]["fullName"]!="Madison Square Garden":continue
            t=dt.datetime.fromisoformat(e["date"].replace("Z","+00:00")).astimezone(NY).isoformat(timespec="minutes")[:16]
            if t[:10] in matches:raise ValueError("Duplicate cross-check date")
            matches[t[:10]]=t
        for g in parse_pdf(txt,s):
            g["source"]=url;g["page"]=page
            current=matches.get(g["scheduled"][:10])
            g["crosscheck_scheduled"]=current
            g["same_time"]=current==g["scheduled"]
            g["venue_confirmed"]=current is not None
            g["crosscheck_source"]=espn_url(s)
            output.append(g)
    return output

def ridership(root):
    raw={}
    receipts=[]
    for period in PERIODS:
        _,start,end=period
        path=root/f'mta-{start}.json'; data=json.loads(path.read_text())
        receipts.append({"source":mta_url(period),"rows":len(data),"sha256_canonical":hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()})
        for r in data:
            t=dt.datetime.fromisoformat(r["transit_timestamp"])
            sid=r["station_complex_id"]; k=(t,sid)
            if sid not in STATIONS or k in raw or t.date().isoformat()<start or t.date().isoformat()>=end: raise ValueError("Unexpected station/hour/period or duplicate")
            if r["entries"] is None or int(r["rows"])<=0:continue
            n=float(r["entries"])
            if not np.isfinite(n) or n<0 or not n.is_integer(): raise ValueError("Invalid aggregate")
            raw[k]=int(n)
    times={k[0] for k in raw}
    both={t:sum(raw[(t,s)] for s in STATIONS) for t in times if all((t,s) in raw for s in STATIONS)}
    return both,receipts,len(raw),len(times)

def slots(start):
    ceil=start.replace(second=0,microsecond=0,minute=0)+dt.timedelta(hours=bool(start.minute))
    if start.hour<17 or ceil.hour>20:return []
    hours=[ceil+dt.timedelta(hours=i) for i in range(4)]
    return hours if hours[-1].date()==start.date() else []

def historical(t,entries):
    # Same weekday/hour, 4 to 12 weeks ago: fixed four-week availability lag proxy.
    v=[entries[t-dt.timedelta(days=d)] for d in range(28,85,7) if t-dt.timedelta(days=d) in entries]
    return float(np.mean(v)) if len(v)>=4 else None

def build_cases(games,entries):
    cases=[]; exclusions={}
    for g in games:
        d=dt.datetime.fromisoformat(g["scheduled"]); ts=slots(d)
        if not ts: reason="outside_evening_window"
        elif not g["venue_confirmed"]:reason="venue_or_date_unconfirmed"
        elif any(t not in entries for t in ts):reason="missing_station_hour"
        else:
            hist=[historical(t,entries) for t in ts]
            if any(x is None or x<=0 for x in hist):reason="insufficient_prior_history"
            else:
                cases.append({**g,"hours":[t.isoformat(timespec="minutes") for t in ts],
                              "baseline":np.array(hist),"actual":np.array([entries[t] for t in ts]),
                              "weekend":d.weekday()>=5})
                continue
        exclusions[reason]=exclusions.get(reason,0)+1
    return cases,exclusions

def choose(forecast):
    """Start index of the two adjacent full hours with largest forecast."""
    a=np.asarray(forecast)
    if a.shape!=(4,) or not np.isfinite(a).all():raise ValueError("Four finite forecasts required")
    return int(np.argmax(a[:-1]+a[1:]))

def fit(train):
    residual=np.stack([g["actual"]/g["baseline"]-1 for g in train])
    overall=residual.mean(axis=0)
    by={}
    for w in (False,True):
        subset=residual[np.array([g["weekend"]==w for g in train])]
        by[w]=(subset.sum(axis=0)+10*overall)/(len(subset)+10)
    return by

def model_forecast(g,fit_by_weekend,strength):
    return np.maximum(0,g["baseline"]*(1+strength*fit_by_weekend[g["weekend"]]))

def select(g,name,model=None,strength=1.):
    if name=="weekday_hour": return choose(g["baseline"])
    if name=="post_start_heuristic": return 1
    if name=="event_aware":return choose(model_forecast(g,model,strength))
    raise ValueError(name)
def capture(g,i):
    if i not in (0,1,2):raise ValueError("Slot outside candidate window")
    return int(g["actual"][i:i+2].sum())

def replay(games,entries):
    cases,exclusions=build_cases(games,entries)
    train=[g for g in cases if g["scheduled"]<'2023-01-01']
    tune=[g for g in cases if '2023-01-01'<=g["scheduled"]<'2024-01-01']
    test=[g for g in cases if g["scheduled"]>='2024-10-01']
    model=fit(train)
    base_names=["weekday_hour","post_start_heuristic"]
    tune_base={n:sum(capture(g,select(g,n)) for g in tune) for n in base_names}
    baseline=max(base_names,key=lambda n:tune_base[n])
    strengths=[.5,1.,2.]
    tune_model={str(s):sum(capture(g,select(g,"event_aware",model,s)) for g in tune) for s in strengths}
    strength=max(strengths,key=lambda s:tune_model[str(s)])
    choices=[]
    for g in test:
        b=select(g,baseline); c=select(g,"event_aware",model,strength)
        choices.append({"scheduled":g["scheduled"],"opponent":g["opponent"],"same_time":g["same_time"],
                        "baseline_window":g["hours"][b:b+2],"challenger_window":g["hours"][c:c+2],
                        "baseline_entries":capture(g,b),"challenger_entries":capture(g,c),
                        "source":g["source"],"page":g["page"],"crosscheck_scheduled":g["crosscheck_scheduled"],
                        "crosscheck_source":g["crosscheck_source"],
                        "baseline_forecast":g["baseline"].tolist(),"challenger_forecast":model_forecast(g,model,strength).tolist(),
                        "candidate_hours":g["hours"]})
    def metrics(rows):
        b=sum(r["baseline_entries"] for r in rows); c=sum(r["challenger_entries"] for r in rows)
        return dict(days=len(rows),hours=2*len(rows),baseline_entries=b,challenger_entries=c,relative_gain=(c-b)/b if b else None)
    m=metrics(choices)
    # Month blocks preserve multiple games and shared ambient conditions within month.
    groups=[[r for r in choices if r["scheduled"][:7]==k] for k in sorted({r["scheduled"][:7] for r in choices})]
    rng=np.random.default_rng(919)
    boot=[metrics([r for i in rng.integers(0,len(groups),len(groups)) for r in groups[i]])["relative_gain"] for _ in range(2000)]
    m["month_bootstrap_ci95"]=np.quantile(boot,[.025,.975]).tolist()
    m["months"]=len(groups);m["different_windows"]=sum(r["baseline_window"]!=r["challenger_window"] for r in choices)
    m["gate_met"]=m["relative_gain"]>=TARGET and m["month_bootstrap_ci95"][0]>0
    return {"splits":{"train":len(train),"tune":len(tune),"test":len(test)},"exclusions":exclusions,
            "tune_baseline_entries":tune_base,"tune_challenger_entries":tune_model,
            "selected_baseline":baseline,"selected_strength":strength,
            "event_residual_weekday":model[False].tolist(),"event_residual_weekend":model[True].tolist(),
            "holdout":m,"same_time_sensitivity":metrics([r for r in choices if r["same_time"]]),
            "target":TARGET,"review_cases":choices}

def main():
    p=argparse.ArgumentParser();p.add_argument("--data",default=".local");p.add_argument("--output",default="results/benchmark.json");args=p.parse_args()
    root=Path(args.data);games=calendar(root);entries,receipts,n,m=ridership(root)
    report=replay(games,entries)
    report["data"]={"station_hour_rows":n,"unique_local_hours":m,"complete_both_hours":len(entries),"mta_receipts":receipts,
                    "schedule_receipts":[{"season":s,"url":u,"page":p,"sha256":hashlib.sha256((root/f'nhl{s}.pdf').read_bytes()).hexdigest()} for s,(u,p) in PDF.items()],
                    "schedule_home_games":len(games),"schedule_crosscheck_mismatches":sum(not g["same_time"] for g in games),
                    "crosscheck_receipts":[{"season":s,"url":espn_url(s),"sha256_canonical":hashlib.sha256(json.dumps(json.loads((root/f'espn{2001+s}.json').read_text()),sort_keys=True,separators=(',',':')).encode()).hexdigest()} for s in PDF]}
    dest=Path(args.output);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ["review_cases","data"]},indent=2))
if __name__=="__main__":main()
