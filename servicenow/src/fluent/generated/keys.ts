import '@servicenow/sdk/global'

declare global {
    namespace Now {
        namespace Internal {
            interface Keys extends KeysRegistry {
                explicit: {
                    api: {
                        table: 'sys_ws_definition'
                        id: '61eb35276add41b6bc2059af5374ab2e'
                    }
                    bom_json: {
                        table: 'sys_module'
                        id: '77453504c1324324a12f01e07fdcb989'
                    }
                    bridge: {
                        table: 'sys_script_include'
                        id: '8e8bdf50076c4beab1486ddc952c449f'
                    }
                    cleanup: {
                        table: 'sysauto_script'
                        id: '017d06f6b65747069bb2094dd65981f7'
                    }
                    configuration: {
                        table: 'sys_properties'
                        id: '62157d1241ec4363b52b62d641222c36'
                    }
                    deny_create: {
                        table: 'sys_security_acl'
                        id: '4e0a970750414a4eaedd49ae8587148c'
                    }
                    deny_delete: {
                        table: 'sys_security_acl'
                        id: '6b096d8162154339bde0ccd52dd1aca2'
                    }
                    deny_read: {
                        table: 'sys_security_acl'
                        id: '3acfe4828d0f485baa04455a6b6a8f53'
                    }
                    deny_write: {
                        table: 'sys_security_acl'
                        id: '83fed29a7bb248c7914888cd2046326b'
                    }
                    diag_page_acl: {
                        table: 'sys_security_acl'
                        id: '8219e1e146504996af8137689ade8c80'
                    }
                    flow_answer: {
                        table: 'sys_hub_action_type_definition'
                        id: 'e9e3ea73333f42bdb1087bf7a6d6768b'
                    }
                    flow_cancel: {
                        table: 'sys_hub_action_type_definition'
                        id: 'f883a89f82ca4e5b8d9db3ce63e0211f'
                    }
                    flow_retrieve: {
                        table: 'sys_hub_action_type_definition'
                        id: 'f432a8102fb446a78296253b543fb496'
                    }
                    flow_status: {
                        table: 'sys_hub_action_type_definition'
                        id: 'd8bb9128c33c438683fc4cbf24b75a1c'
                    }
                    incident: {
                        table: 'sys_ui_action'
                        id: '6f8ff4038723457ca54dca1be4b72c00'
                    }
                    optional_change_request: {
                        table: 'sys_ui_action'
                        id: '341124c190d44d0b92b16f133aa62baa'
                    }
                    optional_problem: {
                        table: 'sys_ui_action'
                        id: '0c7c9fb82fc64b9aa2709872b78b6905'
                    }
                    optional_sc_request: {
                        table: 'sys_ui_action'
                        id: 'a9ba2224e03348b1b2331160f6e66994'
                    }
                    optional_sc_task: {
                        table: 'sys_ui_action'
                        id: 'cbe96ffaedfd4e4d970ac06d76bb5603'
                    }
                    optional_sn_customerservice_case: {
                        table: 'sys_ui_action'
                        id: '849ff43eaf1d45efb88323732b83c9f5'
                    }
                    package_json: {
                        table: 'sys_module'
                        id: '4efe36efc87447d582e88fe94a44d371'
                    }
                    page_acl: {
                        table: 'sys_security_acl'
                        id: '7d272069b89243218eea98dd873661a8'
                    }
                    portal: {
                        table: 'sp_widget'
                        id: '13e1345dad4c4eb5a4cc1357ca8e160f'
                    }
                    rest_diagnose: {
                        table: 'sys_security_acl'
                        id: '7f45e71b0a4c498ab8c820e9e31ce043'
                    }
                    rest_interactive: {
                        table: 'sys_security_acl'
                        id: '3fd9bf02b87944e499178ae1c55dfb42'
                    }
                    rest_member: {
                        table: 'sys_security_acl'
                        id: '9fe8a1262fb44cadbd9ba38d69558644'
                    }
                    rest_sync: {
                        table: 'sys_security_acl'
                        id: 'e8e34ec2b243415b9faa9f41be345fc0'
                    }
                    rest_worker: {
                        table: 'sys_security_acl'
                        id: '92012d5b6166463fab1e1e96bb726a95'
                    }
                    route_check: {
                        table: 'sys_ws_operation'
                        id: '1afdaea15b1040aca1da13369d86ac12'
                    }
                    route_claim: {
                        table: 'sys_ws_operation'
                        id: 'a6deed392ed248178f07918ddd8c3f45'
                    }
                    route_deliver: {
                        table: 'sys_ws_operation'
                        id: '1d53e908d35643acb000d2bb63956ef4'
                    }
                    route_diagnose: {
                        table: 'sys_ws_operation'
                        id: '2266ac8a7d2348c885cff733f950f3a1'
                    }
                    route_inventory: {
                        table: 'sys_ws_operation'
                        id: '9b342f06f040465081dd0444cede6414'
                    }
                    route_me: {
                        table: 'sys_ws_operation'
                        id: '87c54dcef4d54308a5284428bce6764a'
                    }
                    route_panel: {
                        table: 'sys_ws_operation'
                        id: '9edb75dc4e314317805cef154e0c4129'
                    }
                    route_ping: {
                        table: 'sys_ws_operation'
                        id: 'b7113e370a594a19982f84d5ef5a103f'
                    }
                    route_probe: {
                        table: 'sys_ws_operation'
                        id: '10627de224534e97838a5f668f3c394b'
                    }
                    route_progress: {
                        table: 'sys_ws_operation'
                        id: 'bbc2978e75104b8eb8ea3cfe86f0c4b8'
                    }
                    route_verify: {
                        table: 'sys_ws_operation'
                        id: 'a83c8e4ece8942ca9e81c47a38fbb419'
                    }
                    route_window: {
                        table: 'sys_ws_operation'
                        id: '0cdd81ae739e42c7818d22efb2f20eff'
                    }
                    signal_kb_category: {
                        table: 'sys_script'
                        id: '9cb35c90bbd145629d07bd28183c1129'
                    }
                    signal_kb_knowledge: {
                        table: 'sys_script'
                        id: '23b9cccb6a844689804b727d154f3995'
                    }
                    signal_kb_knowledge_base: {
                        table: 'sys_script'
                        id: '5d13b68b5aa74bf78015d487d647e112'
                    }
                    signal_sys_attachment: {
                        table: 'sys_script'
                        id: 'c676740668944041950b4bc16b68b5ef'
                    }
                    step_answer: {
                        table: 'sys_hub_step_instance'
                        id: '6456d3d9790645d0b126962d6ecc03a9'
                    }
                    step_cancel: {
                        table: 'sys_hub_step_instance'
                        id: 'e5128302c44048c194862d9cb5d04de0'
                    }
                    step_retrieve: {
                        table: 'sys_hub_step_instance'
                        id: '3e598a9a179248d5ba104290cff2db3a'
                    }
                    step_status: {
                        table: 'sys_hub_step_instance'
                        id: 'fb3ee89a78f44b029a2c0b39d298fa16'
                    }
                }
                composite: [
                    {
                        table: 'sys_variable_value'
                        id: '00072e44472742a3bab85eb4e793399d'
                        key: {
                            document_key: 'e5128302c44048c194862d9cb5d04de0'
                            variable: '682ca37c61fd45b799e63e6c7b6bc7c1'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '01eb321ee05b4ef284306d0d12d21335'
                        key: {
                            id: 'fb3ee89a78f44b029a2c0b39d298fa16'
                            table: 'var__m_sys_hub_step_ext_input_fb3ee89a78f44b029a2c0b39d298fa16'
                            field: 'argument'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '03688e7d96374b1e87e7e3fcb5549203'
                        key: {
                            model: 'd8bb9128c33c438683fc4cbf24b75a1c'
                            element: 'panel'
                        }
                    },
                    {
                        table: 'sys_security_acl_role'
                        id: '04d03ddae4c1455e8439848b96705617'
                        key: {
                            sys_security_acl: '7d272069b89243218eea98dd873661a8'
                            sys_user_role: {
                                id: '3f6a91533a6540c68e5e65787096abbd'
                                key: {
                                    name: 'x_crag_bridge.portal'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_hub_action_input'
                        id: '05881133fc8f4605afb5f7d8b1660f67'
                        key: {
                            model: 'f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: 'incident'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '05b393da445e47369daa6a603d10858c'
                        key: {
                            id: 'e5128302c44048c194862d9cb5d04de0'
                            table: 'var__m_sys_hub_step_ext_input_e5128302c44048c194862d9cb5d04de0'
                            field: 'incident'
                        }
                    },
                    {
                        table: 'sys_security_acl_role'
                        id: '08168f7354064f5a938c4ca53e40e159'
                        key: {
                            sys_security_acl: '7d272069b89243218eea98dd873661a8'
                            sys_user_role: {
                                id: '5827daadb75249f5bce0a4baa1405ecf'
                                key: {
                                    name: 'x_crag_bridge.agent'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_ui_action_role'
                        id: '0877e2fe0895412d80dcb9282fbf9ee0'
                        key: {
                            sys_ui_action: '849ff43eaf1d45efb88323732b83c9f5'
                            sys_user_role: {
                                id: '5827daadb75249f5bce0a4baa1405ecf'
                                key: {
                                    name: 'x_crag_bridge.agent'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '0bbcac96312f4fe1a54f396d7e37ca70'
                        key: {
                            id: 'f883a89f82ca4e5b8d9db3ce63e0211f'
                            table: 'var__m_sys_hub_action_output_f883a89f82ca4e5b8d9db3ce63e0211f'
                            field: 'request_id'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '0e952d9d8dc644c99eff9d52c5721db8'
                        key: {
                            id: 'fb3ee89a78f44b029a2c0b39d298fa16'
                            table: 'var__m_sys_hub_step_ext_input_fb3ee89a78f44b029a2c0b39d298fa16'
                            field: 'incident'
                        }
                    },
                    {
                        table: 'sys_dictionary'
                        id: '10d21b417f97491381fe41e1d4f8e171'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'subject'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '11c5bb3c8efb4695ab4a5deac44e90ae'
                        key: {
                            id: 'f883a89f82ca4e5b8d9db3ce63e0211f'
                            table: 'var__m_sys_hub_action_output_f883a89f82ca4e5b8d9db3ce63e0211f'
                            field: 'state'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '13b8452c95a1409b949f1fdd6c840a2d'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'binding'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '16ace0f5880b48eda4bef39952ade794'
                        key: {
                            name: 'var__m_sys_hub_action_output_f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: '__dont_treat_as_error__'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: '18c5aedf56fd46e3a0e933d9b2fbf589'
                        key: {
                            model: 'fb3ee89a78f44b029a2c0b39d298fa16'
                            element: 'incident'
                        }
                    },
                    {
                        table: 'sys_variable_value'
                        id: '190c67db301640f6905639a470e0078d'
                        key: {
                            document_key: 'fb3ee89a78f44b029a2c0b39d298fa16'
                            variable: '71aa7f6647032200b4fad7527c9a719b'
                        }
                    },
                    {
                        table: 'sys_variable_value'
                        id: '1bbfd3654f414b558d2114f6b79eec89'
                        key: {
                            document_key: '3e598a9a179248d5ba104290cff2db3a'
                            variable: '74315b04b3201300176b051a16a8dc2b'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '1bf5f447d6a746b3964a9f7ca13c1950'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'stage'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '1c9c287cf92943838544d972f358385a'
                        key: {
                            model: 'f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: 'panel'
                        }
                    },
                    {
                        table: 'sys_index'
                        id: '1de928cf61c84ca4b32ceb2410332a70'
                        key: {
                            logical_table_name: 'x_crag_bridge_request'
                            col_name_string: 'deadline'
                        }
                    },
                    {
                        table: 'sys_dictionary'
                        id: '20422edf246b4aa6aa7b6ab7f81a7ef1'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'stage'
                        }
                    },
                    {
                        table: 'sys_db_object'
                        id: '21576afa62b54383ab7ce3468eddbf1c'
                        key: {
                            name: 'x_crag_bridge_request'
                        }
                    },
                    {
                        table: 'sys_variable_value'
                        id: '22aef6b9d9684d458bc3ed8e2718a6db'
                        key: {
                            document_key: '3e598a9a179248d5ba104290cff2db3a'
                            variable: 'a5d8c11d7e9e46c7bb5e3ab96c8f5592'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '24113e337ab34fb9ae5f0b19d6630ced'
                        key: {
                            id: 'e9e3ea73333f42bdb1087bf7a6d6768b'
                            table: 'var__m_sys_hub_action_output_e9e3ea73333f42bdb1087bf7a6d6768b'
                            field: 'state'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: '242810f2891248eca7f6ddd8469501f4'
                        key: {
                            model: 'fb3ee89a78f44b029a2c0b39d298fa16'
                            element: 'panel'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '243d8f49ee5e4fe3824c3e9d844e89aa'
                        key: {
                            model: 'e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: 'request_id'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '25efd067f2324aea8930c0f0634ed885'
                        key: {
                            name: 'var__m_sys_hub_action_output_e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: '__action_status__'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: '2d5dce23f6b7476d8b773c78f5d8e21a'
                        key: {
                            model: '6456d3d9790645d0b126962d6ecc03a9'
                            element: 'panel'
                        }
                    },
                    {
                        table: 'sys_variable_value'
                        id: '2f5935bdf7d644a4ba08f5873ab4ea55'
                        key: {
                            document_key: 'e5128302c44048c194862d9cb5d04de0'
                            variable: '74315b04b3201300176b051a16a8dc2b'
                        }
                    },
                    {
                        table: 'sys_dictionary'
                        id: '30273fe93db64a2e8fdb078d04c19ea2'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'lease'
                        }
                    },
                    {
                        table: 'sys_variable_value'
                        id: '334ffedaac234250becf2327e0aecf93'
                        key: {
                            document_key: '3e598a9a179248d5ba104290cff2db3a'
                            variable: '71aa7f6647032200b4fad7527c9a719b'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '348161bafa9c4664aad2a815aa51c4d3'
                        key: {
                            model: 'e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: '__dont_treat_as_error__'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '3627ce2ca67040f183f4c8ac342c9ee7'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'lease'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '369d3c6d7dea448bbe2661298d856606'
                        key: {
                            name: 'var__m_sys_hub_action_output_f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: 'state'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_user_role'
                        id: '36aab694dc934e59b092cc7934955954'
                        key: {
                            name: 'x_crag_bridge.queue'
                        }
                    },
                    {
                        table: 'sys_ui_action_role'
                        id: '3ab04d855e8046bba2b582616e4a51d5'
                        key: {
                            sys_ui_action: 'cbe96ffaedfd4e4d970ac06d76bb5603'
                            sys_user_role: {
                                id: '5827daadb75249f5bce0a4baa1405ecf'
                                key: {
                                    name: 'x_crag_bridge.agent'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '3b803747b5d84f3593c4c251c40b889f'
                        key: {
                            id: '3e598a9a179248d5ba104290cff2db3a'
                            table: 'var__m_sys_hub_step_ext_input_3e598a9a179248d5ba104290cff2db3a'
                            field: 'argument'
                        }
                    },
                    {
                        table: 'sys_security_acl_role'
                        id: '3d0ab71db738497089405799d99b59ad'
                        key: {
                            sys_security_acl: '3fd9bf02b87944e499178ae1c55dfb42'
                            sys_user_role: {
                                id: '5827daadb75249f5bce0a4baa1405ecf'
                                key: {
                                    name: 'x_crag_bridge.agent'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '3d6f236a6e6e436894ad398837390453'
                        key: {
                            id: 'f432a8102fb446a78296253b543fb496'
                            table: 'var__m_sys_hub_action_output_f432a8102fb446a78296253b543fb496'
                            field: 'request_id'
                        }
                    },
                    {
                        table: 'sys_user_role'
                        id: '3f6a91533a6540c68e5e65787096abbd'
                        key: {
                            name: 'x_crag_bridge.portal'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '42238197e4bc437a92f3845171fe3efa'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'installation'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: '424c5e115e4f4384b23026888fb77ffe'
                        key: {
                            model: 'fb3ee89a78f44b029a2c0b39d298fa16'
                            element: 'state'
                        }
                    },
                    {
                        table: 'sys_user_role'
                        id: '425178c71ee5464c89b03b0867cc14be'
                        key: {
                            name: 'x_crag_bridge.index'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '4263358dd79e4715a1380a17d11d216c'
                        key: {
                            model: 'f432a8102fb446a78296253b543fb496'
                            element: 'panel'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: '455204db9a11427f9a53e1842acdcb8d'
                        key: {
                            model: 'fb3ee89a78f44b029a2c0b39d298fa16'
                            element: 'request_id'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: '470ff6361eef472c8006a96d85e4611f'
                        key: {
                            model: '6456d3d9790645d0b126962d6ecc03a9'
                            element: 'operation'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '47b8c135a22d421ba0508b7b551171ac'
                        key: {
                            model: 'f432a8102fb446a78296253b543fb496'
                            element: 'request_id'
                        }
                    },
                    {
                        table: 'sys_hub_action_input'
                        id: '489410bfdfdb4431807df873300b7aef'
                        key: {
                            model: 'd8bb9128c33c438683fc4cbf24b75a1c'
                            element: 'request_id'
                        }
                    },
                    {
                        table: 'sys_hub_action_input'
                        id: '4963f8da2e504521b9feabed12d61845'
                        key: {
                            model: 'd8bb9128c33c438683fc4cbf24b75a1c'
                            element: 'incident'
                        }
                    },
                    {
                        table: 'sys_hub_action_input'
                        id: '4ad333bdeab3416ab1613bc667a96385'
                        key: {
                            model: 'f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: 'request_id'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: '4c9c8212b26e45d886d02f0c3ce03299'
                        key: {
                            model: '6456d3d9790645d0b126962d6ecc03a9'
                            element: 'argument'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: '4f2af45d6926478aadf92d81fe14cd17'
                        key: {
                            model: '6456d3d9790645d0b126962d6ecc03a9'
                            element: 'state'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: '4fa53297ff3a46fb9abbc91df8b75251'
                        key: {
                            model: '3e598a9a179248d5ba104290cff2db3a'
                            element: 'request_id'
                        }
                    },
                    {
                        table: 'sys_ui_page'
                        id: '5043664eb87240ca9caa4f21d33bd158'
                        key: {
                            endpoint: 'x_crag_bridge_panel.do'
                        }
                    },
                    {
                        table: 'sys_security_acl_role'
                        id: '50471c47515a448a9f59daf36b574434'
                        key: {
                            sys_security_acl: '7f45e71b0a4c498ab8c820e9e31ce043'
                            sys_user_role: {
                                id: 'e787ee00a84342a7889bde9833d87df1'
                                key: {
                                    name: 'x_crag_bridge.diagnostics'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_user_role'
                        id: '5194879533894ffc92cdfdd355d103ad'
                        key: {
                            name: 'x_crag_bridge.reader'
                        }
                    },
                    {
                        table: 'sys_security_acl_role'
                        id: '5276fcdbc18641ab92681c2d367fc44f'
                        key: {
                            sys_security_acl: '92012d5b6166463fab1e1e96bb726a95'
                            sys_user_role: {
                                id: '36aab694dc934e59b092cc7934955954'
                                key: {
                                    name: 'x_crag_bridge.queue'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '52d6d5a5aeeb4421a6cafce897bd82e4'
                        key: {
                            name: 'var__m_sys_hub_action_input_e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: 'incident'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_ui_action_role'
                        id: '538ff73247c240f39a554eae376df33d'
                        key: {
                            sys_ui_action: '0c7c9fb82fc64b9aa2709872b78b6905'
                            sys_user_role: {
                                id: '5827daadb75249f5bce0a4baa1405ecf'
                                key: {
                                    name: 'x_crag_bridge.agent'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_ui_action_role'
                        id: '54d51698d9364a2c94df6e78fad84072'
                        key: {
                            sys_ui_action: '6f8ff4038723457ca54dca1be4b72c00'
                            sys_user_role: {
                                id: '5827daadb75249f5bce0a4baa1405ecf'
                                key: {
                                    name: 'x_crag_bridge.agent'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '55232c6fa37e401d9d36462910486179'
                        key: {
                            id: 'd8bb9128c33c438683fc4cbf24b75a1c'
                            table: 'var__m_sys_hub_action_output_d8bb9128c33c438683fc4cbf24b75a1c'
                            field: 'state'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '56bfa21063cc4af3b4bc8fef045f62df'
                        key: {
                            model: 'f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: '__action_status__'
                        }
                    },
                    {
                        table: 'sys_variable_value'
                        id: '57b5562fe9c9410cb43c30af5523f810'
                        key: {
                            document_key: 'fb3ee89a78f44b029a2c0b39d298fa16'
                            variable: '74315b04b3201300176b051a16a8dc2b'
                        }
                    },
                    {
                        table: 'sys_user_role'
                        id: '5827daadb75249f5bce0a4baa1405ecf'
                        key: {
                            name: 'x_crag_bridge.agent'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '5a4383868bf74134b97ada2e45bb8c2b'
                        key: {
                            name: 'var__m_sys_hub_action_output_f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: 'panel'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '5a4e7fe9a1584984b6fa0dd182718cb2'
                        key: {
                            name: 'var__m_sys_hub_action_output_f432a8102fb446a78296253b543fb496'
                            element: 'request_id'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '5a5db1c5d36c420fb457383be9faa025'
                        key: {
                            id: '6456d3d9790645d0b126962d6ecc03a9'
                            table: 'var__m_sys_hub_step_ext_input_6456d3d9790645d0b126962d6ecc03a9'
                            field: 'argument'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '5d331879685940578f3c3a314bcce4c8'
                        key: {
                            name: 'var__m_sys_hub_action_output_d8bb9128c33c438683fc4cbf24b75a1c'
                            element: 'panel'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_variable_value'
                        id: '615f85b567134dd9a15b1e58ff7af988'
                        key: {
                            document_key: '6456d3d9790645d0b126962d6ecc03a9'
                            variable: '470ff6361eef472c8006a96d85e4611f'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '668cced692f6463a97bff61efae13212'
                        key: {
                            name: 'var__m_sys_hub_action_output_e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: 'panel'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: '682ca37c61fd45b799e63e6c7b6bc7c1'
                        key: {
                            model: 'e5128302c44048c194862d9cb5d04de0'
                            element: 'operation'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '690c72959aea4d4fb6a805c47fbb8766'
                        key: {
                            model: 'd8bb9128c33c438683fc4cbf24b75a1c'
                            element: 'request_id'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '692d073cdabc4073832e2b9dbe37d26b'
                        key: {
                            model: 'e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: 'state'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: '6e44a53699cf46d6a632b74493ee0408'
                        key: {
                            model: '3e598a9a179248d5ba104290cff2db3a'
                            element: 'panel'
                        }
                    },
                    {
                        table: 'ua_table_licensing_config'
                        id: '7066de69ec9c4992b1c15e3c4eb73697'
                        key: {
                            name: 'x_crag_bridge_request'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '7077ac050b324ad08500dfb93a81858e'
                        key: {
                            id: '3e598a9a179248d5ba104290cff2db3a'
                            table: 'var__m_sys_hub_step_ext_input_3e598a9a179248d5ba104290cff2db3a'
                            field: 'incident'
                        }
                    },
                    {
                        table: 'sys_variable_value'
                        id: '7337c7915d5a4268a3e21463577e3859'
                        key: {
                            document_key: 'e5128302c44048c194862d9cb5d04de0'
                            variable: '71aa7f6647032200b4fad7527c9a719b'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: '74b17fbe52cf4035bc684aa448885d62'
                        key: {
                            model: 'e5128302c44048c194862d9cb5d04de0'
                            element: 'incident'
                        }
                    },
                    {
                        table: 'sys_hub_action_input'
                        id: '7612fc5cc1e8442cb304fb23ee8f1752'
                        key: {
                            model: 'e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: 'confirmation'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '764b4d3b1a264762811cf5b151c15b35'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'source_id'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_security_acl_role'
                        id: '779d083cca9644bfb8d2f00d9150c041'
                        key: {
                            sys_security_acl: '9fe8a1262fb44cadbd9ba38d69558644'
                            sys_user_role: {
                                id: '5194879533894ffc92cdfdd355d103ad'
                                key: {
                                    name: 'x_crag_bridge.reader'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '791f686646bd4113bcea7b7904d207bd'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'deadline'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '7d6c7429f8344c63864aae1f538aad0e'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'available'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '823eaf31ca324ab1bfa4358ae4e918bc'
                        key: {
                            name: 'var__m_sys_hub_action_output_f432a8102fb446a78296253b543fb496'
                            element: '__action_status__'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: '84043a8a37fb4e44b0f624cdd8122c78'
                        key: {
                            model: 'e5128302c44048c194862d9cb5d04de0'
                            element: 'panel'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '87076eb78648469299f31181ebbe4a8e'
                        key: {
                            model: 'f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: '__dont_treat_as_error__'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '8bdb6b91e2f244a1b6833c5d7db10715'
                        key: {
                            name: 'var__m_sys_hub_action_output_d8bb9128c33c438683fc4cbf24b75a1c'
                            element: '__action_status__'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '8c1fb11497c546b6b79ed17b96720689'
                        key: {
                            model: 'f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: 'state'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '8c30586907974b468052347bb9c839aa'
                        key: {
                            name: 'var__m_sys_hub_action_input_d8bb9128c33c438683fc4cbf24b75a1c'
                            element: 'incident'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_action_input'
                        id: '8c55033871f54db6a84045c858c86689'
                        key: {
                            model: 'e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: 'incident'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '8ccaef1cb1d949d0bc434f6099d2ef20'
                        key: {
                            name: 'var__m_sys_hub_action_output_e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: '__dont_treat_as_error__'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_action_input'
                        id: '8fecf4b43fe44948aa220c926c98186d'
                        key: {
                            model: 'f432a8102fb446a78296253b543fb496'
                            element: 'confirmation'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: '9173fae3c0cf4d6fa2b35ce21e95c345'
                        key: {
                            id: 'e5128302c44048c194862d9cb5d04de0'
                            table: 'var__m_sys_hub_step_ext_input_e5128302c44048c194862d9cb5d04de0'
                            field: 'argument'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: '936469c1edf24d9ba238fba57bd704b4'
                        key: {
                            model: 'fb3ee89a78f44b029a2c0b39d298fa16'
                            element: 'operation'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '95a1243127d34e18b6d20aa8b4edc5a8'
                        key: {
                            model: 'f432a8102fb446a78296253b543fb496'
                            element: '__action_status__'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '97b1f94aedbe458cbe2290adf38994b3'
                        key: {
                            name: 'var__m_sys_hub_action_output_e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: 'state'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '99eb4d586e04412e952310e8824afa0e'
                        key: {
                            name: 'var__m_sys_hub_action_input_f432a8102fb446a78296253b543fb496'
                            element: 'incident'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_variable_value'
                        id: '9a58c934d0164d589a2c32fd836ed88c'
                        key: {
                            document_key: 'fb3ee89a78f44b029a2c0b39d298fa16'
                            variable: '936469c1edf24d9ba238fba57bd704b4'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '9c8fcd108251431c9466f4f201b0758b'
                        key: {
                            name: 'var__m_sys_hub_action_output_f432a8102fb446a78296253b543fb496'
                            element: '__dont_treat_as_error__'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_security_acl_role'
                        id: '9db7682140854b1fb89424fbd5840ad0'
                        key: {
                            sys_security_acl: '8219e1e146504996af8137689ade8c80'
                            sys_user_role: {
                                id: 'e787ee00a84342a7889bde9833d87df1'
                                key: {
                                    name: 'x_crag_bridge.diagnostics'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: '9f2f3df04de24b9c9e58db9351e86a16'
                        key: {
                            name: 'var__m_sys_hub_action_input_f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: 'request_id'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: '9f37975496934fe7b70bd9f6d3dd7270'
                        key: {
                            model: 'e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: '__action_status__'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'a039c1e2d585478387384f9cf072b3e4'
                        key: {
                            name: 'var__m_sys_hub_action_output_f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: '__action_status__'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_ui_action_role'
                        id: 'a3e72548befb424e9b8e5a5850a287f6'
                        key: {
                            sys_ui_action: '341124c190d44d0b92b16f133aa62baa'
                            sys_user_role: {
                                id: '5827daadb75249f5bce0a4baa1405ecf'
                                key: {
                                    name: 'x_crag_bridge.agent'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: 'a4c9fed611f54bbe8ef85db942baf507'
                        key: {
                            id: '6456d3d9790645d0b126962d6ecc03a9'
                            table: 'var__m_sys_hub_step_ext_input_6456d3d9790645d0b126962d6ecc03a9'
                            field: 'incident'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: 'a5d8c11d7e9e46c7bb5e3ab96c8f5592'
                        key: {
                            model: '3e598a9a179248d5ba104290cff2db3a'
                            element: 'operation'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: 'a7fc7148251e44a099f0e3619eddf399'
                        key: {
                            id: 'f432a8102fb446a78296253b543fb496'
                            table: 'var__m_sys_hub_action_output_f432a8102fb446a78296253b543fb496'
                            field: 'panel'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: 'a9341fcd69e740b389914f326c1bd4ca'
                        key: {
                            model: '6456d3d9790645d0b126962d6ecc03a9'
                            element: 'request_id'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'a9a3069a343f4ba1bdc46f7332067b19'
                        key: {
                            name: 'var__m_sys_hub_action_output_d8bb9128c33c438683fc4cbf24b75a1c'
                            element: '__dont_treat_as_error__'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_action_input'
                        id: 'a9d477f8b37e452f86cce5522b541cda'
                        key: {
                            model: 'f432a8102fb446a78296253b543fb496'
                            element: 'incident'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'ab52af76eee94fae9c4fe9fc3700f6f4'
                        key: {
                            name: 'var__m_sys_hub_action_output_f432a8102fb446a78296253b543fb496'
                            element: 'panel'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'ac171375d6be4909a146795e27baf735'
                        key: {
                            name: 'var__m_sys_hub_action_output_d8bb9128c33c438683fc4cbf24b75a1c'
                            element: 'request_id'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_security_acl_role'
                        id: 'ad24fca9f5d1449b8856494b5fe6903d'
                        key: {
                            sys_security_acl: 'e8e34ec2b243415b9faa9f41be345fc0'
                            sys_user_role: {
                                id: '425178c71ee5464c89b03b0867cc14be'
                                key: {
                                    name: 'x_crag_bridge.index'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_dictionary'
                        id: 'ae1978b3d63a4cd48b5b9fd468eada31'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'payload'
                        }
                    },
                    {
                        table: 'sys_user_role'
                        id: 'b0cbaf389d364219ad603ee8726a91fb'
                        key: {
                            name: 'x_crag_bridge.workflow'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: 'b19cb1bdfc8a4d628abb61d2064d21db'
                        key: {
                            id: 'd8bb9128c33c438683fc4cbf24b75a1c'
                            table: 'var__m_sys_hub_action_output_d8bb9128c33c438683fc4cbf24b75a1c'
                            field: 'panel'
                        }
                    },
                    {
                        table: 'sys_dictionary'
                        id: 'b21b18fbaa394b3eb19454766da831ed'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'NULL'
                        }
                    },
                    {
                        table: 'sys_ui_action_role'
                        id: 'b21d7bcb2a15428f9ab2e0386121a83f'
                        key: {
                            sys_ui_action: 'a9ba2224e03348b1b2331160f6e66994'
                            sys_user_role: {
                                id: '5827daadb75249f5bce0a4baa1405ecf'
                                key: {
                                    name: 'x_crag_bridge.agent'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_dictionary'
                        id: 'b2ad6dd3ede3444a81834aa90ab6388c'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'source_id'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'b67dc42bb2e346d1b3d26c2b3370d5b0'
                        key: {
                            name: 'var__m_sys_hub_action_input_d8bb9128c33c438683fc4cbf24b75a1c'
                            element: 'request_id'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'b68f875ebe96476899f55a38d3ac914e'
                        key: {
                            name: 'var__m_sys_hub_action_output_e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: 'request_id'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'b6f1c308d3094e2f8c6d9defa138b2a4'
                        key: {
                            name: 'var__m_sys_hub_action_output_d8bb9128c33c438683fc4cbf24b75a1c'
                            element: 'state'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: 'ba5d776869094a0aa520d20c7c83be74'
                        key: {
                            model: 'f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: 'request_id'
                        }
                    },
                    {
                        table: 'sys_dictionary'
                        id: 'ba8b7dd787db4444a7a71a0f345a5ffc'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'deadline'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: 'bcef69abd48e4b66a34fff37e7e48653'
                        key: {
                            id: 'e9e3ea73333f42bdb1087bf7a6d6768b'
                            table: 'var__m_sys_hub_action_output_e9e3ea73333f42bdb1087bf7a6d6768b'
                            field: 'request_id'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'be3b8c85b1a34646a41f2ecf1f0d4c3e'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'NULL'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: 'c483bfd207ab4ef29cf1fe98f1ea03d2'
                        key: {
                            id: 'e9e3ea73333f42bdb1087bf7a6d6768b'
                            table: 'var__m_sys_hub_action_output_e9e3ea73333f42bdb1087bf7a6d6768b'
                            field: 'panel'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: 'c4e72b99b722418287a21c15e35c1d85'
                        key: {
                            model: 'd8bb9128c33c438683fc4cbf24b75a1c'
                            element: 'state'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: 'c629860008814f95b68f925c73639705'
                        key: {
                            model: '3e598a9a179248d5ba104290cff2db3a'
                            element: 'argument'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'c63173b43dbc48239fccbadb1ad91f30'
                        key: {
                            name: 'var__m_sys_hub_action_input_f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: 'incident'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'ca48b5ac817e474ebd839164691ee58f'
                        key: {
                            name: 'var__m_sys_hub_action_input_e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: 'confirmation'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: 'cde851668af14f7f85c03c371b0032d7'
                        key: {
                            model: 'fb3ee89a78f44b029a2c0b39d298fa16'
                            element: 'argument'
                        }
                    },
                    {
                        table: 'sys_variable_value'
                        id: 'cf8714e4ffe240e1abfb1e4b07a49802'
                        key: {
                            document_key: '6456d3d9790645d0b126962d6ecc03a9'
                            variable: '74315b04b3201300176b051a16a8dc2b'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: 'd0a118c2452f4b5b956ea86e9196397b'
                        key: {
                            model: '3e598a9a179248d5ba104290cff2db3a'
                            element: 'incident'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: 'd718d5cdfb4d4eaca9a63f576a581a06'
                        key: {
                            id: 'f432a8102fb446a78296253b543fb496'
                            table: 'var__m_sys_hub_action_output_f432a8102fb446a78296253b543fb496'
                            field: 'state'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: 'd99c39671f6346a98bcee441683e81ac'
                        key: {
                            model: 'e5128302c44048c194862d9cb5d04de0'
                            element: 'state'
                        }
                    },
                    {
                        table: 'sys_dictionary'
                        id: 'dc2275a9bfb14ab586372e0c094c5f74'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'available'
                        }
                    },
                    {
                        table: 'sys_variable_value'
                        id: 'dc3e4028e8d64d1c91fcb2c97a93ef38'
                        key: {
                            document_key: '6456d3d9790645d0b126962d6ecc03a9'
                            variable: '71aa7f6647032200b4fad7527c9a719b'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: 'dca4346408c2495c931a632e23fcfbf4'
                        key: {
                            model: 'e5128302c44048c194862d9cb5d04de0'
                            element: 'argument'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'dcb8601f72be47ff82575b284b20922d'
                        key: {
                            name: 'var__m_sys_hub_action_output_f432a8102fb446a78296253b543fb496'
                            element: 'state'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'dcf79d93f843454a9ddfce12812dcb64'
                        key: {
                            name: 'var__m_sys_hub_action_input_f432a8102fb446a78296253b543fb496'
                            element: 'confirmation'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: 'ddd122b00e6844f1a005f5c78400ded7'
                        key: {
                            model: 'f432a8102fb446a78296253b543fb496'
                            element: 'state'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_input'
                        id: 'def5fe0aed9a45eb897b65c499ad0039'
                        key: {
                            model: '6456d3d9790645d0b126962d6ecc03a9'
                            element: 'incident'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: 'df71faf26b1f492f8202ed61d7b5d9d8'
                        key: {
                            model: 'd8bb9128c33c438683fc4cbf24b75a1c'
                            element: '__action_status__'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: 'e1002bc4798e46e2a9150046b0510d5b'
                        key: {
                            model: 'e5128302c44048c194862d9cb5d04de0'
                            element: 'request_id'
                        }
                    },
                    {
                        table: 'sys_hub_step_ext_output'
                        id: 'e1b65fc41d5b46e9b82f317748748b60'
                        key: {
                            model: '3e598a9a179248d5ba104290cff2db3a'
                            element: 'state'
                        }
                    },
                    {
                        table: 'sys_dictionary'
                        id: 'e361ef77613845b3b25b60906a3c5aa8'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'installation'
                        }
                    },
                    {
                        table: 'sys_ui_page'
                        id: 'e4ea65aa4e16486694158aa015fc4120'
                        key: {
                            endpoint: 'x_crag_bridge_diagnostics.do'
                        }
                    },
                    {
                        table: 'sys_user_role'
                        id: 'e787ee00a84342a7889bde9833d87df1'
                        key: {
                            name: 'x_crag_bridge.diagnostics'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: 'e83e4d913f16430db34a4d523e7947e0'
                        key: {
                            id: 'd8bb9128c33c438683fc4cbf24b75a1c'
                            table: 'var__m_sys_hub_action_output_d8bb9128c33c438683fc4cbf24b75a1c'
                            field: 'request_id'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: 'e844b37f400340eba95713d76c409f41'
                        key: {
                            model: 'd8bb9128c33c438683fc4cbf24b75a1c'
                            element: '__dont_treat_as_error__'
                        }
                    },
                    {
                        table: 'sys_security_acl_role'
                        id: 'eb977bc3e9df4e69b7dfaf1c5629691f'
                        key: {
                            sys_security_acl: '3fd9bf02b87944e499178ae1c55dfb42'
                            sys_user_role: {
                                id: '3f6a91533a6540c68e5e65787096abbd'
                                key: {
                                    name: 'x_crag_bridge.portal'
                                }
                            }
                        }
                    },
                    {
                        table: 'sys_index'
                        id: 'ed5fbb66de524ec7b65962dca5b2fbc0'
                        key: {
                            logical_table_name: 'x_crag_bridge_request'
                            col_name_string: 'installation,stage,available'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'ee04058541264cc6810134abd90c76c5'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'payload'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_element_mapping'
                        id: 'f2f702c1d49e495eaea3a6877ff495be'
                        key: {
                            id: 'f883a89f82ca4e5b8d9db3ce63e0211f'
                            table: 'var__m_sys_hub_action_output_f883a89f82ca4e5b8d9db3ce63e0211f'
                            field: 'panel'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'f4f6c834387e47419e41497de9141079'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'subject'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_documentation'
                        id: 'f92818d90ac84219a4d3d3bc916dce99'
                        key: {
                            name: 'var__m_sys_hub_action_output_f883a89f82ca4e5b8d9db3ce63e0211f'
                            element: 'request_id'
                            language: 'en'
                        }
                    },
                    {
                        table: 'sys_dictionary'
                        id: 'fa943003a63e44d484641e13fd80e38a'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'binding'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: 'fc2efa82caf6436d84cf44eccd9fc9ea'
                        key: {
                            model: 'f432a8102fb446a78296253b543fb496'
                            element: '__dont_treat_as_error__'
                        }
                    },
                    {
                        table: 'sys_hub_action_output'
                        id: 'fe0697f226b14c41a733756eebf85465'
                        key: {
                            model: 'e9e3ea73333f42bdb1087bf7a6d6768b'
                            element: 'panel'
                        }
                    },
                ]
            }
        }
    }
}
