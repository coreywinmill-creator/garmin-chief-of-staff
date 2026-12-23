"""Update a pre-existing Google Drive test file using service-account credentials."""
import json, os, sys
from pathlib import Path
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

file_id=os.environ['GARMIN_DRIVE_FILE_ID'].strip()
info=json.loads(os.environ['GOOGLE_SERVICE_ACCOUNT_JSON'])
creds=service_account.Credentials.from_service_account_info(info,scopes=['https://www.googleapis.com/auth/drive'])
service=build('drive','v3',credentials=creds,cache_discovery=False)
source=Path(sys.argv[1]); assert source.is_file()
# Protect previously available metrics when a Garmin endpoint returns no reading.
# Keep original measurement dates/times and mark carried-forward readings explicitly.
report=json.loads(source.read_text())
previous_raw=service.files().get_media(fileId=file_id,supportsAllDrives=True).execute(num_retries=3)
previous=json.loads(previous_raw) if previous_raw.strip() else {}
if not isinstance(previous,dict):
    raise ValueError("Existing Drive report is not a JSON object; refusing to overwrite")
groups={
    "vo2_generic":"vo2MaxValue vo2MaxPreciseValue",
    "vo2_cycling":"vo2MaxValue vo2MaxPreciseValue",
    "training_readiness":"score level recoveryTime acuteLoad",
    "training_status":"trainingStatus trainingStatusFeedbackPhrase",
    "acute_chronic_load":"dailyTrainingLoadAcute dailyTrainingLoadChronic dailyAcuteChronicWorkloadRatio",
    "load_balance":"monthlyLoadAerobicLow monthlyLoadAerobicHigh monthlyLoadAnaerobic",
    "body_battery_latest":"level",
    "respiration":"avgWakingRespirationValue avgSleepRespirationValue",
    "spo2":"averageSpO2 lowestSpO2 latestSpO2 avgSleepSpO2",
    "lactate_threshold":"heartRate speed"
}
def valid(group, value):
    return isinstance(value,dict) and any(value.get(k) is not None for k in groups[group].split())
current=report.get("advanced_metrics") or {}
old=previous.get("advanced_metrics") or {}
old_freshness=previous.get("advanced_metric_freshness") or {}
freshness={}
if "advanced_metrics" not in report:
    report.setdefault("advanced_errors",{})["enrichment"]="not_completed"
for group in groups:
    if valid(group,current.get(group)):
        freshness[group]={"carried_forward":False,"collected_at":report.get("advanced_generated_at_eastern")}
    elif valid(group,old.get(group)):
        current[group]=old[group]
        old_stamp=(old_freshness.get(group) or {}).get("collected_at") or previous.get("advanced_generated_at_eastern")
        freshness[group]={"carried_forward":True,"collected_at":old_stamp}
        report.setdefault("advanced_errors",{}).setdefault(group,"no_new_reading")
        print("::warning::Using last known advanced metric group:",group)
    else:
        report.setdefault("advanced_errors",{}).setdefault(group,"no_reading")
report["advanced_metrics"]=current
report["advanced_metric_freshness"]=freshness
if report.get("advanced_errors"):
    print("::warning::Some advanced metrics unavailable; see advanced_errors and freshness in private Drive report.")
tmp=source.with_suffix(".upload.tmp")
tmp.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
tmp.replace(source)
media=MediaFileUpload(str(source),mimetype='application/json',resumable=False)
result=service.files().update(fileId=file_id,media_body=media,fields='id,name,modifiedTime',supportsAllDrives=True).execute(num_retries=3)
print('Updated Drive test file:',result['name'],'at',result.get('modifiedTime'))
