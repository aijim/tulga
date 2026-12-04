"""Read-only audit of the pinned benchmark's native tool contracts."""
import json
from pathlib import Path
from tau2.runner import build_environment,get_tasks
from diagnostics.symbolic.pin import verify_benchmark_revision
from runtime.unified.skills import SKILLS

def main():
 revision=verify_benchmark_revision();env=build_environment('retail');tools=env.get_tools()
 data={'benchmark_commit':revision,'task_ids':[t.id for t in get_tasks('retail',task_ids=['0','1','2','3','4'])],
       'generic_skills':list(SKILLS),'native_tools':[{'name':t.name,'schema':t.openai_schema} for t in tools],
       'adapter_status':'not implemented','integration_gap':'tau2 orchestrator owns native tool execution and returns ToolMessage on subsequent turns; current SkillExecutor cannot yield a native ToolCall and resume it as a skill result; no benchmark results produced'}
 out=Path('results/integrated_benchmark/tau2_preflight.json');out.write_text(json.dumps(data,indent=2,ensure_ascii=False));print('native tools:',len(tools),'pinned revision:',revision)
if __name__=='__main__':main()
