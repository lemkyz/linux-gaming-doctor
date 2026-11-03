#!/usr/bin/env python3
import json, os, subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
BIN=ROOT/"bin"/"gaming-doctor"
p=subprocess.run([str(BIN),"session","--duration","0","--json"],
                 capture_output=True,text=True,timeout=50,check=False)
if p.returncode:
    raise SystemExit("P12_VALIDATION=FAIL reason=command_failed")
d=json.loads(p.stdout)
assert d["schema_version"]==1 and d["phase"]=="P12" and d["read_only"] is True
c=d["capture"]
assert c["sample_count"]==len(c["samples"])
assert c["event_count"]==len(c["events"])
assert c["sample_count"]>=1
assert d["finding_count"]==len(d["findings"])
policy=d["policy"]
assert policy["timeline_is_diagnosis"] is False
assert policy["process_presence_proves_game_health"] is False
assert policy["single_sample_proves_bottleneck"] is False
assert policy["runtime_evidence_can_confirm_preconditions_later"] is True
for key in (
    "absolute_paths_emitted","process_names_emitted",
    "raw_process_command_lines_emitted","process_ids_emitted",
    "environment_values_collected","account_identifiers_collected",
    "network_identifiers_collected","tokens_collected"
):
    assert d["privacy"][key] is False
home=os.environ.get("HOME","")
assert not(home and home!="/" and home in p.stdout)
print("P12_JSON=PASS")
print("P12_READ_ONLY=PASS")
print("P12_PRIVACY_MINIMIZATION=PASS")
print("P12_SAMPLES="+str(c["sample_count"]))
print("P12_EVENTS="+str(c["event_count"]))
print("P12_MAX_RELEVANT_PROCESSES="+str(c["max_relevant_process_count"]))
print("P12_MAX_TARGET_LINEAGE="+str(c["max_target_lineage_count"]))
print("P12_FINDINGS="+str(d["finding_count"]))
print("P12_VALIDATION=PASS")
