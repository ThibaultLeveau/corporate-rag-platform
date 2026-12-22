(function execute(inputs, outputs) {
  var bridge = new CorporateBridge();
  var result = bridge.workflow(String(inputs.operation),String(inputs.incident),String(inputs.argument));
  outputs.request_id = result.id;
  outputs.state = result.state;
  outputs.panel = result.panel;
})(inputs, outputs);
