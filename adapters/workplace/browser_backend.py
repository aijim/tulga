"""Small browser interface over Playwright, limited to benchmark service origins."""
from urllib.parse import urlsplit

def approved(url):
    u=urlsplit(url)
    return u.scheme=='http' and u.hostname=='the-agent-company.com' and u.port in (3000,8091,8092,8929)

class BrowserBackend:
    def __init__(self, executable_path='/usr/bin/google-chrome'):
        from playwright.sync_api import sync_playwright
        self.playwright=sync_playwright().start()
        self.browser=self.playwright.chromium.launch(headless=True,executable_path=executable_path,args=['--host-resolver-rules=MAP the-agent-company.com 127.0.0.1'])
        self.context=self.browser.new_context()
        self.context.route('**/*',lambda route:route.continue_() if approved(route.request.url) else route.abort())
        self.page=self.context.new_page()
        self.pages={'__default__':self.page};self.contexts={'__default__':self.context};self.active_frame='__default__'
    def activate_frame(self,frame_id):
        if not isinstance(frame_id,str) or not frame_id:raise ValueError('frame ID required')
        if frame_id not in self.pages:
            context=self.browser.new_context(storage_state=self.contexts['__default__'].storage_state())
            context.route('**/*',lambda route:route.continue_() if approved(route.request.url) else route.abort())
            self.contexts[frame_id]=context;self.pages[frame_id]=context.new_page()
        self.active_frame=frame_id;self.context=self.contexts[frame_id];self.page=self.pages[frame_id]
    def list_capabilities(self):
        return [
            {'name':'browser_open','description':'Open a benchmark service URL','inputs':{'url':'str'}},
            {'name':'browser_read','execution_type':'mutable_read','description':'Read visible page text and element labels','inputs':{}},
            {'name':'browser_wait','description':'Wait up to 60 seconds for a page update, then read it','inputs':{'seconds':'str'}},
            {'name':'browser_click','description':'Click a CSS selector on the current page','inputs':{'selector':'str'}},
            {'name':'browser_fill','description':'Fill a CSS selector on the current page','inputs':{'selector':'str','value':'str'}},
        ]
    def validate(self,name,args):
        specs={c['name']:c['inputs'] for c in self.list_capabilities()}
        if name not in specs or not isinstance(args,dict) or set(args)!=set(specs[name]) or any(not isinstance(v,str) for v in args.values()):raise ValueError('invalid browser arguments')
        if name=='browser_open' and not approved(args['url']):raise ValueError('unapproved browser URL')
        return dict(args)
    def execute(self,name,args,execution_id):
        args=self.validate(name,args)
        if name=='browser_open':self.page.goto(args['url'],wait_until='domcontentloaded',timeout=15000)
        elif name=='browser_click':self.page.locator(args['selector']).first.click(timeout=10000)
        elif name=='browser_fill':self.page.locator(args['selector']).first.fill(args['value'],timeout=10000)
        elif name=='browser_wait':
            seconds=float(args['seconds'])
            if not 0 <= seconds <= 60:raise ValueError('wait must be between 0 and 60 seconds')
            self.page.wait_for_timeout(seconds*1000)
        text=self.page.locator('body').inner_text(timeout=10000)[:50000]
        return {'status':'completed','value':{'url':self.page.url,'title':self.page.title(),'text':text,'accessibility':self.page.locator('body').aria_snapshot(timeout=10000)[:50000]}}
    def poll(self,execution_id):raise KeyError('browser operations complete synchronously')
    def snapshot_state(self):return {'storage':self.context.storage_state(),'url':self.page.url if approved(self.page.url) else None,'active_frame':self.active_frame,'frame_urls':{k:(p.url if approved(p.url) else None) for k,p in self.pages.items()},'frame_storage':{k:c.storage_state() for k,c in self.contexts.items()}}
    def restore_state(self,state):
        for context in self.contexts.values():context.close()
        urls=state.get('frame_urls') or {'__default__':state.get('url')};self.pages={};self.contexts={}
        storage=state.get('frame_storage') or {'__default__':state['storage']}
        for frame,url in urls.items():
            context=self.browser.new_context(storage_state=storage.get(frame,state['storage']))
            context.route('**/*',lambda route:route.continue_() if approved(route.request.url) else route.abort())
            self.contexts[frame]=context;page=context.new_page();self.pages[frame]=page
            if url:page.goto(url,wait_until='domcontentloaded',timeout=15000)
        self.active_frame=state.get('active_frame','__default__')
        if self.active_frame not in self.pages:raise ValueError('active browser frame missing')
        self.context=self.contexts[self.active_frame];self.page=self.pages[self.active_frame]
    def close(self):
        for context in self.contexts.values():context.close()
        self.browser.close();self.playwright.stop()

class CombinedBackend:
    @property
    def tulga_controller_factory(self):
        factories={getattr(b,'tulga_controller_factory',None) for b in self.backends}
        factories.discard(None)
        if len(factories)>1:raise ValueError('conflicting application controller factories')
        return next(iter(factories),None)
    def __init__(self,*backends):self.backends=backends
    def list_capabilities(self):return [c for b in self.backends for c in b.list_capabilities()]
    def compact_json_argument_names(self,name):
        return tuple(field for backend in self.backends
                     for field in getattr(backend,'compact_json_argument_names',lambda _name: ())(name))
    def control_forbidden_action_names(self):
        return tuple(name for backend in self.backends
                     for name in getattr(backend,'control_forbidden_action_names',lambda: ())())
    def pagination_contracts(self):
        contracts={}
        for backend in self.backends:
            for name,spec in getattr(backend,'pagination_contracts',lambda: {})().items():
                if name in contracts:raise ValueError('duplicate pagination contract')
                contracts[name]=spec
        return contracts
    def attach_runtime(self,runtime):
        for backend in self.backends:
            if hasattr(backend,'attach_runtime'):backend.attach_runtime(runtime)
    def capability_readiness(self):
        result={}
        for backend in self.backends:
            if hasattr(backend,'capability_readiness'):result.update(backend.capability_readiness())
        return result
    def _backend(self,name):
        matches=[b for b in self.backends if name in {c['name'] for c in b.list_capabilities()}]
        if len(matches)!=1:raise ValueError('unknown or duplicate capability')
        return matches[0]
    def validate(self,name,args):return self._backend(name).validate(name,args)
    def execute(self,name,args,execution_id):return self._backend(name).execute(name,args,execution_id)
    def activate_frame(self,frame_id):
        for backend in self.backends:
            if hasattr(backend,'activate_frame'):backend.activate_frame(frame_id)
    def poll_pending(self,execution_id,pending):
        backend=self._backend(pending['action'])
        return backend.poll_pending(execution_id,pending)
    def snapshot_state(self):return [b.snapshot_state() if hasattr(b,'snapshot_state') else None for b in self.backends]
    def restore_state(self,states):
        if len(states)!=len(self.backends):raise ValueError('backend configuration mismatch')
        for b,state in zip(self.backends,states):
            if state is not None:b.restore_state(state)
