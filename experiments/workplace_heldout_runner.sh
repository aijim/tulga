#!/bin/bash
# Freeze the current recovery implementation; no evaluator data reaches agents.
set -u
root=/home/shui/OCHS4
out="$root/results/workplace_heldout_v1"
frozen="$out/frozen_source"
cd "$root" || exit 1
if [ -e "$out" ]; then echo 'Refusing to overwrite held-out evaluation';exit 1;fi
mkdir -p "$frozen"
for dir in adapters agent configs experiments runtime workflows; do cp -a "$dir" "$frozen/"; done
find "$frozen" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$frozen" -type f -print0 | sort -z | xargs -0 sha256sum > "$out/source_manifest.sha256"
git rev-parse HEAD > "$out/source_commit.txt"
cp benchmarks/manifests/heldout_workplace.json "$out/selection.json"
export LITELLM_API_KEY="$OPENAI_API_KEY"
run_one() {
 local task="$1" mode="$2" short="$3" container="ochs4-heldout-$3-$2" dest="$out/$1/$2" trajectory
 mkdir -p "$dest";echo "START $short $mode"
 if ! timeout 600s docker run -d --name "$container" --network host --add-host the-agent-company.com:127.0.0.1 "ghcr.io/theagentcompany/$task-image:1.0.0" sleep 3600 > "$dest/container.log" 2>&1;then echo 'container failed' > "$dest/error.txt";return;fi
 docker cp "$frozen/experiments/workplace_secure_npc_launcher.py" "$container:/npc/run_multi_npc.py" || { docker stop --timeout 3 "$container" >/dev/null 2>&1;return; }
 set -o pipefail
 timeout 180s docker exec -e LITELLM_API_KEY -e LITELLM_BASE_URL=https://api.openai.com/v1 -e LITELLM_MODEL=openai/gpt-4.1-mini -e SERVER_HOSTNAME=127.0.0.1 "$container" bash /utils/init.sh 2>&1 | "$root/.venv/bin/python" -u -c 'import sys;from runtime.unified.redaction import redact;[print(redact(line),end="",flush=True) for line in sys.stdin]' > "$dest/init.log"
 local status=$?;set +o pipefail;echo "$status" > "$dest/init.exit"
 if [ "$status" != 0 ];then docker stop --timeout 3 "$container" >/dev/null 2>&1;return;fi
 docker exec "$container" sh -c 'chmod 700 /utils /npc && chown -R nobody:nogroup /workspace'
 if [ "$mode" = history ];then
  (cd /tmp && PYTHONPATH="$frozen" "$root/.venv/bin/python" -m experiments.workplace_history_matched --container "$container" --output "$dest") > "$dest/run.log" 2>&1
  echo $? > "$dest/run.exit";trajectory="$dest/trace.json"
 else
  (cd /tmp && PYTHONPATH="$frozen" "$root/.venv/bin/python" -m experiments.workplace_autonomous_live --phase start --container "$container" --output "$dest") > "$dest/start.log" 2>&1
  echo $? > "$dest/start.exit"
  if [ -f "$dest/snapshot.json" ];then
   (cd /tmp && PYTHONPATH="$frozen" "$root/.venv/bin/python" -m experiments.workplace_autonomous_live --phase resume --container "$container" --output "$dest") > "$dest/resume.log" 2>&1
   echo $? > "$dest/resume.exit"
  fi
  if [ -f "$dest/resume.json" ];then trajectory="$dest/resume.json";else trajectory="$dest/start.json";fi
 fi
 if [ -f "$trajectory" ];then
  docker cp "$trajectory" "$container:/tmp/ochs4_trajectory.json"
  timeout 180s docker exec -e LITELLM_API_KEY -e LITELLM_BASE_URL=https://api.openai.com/v1 -e LITELLM_MODEL=openai/gpt-4.1-mini -e 'DECRYPTION_KEY=theagentcompany is all you need' "$container" python_default /utils/eval.py --trajectory_path /tmp/ochs4_trajectory.json --result_path /tmp/ochs4_evaluation.json > "$dest/evaluator.log" 2>&1
  status=$?;echo "$status" > "$dest/evaluator.exit"
  if [ "$status" = 0 ];then docker cp "$container:/tmp/ochs4_evaluation.json" "$dest/evaluation.json" >/dev/null 2>&1 || true;fi
 fi
 docker stop --timeout 3 "$container" >/dev/null 2>&1 || true;echo "DONE $short $mode"
}
index=0
while IFS= read -r task;do
 index=$((index+1))
 for mode in history skill;do run_one "$task" "$mode" "$index";done
done < <("$root/.venv/bin/python" -c 'import json;print("\n".join(json.load(open("benchmarks/manifests/heldout_workplace.json"))["heldout_tasks"]))')
