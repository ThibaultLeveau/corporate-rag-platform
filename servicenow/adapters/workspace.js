// Client script for a Form Action assignment on a saved incident.
function onClick(g_form) {
  var id = g_form.getUniqueValue();
  if (g_form.getTableName() === 'incident' && /^[a-f0-9]{32}$/.test(id)) {
    g_modal.showFrame({
      title: 'Corporate RAG',
      url: '/x_crag_bridge_panel.do?incident=' + encodeURIComponent(id),
      size: 'lg',
      height: 640
    });
  }
}
