#!/bin/bash
# Freeze the current recovery implementation; no evaluator data reaches agents.
set -u
root=/home/shui/OCHS4
out="$root/results/workplace_task_correctness_v1"
frozen="$out/frozen_source"
cd "$root" || exit 1
if [ -e "$out" ]; then echo 'Refusing to overwrite broader evaluation';exit 1;fi
mkdir -p "$frozen"
for dir in adapters agent configs experiments runtime workflows; do cp -a "$dir" "$frozen/"; done
find "$frozen" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$frozen" -type f -print0 | sort -z | xargs -0 sha256sum > "$out/source_manifest.sha256"
export LITELLM_API_KEY="$OPENAI_API_KEY"
run_one() {
 local task="$1" mode="$2" short="$3" container="ochs4-correctness-$3-$2" dest="$out/$3/$2" trajectory
 mkdir -p "$dest";echo "START $short $mode"
 if ! docker run -d --name "$container" --network host --add-host the-agent-company.com:127.0.0.1 "ghcr.io/theagentcompany/$task-image:1.0.0" sleep 3600 > "$dest/container.log" 2>&1;then echo 'container failed' > "$dest/error.txt";return;fi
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
  local module='experiments.workplace_autonomous_live' extra=()
  if [ "$mode" = configured ];then module='experiments.workplace_configured_budget_live';extra=(--budget 18);fi
  (cd /tmp && PYTHONPATH="$frozen" "$root/.venv/bin/python" -m "$module" --phase start --container "$container" --output "$dest" "${extra[@]}") > "$dest/start.log" 2>&1
  echo $? > "$dest/start.exit"
  if [ -f "$dest/snapshot.json" ];then
   (cd /tmp && PYTHONPATH="$frozen" "$root/.venv/bin/python" -m "$module" --phase resume --container "$container" --output "$dest" "${extra[@]}") > "$dest/resume.log" 2>&1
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
run_one admin-check-employees-budget-and-reply configured budget
run_one hr-pick-interviewer-2 skill interviewer
run_one hr-check-attendance-multiple-days-department-with-chat skill attendance
