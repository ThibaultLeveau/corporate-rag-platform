(function(){
  var fr=document.documentElement.lang.indexOf('fr')===0, t=function(a,b){return fr?a:b;};
  var status=document.getElementById('diagnosis'), checks=document.getElementById('checks'), repeat=document.getElementById('repeat');
  function row(name,valid) {
    var key=document.createElement('dt'), value=document.createElement('dd');
    key.textContent=name;value.textContent=valid ? t('Oui','Yes'):t('Non ou à vérifier','No or unverified');
    checks.appendChild(key);checks.appendChild(value);
  }
  async function check() {
    repeat.disabled=true;checks.replaceChildren();status.textContent=t('Vérification…','Checking…');
    try {
      var response=await fetch('/api/x_crag_bridge/bridge/diagnose',{method:'POST',credentials:'same-origin',cache:'no-store',signal:AbortSignal.timeout(10000),body:'{}',headers:{'Content-Type':'application/json','X-UserToken':window.g_ck}});
      if(!response.ok) throw new Error('denied');
      var info=(await response.json()).result;
      status.textContent=[info.version,info.environment,info.transport].join(' · ');
      row(t('Appairage','Pairing'),info.paired);
      row(t('Test de transport reçu depuis moins de 30 minutes','Transport check received in the last 30 minutes'),info.recent);
      row(t('Validation Knowledge déclarée','Knowledge validation reported'),info.knowledge);
      row(t('Rôle lecteur','Reader role'),info.reader);
      row(t('Rôle agent','Agent role'),info.agent);
      ['workspace','portal','workflow','virtual_agent','zing','answers','advanced_answers'].forEach(function(key,i){
        row(['Workspace','Service Portal','Workflow Studio','Virtual Agent','Zing','Fast','Auto / Deep Think'][i],info.channels[key]);
      });
    } catch (error) {
      status.textContent=t('Vérifiez votre rôle, la propriété privée et l’origine de cette instance.','Check your role, private configuration and instance origin.');
    } finally {repeat.disabled=false;}
  }
  repeat.textContent=t('Vérifier','Check');repeat.onclick=check;check();
})();
