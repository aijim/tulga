"""Install opt-in model-visible deterministic primitives in the action registry."""
import json
import uuid
from copy import deepcopy

from runtime.data_processing.collections import transform_collection
from runtime.unified.core import Action


def reject_incomplete_collection_references(value, runtime, frame):
    """Prevent direct use of a partial pagination result as complete data."""
    def check_ref(ref):
        if not isinstance(ref,dict) or not isinstance(ref.get('binding'),str):return
        binding=runtime.retrieve_binding(frame,ref['binding'])
        source=binding.value
        path=ref.get('path',[])
        if (isinstance(source,dict) and source.get('complete') is False
            and isinstance(source.get('items'),list)
            and 'pages_completed' in source and 'stop_reason' in source
            and (not path or path[0]=='items')):
            raise ValueError('collection is incomplete; fetch all pages before processing its items')
    def visit(item,expression=False):
        if isinstance(item,dict):
            if set(item)=={'$ref'}:check_ref(item['$ref']);return
            if expression and set(item)=={'ref'}:check_ref(item['ref']);return
            if set(item)=={'$expr'}:visit(item['$expr'],True);return
            for child in item.values():visit(child,expression)
        elif isinstance(item,list):
            for child in item:visit(child,expression)
    visit(value)


def install_collection_primitives(controller, goal_runner=None):
    runtime=controller.runtime
    if 'transform_collection' in runtime.registry.actions:
        raise ValueError('transform_collection conflicts with an existing action')
    runtime.registry.register(Action('transform_collection',transform_collection,
        {'data':'list','others':'list','operations':'list'},'json',
        kind='deterministic',execution_type='pure_computation',
        description=('Apply a bounded deterministic pipeline to data (a list); others is a list of additional lists. '
            'Operations: pluck {path,flatten?}; unique {path?}; union/intersection {other index,path?}; '
            'filter {path,comparison:eq|ne|lt|le|gt|ge|in,value}; sort {path,order:ascending|descending}; '
            'take {count}; select {fields}; count (must be last). Paths are lists of keys and indices. '
            'Use visible binding references for data and other lists; values are not rewritten as code. '
            'Invalid paths, incompatible data and bounds are rejected.')))
    if 'execute_plan' in runtime.registry.actions:
        raise ValueError('execute_plan conflicts with an existing action')
    def execute_plan(plan, inputs):
        from runtime.unified.control import ControlExecutor
        frame=controller.active_frame
        visible=getattr(controller,'_primitive_exposed_actions',None)
        if not frame or visible is None:raise PermissionError('control plan requires an exposed reactive invocation')
        forbidden={'execute_plan','collect_pages'}
        hook=getattr(controller.backend,'control_forbidden_action_names',None)
        if callable(hook):forbidden.update(hook())
        allowed=set(visible)-forbidden
        runner=ControlExecutor(runtime,goal_runner=goal_runner,allowed_actions=allowed,
                               before_action=controller._activate,max_actions=100,max_iterations=50,max_depth=6)
        try:
            binding=runner.execute(frame,plan,inputs)
            return {'result':runtime.retrieve_binding(frame,binding).value,
                    'result_binding':binding,'actions_executed':runner.action_count}
        finally:controller._activate(frame)
    runtime.registry.register(Action('execute_plan',execute_plan,{'plan':'dict','inputs':'dict'},'json',
        kind='deterministic',execution_type='unknown',
        description=('Execute a bounded synchronous sequence or foreach using exposed registered actions. '
            'Plan uses control:sequence with steps {id,action,arguments} or {id,capability,inputs} and outputs; '
            'control:foreach uses collection, body, optional on_failure fail_fast/collect and concurrency 1. '
            'Use {$input:name} and {$step:id} with optional path for inputs and prior results. '
            'Subtasks require a host-supplied goal runner. Maximum 100 actions, 50 items per loop, depth 6; '
            'external effects cannot be rolled back and interrupted plans do not resume automatically.')))
    contract_fn=getattr(controller.backend,'pagination_contracts',None)
    contracts=deepcopy(contract_fn()) if callable(contract_fn) else {}
    if not isinstance(contracts,dict):raise ValueError('pagination contracts must be a mapping')
    for name,contract in contracts.items():
        if (not isinstance(name,str) or name not in runtime.registry.actions or name in ('execute_plan','collect_pages') or runtime.registry.actions[name].reply_event_type or not isinstance(contract,dict)
            or set(contract)!={'index_key','size_key','page_size','start_index','result_path','wrapped_json'}
            or any(not isinstance(contract[k],str) or not contract[k] for k in ('index_key','size_key'))
            or contract['index_key']==contract['size_key']
            or type(contract['page_size']) is not int or not 1<=contract['page_size']<=100
            or type(contract['start_index']) is not int or contract['start_index']<0
            or not isinstance(contract['result_path'],list)
            or type(contract['wrapped_json']) is not bool):
            raise ValueError('invalid trusted pagination contract')
    if contracts:
        if 'collect_pages' in runtime.registry.actions:raise ValueError('collect_pages conflicts with an existing action')
        def collect_pages(action, arguments, max_pages):
            from runtime.data_processing.collections import _bounded
            from runtime.execution_binding.references import project_path
            frame=controller.active_frame
            visible=getattr(controller,'_primitive_exposed_actions',None)
            if not frame or visible is None or action not in visible:raise PermissionError('page action was not exposed for this inference')
            if action not in contracts:raise ValueError('no trusted pagination contract for this action')
            if not isinstance(arguments,dict) or type(max_pages) is not int or not 1<=max_pages<=50:raise ValueError('arguments and max_pages (1 to 50) required')
            contract=contracts[action]
            if contract['index_key'] in arguments or contract['size_key'] in arguments:raise ValueError('page fields are managed by collect_pages')
            items=[];bindings=[]
            for page in range(max_pages):
                args={**arguments,contract['index_key']:contract['start_index']+page,contract['size_key']:contract['page_size']}
                if contract['wrapped_json']:args={'arguments_json':json.dumps(args,ensure_ascii=False,allow_nan=False)}
                bid=frame+':page:'+uuid.uuid4().hex
                try:
                    runtime.create_binding(frame,{'id':bid,'name':'Page of '+action,'data_type':'json'})
                    controller._activate(frame)
                    result=runtime.execute_action(frame,action,args,output_binding=bid,idempotency_key=bid)
                    page_items=project_path(result,contract['result_path'])
                    if not isinstance(page_items,list) or len(page_items)>contract['page_size']:raise ValueError('page result violates trusted contract')
                    if len(items)+len(page_items)>10_000:raise ValueError('collected item limit exceeded')
                    candidate=items+page_items;_bounded(candidate);items=candidate;bindings.append(bid)
                except Exception as exc:
                    return {'items':items,'complete':False,'pages_completed':len(bindings),
                            'page_bindings':bindings,'stop_reason':'page_error','error_type':type(exc).__name__}
                if len(page_items)<contract['page_size']:
                    return {'items':items,'complete':True,'pages_completed':len(bindings),
                            'page_bindings':bindings,'stop_reason':'short_page'}
            return {'items':items,'complete':False,'pages_completed':len(bindings),
                    'page_bindings':bindings,'stop_reason':'page_limit'}
        runtime.registry.register(Action('collect_pages',collect_pages,{'action':'str','arguments':'dict','max_pages':'int'},'json',
            kind='deterministic',execution_type='unknown',
            description=('Read all pages from a host-approved paginated action. Provide the action name, its non-page arguments, '
                'and max_pages (1-50). The host supplies paging and read-only contracts. '
                'Returns items, complete, pages_completed, page bindings and stop_reason; '
                'Use its items only when complete=true; incomplete item references are rejected by the processing and plan tools. Available actions: '+', '.join(sorted(contracts)))))
    runtime.agent_state['__collection_primitives_enabled__']=True
