// Zing scripted source, explicit submit only. Keep the query and evidence
// outside result URLs. Do not bind this script to autocomplete.
(function (query) {
  try {
    var url = new CorporateBridge().selfService('zing', query);
    return [{title:'Corporate RAG',url:url}];
  } catch (denied) {
    return [];
  }
})(query);
