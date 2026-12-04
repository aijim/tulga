"""Run the official NPC processes without printing credentials or passing them as argv."""
import json
import os
import subprocess
import time

with open(os.getenv('SCENARIOS_FILE_PATH') or 'scenarios.json', encoding='utf-8') as source:
    names = list(json.load(source))
for name in names:
    print(f'Launching {name}', flush=True)
    subprocess.Popen(['python_default', '/npc/run_one_npc.py', '--agent_name', name],
                     env=os.environ.copy(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(30)
