var CorporateBridge = Class.create();
CorporateBridge.prototype = {
  initialize: function () {
    this.table = 'x_crag_bridge_request';
    this.version = '1.1.0';
    this.config = JSON.parse(gs.getProperty('x_crag_bridge.configuration', '{}'));
    this.user = String(gs.getUserID());
  },
  require: function (condition) {
    if (!condition) throw new Error('denied');
  },
  valid: function (id) {
    return typeof id === 'string' && /^[a-f0-9]{32}$/.test(id);
  },
  paired: function () {
    var cfg = this.config;
    return /^[a-f0-9-]{36}$/.test(cfg.installation) &&
      /^(dev|test|production)$/.test(cfg.environment) &&
      /^https:\/\/[a-z0-9-]+\.service-now\.com$/.test(cfg.instance) &&
      gs.getProperty('glide.servlet.uri', '').replace(/\/$/, '') === cfg.instance &&
      /^https:\/\/[a-zA-Z0-9.-]+(:[0-9]+)?$/.test(cfg.rag_origin);
  },
  serve: function (operation, request, response) {
    response.setHeader('Cache-Control', 'private, no-store');
    try {
      var cfg = this.config;
      var input = request.body.data;
      this.require(this.valid(this.user) && gs.getUserName() !== 'guest' && this.paired());
      if(operation==='diagnose') {
        this.require(gs.getSession().isInteractive() && gs.hasRole('x_crag_bridge.diagnostics'));
        response.setBody(this.diagnostics());
        return;
      }
      if (operation === 'panel') {
        this.require(gs.getSession().isInteractive());
        response.setBody(this.panel(input));
        return;
      }
      this.require(input && input.installation === cfg.installation &&
        input.environment === cfg.environment && input.version === this.version);
      var result = {};
      if (operation === 'check' || operation === 'me') {
        this.require(gs.hasRole('x_crag_bridge.reader') && this.user !== cfg.queue_user && this.user !== cfg.index_user);
        if (operation === 'check') result = this.knowledge(input, true);
      } else if (operation === 'inventory' || operation === 'probe' || operation === 'window' || operation === 'verify') {
        this.require(gs.hasRole('x_crag_bridge.index') && cfg.index_user === this.user && this.user !== cfg.queue_user);
        result = operation === 'probe' ? this.probe(input) : operation==='window' ? this.window(input) : this.knowledge(input, operation==='verify');
      } else {
        this.require(gs.hasRole('x_crag_bridge.queue') && cfg.queue_user === this.user && this.user !== cfg.index_user && cfg.queue_verified === true);
        if (operation === 'ping') {
          this.heartbeat();
          result = {challenge:input.challenge,ready:true,transport:cfg.transport,profile:cfg.profile,channels:this.channels()};
        }
        else if (operation === 'claim') result = this.claim(input);
        else if (operation === 'progress') result = this.progress(input);
        else if (operation === 'deliver') result = this.deliver(input);
        else this.require(false);
      }
      result.context = {installation:cfg.installation,version:this.version,environment:cfg.environment,instance:cfg.instance,subject:this.user};
      response.setBody(result);
    } catch (ignored) {
      response.setStatus(403);
      response.setBody({code:'denied'});
    }
  },
  channels: function() {
    var cfg=this.config;
    return {classic:cfg.queue_verified===true,workspace:cfg.workspace_verified===true,portal:cfg.portal===true,
      workflow:cfg.workflow_verified===true,virtual_agent:cfg.portal===true && cfg.virtual_agent_verified===true,
      zing:cfg.portal===true && cfg.zing_verified===true,answers:cfg.answers===true,
      advanced_answers:cfg.answers===true && cfg.advanced_answers===true};
  },
  heartbeat: function () {
    var gr=new GlideRecord(this.table);
    gr.initialize();gr.setWorkflow(false);
    gr.setValue('subject',this.user);gr.setValue('installation',this.config.installation);
    gr.setValue('binding',gs.generateGUID());gr.setValue('stage','probe');
    gr.setValue('available',this.time(0));gr.setValue('deadline',this.time(1800));
    gr.insert();
  },
  diagnostics: function() {
    var gr=new GlideRecord(this.table);
    gr.addQuery('installation',this.config.installation);
    gr.addQuery('subject',this.config.queue_user);
    gr.addQuery('stage','probe');gr.addQuery('deadline','>',this.time(0));
    gr.setLimit(1);gr.query();
    return {version:this.version,environment:this.config.environment,transport:this.config.transport,
      paired:this.paired(),recent:gr.next(),knowledge:this.config.knowledge_verified===true,
      reader:gs.hasRole('x_crag_bridge.reader'),agent:gs.hasRole('x_crag_bridge.agent'),
      channels:this.channels()};
  },
  field: function (record, field) {
    this.require(record.isValidField(field) && record.getElement(field).canRead());
    return record.getValue(field);
  },
  kind: function (base) {
    var spec = (this.config.publications || {})[base];
    if(!spec) return 'knowledge';
    return spec.verified===true && ['incident','problem','change_request','sc_cat_item','sys_template','sn_customerservice_case'].indexOf(spec.table)>=0 ? spec.table : null;
  },
  reviewed: function(article,base,kind) {
    // The full approved derivative is a published KM article. The linked
    // case contributes an access decision, never its title, notes or files.
    var spec = this.config.publications[base];
    var id = this.field(article,'u_crag_source_id');
    this.require(kind!=='knowledge' && this.valid(id) && this.kind(base)===kind &&
      this.field(article,'u_crag_approved')==='1' && this.valid(this.field(article,'u_crag_reviewed_by')) &&
      this.field(article,'valid_to'));
    var source = new GlideRecordSecure(kind);
    if(!source.get(id) || !source.canRead()) return null;
    var activeOnly = kind==='sc_cat_item' || kind==='sys_template';
    var state = this.field(source,activeOnly ? 'active':'state');
    if(!state || (activeOnly ? state!=='1' : !Array.isArray(spec.states) || spec.states.indexOf(state)<0)) return null;
    var stamp=this.field(source,'sys_updated_on');
    return stamp && stamp===this.field(article,'u_crag_source_updated') ? id : null;
  },
  ancestors: function (id,base,index) {
    var path=[],visited=[];
    while(id && id!==base) {
      this.require(this.valid(id) && path.length<20 && visited.indexOf(id)<0);visited.push(id);
      if(index) id=index[id];
      else {
        var category = new GlideRecordSecure('kb_category');
        this.require(category.get(id) && category.canRead() && this.field(category,'active')==='1');
        id=this.field(category,'parent_id');
      }
      this.require(this.valid(id));
      if(id!==base) path.push(id);
    }
    return path;
  },
  selected: function(input) {
    var index={},ids=[],self=this;
    this.choices('kb_category','label').forEach(function(category){index[category.id]=category.parent;});
    input.categories.forEach(function(id){self.ancestors(id,input.base,index);});
    Object.keys(index).forEach(function(id){
      if(input.categories.indexOf(id)>=0) ids.push(id);
      else if(input.descendants===true) {
        var path;
        try {path=self.ancestors(id,input.base,index);} catch(denied) {return;}
        if(path.some(function(parent){return input.categories.indexOf(parent)>=0;})) ids.push(id);
      }
    });
    this.require(ids.length>0);
    return ids;
  },
  signal: function (current) {
    if(!this.paired() || this.config.events_verified!==true) return;
    var table=String(current.getTableName());
    if(['kb_knowledge','kb_knowledge_base','kb_category','sys_attachment'].indexOf(table)<0) return;
    if(table==='sys_attachment' && String(current.getValue('table_name'))!=='kb_knowledge') return;
    var gr=new GlideRecord(this.table);
    gr.initialize();
    gr.setWorkflow(false);
    gr.setValue('subject',this.config.index_user);
    gr.setValue('installation',this.config.installation);
    gr.setValue('binding',gs.generateGUID());
    gr.setValue('stage','signal');
    gr.setValue('available',this.time(0));
    gr.setValue('deadline',this.time(600));
    gr.insert();
  },
  window: function(input) {
    this.require(this.config.knowledge_verified===true);
    var signal=null;
    if(input.events) {
      this.require(this.config.events_verified===true);
      var gr=new GlideRecord(this.table);
      gr.addQuery('installation',this.config.installation);
      gr.addQuery('stage','signal');
      gr.addQuery('subject',this.user);
      gr.addQuery('deadline','>',this.time(0));
      gr.orderByDesc('available');
      gr.orderByDesc('sys_id');
      gr.setLimit(1);
      gr.query();
      if(gr.next()) signal={id:String(gr.getUniqueValue()),changed:gr.getValue('available').replace(' ','T')+'Z'};
    }
    return {now:this.time(0).replace(' ','T')+'Z',signal:signal};
  },
  choices: function (table, field) {
    var gr = new GlideRecordSecure(table);
    gr.addQuery('active',true);
    gr.orderBy('sys_id');
    gr.setLimit(501);
    gr.query();
    var items = [];
    while(gr.next()) {
      var parent = table === 'kb_category' ? this.field(gr,'parent_id') : null;
      var label = this.field(gr,field);
      if (gr.canRead() && label && label.trim()) items.push({id:gr.getUniqueValue(),label:label.trim().slice(0,96),parent:parent || null});
    }
    this.require(items.length <= 500);
    return items;
  },
  probe: function (input) {
    this.require(this.config.knowledge_verified === true);
    var self=this;
    var bases=this.choices('kb_knowledge_base','title').filter(function(base){
      base.publication=self.kind(base.id);return !!base.publication;
    });
    return {ready:true,challenge:input.challenge,bases:bases,events:this.config.events_verified===true,categories:this.choices('kb_category','label')};
  },
  knowledge: function (input, check) {
    this.require(this.config.knowledge_verified === true);
    var gr = new GlideRecordSecure('kb_knowledge');
    var self = this;
    if(check) {
      this.require(Array.isArray(input.ids) && input.ids.length > 0 && input.ids.length <= 24 && input.ids.every(this.valid));
      gr.addQuery('sys_id','IN',input.ids.join(','));
    } else {
      this.require(this.valid(input.base) && Array.isArray(input.categories) && input.categories.every(this.valid));
      this.require(Array.isArray(input.languages) && input.languages.length && input.languages.every(function(x){return x==='fr'||x==='en';}));
      gr.addQuery('kb_knowledge_base',input.base);
      gr.addQuery('language','IN',input.languages.join(','));
      this.require(input.categories.length<=50 && this.kind(input.base)===input.publication);
      if(input.categories.length) gr.addQuery('kb_category','IN',this.selected(input).join(','));
      var date=/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/;
      if(input.after) {this.require(date.test(input.after));gr.addQuery('sys_updated_on','>=',input.after);}
      if(input.through) {this.require(date.test(input.through));gr.addQuery('sys_updated_on','<=',input.through);}
      if(input.cursor) {
        this.require(this.valid(input.cursor));
        gr.addQuery('sys_id','>',input.cursor);
      }
    }
    gr.addQuery('workflow_state','published');
    gr.addQuery('active',true);
    gr.orderBy('sys_id');
    gr.setLimit(check ? 24 : 9);
    gr.query();
    var items = [], last = null, count = 0, more = false;
    while(gr.next()) {
      if(!check && ++count>8) { more = true; break; }
      last = String(gr.getUniqueValue());
      if(!gr.canRead() || !gr.getElement('text').canRead() || !gr.getElement('short_description').canRead()) continue;
      function value(field) {return self.field(gr,field);}
      this.require(value('workflow_state')==='published' && value('active')==='1');
      var until = value('valid_to');
      // Treat date-only expirations conservatively at the start of the UTC day.
      if(until && until <= new GlideDateTime().getValue().slice(0,10)) continue;
      var family = value('article_id');
      this.require(this.valid(family) && value('version'));
      var base=value('kb_knowledge_base'), category=value('kb_category')||null, kind=this.kind(base), source=null;
      if(!kind || kind!==input.publication) continue;
      if(kind!=='knowledge') {
        source=this.reviewed(gr,base,kind);
        if(!source) continue;
      }
      items.push({sys_id:last,publication:kind,source:source,ancestors:input.descendants ? this.ancestors(category,base) : [], family:family, number:value('number'),revision:String(gr.getDisplayValue('version')),
        base:value('kb_knowledge_base'), category:value('kb_category')||null,language:value('language'),state:'published',
        updated:value('sys_updated_on').replace(' ','T')+'Z',until:until ? until.slice(0,10)+'T00:00:00Z' : null});
    }
    return {items:items,cursor:more ? last : null,complete:!more};
  },
  time: function (seconds) {
    var time = new GlideDateTime();
    time.addSeconds(seconds);
    return time.getValue();
  },
  purge: function () {
    var expired = new GlideRecord(this.table);
    expired.addQuery('deadline','<=',this.time(0));
    expired.setWorkflow(false);
    expired.deleteMultiple();
  },
  binding: function (source) {
    return new GlideDigest().getSHA256Hex(gs.getSessionID()+":"+this.user+":"+source).slice(0,32).toLowerCase();
  },
  incident: function (id,form) {
    if(!id) {
      this.require(this.config.portal === true && gs.hasRole('x_crag_bridge.portal'));
      return '';
    }
    this.require(this.valid(id) && gs.hasRole('x_crag_bridge.agent'));
    var table=form || 'incident';
    if(table!=='incident') {
      this.require(['problem','change_request','sc_request','sc_task','sn_customerservice_case'].indexOf(table)>=0 &&
        (this.config.forms || {})[table]==='short_description');
    }
    var gr = new GlideRecordSecure(table);
    this.require(gr.get(id) && gr.canRead());
    return String(this.field(gr,'short_description') || '').slice(0,300)
      .replace(/\S+@\S+/g,'[…]')
      .replace(/\+?\d[\d ()-]{7,}\d/g,'[…]')
      .replace(/(password|token|secret|mot de passe)\s*[:=]\s*\S+/gi,'[…]');
  },
  dispatch: function(id) {
    // The creation transaction must have committed before the return call.
    var message = new sn_ws.RESTMessageV2('Corporate RAG dispatch','post');
    this.require(message.getEndpoint() === this.config.rag_origin+'/api/v1/integrations/servicenow/dispatch');
    message.setAllowedRedirectURIs([]);
    message.setHttpTimeout(20000);
    message.setRequestHeader('Content-Type','application/json');
    message.setRequestBody(JSON.stringify({installation:this.config.installation,request_id:id}));
    this.require(message.execute().getStatusCode()===200);
  },
  selfService: function(channel,question) {
    var cfg=this.config;
    this.require(this.paired() && cfg.queue_verified===true && cfg.portal===true &&
      ((channel==='zing' && cfg.zing_verified===true) ||
       (channel==='virtual_agent' && cfg.virtual_agent_verified===true)) &&
      gs.getSession().isInteractive() && this.valid(this.user) && gs.getUserName()!=='guest' &&
      this.user!==cfg.queue_user && this.user!==cfg.index_user && gs.hasRole('x_crag_bridge.portal'));
    this.require(typeof question==='string' && question.trim().length>2 && question.length<=300 &&
      !/\S+@\S+|(?:password|token|secret|mot de passe)\s*[:=]|\+?\d[\d ()-]{7,}\d/i.test(question));
    var ticket=this.panel({action:'retrieve',question:question});
    return '/x_crag_bridge_panel.do?portal=1&request='+ticket.id;
  },
  workflow: function (action, source, argument) {
    var cfg=this.config;
    this.require(this.paired() && cfg.workflow_verified===true && cfg.queue_verified===true &&
      gs.getSession().isInteractive() && this.valid(this.user) && this.valid(source) &&
      gs.hasRole('x_crag_bridge.workflow') && gs.hasRole('x_crag_bridge.agent') &&
      this.user!==cfg.index_user && this.user!==cfg.queue_user && gs.getUserName()!=='guest');
    var summary=this.incident(source), id, state='waiting';
    if(action==='retrieve' || action==='answer') {
      this.require(argument==='confirmed' && summary.trim());
      id=this.panel({action:action,incident:source,question:summary}).id;
    } else {
      this.require(this.valid(argument) && (action==='status' || action==='cancel'));
      id=argument;
      var gr=new GlideRecord(this.table);
      this.require(gr.get(id) && gr.getValue('subject')===this.user &&
        gr.getValue('source_id')===source && gr.getValue('binding')===this.binding(source) &&
        gr.getValue('installation')===cfg.installation && gr.getValue('deadline')>this.time(0));
      if(action==='cancel') {
        this.panel({action:'cancel',incident:source,id:id});
        return {id:id,state:'cancelled',panel:''};
      }
      if(gr.getValue('stage')==='ready') state='ready';
      else if(gr.getValue('stage')==='pending' && cfg.transport==='direct') this.dispatch(id);
    }
    return {id:id,state:state,panel:'/x_crag_bridge_panel.do?incident='+source+'&request='+id};
  },
  panel: function (input) {
    var cfg=this.config,source=input.incident || '', form=input.form || 'incident';
    this.require(source || form==='incident');
    var summary=this.incident(source,form);
    this.require(cfg.queue_verified === true);
    if(input.action === 'init') return {summary:summary,version:this.version,origin:cfg.rag_origin,answers:cfg.answers === true,advanced:cfg.advanced_answers === true};
    var binding = this.binding(form==='incident' ? source : form+':'+source), gr = new GlideRecord(this.table);
    if(input.action === 'cancel' || input.action === 'status') {
      this.require(this.valid(input.id) && gr.get(input.id) && gr.getValue('subject')===this.user &&
        gr.getValue('binding')===binding && gr.getValue('installation')===cfg.installation &&
        (gr.getValue('source_id')||'')===source);
      if(input.action==='cancel' || gr.getValue('deadline')<=this.time(0)) {
        gr.setWorkflow(false); gr.deleteRecord(); return {status:'expired'};
      }
      if(gr.getValue('stage')!=='ready') {
        if(cfg.transport==='direct' && gr.getValue('stage')==='pending') this.dispatch(input.id);
        return {status:'waiting'};
      }
      var lock = gs.generateGUID();
      this.require(this.transition(input.id,'ready',gr.getValue('lease'), 'consumed',lock,null));
      var result = JSON.parse(gr.payload.getDecryptedValue());
      gr.setWorkflow(false);
      this.require(gr.deleteRecord());
      return result;
    }
    this.require(['retrieve','answer','display','feedback'].indexOf(input.action)>=0);
    var payload = {action:input.action,profile:cfg.profile,locale:gs.getSession().getLanguage()==='fr'?'fr':'en'};
    if(input.action==='retrieve' || input.action==='answer') {
      this.require(input.action!=='answer' || cfg.answers === true);
      this.require(typeof input.question==='string' && input.question.trim().length && input.question.length<=1500);
      payload.question=input.question.trim();
      if(input.action==='answer') {
        payload.mode=input.mode || 'fast';
        this.require(payload.mode==='fast' || (cfg.advanced_answers===true &&
          ['auto','deep_think'].indexOf(payload.mode)>=0));
      }
    } else {
      this.require(/^[0-9a-f-]{36}$/.test(input.reference));
      payload.reference=input.reference;
      if(input.action==='feedback') {
        this.require(['useful','unhelpful','stale','missing'].indexOf(input.reason)>=0);
        payload.reason=input.reason;
      }
    }
    gr.addQuery('subject',this.user); gr.addQuery('deadline','>',this.time(0)); gr.setLimit(4); gr.query();
    this.require(gr.getRowCount()<4);
    gr.initialize();
    gr.setWorkflow(false);
    gr.setValue('subject',this.user);
    gr.setValue('installation',cfg.installation);
    gr.setValue('binding',binding);
    gr.setValue('source_id',source);
    gr.setValue('stage','pending');
    gr.setValue('available',this.time(0));
    gr.setValue('deadline',this.time(60));
    gr.payload.setDisplayValue(JSON.stringify(payload));
    var id = gr.insert();
    this.require(this.valid(String(id)));
    return {id:String(id)};
  },
  transition: function (id,prior,lease,stage,next,payload,seconds) {
    // One conditional database update wins even with two polling workers.
    var change = new GlideRecord(this.table);
    change.addQuery('sys_id',id);
    change.addQuery('installation',this.config.installation);
    change.addQuery('stage',prior);
    if(lease) change.addQuery('lease',lease);
    else change.addNullQuery('lease');
    change.addQuery('deadline','>',this.time(0));
    change.setWorkflow(false);
    change.setValue('stage',stage);
    change.setValue('lease',next);
    if(stage==='leased') change.setValue('available',this.time(seconds || 20));
    if(payload) {
      change.payload.setDisplayValue(JSON.stringify(payload));
      var original = new GlideRecord(this.table);
      this.require(original.get(id));
      var cutoff = this.time(30);
      if(original.getValue('deadline')>cutoff) change.setValue('deadline',cutoff);
    }
    change.updateMultiple();
    var verify = new GlideRecord(this.table);
    return verify.get(id) && verify.getValue('lease')===next && verify.getValue('stage')===stage;
  },
  claim: function (input) {
    var gr = new GlideRecord(this.table);
    gr.addQuery('installation',this.config.installation);
    gr.addQuery('stage','IN','pending,leased');
    gr.addQuery('available','<=',this.time(0));
    gr.addQuery('deadline','>',this.time(0));
    if(input.id) {this.require(this.valid(input.id));gr.addQuery('sys_id',input.id);}
    gr.orderBy('available');
    gr.setLimit(1); gr.query();
    if(!gr.next()) return {ticket:null};
    var id = String(gr.getUniqueValue()), lease = gs.generateGUID();
    var ticket = JSON.parse(gr.payload.getDecryptedValue());
    var seconds = ticket.action==='answer' && this.config.transport==='private' ? 52 : 20;
    if(!this.transition(id,gr.getValue('stage'),gr.getValue('lease'),'leased',lease,null,seconds)) return {ticket:null};
    ticket.subject=gr.getValue('subject'); ticket.id=id; ticket.lease=lease;
    ticket.binding=gr.getValue('binding');ticket.deadline=gr.getValue('deadline').replace(' ','T')+'Z';
    return {ticket:ticket};
  },
  progress: function (input) {
    var gr = new GlideRecord(this.table);
    return {active:this.valid(input.id) && this.valid(input.lease) && gr.get(input.id) &&
      gr.getValue('stage')==='leased' && gr.getValue('lease')===input.lease &&
      gr.getValue('installation')===this.config.installation &&
      gr.getValue('subject')===input.subject && gr.getValue('binding')===input.binding &&
      gr.getValue('deadline')>this.time(0) && gr.getValue('available')>this.time(0)};
  },
  deliver: function (input) {
    var gr = new GlideRecord(this.table);
    this.require(this.valid(input.id) && this.valid(input.lease) && gr.get(input.id) &&
      gr.getValue('subject')===input.subject && gr.getValue('binding')===input.binding &&
      gr.getValue('available')>this.time(0) && JSON.stringify(input.payload).length<=24000);
    return {accepted:this.transition(input.id,'leased',input.lease,'ready',gs.generateGUID(),input.payload)};
  },
  type: 'CorporateBridge'
};
