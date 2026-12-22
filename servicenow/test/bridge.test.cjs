const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function fixture() {
  const rows = new Map();
  let sequence = 0;
  let time = 0;
  const guid = () => (++sequence).toString(16).padStart(32, '0');
  const user = guid(), incident = guid();
  const cfg = {
    installation: '00000000-0000-4000-8000-000000000001',
    environment: 'test', instance: 'https://demo.service-now.com',
    rag_origin: 'https://rag.example.org', profile: 'support-it',
    transport: 'private', queue_verified: true, queue_user: guid(), index_user: guid(),
  };
  class Record {
    filters = [];
    data = {};
    payload = {
      setDisplayValue: value => this.data.payload = value,
      getDecryptedValue: () => this.data.payload,
    };
    constructor(table) {assert.equal(table, 'x_crag_bridge_request');}
    initialize() {this.data = {};}
    setWorkflow(on) {assert.equal(on, false);}
    get(id) {this.data = {...rows.get(id)};return rows.has(id);}
    getValue(field) {return this.data[field] ?? null;}
    setValue(field, value) {this.data[field] = value;}
    addQuery(key, op, value) {
      this.filters.push(row => {
        if (value === undefined) return row[key] === op;
        if(op === 'IN') return value.split(',').includes(row[key]);
        if(op === '>') return row[key] > value;
        if(op === '<=') return row[key] <= value;
        throw Error(op);
      });
    }
    addNullQuery(key) {this.filters.push(row => row[key] == null);}
    orderBy(key) {this.sort = key;}
    orderByDesc(key) {this.sort = key;this.desc = true;}
    setLimit(count) {this.limit = count;}
    query() {
      this.selected = [...rows.values()].filter(row => this.filters.every(match => match(row)));
      if(this.sort) this.selected.sort((a,b) => a[this.sort].localeCompare(b[this.sort]));
      if(this.desc) this.selected.reverse();
      if(this.limit) this.selected = this.selected.slice(0, this.limit);
    }
    next() {this.data = this.selected.shift();return !!this.data;}
    getRowCount() {return this.selected.length;}
    getUniqueValue() {return this.data.sys_id;}
    insert() {this.data.sys_id = guid(); rows.set(this.data.sys_id, {...this.data});return this.data.sys_id;}
    deleteRecord() {return rows.delete(this.getUniqueValue());}
    deleteMultiple() {this.query();for(const row of this.selected) rows.delete(row.sys_id);}
    updateMultiple() {this.query();for(const row of this.selected) Object.assign(row,this.data);}
  }
  class Secure {
    constructor(table) {this.table=table;assert.ok(['incident','problem'].includes(table));}
    get(id) {return id === incident;}
    canRead() {return true;}
    isValidField(field) {return ['short_description','state','sys_updated_on'].includes(field);}
    getElement() {return this;}
    getValue(field) {if(field==='state')return '9';if(field==='sys_updated_on')return '2026-01-01 10:00:00';return 'VPN 809 test@example.org password=redacted 0123456789';}
  }
  const context = {
    Class: { create: () => function() {this.initialize();} },
    GlideRecord: Record, GlideRecordSecure: Secure,
    gs: {
      getUserName: () => 'operator', getUserID: () => user, generateGUID: guid,
      getProperty: key => key === 'glide.servlet.uri' ? cfg.instance + '/' : JSON.stringify(cfg),
      getSession: () => ({ getLanguage: () => 'fr', isInteractive: () => true }),
      hasRole: role => role.startsWith('x_crag_bridge.'),
    },
  };
  vm.runInNewContext(fs.readFileSync('src/scripts/CorporateBridge.js', 'utf8'), context);
  const bridge = new context.CorporateBridge();
  bridge.time = offset => new Date((time + offset)*1000).toISOString().slice(0,19).replace('T',' ');
  const binding = guid();
  bridge.binding = () => binding;
  const request = () => bridge.panel({incident, action:'retrieve',question:'VPN 809', subject:guid(), profile:'forged'});
  return {bridge, rows, user, incident, binding, guid, request, advance: seconds => time += seconds};
}

test('rejects unpaired instances, wrong protocol and impersonating roles', () => {
  const {bridge} = fixture();
  const input = {...bridge.config,version:bridge.version};
  const call = () => {
    let code = 200;
    bridge.serve('ping',{body:{data:input}},{setHeader(){},setStatus(value){code=value;},setBody(){}});
    return code;
  };
  assert.equal(call(),403);
  bridge.user=bridge.config.queue_user;
  assert.equal(call(),200);
  input.environment='production';assert.equal(call(),403);
  input.environment='test'; input.version='0'; assert.equal(call(),403);
  input.version=bridge.version;bridge.config.instance='https://clone.service-now.com';assert.equal(call(),403);
});

test('one claim, one delivery and one display, bound to user, incident and session', () => {
  const {bridge, rows, user, incident, guid, request, binding} = fixture();
  assert.equal(bridge.panel({action:'init',incident}).summary,'VPN 809 […] […] […]');
  assert.throws(() => bridge.panel({action:'init',incident:guid()}));
  assert.throws(() => bridge.panel({action:'init'}));
  assert.throws(() => bridge.panel({action:'answer',incident,question:'VPN'}));
  const {id} = request();
  assert.equal(bridge.claim({id:guid()}).ticket,null);
  const {ticket} = bridge.claim({id});
  assert.equal(ticket.subject,user);
  assert.equal(ticket.binding,binding);
  assert.equal(ticket.profile,'support-it');
  assert.equal(ticket.incident,undefined);
  assert.equal(bridge.claim({}).ticket,null);
  const result = {...ticket,payload:{status:'ok'}};
  assert.throws(() => bridge.deliver({...result,subject:guid()}));
  assert.equal(bridge.deliver(result).accepted,true);
  assert.equal(bridge.deliver(result).accepted,false);
  const read = () => bridge.panel({id,incident,action:'status'});
  bridge.user=guid(); assert.throws(read);
  bridge.user=user;bridge.binding=guid;assert.throws(read);
  bridge.binding=() => binding;
  assert.equal(read().status,'ok');assert.throws(read);
  assert.equal(rows.size,0);
});

test('reclaims abandoned leases, cancels and purges expired requests', () => {
  const {bridge, rows, incident, request, advance} = fixture();
  const {id} = request();
  const {ticket} = bridge.claim({});
  advance(21);
  const again = bridge.claim({}).ticket;
  assert.notEqual(ticket.lease,again.lease);
  assert.equal(bridge.deliver({...ticket,payload:{}}).accepted,false);
  bridge.panel({id,incident,action:'cancel'});
  assert.throws(() => bridge.deliver({...again,payload:{}}));
  request();request();request();request();assert.throws(request);
  advance(61);
  assert.equal(bridge.claim({}).ticket,null);
  bridge.purge();assert.equal(rows.size,0);
});

test('advanced answers require opt-in and stop after cancellation', () => {
  const {bridge, incident, advance} = fixture();
  bridge.config.answers=true;
  const input={incident,action:'answer',question:'VPN',mode:'deep_think'};
  assert.throws(() => bridge.panel(input));
  bridge.config.advanced_answers=true;
  assert.throws(() => bridge.panel({...input,mode:'unknown'}));
  const {id}=bridge.panel(input);
  const {ticket}=bridge.claim({id});
  assert.equal(ticket.mode,'deep_think');
  advance(21);
  assert.equal(bridge.progress(ticket).active,true);
  assert.equal(bridge.progress({...ticket,subject:'forged'}).active,false);
  bridge.panel({incident,action:'cancel',id});
  assert.equal(bridge.progress(ticket).active,false);
  assert.throws(() => bridge.deliver({...ticket,payload:{}}));
});

test('workflow actions keep content out of the flow and reject unconfirmed use', () => {
  const {bridge, incident, guid} = fixture();
  const start = () => bridge.workflow('retrieve',incident,'confirmed');
  assert.throws(start);
  bridge.config.workflow_verified=true;
  assert.throws(() => bridge.workflow('retrieve',incident,'no'));
  const scheduled=start();
  assert.equal(scheduled.state,'waiting');
  assert.equal(JSON.stringify(scheduled).includes('VPN'),false);
  assert.throws(() => bridge.workflow('status',guid(),scheduled.id));
  const {ticket}=bridge.claim({});
  bridge.deliver({...ticket,payload:{status:'ready',reference:guid()}});
  assert.equal(bridge.workflow('status',incident,scheduled.id).state,'ready');
  assert.equal(bridge.workflow('cancel',incident,scheduled.id).state,'cancelled');
  assert.throws(() => bridge.workflow('status',incident,scheduled.id));
});

test('metadata-only signals expire, are not tickets and need explicit enablement', () => {
  const {bridge, rows, advance}=fixture();
  const attachment={getTableName:()=> 'sys_attachment',getValue:()=> 'incident'};
  bridge.config.knowledge_verified=true;
  assert.throws(()=>bridge.window({events:true}));
  bridge.signal(attachment);
  bridge.config.events_verified=true;
  bridge.signal(attachment);
  assert.equal(rows.size,0);
  bridge.signal({getTableName:()=> 'kb_knowledge'});
  bridge.user=bridge.config.index_user;
  const signal=bridge.window({events:true}).signal;
  assert.ok(signal.id);
  assert.deepEqual(Object.keys(signal),['id','changed']);
  assert.equal(bridge.claim({}).ticket,null);
  assert.equal(bridge.window({events:true}).signal.id,signal.id);
  advance(601);bridge.purge();
  assert.equal(bridge.window({events:true}).signal,null);
  assert.equal(rows.size,0);
});

test('derived content is bound to an approved record and the reviewed timestamp',()=>{
  const {bridge, incident, guid}=fixture();
  const base=guid(),root=guid(),child=guid();
  const fields={u_crag_source_id:incident,u_crag_approved:'1',u_crag_reviewed_by:guid(),valid_to:'2029-01-01',u_crag_source_updated:'2026-01-01 10:00:00'};
  const article={isValidField:f=>f in fields,getValue:f=>fields[f],getElement:()=>({canRead:()=>true})};
  bridge.config.publications={[base]:{verified:false,table:'incident',states:['9']}};
  assert.equal(bridge.kind(base),null);
  const rule=bridge.config.publications[base];
  rule.verified=true;
  assert.equal(bridge.reviewed(article,base,'incident'),incident);
  fields.u_crag_source_updated='2026-01-01 09:59:59';
  assert.equal(bridge.reviewed(article,base,'incident'),null);
  rule.table='task';
  assert.equal(bridge.kind(base),null);
  assert.throws(()=>bridge.reviewed(article,base,'task'));
  bridge.choices=()=>[{id:root,parent:base},{id:child,parent:root}];
  const selection={base,categories:[root]};
  assert.deepEqual([...bridge.selected(selection)],[root]);
  assert.deepEqual([...bridge.selected({...selection,descendants:true})],[root,child]);
  assert.throws(()=>bridge.selected({...selection,base:guid()}));
  assert.throws(()=>bridge.ancestors(child,base,{[child]:root,[root]:child}));
});

test('optional forms, diagnostics, private portal and licensed channels fail closed',()=>{
  const {bridge,incident,rows,advance}=fixture();
  assert.equal(bridge.diagnostics().recent,false);
  const user=bridge.user;bridge.user=bridge.config.queue_user;bridge.heartbeat();bridge.user=user;
  assert.equal(bridge.diagnostics().recent,true);
  advance(1801);bridge.purge();assert.equal(bridge.diagnostics().recent,false);
  const init=form=>bridge.panel({action:'init',form,incident});
  assert.throws(()=>init('problem'));
  bridge.config.forms={problem:'short_description',task:'short_description'};
  assert.throws(()=>init('task'));
  assert.ok(init('problem').summary.startsWith('VPN'));
  const childContext={CorporateBridge: function(){return bridge;},query:'VPN 809',vaVars:{},vaInputs:{question:'VPN 809',confirmed:true}};
  const run=name=>vm.runInNewContext(fs.readFileSync('adapters/'+name+'.js','utf8'),childContext);
  assert.equal(run('zing').length,0);
  run('virtual-agent');assert.equal(childContext.vaVars.private_panel,'');
  assert.equal(rows.size,0);
  bridge.config.portal=bridge.config.zing_verified=bridge.config.virtual_agent_verified=true;
  const result=run('zing')[0];
  assert.ok(result.url.startsWith('/x_crag_bridge_panel.do?portal=1&request='));
  assert.equal(JSON.stringify(result).includes('VPN'),false);
  run('virtual-agent');
  assert.ok(childContext.vaVars.private_panel.includes('request='));
  assert.notEqual(result.url,childContext.vaVars.private_panel);
  assert.equal(rows.size,2);
  assert.equal(bridge.claim({}).ticket.action,'retrieve');
  assert.throws(()=>bridge.selfService('zing','secret=forbidden'));
  assert.throws(()=>bridge.selfService('untrusted','VPN 809'));
});

test('workspace form adapter only opens a frame for a saved incident',()=>{
  const {incident}=fixture();const frames=[];
  const script=fs.readFileSync('adapters/workspace.js','utf8');
  function open(table,id) {
    vm.runInNewContext(script+'\nonClick(g_form)',{g_form:{getUniqueValue:()=>id,getTableName:()=>table},g_modal:{showFrame:opts=>frames.push(opts)}});
  }
  open('problem',incident);open('incident','');open('incident','?user=someone');
  assert.equal(frames.length,0);
  open('incident',incident);
  assert.equal(frames[0].url,'/x_crag_bridge_panel.do?incident='+incident);
});
