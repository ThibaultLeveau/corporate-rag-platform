import {
    Acl, DateTimeColumn, Password2Column, Property, RestApi, Role, ScheduledScript,
    ScriptInclude, SPWidget, StringColumn, Table, UiAction, UiPage
} from '@servicenow/sdk/core'

const agent = Role({ name: 'x_crag_bridge.agent', canDelegate: false })
const reader = Role({ name: 'x_crag_bridge.reader', canDelegate: false })
const indexer = Role({ name: 'x_crag_bridge.index', canDelegate: false })
const courier = Role({ name: 'x_crag_bridge.queue', canDelegate: false })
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

    { $id: Now.ID['route_me'], name:'me', path:'/me',method:'POST',
      authentication:true,authorization:true,enforceAcl:[member],
      script:"(function process(request,response){new CorporateBridge().serve('me',request,response);})(request,response);"},

    { $id: Now.ID['route_check'], name:'check', path:'/check',method:'POST',
      authentication:true,authorization:true,enforceAcl:[member],
      script:"(function process(request,response){new CorporateBridge().serve('check',request,response);})(request,response);"},

    { $id: Now.ID['route_inventory'], name:'inventory', path:'/inventory',method:'POST',
      authentication:true,authorization:true,enforceAcl:[sync],
      script:"(function process(request,response){new CorporateBridge().serve('inventory',request,response);})(request,response);"},

    { $id: Now.ID['route_probe'], name:'probe', path:'/probe',method:'POST',
      authentication:true,authorization:true,enforceAcl:[sync],
      script:"(function process(request,response){new CorporateBridge().serve('probe',request,response);})(request,response);"},

    { $id: Now.ID['route_ping'], name:'ping', path:'/ping',method:'POST',
      authentication:true,authorization:true,enforceAcl:[worker],
      script:"(function process(request,response){new CorporateBridge().serve('ping',request,response);})(request,response);"},

    { $id: Now.ID['route_claim'], name:'claim', path:'/claim',method:'POST',
      authentication:true,authorization:true,enforceAcl:[worker],
      script:"(function process(request,response){new CorporateBridge().serve('claim',request,response);})(request,response);"},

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
