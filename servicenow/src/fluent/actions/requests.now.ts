import { Action, wfa, actionStep } from '@servicenow/sdk/automation'
import { StringColumn } from '@servicenow/sdk/core'

// The flow engine can record typed inputs and outputs. Neither questions,
// excerpts nor answers enter the flow context. The panel redeems the handle.

export const retrieveProofs = Action({
    $id: Now.ID['flow_retrieve'],
    name: 'Corporate RAG · Search',
    internalName: 'crag_retrieve',
    access: 'package_private',
    status: 'draft',
    inputs: {
        incident: StringColumn({label: 'Incident ID', mandatory: true, maxLength: 32}),
        confirmation: StringColumn({label: 'Confirmed summary', mandatory:true,maxLength:32})
    },
    outputs: {
        request_id: StringColumn({label:'Request ID',maxLength:32}),
        state: StringColumn({label:'Status',maxLength:24}),
        panel: StringColumn({label:'Private panel',maxLength:180})
    }
}, params => {
    const result = wfa.actionStep(actionStep.script, {
        $id: Now.ID['step_retrieve'], label: 'Verify the interactive reader'
    }, {
        required_run_time: 'instance',
        script: Now.include('../../scripts/workflow.js'),
        inputVariables: {
            operation: {label:'Operation',value:'retrieve'},
            incident: {label:'Incident', value:wfa.dataPill(params.inputs.incident,'string')},
            argument: {label:'Argument',value:wfa.dataPill(params.inputs.confirmation,'string')}
        },
        outputVariables: {
            request_id: StringColumn({label:'Request ID',maxLength:32}),
            state: StringColumn({label:'State',maxLength:24}),
            panel: StringColumn({label:'Panel',maxLength:180})
        }
    })
    wfa.assignActionOutputs(params.outputs, {
        request_id: wfa.dataPill(result.request_id,'string'),
        state: wfa.dataPill(result.state,'string'),
        panel: wfa.dataPill(result.panel,'string')
    })
})

export const answerProofs = Action({
    $id: Now.ID['flow_answer'],
    name: 'Corporate RAG · Answer',
    internalName: 'crag_answer',
    access: 'package_private',
    status: 'draft',
    inputs: {
        incident: StringColumn({label: 'Incident ID', mandatory: true, maxLength: 32}),
        confirmation: StringColumn({label: 'Confirmed summary', mandatory:true,maxLength:32})
    },
    outputs: {
        request_id: StringColumn({label:'Request ID',maxLength:32}),
        state: StringColumn({label:'Status',maxLength:24}),
        panel: StringColumn({label:'Private panel',maxLength:180})
    }
}, params => {
    const result = wfa.actionStep(actionStep.script, {
        $id: Now.ID['step_answer'], label: 'Verify the interactive reader'
    }, {
        required_run_time: 'instance',
        script: Now.include('../../scripts/workflow.js'),
        inputVariables: {
            operation: {label:'Operation',value:'answer'},
            incident: {label:'Incident', value:wfa.dataPill(params.inputs.incident,'string')},
            argument: {label:'Argument',value:wfa.dataPill(params.inputs.confirmation,'string')}
        },
        outputVariables: {
            request_id: StringColumn({label:'Request ID',maxLength:32}),
            state: StringColumn({label:'State',maxLength:24}),
            panel: StringColumn({label:'Panel',maxLength:180})
        }
    })
    wfa.assignActionOutputs(params.outputs, {
        request_id: wfa.dataPill(result.request_id,'string'),
        state: wfa.dataPill(result.state,'string'),
        panel: wfa.dataPill(result.panel,'string')
    })
})

export const statusProofs = Action({
    $id: Now.ID['flow_status'],
    name: 'Corporate RAG · Check',
    internalName: 'crag_status',
    access: 'package_private',
    status: 'draft',
    inputs: {
        incident: StringColumn({label: 'Incident ID', mandatory: true, maxLength: 32}),
        request_id: StringColumn({label: 'Request ID', mandatory:true,maxLength:32})
    },
    outputs: {
        request_id: StringColumn({label:'Request ID',maxLength:32}),
        state: StringColumn({label:'Status',maxLength:24}),
        panel: StringColumn({label:'Private panel',maxLength:180})
    }
}, params => {
    const result = wfa.actionStep(actionStep.script, {
        $id: Now.ID['step_status'], label: 'Verify the interactive reader'
    }, {
        required_run_time: 'instance',
        script: Now.include('../../scripts/workflow.js'),
        inputVariables: {
            operation: {label:'Operation',value:'status'},
            incident: {label:'Incident', value:wfa.dataPill(params.inputs.incident,'string')},
            argument: {label:'Argument',value:wfa.dataPill(params.inputs.request_id,'string')}
        },
        outputVariables: {
            request_id: StringColumn({label:'Request ID',maxLength:32}),
            state: StringColumn({label:'State',maxLength:24}),
            panel: StringColumn({label:'Panel',maxLength:180})
        }
    })
    wfa.assignActionOutputs(params.outputs, {
        request_id: wfa.dataPill(result.request_id,'string'),
        state: wfa.dataPill(result.state,'string'),
        panel: wfa.dataPill(result.panel,'string')
    })
})

export const cancelProofs = Action({
    $id: Now.ID['flow_cancel'],
    name: 'Corporate RAG · Cancel',
    internalName: 'crag_cancel',
    access: 'package_private',
    status: 'draft',
    inputs: {
        incident: StringColumn({label: 'Incident ID', mandatory: true, maxLength: 32}),
        request_id: StringColumn({label: 'Request ID', mandatory:true,maxLength:32})
    },
    outputs: {
        request_id: StringColumn({label:'Request ID',maxLength:32}),
        state: StringColumn({label:'Status',maxLength:24}),
        panel: StringColumn({label:'Private panel',maxLength:180})
    }
}, params => {
    const result = wfa.actionStep(actionStep.script, {
        $id: Now.ID['step_cancel'], label: 'Verify the interactive reader'
    }, {
        required_run_time: 'instance',
        script: Now.include('../../scripts/workflow.js'),
        inputVariables: {
            operation: {label:'Operation',value:'cancel'},
            incident: {label:'Incident', value:wfa.dataPill(params.inputs.incident,'string')},
            argument: {label:'Argument',value:wfa.dataPill(params.inputs.request_id,'string')}
        },
        outputVariables: {
            request_id: StringColumn({label:'Request ID',maxLength:32}),
            state: StringColumn({label:'State',maxLength:24}),
            panel: StringColumn({label:'Panel',maxLength:180})
        }
    })
    wfa.assignActionOutputs(params.outputs, {
        request_id: wfa.dataPill(result.request_id,'string'),
        state: wfa.dataPill(result.state,'string'),
        panel: wfa.dataPill(result.panel,'string')
    })
})
