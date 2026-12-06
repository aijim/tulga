"""A configurable project-report workflow, using existing skills and actions.

The host supplies an authorized backend, contacts, task goal, deadline and output
path. This factory does not send messages or access services by itself.
"""
from datetime import datetime


def project_report_workflow(inputs):
    people=inputs.get('people');deadline=inputs.get('deadline');path=inputs.get('output_path')
    project=inputs.get('project')
    if not isinstance(project,str) or not project.strip():raise ValueError('project is required')
    if not isinstance(people,list) or not people or len(set(people))!=len(people) or any(not isinstance(x,str) or not x for x in people):raise ValueError('unique people required')
    if not isinstance(path,str) or not path.startswith('/workspace/') or not path.endswith('.md'):raise ValueError('workspace Markdown output path required')
    if not isinstance(deadline,str) or datetime.fromisoformat(deadline.replace('Z','+00:00')).tzinfo is None:raise ValueError('deadline must include timezone')
    prior=inputs.get('previous_report_path')
    if prior is not None and (not isinstance(prior,str) or not prior.startswith('/workspace/') or not prior.endswith('.md')):raise ValueError('previous report must be a workspace Markdown path')
    previous=[] if prior is None else [{'id':'previous','skill':'native_action','goal':'Read the previous report',
        'inputs':{'name':'read_file','arguments':{'path':prior}},'output':'previous_report'}]
    sources=[{'$output':'updates'}]+([{'$output':'previous_report'}] if prior else [])
    return {'steps':previous+[
        {'id':'collect','skill':'collect_information','goal':'Collect project progress from contributors',
         'inputs':{'recipients':people,'requirement':'Progress, current blockers, and next steps for '+project,'expected_type':'str',
                   'question':'Please share your progress, blockers, and next steps for '+project+'.','deadline':deadline},'output':'updates'},
        {'id':'summarize','skill':'interpret_information','goal':'Synthesize a project status report from the collected updates',
         'inputs':{'observations':sources,'requirement':'Write a Markdown project status report for '+project+'; distinguish current updates from prior reports and facts from uncertainty.','expected_type':'str'},'output':'report','depends_on':['collect']+(['previous'] if prior else [])},
        {'id':'save','skill':'native_action','goal':'Write the project report',
         'inputs':{'name':'write_file','arguments':{'path':path,'content':{'$output':'report'}}},'output':'written_report','depends_on':['summarize']}
    ]}
