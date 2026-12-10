"""Read-only advanced Garmin Connect diagnostic. Never log personal values."""
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from garminconnect import Garmin

def shape(v, depth=0):
    if depth >= 5: return type(v).__name__
    if isinstance(v, dict):
        return {k if not k.isdigit() else "<numeric-key>": shape(x, depth+1)
                for k,x in v.items() if isinstance(k,str) and not any(s in k.lower() for s in ("token","email","name","id","password"))}
    if isinstance(v,list): return [shape(v[0],depth+1)] if v else []
    return type(v).__name__

def main():
    email=os.getenv("GARMIN_CONNECT_EMAIL")
    password=os.getenv("GARMIN_CONNECT_PASSWORD")
    if not email or not password:
        raise SystemExit("Missing Garmin Connect authentication secrets")
    try:
        api=Garmin(email,password)
        api.login()
    except Exception as e:
        raise SystemExit("Authentication failed: "+type(e).__name__) from None
    today=datetime.now(ZoneInfo("America/New_York")).date()
    t=today.isoformat()
    s=(today-timedelta(days=7)).isoformat()
    methods={
        "get_max_metrics_latest":(t,),
        "get_max_metrics":(t,),
        "get_training_readiness":(t,),
        "get_training_status":(t,),
        "get_daily_training_status":(t,),
        "get_training_four_week_load_balance":(t,),
        "get_body_battery":(t,t),
        "get_respiration_data":(t,),
        "get_spo2_data":(t,),
        "get_endurance_score":(s,t),
        "get_hill_score":(s,t),
        "get_lactate_threshold":(),
    }
    for name,args in methods.items():
        try:
            value=getattr(api,name)(*args)
            print(name, "empty" if not value else "returned", shape(value))
        except Exception as e:
            print(name, type(e).__name__)
if __name__=="__main__": main()
