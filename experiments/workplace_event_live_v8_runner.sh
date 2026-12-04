#!/bin/bash
set -u
root=/home/shui/OCHS4
out="$root/results/workplace_event_live_v8"
frozen="$out/frozen_source"
container=ochs4-event-v8-equipment
if [ -e "$out" ]; then echo 'Refusing to overwrite run'; exit 1; fi
mkdir -p "$frozen"
cd "$root" || exit 1
for dir in adapters agent configs experiments runtime workflows; do cp -a "$dir" "$frozen/"; done
find "$frozen" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$frozen" -type f -print0 | sort -z | xargs -0 sha256sum > "$out/source_manifest.sha256"
export LITELLM_API_KEY="$OPENAI_API_KEY"
trap 'docker stop --timeout 3 "$container" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$container" --network host --add-host the-agent-company.com:127.0.0.1 ghcr.io/theagentcompany/admin-collect-requests-and-compute-total-price-image:1.0.0 sleep 3600 > "$out/container.log" 2>&1 || exit 1
# The official launcher prints API credentials and embeds them in a shell argv.
# Preserve its NPC behavior while passing credentials only through the environment.
docker cp "$frozen/experiments/workplace_secure_npc_launcher.py" "$container:/npc/run_multi_npc.py" || exit 1
set -o pipefail
timeout 180s docker exec -e LITELLM_API_KEY -e LITELLM_BASE_URL=https://api.openai.com/v1 -e LITELLM_MODEL=openai/gpt-4.1-mini -e SERVER_HOSTNAME=127.0.0.1 "$container" bash /utils/init.sh 2>&1 | "$root/.venv/bin/python" -u -c 'import sys;from runtime.unified.redaction import redact;[print(redact(line),end="",flush=True) for line in sys.stdin]' > "$out/init.log"
status=$?
set +o pipefail
echo "$status" > "$out/init.exit"
if [ "$status" != 0 ]; then exit 1; fi
docker exec "$container" sh -c 'chmod 700 /utils /npc && chown -R nobody:nogroup /workspace'
(cd /tmp && PYTHONPATH="$frozen" "$root/.venv/bin/python" -m experiments.workplace_event_live --phase start --container "$container" --output "$out" --budget 80) > "$out/start.log" 2>&1
echo $? > "$out/start.exit"
if [ -f "$out/snapshot.json" ]; then
 (cd /tmp && PYTHONPATH="$frozen" "$root/.venv/bin/python" -m experiments.workplace_event_live --phase resume --container "$container" --output "$out") > "$out/resume.log" 2>&1
 echo $? > "$out/resume.exit"
fi
if [ -f "$out/resume.json" ]; then trajectory="$out/resume.json"; else trajectory="$out/start.json"; fi
if [ -f "$trajectory" ]; then
 docker cp "$trajectory" "$container:/tmp/ochs4_event_trajectory.json"
 timeout 180s docker exec -e LITELLM_API_KEY -e LITELLM_BASE_URL=https://api.openai.com/v1 -e LITELLM_MODEL=openai/gpt-4.1-mini -e 'DECRYPTION_KEY=theagentcompany is all you need' "$container" python_default /utils/eval.py --trajectory_path /tmp/ochs4_event_trajectory.json --result_path /tmp/ochs4_event_evaluation.json > "$out/evaluator.log" 2>&1
 status=$?;echo "$status" > "$out/evaluator.exit"
 if [ "$status" = 0 ]; then docker cp "$container:/tmp/ochs4_event_evaluation.json" "$out/evaluation.json" >/dev/null 2>&1 || true;fi
fi
