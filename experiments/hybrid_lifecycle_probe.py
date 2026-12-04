"""Scripted A2 execution: capture context transitions, not a live benchmark score."""
import json
from pathlib import Path
from tau2.runner import build_environment
from tau2.data_model.message import UserMessage,ToolMessage
from adapters.tau2.hybrid_agent import HybridTauAgent
from tests.test_hybrid_agent import FakeClient

def main():
 env=build_environment('retail');client=FakeClient([{'kind':'skill','name':'retrieve_and_count','tool':'get_product_details','arguments':{'product_id':'p'},'path':['variants']},{'kind':'respond','text':'Two variants.'}]);agent=HybridTauAgent(env.get_tools(),env.get_policy(),client);state=agent.get_init_state();before=state.runtime.build_context('tau','before');out,state=agent.generate_next_message(UserMessage(role='user',content='Count the variants.'),state);call=out.tool_calls[0];waiting=state.runtime.snapshot();out,state=agent.generate_next_message(ToolMessage(role='tool',id=call.id,content='{"variants":{"a":{},"b":{}}}',requestor='assistant',error=False),state);after=state.runtime.build_context('tau','after')
 record={'scope':'scripted tool result; no live benchmark conclusion','before':before,'waiting_snapshot':waiting,'after':after,'final_snapshot':state.runtime.snapshot(),'actual_next_prompt':agent.calls[-1]['prompt'],'skill_calls':agent.skill_calls};Path('results/hybrid_regression/lifecycle_scripted.json').write_text(json.dumps(record,indent=2,ensure_ascii=False,default=str))
if __name__=='__main__':main()
