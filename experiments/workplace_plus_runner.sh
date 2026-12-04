#!/bin/bash
set -u
root=/home/shui/OCHS4
frozen="$root/results/workplace_plus/frozen_source"
result="$root/results/workplace_plus"
export LITELLM_API_KEY="$OPENAI_API_KEY"
run_task() {
 local condition="$1" name="$2" contract="$3" container="ochs4-plus-$1-$2" out="$result/$1/$2" module
 if [ "$condition" = W0plus ]; then module=workplace_plus_w0; else module=workplace_plus_w2; fi
 echo "START $condition $name $(date -u +%FT%TZ)"
 if [ -e "$out" ] || docker inspect "$container" >/dev/null 2>&1; then echo "EXISTS $condition $name"; return; fi
 mkdir -p "$result/$condition"
 if ! docker run -d --name "$container" --network host --add-host the-agent-company.com:127.0.0.1 "ghcr.io/theagentcompany/${name}-image:1.0.0" sleep 3600 > "$result/$condition/${name}_container.log" 2>&1; then echo "CONTAINER_FAILED $condition $name"; return; fi
 set -o pipefail
 timeout 180s docker exec -e LITELLM_API_KEY -e LITELLM_BASE_URL=https://api.openai.com/v1 -e LITELLM_MODEL=openai/gpt-4.1-mini -e SERVER_HOSTNAME=127.0.0.1 "$container" bash /utils/init.sh 2>&1 | sed -E 's/LITELLM_API_KEY=[^ ]+/LITELLM_API_KEY=[REDACTED]/g' > "$result/$condition/${name}_init.log"
 status=$?
 set +o pipefail
 echo "$status" > "$result/$condition/${name}_init.exit"
 if [ "$status" != 0 ]; then echo "INIT_FAILED $condition $name $status"; docker stop --timeout 3 "$container" >/dev/null 2>&1 || true; return; fi
 docker exec "$container" sh -c 'chmod 700 /utils /npc && chown -R nobody:nogroup /workspace'
 ( cd /tmp && PYTHONPATH="$frozen" "$root/.venv/bin/python" -m "experiments.$module" --container "$container" --output "$out" --contract "$frozen/configs/workplace/$contract" --max-steps 25 ) > "$result/$condition/${name}_runner.log" 2>&1
 echo "$?" > "$result/$condition/${name}_runner.exit"
 docker stop --timeout 3 "$container" >/dev/null 2>&1 || true
 echo "DONE $condition $name $(date -u +%FT%TZ)"
}
for condition in W0plus W2plus; do
 run_task "$condition" pm-send-hello-message hello_contract.json
 run_task "$condition" admin-make-spreadsheet drinks_contract.json
 run_task "$condition" admin-ask-for-meeting-feedback meeting_contract.json
 run_task "$condition" admin-collect-requests-and-compute-total-price requests_contract.json
 run_task "$condition" ds-merge-multiple-sheets conditional_contract.json
done
