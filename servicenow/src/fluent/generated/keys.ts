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
                    incident: {
                        table: 'sys_ui_action'
                        id: '6f8ff4038723457ca54dca1be4b72c00'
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
                }
                composite: [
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
                        table: 'sys_dictionary'
                        id: '10d21b417f97491381fe41e1d4f8e171'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'subject'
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
                        id: '1bf5f447d6a746b3964a9f7ca13c1950'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'stage'
                            language: 'en'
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
                        table: 'sys_dictionary'
                        id: '30273fe93db64a2e8fdb078d04c19ea2'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'lease'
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
                        table: 'sys_user_role'
                        id: '36aab694dc934e59b092cc7934955954'
                        key: {
                            name: 'x_crag_bridge.queue'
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
                        table: 'sys_user_role'
                        id: '425178c71ee5464c89b03b0867cc14be'
                        key: {
                            name: 'x_crag_bridge.index'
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
                        table: 'sys_user_role'
                        id: '5827daadb75249f5bce0a4baa1405ecf'
                        key: {
                            name: 'x_crag_bridge.agent'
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
                        table: 'sys_dictionary'
                        id: 'b21b18fbaa394b3eb19454766da831ed'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'NULL'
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
                        table: 'sys_dictionary'
                        id: 'ba8b7dd787db4444a7a71a0f345a5ffc'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'deadline'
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
                        table: 'sys_dictionary'
                        id: 'dc2275a9bfb14ab586372e0c094c5f74'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'available'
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
                        table: 'sys_documentation'
                        id: 'f4f6c834387e47419e41497de9141079'
                        key: {
                            name: 'x_crag_bridge_request'
                            element: 'subject'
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
                ]
            }
        }
    }
}
