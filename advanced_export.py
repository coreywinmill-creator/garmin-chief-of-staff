"""Enrich existing summary; never print raw Garmin data."""
import os, sys, json
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

def pick(obj, keys):
    return {k:obj[k] for k in keys.split() if isinstance(obj,dict) and isinstance(obj.get(k),(str,int,float,bool))}
def primary(mapping):
    rows=[v for v in mapping.values() if isinstance(v,dict)] if isinstance(mapping,dict) else []
    return max(rows,key=lambda v:(bool(v.get("primaryTrainingDevice")),str(v.get("calendarDate","")),str(v.get("timestamp",""))),default={})
def main():
    path=Path(sys.argv[1])
    report=json.loads(path.read_text())
    metrics={}
    errors={}
    now=datetime.now(ZoneInfo("America/New_York"))
    def save():
        report["advanced_metrics"]={k:v for k,v in metrics.items() if v}
        report["advanced_generated_at_eastern"]=now.isoformat()
        report["advanced_errors"]=errors
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report,indent=2))
        tmp.replace(path)
        print("Advanced metric groups exported:",", ".join(report["advanced_metrics"]))
    try:
        from garminconnect import Garmin
        api=Garmin(os.environ["GARMIN_CONNECT_EMAIL"],os.environ["GARMIN_CONNECT_PASSWORD"])
        api.login()
    except Exception as e:
        errors["authentication"]=type(e).__name__
        print("Advanced authentication unavailable:",type(e).__name__)
        save()
        return
    t=now.date().isoformat()
    def call(name,*args):
        try: return getattr(api,name)(*args)
        except Exception as e:
            errors[name]=type(e).__name__
            return None
    def obj(v): return v if isinstance(v,dict) else {}
    def arr(v): return v if isinstance(v,list) else []
    vo=obj(call("get_max_metrics_latest",t))
    for sport in ("generic","cycling"):
        metrics["vo2_"+sport]=pick(vo.get(sport),"calendarDate vo2MaxValue vo2MaxPreciseValue sport")
    ready=call("get_training_readiness",t) or []
    if isinstance(ready,list):
        row=max((v for v in ready if isinstance(v,dict)),key=lambda v:(bool(v.get("primaryActivityTracker")),str(v.get("timestamp",""))),default={})
        metrics["training_readiness"]=pick(row,"calendarDate timestamp timestampLocal level score recoveryTime acuteLoad feedbackShort")
    status=obj(call("get_training_status",t))
    row=primary(obj(status.get("mostRecentTrainingStatus")).get("latestTrainingStatusData"))
    metrics["training_status"]=pick(row,"calendarDate sinceDate timestamp trainingStatus trainingStatusFeedbackPhrase trainingPaused")
    metrics["acute_chronic_load"]=pick(row.get("acuteTrainingLoadDTO"),"dailyTrainingLoadAcute dailyTrainingLoadChronic dailyAcuteChronicWorkloadRatio acwrStatus acwrPercent minTrainingLoadChronic maxTrainingLoadChronic")
    if metrics["acute_chronic_load"]: metrics["acute_chronic_load"]["calendarDate"]=row.get("calendarDate")
    balance=primary(obj(status.get("mostRecentTrainingLoadBalance")).get("metricsTrainingLoadBalanceDTOMap"))
    metrics["load_balance"]=pick(balance,"calendarDate monthlyLoadAerobicLow monthlyLoadAerobicHigh monthlyLoadAnaerobic trainingBalanceFeedbackPhrase")
    battery=call("get_body_battery",t,t) or []
    samples=[]
    for day in battery if isinstance(battery,list) else []:
        if not isinstance(day,dict): continue
        descriptors={str(d.get("bodyBatteryValueDescriptorKey","")).lower():d.get("bodyBatteryValueDescriptorIndex") for d in arr(day.get("bodyBatteryValueDescriptorDTOList")) if isinstance(d,dict)}
        ti=next((i for k,i in descriptors.items() if "timestamp" in k),None)
        vi=next((i for k,i in descriptors.items() if k in ("bodybattery","bodybatteryvalue","bodybatterylevel")),None)
        if not isinstance(ti,int) or not isinstance(vi,int): continue
        for a in arr(day.get("bodyBatteryValuesArray")):
            if not isinstance(a,list) or len(a)<=max(ti,vi): continue
            ts,v=a[ti],a[vi]
            if isinstance(ts,(int,float)) and isinstance(v,(int,float)) and 0<=v<=100:
                try:
                    dt=datetime.fromtimestamp(ts/1000,timezone.utc).astimezone(now.tzinfo)
                    if dt<=now and dt.date()==now.date(): samples.append((dt,v))
                except (ValueError,OverflowError,OSError): pass
    if not samples:
        errors.setdefault("body_battery_latest","no_valid_samples")
    if samples:
        dt,v=max(samples)
        metrics["body_battery_latest"]={"timestamp":dt.isoformat(),"level":v}
    metrics["respiration"]=pick(call("get_respiration_data",t),"calendarDate avgWakingRespirationValue avgSleepRespirationValue lowestRespirationValue highestRespirationValue")
    metrics["spo2"]=pick(call("get_spo2_data",t),"calendarDate averageSpO2 lowestSpO2 latestSpO2 latestSpO2TimestampLocal avgSleepSpO2")
    lt=obj(call("get_lactate_threshold"))
    metrics["lactate_threshold"]=pick(lt.get("speed_and_heart_rate"),"calendarDate speed heartRate")
    save()
if __name__=="__main__": main()
