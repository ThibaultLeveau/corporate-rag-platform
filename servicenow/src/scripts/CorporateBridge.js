var CorporateBridge = Class.create();
CorporateBridge.prototype = {
  initialize: function () {
    this.table = 'x_crag_bridge_request';
    this.version = '1.0.0';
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
      } else if (operation === 'inventory' || operation === 'probe') {
        this.require(gs.hasRole('x_crag_bridge.index') && cfg.index_user === this.user && this.user !== cfg.queue_user);
        result = operation === 'probe' ? this.probe(input) : this.knowledge(input, false);
      } else {
        this.require(gs.hasRole('x_crag_bridge.queue') && cfg.queue_user === this.user && this.user !== cfg.index_user && cfg.queue_verified === true);
        if (operation === 'ping') result = { challenge: input.challenge, ready: true, transport: cfg.transport };
        else if (operation === 'claim') result = this.claim(input);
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
  field: function (record, field) {
    this.require(record.isValidField(field) && record.getElement(field).canRead());
    return record.getValue(field);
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
    return {ready:true,challenge:input.challenge,bases:this.choices('kb_knowledge_base','title'),categories:this.choices('kb_category','label')};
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
      if(input.categories.length) gr.addQuery('kb_category','IN',input.categories.join(','));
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
      items.push({sys_id:last, family:family, number:value('number'),revision:String(gr.getDisplayValue('version')),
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
  incident: function (id) {
    if(!id) {
      this.require(this.config.portal === true && gs.hasRole('x_crag_bridge.portal'));
      return '';
    }
    this.require(this.valid(id) && gs.hasRole('x_crag_bridge.agent'));
    var gr = new GlideRecordSecure('incident');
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
  panel: function (input) {
    var cfg = this.config, source = input.incident || '', summary = this.incident(source);
    this.require(cfg.queue_verified === true);
    if(input.action === 'init') return {summary:summary,version:this.version,origin:cfg.rag_origin,answers:cfg.answers === true};
    var binding = this.binding(source), gr = new GlideRecord(this.table);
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
  transition: function (id,prior,lease,stage,next,payload) {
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
    if(stage==='leased') change.setValue('available',this.time(20));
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
    if(!this.transition(id,gr.getValue('stage'),gr.getValue('lease'),'leased',lease,null)) return {ticket:null};
    var ticket = JSON.parse(gr.payload.getDecryptedValue());
    ticket.subject=gr.getValue('subject'); ticket.id=id; ticket.lease=lease;
    ticket.binding=gr.getValue('binding');ticket.deadline=gr.getValue('deadline').replace(' ','T')+'Z';
    return {ticket:ticket};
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
