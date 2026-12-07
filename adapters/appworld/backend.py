"""AppWorld's authorized documented APIs through TULGA's capability interface.

An AppWorld world instance is supplied by the host. No benchmark ground truth or
unrestricted model code is exposed. Official evaluator is host-only.
"""
import json
import re
from copy import deepcopy
from jsonschema import Draft202012Validator


class AppWorldBackend:
    def __init__(self, world):
        self.world=world
        self.docs={}
        for item in world.task.api_docs.function_calling():
            function=item.get('function',{})
            name=function.get('name')
            if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*__[A-Za-z][A-Za-z0-9_]*',name):raise ValueError('invalid API name')
            if name in self.docs:raise ValueError('duplicate API name')
            schema=deepcopy(function.get('parameters',{}))
            Draft202012Validator.check_schema(schema)
            self.docs[name]={'schema':schema,'description':function.get('description','')}

    def list_capabilities(self):
        return [{'name':name,'execution_type':'unknown',
                 'description':doc['description']+' Supply arguments_json as an object matching this API schema: '+json.dumps(doc['schema'],ensure_ascii=False),
                 'inputs':{'arguments_json':'str'}} for name,doc in self.docs.items()]

    def compact_json_argument_names(self,name):
        return ('arguments_json',) if name in self.docs else ()

    def control_forbidden_action_names(self):
        # A terminal submission must return to the outer host lifecycle.
        return ('supervisor__complete_task',)

    def pagination_contracts(self):
        # Explicitly reviewed read-only AppWorld list APIs. Other APIs need a
        # trusted host contract before they can be used with collect_pages.
        names=('spotify__show_song_library','spotify__show_album_library',
               'spotify__show_playlist_library','spotify__search_songs',
               'spotify__show_liked_songs','spotify__show_liked_albums')
        return {name:{'index_key':'page_index','size_key':'page_limit','page_size':20,
                      'start_index':0,'result_path':['value','parsed_output'],'wrapped_json':True}
                for name in names if name in self.docs}

    def validate(self,name,args):
        if name not in self.docs:raise ValueError('API is not authorized or documented for this task')
        if not isinstance(args,dict) or set(args)!={'arguments_json'} or not isinstance(args['arguments_json'],str) or len(args['arguments_json'])>32000:raise ValueError('arguments_json must be a bounded JSON object string')
        parsed=json.loads(args['arguments_json'],parse_constant=lambda _: (_ for _ in ()).throw(ValueError('non-finite number')))
        if not isinstance(parsed,dict):raise ValueError('API arguments must be an object')
        Draft202012Validator(self.docs[name]['schema']).validate(parsed)
        return dict(args)

    def execute(self,name,args,execution_id):
        self.validate(name,args)
        app,api=name.split('__',1);payload=json.loads(args['arguments_json'])
        # A fixed host-generated call contains only schema-validated JSON literals;
        # model-generated Python is never accepted. AppWorld owns execution, logs,
        # interaction limits, world state and the official evaluator.
        code='print(apis.'+app+'.'+api+'(**'+repr(payload)+'))'
        output=self.world.execute(code)
        # AppWorld reports cell failures as strings, including timeouts.  Their
        # effects may be unknown, so do not claim that execution was safe to retry.
        if output.startswith('Execution failed. Traceback:'):
            return {'status':'failed','error':output}
        value={'output':output,'api':name,'execution_id':execution_id}
        try:
            parsed=json.loads(output,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('non-finite number')))
        except (ValueError,TypeError):pass
        else:value['parsed_output']=parsed
        return {'status':'completed','value':value}

    def require_task_completion(self):
        """Reject a local final response until AppWorld's public task is complete."""
        if not self.world.task_completed():
            raise ValueError('AppWorld task is still active. Call supervisor__complete_task with an answer when required before responding.')

    def map_reactive_output(self,response,context):
        """Apply the existing reactive output mapping and AppWorld lifecycle check."""
        from runtime.unified.reactive_mapping import map_output
        decision=map_output(response,context)
        if isinstance(decision,dict) and decision.get('kind')=='tool' and decision.get('name') in self.docs:
            args=decision.get('arguments')
            if isinstance(args,dict) and isinstance(args.get('arguments_json'),dict):
                # The wrapped API takes a JSON string, but native tool callers
                # sometimes supply the represented object. Preserve the value;
                # normal reference authorization and API-schema validation still apply.
                args['arguments_json']=json.dumps(args['arguments_json'],ensure_ascii=False,allow_nan=False)
        if isinstance(decision,dict) and decision.get('kind')=='respond':
            self.require_task_completion()
        return decision

    def poll(self,execution_id):raise KeyError('AppWorld calls complete synchronously')
