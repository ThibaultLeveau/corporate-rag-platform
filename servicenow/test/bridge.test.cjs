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
    setLimit(count) {this.limit = count;}
    query() {
      this.selected = [...rows.values()].filter(row => this.filters.every(match => match(row)));
      if(this.sort) this.selected.sort((a,b) => a[this.sort].localeCompare(b[this.sort]));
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
    constructor(table) {assert.equal(table, 'incident');}
    get(id) {return id === incident;}
    canRead() {return true;}
    isValidField(field) {return field === 'short_description';}
    getElement() {return this;}
    getValue() {return 'VPN 809 test@example.org password=redacted 0123456789';}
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
