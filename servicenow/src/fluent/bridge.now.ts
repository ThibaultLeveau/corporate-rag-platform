import {
    Acl, BusinessRule, DateTimeColumn, Password2Column, Property, RestApi, Role, ScheduledScript,
    ScriptInclude, SPWidget, StringColumn, Table, UiAction, UiPage
} from '@servicenow/sdk/core'

const agent = Role({ name: 'x_crag_bridge.agent', canDelegate: false })
const reader = Role({ name: 'x_crag_bridge.reader', canDelegate: false })
const indexer = Role({ name: 'x_crag_bridge.index', canDelegate: false })
const courier = Role({ name: 'x_crag_bridge.queue', canDelegate: false })
Role({ name: 'x_crag_bridge.workflow', canDelegate: false })
const diagnostics = Role({name:'x_crag_bridge.diagnostics',canDelegate:false})
const portal = Role({ name: 'x_crag_bridge.portal', canDelegate: false })

Property({
    $id: Now.ID['configuration'], name: 'x_crag_bridge.configuration', type: 'string',
    isPrivate: true, roles: { read: ['admin'], write: ['admin'] },
    description: 'Corporate RAG pairing. No credentials. Reset after a clone.',
    value: '{}', $meta: { installMethod: 'first install' }
})

export const x_crag_bridge_request = Table({
    name: 'x_crag_bridge_request', label: 'Corporate RAG temporary request',
    accessibleFrom: 'package_private', audit: false, allowWebServiceAccess: false,
    allowClientScripts: false, allowUiActions: false,
    schema: {
        installation: StringColumn({ maxLength: 36, mandatory: true }),
        subject: StringColumn({ maxLength: 32, mandatory: true }),
        binding: StringColumn({ maxLength: 32, mandatory: true }),
        source_id: StringColumn({ maxLength: 32 }),
        stage: StringColumn({ maxLength: 16, mandatory: true }),
        lease: StringColumn({ maxLength: 32 }),
        available: DateTimeColumn({ mandatory: true }),
        deadline: DateTimeColumn({ mandatory: true }),
        payload: Password2Column({ maxLength: 64000, audit: false })
    },
    index: [{unique:false,element:['installation','stage','available']},{unique:false,element:'deadline'}]
})

Acl({$id:Now.ID['deny_read'],type:'record',table:'x_crag_bridge_request',operation:'read',
    adminOverrides:false,script:'answer = false;'})

Acl({$id:Now.ID['deny_write'],type:'record',table:'x_crag_bridge_request',operation:'write',
    adminOverrides:false,script:'answer = false;'})

Acl({$id:Now.ID['deny_create'],type:'record',table:'x_crag_bridge_request',operation:'create',
    adminOverrides:false,script:'answer = false;'})

Acl({$id:Now.ID['deny_delete'],type:'record',table:'x_crag_bridge_request',operation:'delete',
    adminOverrides:false,script:'answer = false;'})

const troubleshoot = Acl({$id:Now.ID['rest_diagnose'],type:'rest_endpoint',operation:'execute',
    name:'x_crag_bridge.diagnose',adminOverrides:false,roles:[diagnostics]})

const member = Acl({$id:Now.ID['rest_member'],type:'rest_endpoint',operation:'execute',
    name:'x_crag_bridge.member',adminOverrides:false,roles:[reader]})

const sync = Acl({$id:Now.ID['rest_sync'],type:'rest_endpoint',operation:'execute',
    name:'x_crag_bridge.sync',adminOverrides:false,roles:[indexer]})

const worker = Acl({$id:Now.ID['rest_worker'],type:'rest_endpoint',operation:'execute',
    name:'x_crag_bridge.worker',adminOverrides:false,roles:[courier]})

const interactive = Acl({$id:Now.ID['rest_interactive'],type:'rest_endpoint',operation:'execute',
    name:'x_crag_bridge.interactive',adminOverrides:false,roles:[agent, portal]})

ScriptInclude({$id:Now.ID['bridge'], name:'CorporateBridge', apiName:'x_crag_bridge.CorporateBridge',
    accessibleFrom:'package_private', clientCallable:false,script:Now.include('../scripts/CorporateBridge.js')})

RestApi({ $id:Now.ID['api'], name:'Corporate RAG', serviceId:'bridge',consumes:'application/json',
    produces:'application/json',routes:[

    { $id: Now.ID['route_diagnose'], name:'diagnose', path:'/diagnose',method:'POST',
      authentication:true,authorization:true,enforceAcl:[troubleshoot],
      script:"(function process(request,response){new CorporateBridge().serve('diagnose',request,response);})(request,response);"},

    { $id: Now.ID['route_me'], name:'me', path:'/me',method:'POST',
      authentication:true,authorization:true,enforceAcl:[member],
      script:"(function process(request,response){new CorporateBridge().serve('me',request,response);})(request,response);"},

    { $id: Now.ID['route_check'], name:'check', path:'/check',method:'POST',
      authentication:true,authorization:true,enforceAcl:[member],
      script:"(function process(request,response){new CorporateBridge().serve('check',request,response);})(request,response);"},

    { $id: Now.ID['route_inventory'], name:'inventory', path:'/inventory',method:'POST',
      authentication:true,authorization:true,enforceAcl:[sync],
      script:"(function process(request,response){new CorporateBridge().serve('inventory',request,response);})(request,response);"},

    { $id: Now.ID['route_window'], name:'window', path:'/window',method:'POST',
      authentication:true,authorization:true,enforceAcl:[sync],
      script:"(function process(request,response){new CorporateBridge().serve('window',request,response);})(request,response);"},

    { $id: Now.ID['route_verify'], name:'verify', path:'/verify',method:'POST',
      authentication:true,authorization:true,enforceAcl:[sync],
      script:"(function process(request,response){new CorporateBridge().serve('verify',request,response);})(request,response);"},

    { $id: Now.ID['route_probe'], name:'probe', path:'/probe',method:'POST',
      authentication:true,authorization:true,enforceAcl:[sync],
      script:"(function process(request,response){new CorporateBridge().serve('probe',request,response);})(request,response);"},

    { $id: Now.ID['route_ping'], name:'ping', path:'/ping',method:'POST',
      authentication:true,authorization:true,enforceAcl:[worker],
      script:"(function process(request,response){new CorporateBridge().serve('ping',request,response);})(request,response);"},

    { $id: Now.ID['route_claim'], name:'claim', path:'/claim',method:'POST',
      authentication:true,authorization:true,enforceAcl:[worker],
      script:"(function process(request,response){new CorporateBridge().serve('claim',request,response);})(request,response);"},

    { $id: Now.ID['route_progress'], name:'progress', path:'/progress',method:'POST',
      authentication:true,authorization:true,enforceAcl:[worker],
      script:"(function process(request,response){new CorporateBridge().serve('progress',request,response);})(request,response);"},

    { $id: Now.ID['route_deliver'], name:'deliver', path:'/deliver',method:'POST',
      authentication:true,authorization:true,enforceAcl:[worker],
      script:"(function process(request,response){new CorporateBridge().serve('deliver',request,response);})(request,response);"},

    { $id: Now.ID['route_panel'], name:'panel', path:'/panel',method:'POST',
      authentication:true,authorization:true,enforceAcl:[interactive],
      script:"(function process(request,response){new CorporateBridge().serve('panel',request,response);})(request,response);"},
]})
ScheduledScript({$id:Now.ID['cleanup'],name:'Corporate RAG • expire requests',
    frequency:'periodically',executionInterval:{hours:0,minutes:1,seconds:0},
    script:"new CorporateBridge().purge();"})
UiAction({$id:Now.ID['incident'],table:'incident',actionName:'corporate_rag',
    name:'Corporate RAG',roles:[agent],
    condition:'current.canRead() && current.short_description.canRead()',
    showInsert:false,showUpdate:true,form:{showButton:true},
    client:{isClient:true,onClick:'return openCorporateRag();',isUi16Compatible:true},
    script: `function openCorporateRag(){
        window.open('/x_crag_bridge_panel.do?incident='+encodeURIComponent(g_form.getUniqueValue()),'_blank','noopener,noreferrer,width=640,height=760');
        return false;
    }`,
    workspace:{isConfigurableWorkspace:true,showFormButtonV2:true,
        clientScriptV2:`function onClick(g_form){
            g_modal.showFrame({title:'Corporate RAG',url:'/x_crag_bridge_panel.do?incident='+encodeURIComponent(g_form.getUniqueValue()),size:'lg',height:640});
        }`}})
UiPage({$id:Now.ID['panel'], endpoint:'x_crag_bridge_panel.do',
    category:'general', html:Now.include('../scripts/panel.html'),clientScript:Now.include('../scripts/panel.js')})
Acl({$id:Now.ID['page_acl'],name:'x_crag_bridge_panel',type:'ui_page',operation:'read',
    adminOverrides:false,roles:[agent,portal]})
SPWidget({$id:Now.ID['portal'],name:'Corporate RAG',id:'corporate-rag',public:false,roles:[portal],
    htmlTemplate:'<a class="btn btn-default" href="/x_crag_bridge_panel.do?portal=1" target="_blank" rel="noopener noreferrer">Corporate RAG</a>'})

BusinessRule({$id:Now.ID['signal_kb_knowledge'],name:'Corporate RAG - notify kb_knowledge',
    active:false,table:'kb_knowledge',when:'async',action:['insert','update','delete'],
    script:'(function executeRule(current){new CorporateBridge().signal(current);})(current);'})

BusinessRule({$id:Now.ID['signal_kb_knowledge_base'],name:'Corporate RAG - notify kb_knowledge_base',
    active:false,table:'kb_knowledge_base',when:'async',action:['insert','update','delete'],
    script:'(function executeRule(current){new CorporateBridge().signal(current);})(current);'})

BusinessRule({$id:Now.ID['signal_kb_category'],name:'Corporate RAG - notify kb_category',
    active:false,table:'kb_category',when:'async',action:['insert','update','delete'],
    script:'(function executeRule(current){new CorporateBridge().signal(current);})(current);'})

BusinessRule({$id:Now.ID['signal_sys_attachment'],name:'Corporate RAG - notify sys_attachment',
    active:false,table:'sys_attachment',when:'async',action:['insert','update','delete'],
    script:'(function executeRule(current){new CorporateBridge().signal(current);})(current);'})

UiPage({$id:Now.ID['diagnostics'],endpoint:'x_crag_bridge_diagnostics.do',
    category:'general',html:Now.include('../scripts/diagnostics.html'),clientScript:Now.include('../scripts/diagnostics.js')})
Acl({$id:Now.ID['diag_page_acl'],name:'x_crag_bridge_diagnostics',type:'ui_page',operation:'read',
    adminOverrides:false,roles:[diagnostics]})

UiAction({$id:Now.ID['optional_problem'],table:'problem',actionName:'corporate_rag_problem',active:false,
    name:'Corporate RAG',roles:[agent],showInsert:false,showUpdate:true,form:{showButton:true},
    condition:'current.canRead() && current.short_description.canRead()',
    client:{isClient:true,onClick:'return openCorporateRag();',isUi16Compatible:true},
    script:`function openCorporateRag(){
        window.open('/x_crag_bridge_panel.do?form=problem&incident='+encodeURIComponent(g_form.getUniqueValue()),'_blank','noopener,noreferrer,width=640,height=760');
        return false;
    }`})

UiAction({$id:Now.ID['optional_change_request'],table:'change_request',actionName:'corporate_rag_change_request',active:false,
    name:'Corporate RAG',roles:[agent],showInsert:false,showUpdate:true,form:{showButton:true},
    condition:'current.canRead() && current.short_description.canRead()',
    client:{isClient:true,onClick:'return openCorporateRag();',isUi16Compatible:true},
    script:`function openCorporateRag(){
        window.open('/x_crag_bridge_panel.do?form=change_request&incident='+encodeURIComponent(g_form.getUniqueValue()),'_blank','noopener,noreferrer,width=640,height=760');
        return false;
    }`})

UiAction({$id:Now.ID['optional_sc_request'],table:'sc_request',actionName:'corporate_rag_sc_request',active:false,
    name:'Corporate RAG',roles:[agent],showInsert:false,showUpdate:true,form:{showButton:true},
    condition:'current.canRead() && current.short_description.canRead()',
    client:{isClient:true,onClick:'return openCorporateRag();',isUi16Compatible:true},
    script:`function openCorporateRag(){
        window.open('/x_crag_bridge_panel.do?form=sc_request&incident='+encodeURIComponent(g_form.getUniqueValue()),'_blank','noopener,noreferrer,width=640,height=760');
        return false;
    }`})

UiAction({$id:Now.ID['optional_sc_task'],table:'sc_task',actionName:'corporate_rag_sc_task',active:false,
    name:'Corporate RAG',roles:[agent],showInsert:false,showUpdate:true,form:{showButton:true},
    condition:'current.canRead() && current.short_description.canRead()',
    client:{isClient:true,onClick:'return openCorporateRag();',isUi16Compatible:true},
    script:`function openCorporateRag(){
        window.open('/x_crag_bridge_panel.do?form=sc_task&incident='+encodeURIComponent(g_form.getUniqueValue()),'_blank','noopener,noreferrer,width=640,height=760');
        return false;
    }`})

UiAction({$id:Now.ID['optional_sn_customerservice_case'],table:'sn_customerservice_case',actionName:'corporate_rag_sn_customerservice_case',active:false,
    name:'Corporate RAG',roles:[agent],showInsert:false,showUpdate:true,form:{showButton:true},
    condition:'current.canRead() && current.short_description.canRead()',
    client:{isClient:true,onClick:'return openCorporateRag();',isUi16Compatible:true},
    script:`function openCorporateRag(){
        window.open('/x_crag_bridge_panel.do?form=sn_customerservice_case&incident='+encodeURIComponent(g_form.getUniqueValue()),'_blank','noopener,noreferrer,width=640,height=760');
        return false;
    }`})
