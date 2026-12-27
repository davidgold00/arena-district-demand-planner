"""Offline calendar/evidence review, optional local model cannot alter decision."""
import argparse
import datetime as dt
import json
from pathlib import Path
from urllib.request import Request,urlopen
from planner import PDF, slots, choose

def review(report,date):
    found=[r for r in report["review_cases"] if r["scheduled"][:10]==date]
    if len(found)!=1:raise ValueError("Choose a unique saved replay date")
    r=found[0]; d=dt.datetime.fromisoformat(r["scheduled"])
    source,page=PDF[24]
    valid=(r["source"],r["page"])==(source,page)
    candidate=[t.isoformat(timespec="minutes") for t in slots(d)]
    if candidate!=r["candidate_hours"] or len(candidate)!=4:raise ValueError("Invalid candidate schedule")
    selected=report["selected_baseline"] if not report["holdout"]["gate_met"] else "event_aware"
    if selected=="post_start_heuristic":i=1
    else:i=choose(r["baseline_forecast"] if selected=="weekday_hour" else r["challenger_forecast"])
    window=candidate[i:i+2]
    saved=r["baseline_window"] if selected!="event_aware" else r["challenger_window"]
    if window!=saved:raise ValueError("Saved window inconsistent")
    matched=r["same_time"] and r["scheduled"]==r["crosscheck_scheduled"]
    evidence={
       "S1":{"scheduled_start":r["scheduled"],"opponent":r["opponent"],"source":r["source"],"page":r["page"],"timezone":"America/New_York"},
       "S2":{"crosscheck_scheduled":r["crosscheck_scheduled"],"source":r["crosscheck_source"],"same_time":matched},
       "F1":{"hours":candidate,"baseline_forecast":r["baseline_forecast"],"event_forecast":r["challenger_forecast"]},
       "G1":{"research_gate_met":report["holdout"]["gate_met"],"policy":selected,"target":report["target"]}
    }
    return {"date":date,"status":"human_review_required" if valid and matched else "abstain_schedule_conflict",
            "suggested_window":window if valid and matched else None,"timezone":"America/New_York",
            "evidence":evidence,"limitations":["Historical replay; not a current or live forecast.","Observed entries are not venue attendance or proven staffing benefits. Verify current schedule before any real shift."]}

def verify_model(call,packet):
    if packet["status"]!="human_review_required":return {"status":"agent_abstained","citations":[]}
    try:
        raw=call({"task":"Select citations for analyst review of the saved shift. Return only JSON {citations:[S1,S2,F1,G1]}; flag missing evidence by returning an empty list.","evidence":packet["evidence"]})
        ids=json.loads(raw)["citations"]
        if not isinstance(ids,list) or len(ids)!=4 or set(ids)!={"S1","S2","F1","G1"}:raise ValueError("Unsupported or missing citation")
    except (OSError,ValueError,TypeError,KeyError):
        return {"status":"agent_abstained","citations":[]}
    return {"status":"needs_human_review","citations":ids}

def ollama(model,prompt):
    payload={"model":model,"stream":False,"format":"json","options":{"temperature":0},"messages":[{"role":"user","content":json.dumps(prompt)}]}
    req=Request("http://127.0.0.1:11434/api/chat",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    with urlopen(req,timeout=40) as r:return json.load(r)["message"]["content"]

def main():
    p=argparse.ArgumentParser();p.add_argument("date",nargs="?");p.add_argument("--report",default="results/benchmark.json");p.add_argument("--model");a=p.parse_args()
    report=json.loads(Path(a.report).read_text())
    if not a.date:
        print("\n".join(r["scheduled"]+" "+r["opponent"] for r in report["review_cases"]));return
    packet=review(report,a.date)
    packet["agent"]=verify_model(lambda x:ollama(a.model,x),packet) if a.model else {"status":"manual_review"}
    print(json.dumps(packet,indent=2))
if __name__=="__main__":main()
