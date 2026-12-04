#!/bin/bash
set -u
root=/home/shui/OCHS4
frozen="$root/results/workplace_baseline/frozen_source"
result="$root/results/workplace_baseline"
export LITELLM_API_KEY="$OPENAI_API_KEY"
docker stop --timeout 3 ochs4-tac-meeting >/dev/null 2>&1 || true
docker stop --timeout 3 ochs4-tac-drinks >/dev/null 2>&1 || true
run_task() {
 local name="$1" contract="$2" container="ochs4-w0-$1" out="$result/$1"
 echo "START $name"
 if docker inspect "$container" >/dev/null 2>&1; then echo "EXISTS $container"; return; fi
 if ! docker run -d --name "$container" --network host --add-host the-agent-company.com:127.0.0.1 "ghcr.io/theagentcompany/${name}-image:1.0.0" sleep 3600 > "$result/${name}_container.log" 2>&1; then echo "CONTAINER_FAILED $name"; return; fi
 set -o pipefail
 timeout 180s docker exec -e LITELLM_API_KEY -e LITELLM_BASE_URL=https://api.openai.com/v1 -e LITELLM_MODEL=openai/gpt-4.1-mini -e SERVER_HOSTNAME=127.0.0.1 "$container" bash /utils/init.sh 2>&1 | sed -E 's/LITELLM_API_KEY=[^ ]+/LITELLM_API_KEY=[REDACTED]/g' > "$result/${name}_init.log"
 status=$?
 set +o pipefail
 echo "$status" > "$result/${name}_init.exit"
 if [ "$status" != 0 ]; then echo "INIT_FAILED $name $status"; docker stop --timeout 3 "$container" >/dev/null 2>&1 || true; return; fi
 docker exec "$container" sh -c 'chmod 700 /utils /npc && chown -R nobody:nogroup /workspace'
 ( cd /tmp && PYTHONPATH="$frozen" "$root/.venv/bin/python" -m experiments.workplace_baseline --container "$container" --output "$out" --contract "$frozen/configs/workplace/$contract" --max-steps 25 ) > "$result/${name}_runner.log" 2>&1
 echo "$?" > "$result/${name}_runner.exit"
 docker stop --timeout 3 "$container" >/dev/null 2>&1 || true
 echo "DONE $name"
}
run_task pm-send-hello-message hello_contract.json
run_task admin-make-spreadsheet drinks_contract.json
run_task admin-ask-for-meeting-feedback meeting_contract.json
run_task admin-collect-requests-and-compute-total-price requests_contract.json
run_task ds-merge-multiple-sheets conditional_contract.json
