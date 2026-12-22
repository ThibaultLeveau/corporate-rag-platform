(function(){
  'use strict';
  var el=function(id){return document.getElementById('crag-'+id);};
  var fr=document.documentElement.lang.indexOf('fr')===0, text=function(a,b){return fr?a:b;};
  var incident=new URLSearchParams(location.search).get('incident')||'';
  var epoch=0, pending=null, origin='', reference=null;
  var status=el('status'), results=el('results'), field=el('question');
  function node(parent,tag,value){
    var child=document.createElement(tag);child.textContent=value;parent.appendChild(child);return child;
  }
  async function send(data){
    data.incident=incident;data.form=new URLSearchParams(location.search).get('form')||'incident';
    var response=await fetch('/api/x_crag_bridge/bridge/panel',{method:'POST',credentials:'same-origin',cache:'no-store',
      headers:{'Content-Type':'application/json','X-UserToken':window.g_ck},
      signal:AbortSignal.timeout(23000),body:JSON.stringify(data)});
    if(!response.ok) throw new Error('unavailable');
    return (await response.json()).result;
  }
  function busy(value){
    el('search').disabled=value;el('answer').disabled=value;el('cancel').hidden=!value;
  }
  function cancel(){
    epoch++;
    if(pending) send({action:'cancel',id:pending}).catch(function(){});
    pending=null;busy(false);status.textContent=text('Annulé.','Cancelled.');
  }
  function render(data){
    var messages={partial:text('Certaines sources sont indisponibles.','Some sources are unavailable.'),
      empty:text('Aucun passage trouvé.','No passages found.'),abstained:text('Preuves insuffisantes.','Insufficient evidence.')};
    status.textContent=messages[data.status]||'';
    results.replaceChildren();
    if(data.status==='error') {
      status.textContent=data.code==='sn_identity'?text('Associez votre compte dans Corporate RAG.','Link your account in Corporate RAG.'):text('Accès ou service indisponible. Réessayez.','Access or service unavailable. Try again.');
      var account=node(results,'a',text('Ouvrir Corporate RAG','Open Corporate RAG'));
      account.href=origin+'/';account.target='_blank';account.rel='noopener noreferrer';return;
    }
    if(data.mode) node(results,'small',text('Mode exécuté · ','Executed mode · ')+(data.mode==='deep_think'?'Deep Think':'Fast'));
    if(data.answer) node(results,'p',data.answer);
    (data.results||[]).forEach(function(hit){
      if(hit.open_url!==origin+'/#citation='+hit.citation_id || !/^[0-9a-f-]{36}$/.test(hit.citation_id)) return;
      var article=node(results,'article','');
      node(article,'h2',hit.rank+'. '+hit.title);
      node(article,'small',[hit.reference||text('Interne','Internal'),'v'+hit.version,hit.section,hit.page?'p. '+hit.page:''].filter(Boolean).join(' · '));
      node(article,'p',hit.excerpt);
      var open=node(article,'a',text('Ouvrir la source','Open source'));
      open.href=hit.open_url;open.target='_blank';open.rel='noopener noreferrer';
    });
    if(reference) {
      var feedback=node(results,'p','');
      ['useful','unhelpful','stale','missing'].forEach(function(reason,i){
        var button=node(feedback,'button',text(['Utile','Inutile','Périmée','Information manquante'][i],['Useful','Not useful','Outdated','Missing information'][i]));
        button.onclick=function(){feedback.remove();run({action:'feedback',reference:reference,reason:reason});};
      });
    }
  }
  async function run(data,resume){
    var id=++epoch, until=Date.now()+60000;
    busy(true);
    status.textContent=text('Recherche en cours…','Searching…');
    if(data.action!=='feedback') results.replaceChildren();
    try {
      while(Date.now()<until && epoch===id) {
        var request=resume ? {id:resume} : await send(data);resume=null;
        if(epoch!==id) {
          if(request.id) send({action:'cancel',id:request.id}).catch(function(){});
          return;
        }
        if(!request.id) throw new Error('expired');
        pending=request.id;
        var reply;
        do {
          await new Promise(function(resolve){setTimeout(resolve,900);});
          if(epoch!==id) return;
          reply=await send({action:'status',id:pending});
          if(epoch!==id) return;
        } while(reply.status==='waiting' && Date.now()<until);
        pending=null;
        if(reply.status==='ready') {reference=reply.reference;data={action:'display',reference:reference};continue;}
        if(reply.status==='expired'||reply.status==='waiting') throw new Error('expired');
        if(data.action==='feedback' && reply.status==='ok') status.textContent=text('Merci.','Thank you.');
        else render(reply);
        return;
      }
      throw new Error('expired');
    } catch (ignored) {
      if(epoch===id) status.textContent=text('Délai dépassé ou service indisponible. Réessayez.','Timed out or unavailable. Try again.');
    } finally {if(epoch===id) busy(false);}
  }
  el('label').textContent=text('Vérifiez la question avant envoi. Retirez les données personnelles.','Review the question and remove personal information before sending.');
  el('search').textContent=text('Rechercher','Search');
  el('answer').textContent=text('Répondre avec les sources','Answer with sources');
  el('cancel').textContent=text('Annuler','Cancel');
  el('form').onsubmit=function(event){event.preventDefault();run({action:'retrieve',question:field.value});};
  el('answer').onclick=function(){if(field.reportValidity()) run({action:'answer',question:field.value,mode:el('mode').value});};
  el('cancel').onclick=cancel;
  window.addEventListener('pagehide',cancel);
  send({action:'init'}).then(function(config){
    el('mode-label').textContent=text('Mode de réponse','Answer mode');
    el('modes').hidden=!(config.answers && config.advanced);
    origin=config.origin;field.value=config.summary;field.focus();busy(false);el('answer').hidden=!config.answers;
    status.textContent='ServiceNow · '+config.version;
    var request=new URLSearchParams(location.search).get('request');
    if(request && /^[a-f0-9]{32}$/.test(request)) run({action:'retrieve'},request);
  }).catch(function(){status.textContent=text('Vérifiez les droits et la configuration.','Check access and configuration.');});
})();
