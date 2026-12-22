// Run in the application scope only if the channel preserves the live user
// and suppresses both transcript and flow logging for this question.
(function execute() {
  vaVars.private_panel = '';
  try {
    if(String(vaInputs.confirmed)==='true') {
      vaVars.private_panel = new CorporateBridge().selfService('virtual_agent', String(vaInputs.question));
    }
  } catch(denied) {
    vaVars.private_panel = '';
  }
})();
