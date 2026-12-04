// Generated from FastAPI OpenAPI by npm run api:generate.

export interface paths {
    "/api/agents/{role_id}/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Settings */
        get: operations["get_settings_api_agents__role_id__settings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Settings */
        patch: operations["update_settings_api_agents__role_id__settings_patch"];
        trace?: never;
    };
    "/api/agents/{role_id}/profile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Profile */
        get: operations["get_profile_api_agents__role_id__profile_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/agents/{role_id}/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Runs */
        get: operations["get_runs_api_agents__role_id__runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/agents/feed": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Feed
         * @description What the agents tell each other while they work (Helio's Solar Operations group).
         */
        get: operations["get_feed_api_agents_feed_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/conversations/{conversation_id}/messages": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Messages */
        get: operations["get_messages_api_conversations__conversation_id__messages_get"];
        put?: never;
        /** Post Message */
        post: operations["post_message_api_conversations__conversation_id__messages_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/evidence/{artifact_id}/content": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Evidence */
        get: operations["get_evidence_api_evidence__artifact_id__content_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/conversations/{conversation_id}/tasks/{task_id}/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Stop Reply */
        post: operations["stop_reply_api_conversations__conversation_id__tasks__task_id__stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/connectors": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Connectors */
        get: operations["connectors_api_connectors_get"];
        put?: never;
        /** Create */
        post: operations["create_api_connectors_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/inspection-media/imports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Inspection Imports
         * @description The enabled imported captures of a string the persona may read (the simulator catalog captures are gone).
         */
        get: operations["inspection_imports_api_inspection_media_imports_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/connectors/{source_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Remove */
        delete: operations["remove_api_connectors__source_id__delete"];
        options?: never;
        head?: never;
        /** Edit */
        patch: operations["edit_api_connectors__source_id__patch"];
        trace?: never;
    };
    "/api/connectors/{source_id}/test": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Test */
        post: operations["test_api_connectors__source_id__test_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/connectors/{source_id}/preview/{artifact_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Preview Media */
        get: operations["preview_media_api_connectors__source_id__preview__artifact_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/connectors/{source_id}/sign-in": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Supabase Sign In
         * @description Start Sign in with Supabase. The browser completes it at Supabase, never here.
         */
        post: operations["supabase_sign_in_api_connectors__source_id__sign_in_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/connectors/{source_id}/projects": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Supabase Projects
         * @description The signed-in account's Supabase projects, to choose the one agents may read.
         */
        get: operations["supabase_projects_api_connectors__source_id__projects_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Status */
        get: operations["vsf_status_api_vsf_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Health */
        get: operations["vsf_health_api_vsf_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Vsf Events
         * @description The platform's SSE, relayed unchanged. A reconnecting EventSource resumes from Last-Event-ID.
         */
        get: operations["vsf_events_api_vsf_events_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/plants/{plant_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Plant */
        get: operations["vsf_plant_api_vsf_plants__plant_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/plants/{plant_id}/realtime": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Plant Status */
        get: operations["vsf_plant_status_api_vsf_plants__plant_id__realtime_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/plants/{plant_id}/devices": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Devices */
        get: operations["vsf_devices_api_vsf_plants__plant_id__devices_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/plants/{plant_id}/devices/realtime": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Vsf Devices Realtime
         * @description Typed for type=inverter, the platform's default; other types carry other fields.
         */
        get: operations["vsf_devices_realtime_api_vsf_plants__plant_id__devices_realtime_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/devices/{device_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Device */
        get: operations["vsf_device_api_vsf_devices__device_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/devices/{device_id}/strings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Inverter Strings */
        get: operations["vsf_inverter_strings_api_vsf_devices__device_id__strings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/incidents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Incidents */
        get: operations["vsf_incidents_api_vsf_incidents_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/analytics/anomalies": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Anomalies */
        get: operations["vsf_anomalies_api_vsf_analytics_anomalies_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/incidents/{incident_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Incident */
        get: operations["vsf_incident_api_vsf_incidents__incident_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/tasks/{task_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Task */
        get: operations["vsf_task_api_vsf_tasks__task_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/commands/{command_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Command */
        get: operations["vsf_command_api_vsf_commands__command_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/approvals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Approvals */
        get: operations["vsf_approvals_api_vsf_approvals_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/approvals/{approval_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Approval */
        get: operations["vsf_approval_api_vsf_approvals__approval_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/vendor-tickets/{ticket_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Vendor Ticket */
        get: operations["vsf_vendor_ticket_api_vsf_vendor_tickets__ticket_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/isolations/{isolation_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Vsf Isolation */
        get: operations["vsf_isolation_api_vsf_isolations__isolation_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/approvals/{approval_id}/decision": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Vsf Decide Approval */
        post: operations["vsf_decide_approval_api_vsf_approvals__approval_id__decision_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/isolations/{isolation_id}/decision": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Vsf Decide Isolation */
        post: operations["vsf_decide_isolation_api_vsf_isolations__isolation_id__decision_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/tasks/{task_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Vsf Cancel Task */
        post: operations["vsf_cancel_task_api_vsf_tasks__task_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/admin/clock": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Vsf Clock */
        post: operations["vsf_clock_api_vsf_admin_clock_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/vsf/{path}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Vsf Read
         * @description Any other allow-listed platform read (README §3.6); everything else is 404.
         */
        get: operations["vsf_read_api_vsf__path__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/bootstrap": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Bootstrap */
        get: operations["get_bootstrap_api_bootstrap_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Events */
        get: operations["get_events_api_events_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * AgentProfile
         * @description The role's anatomy in one conversation. `snapshot_grants`, `checkpoint` and `learning_outcome` belonged to the
         *     removed simulator and stay empty.
         */
        AgentProfile: {
            /**
             * Role Id
             * @enum {string}
             */
            role_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            /** Label */
            label: string;
            /** Run Id */
            run_id: string;
            /** Context Epoch */
            context_epoch: number;
            /** Audience */
            audience: string;
            soul: components["schemas"]["AuthoredDocument"];
            /** Playbooks */
            playbooks: components["schemas"]["AuthoredDocument"][];
            /** Source Ids */
            source_ids: string[];
            /** Snapshot Grants */
            snapshot_grants: components["schemas"]["ProfileSnapshotGrant"][];
            /**
             * Tool Grants
             * @default []
             */
            tool_grants: components["schemas"]["ProfileSnapshotGrant"][];
            /** Inspection Grants */
            inspection_grants: components["schemas"]["ProfileSnapshotGrant"][];
            /** Tools */
            tools: string[];
            limits: components["schemas"]["ProfileLimits"];
            memory: components["schemas"]["RoleMemory"];
            current_task?: components["schemas"]["ProfileTask"] | null;
            checkpoint?: components["schemas"]["ProfileCheckpoint"] | null;
            /** Consultations */
            consultations: components["schemas"]["ProfileTask"][];
            /** Learning Outcome */
            learning_outcome?: ("learned" | "full" | "ineligible") | null;
        };
        /** AgentRun */
        AgentRun: {
            /** Run Id */
            run_id: string;
            /** Reason */
            reason: string;
            /** Incident Id */
            incident_id: string | null;
            /** Started At */
            started_at: string;
            /** Finished At */
            finished_at: string | null;
            /** Status */
            status: string;
            /** Error */
            error: string | null;
            /** Tool Calls */
            tool_calls: number;
            /** Cost Usd */
            cost_usd: number;
        };
        /** AgentRunPage */
        AgentRunPage: {
            /** Runs */
            runs: components["schemas"]["AgentRun"][];
        };
        /** AgentSettings */
        AgentSettings: {
            /** Revision */
            revision: number;
            /** Soul */
            soul: string;
            /** Memory */
            memory: string;
            /** Disabled Tools */
            disabled_tools: string[];
            /**
             * Role Id
             * @enum {string}
             */
            role_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            /** Tools */
            tools: components["schemas"]["SettingsTool"][];
        };
        /** ApiError */
        ApiError: {
            /** Detail */
            detail: string;
        };
        /** AssigneeAccount */
        AssigneeAccount: {
            /** Summary */
            summary: string;
            /** Claims */
            claims: components["schemas"]["SpecialistClaim"][];
            /** Uncertainty */
            uncertainty: string;
            /** Suggested Next Step */
            suggested_next_step: string;
            /**
             * Validation
             * @default validated
             * @constant
             */
            validation: "validated";
        };
        /** AuthoredDocument */
        AuthoredDocument: {
            /** Id */
            id: string;
            /** Revision */
            revision: string;
            /** Text */
            text: string;
        };
        /** Bootstrap */
        Bootstrap: {
            workspace: components["schemas"]["Workspace"];
            /** Personas */
            personas: components["schemas"]["Persona"][];
            selected: components["schemas"]["Persona"];
            /** Roles */
            roles: components["schemas"]["Role"][];
            /** Conversations */
            conversations: components["schemas"]["OperationsGroup"][];
            scope: components["schemas"]["Scope"];
            /** Context Epoch */
            context_epoch: number;
            /** Revision */
            revision: number;
            /** Event Cursor */
            event_cursor: number;
        };
        /** CaseChatProgress */
        CaseChatProgress: {
            /**
             * Stage
             * @enum {string}
             */
            stage: "triage" | "investigating" | "decision_ready" | "awaiting_work" | "work_in_progress" | "awaiting_verification" | "resolved" | "closed_unresolved";
            /** Revision */
            revision: number;
            /**
             * Task State
             * @enum {string}
             */
            task_state: "ready" | "running" | "waiting" | "blocked" | "done" | "cancelled";
        };
        /** ChatEvent */
        ChatEvent: {
            /** Conversation Id */
            conversation_id: string;
            /** Context Epoch */
            context_epoch: number;
            /** Run Id */
            run_id: string;
            /** Message Id */
            message_id: string;
            /** Task Id */
            task_id: string;
            /** Actor Id */
            actor_id: string;
            message?: components["schemas"]["ChatMessage"] | null;
            task?: components["schemas"]["ChatTask"] | null;
            consultation?: components["schemas"]["PeerTask"] | null;
            assignee_account?: components["schemas"]["AssigneeAccount"] | null;
            /** Tools */
            tools?: components["schemas"]["PlatformToolActivity"][];
        };
        /** ChatMessage */
        ChatMessage: {
            /** Id */
            id: string;
            /** Actor Id */
            actor_id: string;
            /**
             * Actor Kind
             * @enum {string}
             */
            actor_kind: "human" | "agent";
            /** Text */
            text: string;
            /**
             * Audience
             * @default workspace
             * @enum {string}
             */
            audience: "workspace" | "alice" | "bob";
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
            /**
             * Wall Time
             * Format: date-time
             */
            wall_time: string;
            /**
             * Revision
             * @default 1
             */
            revision: number;
            /** Client Message Id */
            client_message_id?: string | null;
            /** Mentions */
            mentions?: ("farm_manager" | "platform_engineer" | "field_ops_manager")[];
            /**
             * Correction
             * @default false
             */
            correction: boolean;
            /** Resolves */
            resolves?: string[];
            attachment?: components["schemas"]["PrivateArtifact"] | null;
        };
        /** ChatPage */
        ChatPage: {
            /** Context Epoch */
            context_epoch: number;
            /** Turns */
            turns: components["schemas"]["ChatTurn"][];
            /** Next Before Message Id */
            next_before_message_id?: string | null;
            /** Shared Facts */
            shared_facts?: components["schemas"]["OperationalFact"][];
        };
        /** ChatTask */
        ChatTask: {
            /** Id */
            id: string;
            /**
             * State
             * @enum {string}
             */
            state: "ready" | "running" | "blocked" | "done" | "cancelled";
            /**
             * Revision
             * @default 1
             */
            revision: number;
            /** Caller Id */
            caller_id: string;
            /**
             * Recipient Id
             * @enum {string}
             */
            recipient_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            /** Role Revision */
            role_revision?: string | null;
            /** Source Ids */
            source_ids?: string[];
            /**
             * Purpose
             * @enum {string}
             */
            purpose: "conversation" | "discussion";
            /** Deadline */
            deadline?: string | null;
            /** Code */
            code?: string | null;
            /** Detail */
            detail?: string | null;
            /** Stopped By */
            stopped_by?: string | null;
            /** Checkpoint Invalidated By */
            checkpoint_invalidated_by?: string | null;
        };
        /** ChatTurn */
        ChatTurn: {
            accepted: components["schemas"]["MessageAccepted"];
            request: components["schemas"]["ChatMessage"];
            task?: components["schemas"]["ChatTask"] | null;
            reply?: components["schemas"]["ChatMessage"] | null;
            runtime_observed?: components["schemas"]["PlatformObserved"] | null;
            /** Consultations */
            consultations?: components["schemas"]["PeerResult"][];
            case_progress?: components["schemas"]["CaseChatProgress"] | null;
            steering?: components["schemas"]["HumanInstruction"] | null;
            /** Unresolved Correction */
            unresolved_correction: boolean;
            /** Source Dependent */
            source_dependent: boolean;
            /** Revision */
            revision: number;
        };
        /** ConnectorApiError */
        ConnectorApiError: {
            detail: components["schemas"]["ConnectorFailure"];
        };
        /** ConnectorEdit */
        ConnectorEdit: {
            /** Revision */
            revision: number;
            /** Config */
            config?: components["schemas"]["InspectionImportConfig"] | components["schemas"]["SupabaseSetup"] | components["schemas"]["RemoteMCPSetup"] | null;
            /**
             * Replace Snapshot
             * @default false
             */
            replace_snapshot: boolean;
            /** Enabled */
            enabled?: boolean | null;
            /** Resources */
            resources?: string[] | null;
            /** Grants */
            grants?: components["schemas"]["SnapshotGrant"][] | null;
            /** Capabilities */
            capabilities?: string[] | null;
        };
        /** ConnectorFailure */
        ConnectorFailure: {
            /** Code */
            code: string;
            /** Detail */
            detail: string;
        };
        /** CrewReport */
        CrewReport: {
            /** Available */
            available: boolean;
            /** Expected Revision */
            expected_revision?: number | null;
        };
        /** EvidenceScope */
        EvidenceScope: {
            /** Asset Id */
            asset_id: string;
            /** Run Id */
            run_id: string;
            /** Context Epoch */
            context_epoch: number;
            /** Tick */
            tick?: number | null;
            /** Case Revision */
            case_revision?: number | null;
            /** Evidence Ids */
            evidence_ids: string[];
            /** Version */
            version: string;
        };
        /**
         * FarmEvent
         * @description A workspace event on /api/events. Farm events come from the platform on /api/vsf/events.
         */
        FarmEvent: {
            /** Id */
            id: number;
            /** Workspace Id */
            workspace_id: string;
            /**
             * Kind
             * @constant
             */
            kind: "conversation.activity";
            /**
             * Audience
             * @enum {string}
             */
            audience: "workspace" | "operator" | "alice" | "bob";
            /**
             * Source Id
             * @enum {string}
             */
            source_id: "operations-group" | "inspection-media" | "vsf-platform";
            /** Entity Id */
            entity_id: string;
            /** Entity Revision */
            entity_revision: number;
            /** Workspace Revision */
            workspace_revision: number;
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
            /**
             * Wall Time
             * Format: date-time
             */
            wall_time: string;
            payload: components["schemas"]["ChatEvent"];
        };
        /** FeedItem */
        FeedItem: {
            /** Id */
            id: string;
            /** Seq */
            seq: number;
            /** Time */
            time: string;
            /** Incident Id */
            incident_id: string | null;
            /**
             * Kind
             * @enum {string}
             */
            kind: "note" | "decision" | "action" | "result" | "handoff" | "approval_requested" | "approval_decided" | "task_completed" | "ticket_opened" | "incident_opened";
            /** Agent */
            agent: string | null;
            /** To */
            to?: string | null;
            /** Text */
            text: string;
            /** Ref */
            ref?: string | null;
        };
        /** FeedPage */
        FeedPage: {
            /** Items */
            items: components["schemas"]["FeedItem"][];
            /** Next Before */
            next_before: number | null;
        };
        /**
         * FootprintBounds
         * @description The string's drawn footprint, recorded on imports made against the removed simulator's farm map.
         */
        FootprintBounds: {
            /** X */
            x: number;
            /** Y */
            y: number;
            /** Width */
            width: number;
            /** Height */
            height: number;
        };
        /** FrameGeometry */
        FrameGeometry: {
            /**
             * Modality
             * @enum {string}
             */
            modality: "RGB" | "IR";
            /**
             * Media Type
             * @default image/jpeg
             * @constant
             */
            media_type: "image/jpeg";
            /** Width Px */
            width_px: number;
            /** Height Px */
            height_px: number;
            /** Target Roi */
            target_roi: [
                number,
                number,
                number,
                number
            ];
            /** Reference Roi */
            reference_roi: [
                number,
                number,
                number,
                number
            ] | null;
            /** Target Module Ids */
            target_module_ids: string[];
        };
        /** FrameMapping */
        FrameMapping: {
            /**
             * View
             * @enum {string}
             */
            view: "rgb_wide" | "rgb_detail" | "ir_wide" | "ir_detail";
            /** Target Roi */
            target_roi: [
                number,
                number,
                number,
                number
            ];
            /** Target Module Ids */
            target_module_ids: string[];
            /** Offset Ms */
            offset_ms?: number | null;
        };
        /** GroupMember */
        GroupMember: {
            /** Id */
            id: string;
            /** Label */
            label: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "human" | "agent";
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** HumanInstruction */
        HumanInstruction: {
            /** Id */
            id: string;
            /** Actor Id */
            actor_id: string;
            /** Asset Id */
            asset_id: string;
            /**
             * Direction
             * @enum {string}
             */
            direction: "clean" | "wait" | "clarify";
            /**
             * State
             * @enum {string}
             */
            state: "pending" | "applied" | "acknowledged" | "rejected" | "superseded";
            /** Detail */
            detail: string;
            /**
             * Submitted At
             * Format: date-time
             */
            submitted_at: string;
            /** Submitted Against */
            submitted_against: number;
            /** Assignment Revision */
            assignment_revision?: number | null;
        };
        /** ImageReceipt */
        ImageReceipt: {
            /** Evidence Id */
            evidence_id: string;
            /**
             * Media Type
             * @enum {string}
             */
            media_type: "image/jpeg" | "image/png";
            /** Sha256 */
            sha256: string;
            /** Byte Count */
            byte_count: number;
        };
        /** ImportArtifact */
        ImportArtifact: {
            /** Id */
            id: string;
            /**
             * Media Type
             * @enum {string}
             */
            media_type: "image/jpeg" | "application/octet-stream";
            /** Sha256 */
            sha256: string;
            /** Byte Count */
            byte_count: number;
        };
        /** ImportedCapture */
        ImportedCapture: {
            /** Captured At */
            captured_at: string | null;
            /**
             * Media Provenance
             * @enum {string}
             */
            media_provenance: "generated" | "prerecorded";
            /**
             * Radiometry Provenance
             * @constant
             */
            radiometry_provenance: "unavailable";
            /** T Min C */
            t_min_c?: number | null;
            /** T Max C */
            t_max_c?: number | null;
            /** T Ref Median C */
            t_ref_median_c?: number | null;
            /** Delta T C */
            delta_t_c?: number | null;
            /** Emissivity */
            emissivity?: number | null;
            /** Poa W M2 */
            poa_w_m2?: number | null;
            /** Wind M S */
            wind_m_s?: number | null;
            /** Viewing Angle Deg */
            viewing_angle_deg?: number | null;
            /** Id */
            id: string;
            /** Source Id */
            source_id: string;
            /** Configuration Revision */
            configuration_revision: number;
            /** Asset Id */
            asset_id: string;
            target_footprint?: components["schemas"]["FootprintBounds"] | null;
            /** Reference Asset Id */
            reference_asset_id?: null;
            /**
             * Aligned
             * @default false
             * @constant
             */
            aligned: false;
            /**
             * Source Kind
             * @default inspection_snapshot
             * @constant
             */
            source_kind: "inspection_snapshot";
            /**
             * Metadata Attribution
             * @default operator_declared
             * @constant
             */
            metadata_attribution: "operator_declared";
            /**
             * Tested At
             * Format: date-time
             */
            tested_at: string;
            /** Video Duration Ms */
            video_duration_ms?: number | null;
            /** Originals */
            originals: components["schemas"]["ImportArtifact"][];
            /** Frames */
            frames: components["schemas"]["ImportedFrame"][];
            /** Quality Caveats */
            quality_caveats: string[];
        };
        /** ImportedFrame */
        ImportedFrame: {
            /** Id */
            id: string;
            /**
             * Media Type
             * @enum {string}
             */
            media_type: "image/jpeg" | "application/octet-stream";
            /** Sha256 */
            sha256: string;
            /** Byte Count */
            byte_count: number;
            /** Original Id */
            original_id: string;
            /**
             * View
             * @enum {string}
             */
            view: "rgb_wide" | "rgb_detail" | "ir_wide" | "ir_detail";
            geometry: components["schemas"]["FrameGeometry"];
            /** Offset Ms */
            offset_ms: number | null;
        };
        /** InspectionImportConfig */
        InspectionImportConfig: {
            /** Captured At */
            captured_at: string | null;
            /**
             * Media Provenance
             * @enum {string}
             */
            media_provenance: "generated" | "prerecorded";
            /**
             * Radiometry Provenance
             * @constant
             */
            radiometry_provenance: "unavailable";
            /** T Min C */
            t_min_c?: number | null;
            /** T Max C */
            t_max_c?: number | null;
            /** T Ref Median C */
            t_ref_median_c?: number | null;
            /** Delta T C */
            delta_t_c?: number | null;
            /** Emissivity */
            emissivity?: number | null;
            /** Poa W M2 */
            poa_w_m2?: number | null;
            /** Wind M S */
            wind_m_s?: number | null;
            /** Viewing Angle Deg */
            viewing_angle_deg?: number | null;
            /**
             * Kind
             * @constant
             */
            kind: "inspection_media";
            /** Name */
            name: string;
            /**
             * Format
             * @enum {string}
             */
            format: "jpeg" | "y4m";
            /** Asset Id */
            asset_id: string;
            /** Frames */
            frames: components["schemas"]["FrameMapping"][];
        };
        /** InspectionImportConnector */
        InspectionImportConnector: {
            /** Id */
            id: string;
            /** Name */
            name: string;
            /**
             * Kind
             * @default inspection_media
             * @constant
             */
            kind: "inspection_media";
            /** Revision */
            revision: number;
            /** Configuration Revision */
            configuration_revision: number;
            config: components["schemas"]["InspectionImportConfig"];
            /** Enabled */
            enabled: boolean;
            /**
             * Health
             * @enum {string}
             */
            health: "untested" | "healthy" | "failed";
            /**
             * Capabilities
             * @default [
             *       "get_selected_frames"
             *     ]
             */
            capabilities: "get_selected_frames"[];
            /** Resources */
            resources: string[];
            /** Grants */
            grants: components["schemas"]["SnapshotGrant"][];
            last_test: components["schemas"]["InspectionImportPreview"] | null;
            ingestion: components["schemas"]["SnapshotIngestion"] | null;
        };
        /** InspectionImportPreview */
        InspectionImportPreview: {
            /** Revision */
            revision: number;
            /** Configuration Revision */
            configuration_revision: number;
            /**
             * Tested At
             * Format: date-time
             */
            tested_at: string;
            /** Passed */
            passed: boolean;
            /** Issues */
            issues: components["schemas"]["PreviewIssue"][];
            /** Discovered Assets */
            discovered_assets: string[];
            capture: components["schemas"]["ImportedCapture"] | null;
        };
        /** MCPCapability */
        MCPCapability: {
            /** Name */
            name: string;
            /** Reviewed */
            reviewed: boolean;
        };
        /** MemoryAudit */
        MemoryAudit: {
            /** Message Id */
            message_id: string;
            /** Actor Id */
            actor_id: string;
            /**
             * Role Id
             * @enum {string}
             */
            role_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            /**
             * Scope
             * @enum {string}
             */
            scope: "shared" | "private";
            /**
             * Recorded At
             * Format: date-time
             */
            recorded_at: string;
            /** Before */
            before: components["schemas"]["OutcomeFact"] | components["schemas"]["PrivatePreference"] | null;
            /** After */
            after: components["schemas"]["OutcomeFact"] | components["schemas"]["PrivatePreference"];
            /** Reason */
            reason?: string | null;
        };
        /** MemoryUsage */
        MemoryUsage: {
            /** Entries */
            entries: number;
            /** Bytes */
            bytes: number;
            /**
             * Max Entries
             * @default 40
             */
            max_entries: number;
            /**
             * Max Bytes
             * @default 12000
             */
            max_bytes: number;
            /** Full Cases */
            full_cases: number;
        };
        /** MessageAccepted */
        MessageAccepted: {
            /** Client Message Id */
            client_message_id: string;
            /** Message Id */
            message_id: string;
            /** Task Id */
            task_id: string;
            /**
             * Recipient Id
             * @enum {string}
             */
            recipient_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            /** Consultation */
            consultation?: ("available" | "unavailable") | null;
            /** Case Id */
            case_id?: string | null;
            /** Case Asset Id */
            case_asset_id?: string | null;
            /** Case Task Recipient Id */
            case_task_recipient_id?: ("farm_manager" | "platform_engineer" | "field_ops_manager") | null;
            /** Context Epoch */
            context_epoch: number;
            shared_fact?: components["schemas"]["OperationalFact"] | null;
            /** Steering Instruction Id */
            steering_instruction_id?: string | null;
            memory_correction?: components["schemas"]["MemoryAudit"] | null;
            /** Memory Clarification */
            memory_clarification?: string | null;
        };
        /** MessageCommand */
        MessageCommand: {
            /** Client Message Id */
            client_message_id: string;
            /** Context Epoch */
            context_epoch: number;
            /** Text */
            text?: string | null;
            /** Mentions */
            mentions?: ("farm_manager" | "platform_engineer" | "field_ops_manager")[];
            /**
             * Intent
             * @default question
             * @enum {string}
             */
            intent: "question" | "investigate";
            /** Case Id */
            case_id?: string | null;
            /** Asset Id */
            asset_id?: string | null;
            /**
             * Correction
             * @default false
             */
            correction: boolean;
            /** Resolves */
            resolves?: string[];
            /** Attachment */
            attachment?: string | null;
            crew_report?: components["schemas"]["CrewReport"] | null;
            steering?: components["schemas"]["SteeringInput"] | null;
            /** Memory Correction */
            memory_correction?: (components["schemas"]["SharedCorrection"] | components["schemas"]["PrivateCorrection"]) | null;
            /** Inspection Frame Ids */
            inspection_frame_ids?: string[];
        };
        /** OperationalFact */
        OperationalFact: {
            /** Id */
            id: string;
            /** Run Id */
            run_id: string;
            /** Context Epoch */
            context_epoch: number;
            /** Farm Id */
            farm_id: string;
            /**
             * Resource Id
             * @default CREW-01
             * @constant
             */
            resource_id: "CREW-01";
            /** Statement */
            statement: string;
            /** Available */
            available: boolean;
            /**
             * Reported By
             * @default alice
             * @constant
             */
            reported_by: "alice";
            /**
             * Status
             * @default operator_reported
             * @constant
             */
            status: "operator_reported";
            /**
             * Valid From
             * Format: date-time
             */
            valid_from: string;
            /**
             * Valid Until
             * Format: date-time
             */
            valid_until: string;
            /**
             * Reported At
             * Format: date-time
             */
            reported_at: string;
            /** Revision */
            revision: number;
            /** Supersedes Id */
            supersedes_id?: string | null;
        };
        /** OperationsGroup */
        OperationsGroup: {
            /** Id */
            id: string;
            /** Label */
            label: string;
            /**
             * Audience
             * @default workspace
             * @enum {string}
             */
            audience: "workspace" | "alice" | "bob";
            /** Members */
            members: components["schemas"]["GroupMember"][];
        };
        /** OutcomeCause */
        OutcomeCause: {
            /** Hypothesis Id */
            hypothesis_id: string;
            /** Diagnostic Task Id */
            diagnostic_task_id: string;
            /**
             * Author Id
             * @enum {string}
             */
            author_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            /** Revision */
            revision: number;
            /**
             * Disposition
             * @enum {string}
             */
            disposition: "supported" | "inconclusive";
            /** Evidence For */
            evidence_for: string[];
            /** Evidence Against */
            evidence_against: string[];
        };
        /** OutcomeFact */
        OutcomeFact: {
            /** Case Id */
            case_id: string;
            /** Run Id */
            run_id: string;
            /** Asset Id */
            asset_id: string;
            /** Affected Footprint */
            affected_footprint: string[];
            /** Action */
            action: string;
            /** Service Target Id */
            service_target_id?: string | null;
            /** Contract Id */
            contract_id: string;
            /** Verdict Id */
            verdict_id: string;
            /** Interpretation Task Id */
            interpretation_task_id?: string | null;
            /** Closure Task Id */
            closure_task_id?: string | null;
            /** Closure Decision Id */
            closure_decision_id?: string | null;
            /**
             * Result
             * @enum {string}
             */
            result: "recovered" | "consistent";
            /**
             * Cause Status
             * @enum {string}
             */
            cause_status: "supported" | "inconclusive";
            /**
             * Cause Attributions
             * @default []
             */
            cause_attributions: components["schemas"]["OutcomeCause"][];
            /** Verified At */
            verified_at: string;
            /** Evidence Ids */
            evidence_ids: string[];
            /** Source Ids */
            source_ids: string[];
            /**
             * Observation Source Ids
             * @default []
             */
            observation_source_ids: string[];
            /** Configuration */
            configuration: {
                [key: string]: string;
            };
            /** Calculation */
            calculation: {
                [key: string]: unknown;
            };
            /** Limitations */
            limitations: string[];
            /**
             * Validity
             * @default historical_outcome
             * @constant
             */
            validity: "historical_outcome";
            /** Id */
            id: string;
            /**
             * Role Id
             * @enum {string}
             */
            role_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            /** Revision */
            revision: number;
            /**
             * Status
             * @enum {string}
             */
            status: "verified" | "retracted";
        };
        /** PeerResult */
        PeerResult: {
            task: components["schemas"]["PeerTask"];
            assignee_account?: components["schemas"]["AssigneeAccount"] | null;
            runtime_observed?: components["schemas"]["PlatformObserved"] | null;
        };
        /** PeerTask */
        PeerTask: {
            /** Id */
            id: string;
            /** Parent Task Id */
            parent_task_id: string;
            /** Root Task Id */
            root_task_id: string;
            /**
             * Requester Id
             * @enum {string}
             */
            requester_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            /**
             * Recipient Id
             * @enum {string}
             */
            recipient_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            /** Origin Conversation Id */
            origin_conversation_id: string;
            /**
             * Audience
             * @enum {string}
             */
            audience: "workspace" | "alice" | "bob";
            /** Case Id */
            case_id?: string | null;
            evidence_scope: components["schemas"]["EvidenceScope"];
            /** Source Ids */
            source_ids: string[];
            /** Role Revision */
            role_revision: string;
            /** Depth */
            depth: number;
            /**
             * Purpose
             * @enum {string}
             */
            purpose: "diagnosis" | "field_evidence" | "coverage" | "verification" | "operational_advice";
            /** Brief */
            brief: string;
            /**
             * Result Contract
             * @constant
             */
            result_contract: "specialist_finding_v1";
            rework?: components["schemas"]["Rework"] | null;
            /**
             * Started At
             * Format: date-time
             */
            started_at: string;
            /**
             * Original Root Deadline
             * Format: date-time
             */
            original_root_deadline: string;
            /**
             * Deadline
             * Format: date-time
             */
            deadline: string;
            /**
             * State
             * @default running
             * @enum {string}
             */
            state: "running" | "blocked" | "done" | "cancelled";
            /**
             * Revision
             * @default 1
             */
            revision: number;
            /** Code */
            code?: string | null;
            /** Detail */
            detail?: string | null;
        };
        /** Persona */
        Persona: {
            /** Id */
            id: string;
            /** Label */
            label: string;
            /**
             * Role
             * @enum {string}
             */
            role: "operator" | "engineer";
        };
        /** PlatformObserved */
        PlatformObserved: {
            /** Requests */
            requests: components["schemas"]["PlatformRequest"][];
            /** Tools */
            tools: components["schemas"]["PlatformToolActivity"][];
            /** Playbook */
            playbook?: string | null;
            /** Partial Output */
            partial_output?: string | null;
            /** Prior Partial Outputs */
            prior_partial_outputs?: string[];
            /**
             * Accounted Microusd
             * @default 0
             */
            accounted_microusd: number;
            /**
             * Unconfirmed Microusd
             * @default 0
             */
            unconfirmed_microusd: number;
            /** Root Model Limit */
            root_model_limit?: number | null;
            /** Root Tool Limit */
            root_tool_limit?: number | null;
            /** Root Seconds */
            root_seconds?: number | null;
            /** Yield Reason */
            yield_reason?: string | null;
        };
        /** PlatformRequest */
        PlatformRequest: {
            /** Number */
            number: number;
            /** Model Requested */
            model_requested: string;
            /** Effort */
            effort: string;
            /** Service Tier Requested */
            service_tier_requested: string | null;
            /** Input Token Ceiling */
            input_token_ceiling: number;
            /** Input Budget */
            input_budget: number;
            /** Response Token Ceiling */
            response_token_ceiling: number;
            /** Image Count */
            image_count: number;
            /** Config Version */
            config_version: string;
            /** Pricing Version */
            pricing_version: string;
            /** Input Ceiling Usd Per Million */
            input_ceiling_usd_per_million: number;
            /** Output Ceiling Usd Per Million */
            output_ceiling_usd_per_million: number;
            /** Reserved Microusd */
            reserved_microusd: number;
            /** Accounted Microusd */
            accounted_microusd: number;
            /** Http Status */
            http_status?: number | null;
            /** Response Id */
            response_id?: string | null;
            /** Response Status */
            response_status?: string | null;
            /** Model Returned */
            model_returned?: string | null;
            /** Service Tier Returned */
            service_tier_returned?: string | null;
            usage?: components["schemas"]["PlatformUsage"] | null;
            /**
             * Usage Over Reserve
             * @default false
             */
            usage_over_reserve: boolean;
            /** Inspection Images */
            inspection_images?: components["schemas"]["ImageReceipt"][] | null;
            /** Inspection Tool Call Id */
            inspection_tool_call_id?: string | null;
        };
        /** PlatformToolActivity */
        PlatformToolActivity: {
            /** Number */
            number: number;
            /** Operation */
            operation: string;
            /**
             * Status
             * @enum {string}
             */
            status: "running" | "ok" | "refused" | "failed" | "cancelled";
            /**
             * Recorded At
             * Format: date-time
             */
            recorded_at: string;
            /** Evidence Id */
            evidence_id?: string | null;
            /** Code */
            code?: string | null;
            /** Detail */
            detail?: string | null;
            /** Evidence */
            evidence?: {
                [key: string]: unknown;
            } | null;
        };
        /** PlatformUsage */
        PlatformUsage: {
            /** Input Tokens */
            input_tokens: number;
            /** Output Tokens */
            output_tokens: number;
            /** Total Tokens */
            total_tokens: number;
            /** Cached Input Tokens */
            cached_input_tokens: number | null;
            /** Reasoning Tokens */
            reasoning_tokens: number | null;
        };
        /** PreviewIssue */
        PreviewIssue: {
            /** Row */
            row?: number | null;
            /** Code */
            code: string;
            /** Detail */
            detail: string;
        };
        /** PrivateArtifact */
        PrivateArtifact: {
            /** Id */
            id: string;
            /** Case Id */
            case_id: string;
        };
        /** PrivateCorrection */
        PrivateCorrection: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            scope: "private";
            /** Fact Id */
            fact_id: string;
            /** Expected Revision */
            expected_revision: number;
            /** Text */
            text: string | null;
        };
        /** PrivatePreference */
        PrivatePreference: {
            /** Id */
            id: string;
            /** Revision */
            revision: number;
            /** Text */
            text: string | null;
        };
        /**
         * ProfileCheckpoint
         * @description A simulator case checkpoint. Kept in the response shape for existing clients; it is always empty now.
         */
        ProfileCheckpoint: {
            /** Case Id */
            case_id: string;
            /** Asset Id */
            asset_id: string;
            /** Revision */
            revision: number;
            /** Stage */
            stage: string;
            /** Budget Id */
            budget_id: string;
            /** Remaining */
            remaining: {
                [key: string]: number;
            };
            /** Physical Cap Usd */
            physical_cap_usd: number;
            /** Evidence Ids */
            evidence_ids: string[];
            /** Recorded Holds */
            recorded_holds: number;
        };
        /** ProfileLimits */
        ProfileLimits: {
            /** Config Revision */
            config_revision: string;
            /** Root Turns */
            root_turns: number;
            /** Root Tools */
            root_tools: number;
            /** Root Seconds */
            root_seconds: number;
            /** Request Seconds */
            request_seconds: number;
            /** Inactivity Seconds */
            inactivity_seconds: number;
            /** Input Budget */
            input_budget: number;
            /** Case Starts */
            case_starts: number;
            /** Case Turns */
            case_turns: number;
            /** Case Tools */
            case_tools: number;
            /** Case Microusd */
            case_microusd: number | null;
            /** Workspace Microusd */
            workspace_microusd: number | null;
            /** Consultation Depth */
            consultation_depth: number;
            /** Consultation Starts */
            consultation_starts: number;
            /** Consultation Turns */
            consultation_turns: number;
            /** Consultation Seconds */
            consultation_seconds: number;
            /** Stop Control */
            stop_control: string;
        };
        /** ProfileSnapshotGrant */
        ProfileSnapshotGrant: {
            /** Source Id */
            source_id: string;
            /** Asset Id */
            asset_id: string;
            /** Configuration Revision */
            configuration_revision: number;
        };
        /** ProfileTask */
        ProfileTask: {
            /** Id */
            id: string;
            /** Kind */
            kind: string;
            /** State */
            state: string;
            /** Deadline */
            deadline?: string | null;
            /**
             * Tools
             * @default []
             */
            tools: string[];
            /**
             * Source Ids
             * @default []
             */
            source_ids: string[];
        };
        /** RemoteMCPConfig */
        RemoteMCPConfig: {
            /** Name */
            name: string;
            /**
             * Kind
             * @constant
             */
            kind: "remote_mcp";
            /** Endpoint */
            endpoint: string;
            /**
             * Auth
             * @default none
             * @enum {string}
             */
            auth: "none" | "bearer" | "api_key";
        };
        /** RemoteMCPConnector */
        RemoteMCPConnector: {
            /** Id */
            id: string;
            /** Name */
            name: string;
            /**
             * Kind
             * @constant
             */
            kind: "remote_mcp";
            /** Revision */
            revision: number;
            /** Configuration Revision */
            configuration_revision: number;
            config: components["schemas"]["RemoteMCPConfig"];
            /** Enabled */
            enabled: boolean;
            /**
             * Health
             * @enum {string}
             */
            health: "untested" | "healthy" | "failed";
            /** Capabilities */
            capabilities: string[];
            /** Resources */
            resources: string[];
            /** Grants */
            grants: components["schemas"]["SnapshotGrant"][];
            last_test: components["schemas"]["RemoteMCPTest"] | null;
            runtime_issue?: components["schemas"]["ConnectorFailure"] | null;
        };
        /**
         * RemoteMCPSetup
         * @description Any Streamable HTTP MCP server the operator can reach.
         */
        RemoteMCPSetup: {
            /** Name */
            name: string;
            /**
             * Kind
             * @constant
             */
            kind: "remote_mcp";
            /** Endpoint */
            endpoint: string;
            /**
             * Auth
             * @default none
             * @enum {string}
             */
            auth: "none" | "bearer" | "api_key";
            /** Secret */
            secret?: string | null;
        };
        /** RemoteMCPTest */
        RemoteMCPTest: {
            /** Revision */
            revision: number;
            /** Configuration Revision */
            configuration_revision: number;
            /**
             * Tested At
             * Format: date-time
             */
            tested_at: string;
            /** Passed */
            passed: boolean;
            /** Server Name */
            server_name?: string | null;
            /** Server Version */
            server_version?: string | null;
            /** Protocol */
            protocol?: string | null;
            /** Tools */
            tools?: components["schemas"]["RemoteTool"][];
            /** Discovered Assets */
            discovered_assets?: string[];
            issue?: components["schemas"]["ConnectorFailure"] | null;
        };
        /** RemoteTool */
        RemoteTool: {
            /** Name */
            name: string;
            /** Description */
            description: string;
            /** Input Schema */
            input_schema: {
                [key: string]: unknown;
            };
            /** Read Only */
            read_only: boolean;
            /** Grantable */
            grantable: boolean;
            /** Review */
            review: string;
            /** Fingerprint */
            fingerprint: string;
        };
        /** Rework */
        Rework: {
            /** Prior Task Id */
            prior_task_id: string;
            /** Reason */
            reason: string;
        };
        /** Role */
        Role: {
            /** Id */
            id: string;
            /** Label */
            label: string;
        };
        /** RoleMemory */
        RoleMemory: {
            /** Facts */
            facts: components["schemas"]["OutcomeFact"][];
            usage: components["schemas"]["MemoryUsage"];
            /** Private Preferences */
            private_preferences: components["schemas"]["PrivatePreference"][];
            /** Private Bytes */
            private_bytes: number;
            /**
             * Private Max Bytes
             * @default 4000
             */
            private_max_bytes: number;
        };
        /** Scope */
        Scope: {
            /** Task Id */
            task_id: string;
            /** Source Ids */
            source_ids: ("operations-group" | "inspection-media" | "vsf-platform")[];
        };
        /** SettingsEdit */
        SettingsEdit: {
            /** Revision */
            revision: number;
            /** Soul */
            soul: string;
            /** Memory */
            memory: string;
            /** Disabled Tools */
            disabled_tools: string[];
        };
        /** SettingsTool */
        SettingsTool: {
            /** Name */
            name: string;
            /** Description */
            description: string;
        };
        /** SharedCorrection */
        SharedCorrection: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            scope: "shared";
            /** Fact Id */
            fact_id: string;
            /** Expected Revision */
            expected_revision: number;
            /** Reason */
            reason: string;
        };
        /** SnapshotGrant */
        SnapshotGrant: {
            /**
             * Role
             * @enum {string}
             */
            role: "farm_manager" | "platform_engineer" | "field_ops_manager";
            /** Identities */
            identities: ("alice" | "bob" | "farm-service")[];
        };
        /** SnapshotIngestion */
        SnapshotIngestion: {
            /** Configuration Revision */
            configuration_revision: number;
            /**
             * Committed At
             * Format: date-time
             */
            committed_at: string;
            /** Row Count */
            row_count: number;
        };
        /** SpecialistClaim */
        SpecialistClaim: {
            /** Statement */
            statement: string;
            /** Evidence Ids */
            evidence_ids: string[];
        };
        /** SteeringInput */
        SteeringInput: {
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /** Case Revision */
            case_revision: number;
            /** Steering Revision */
            steering_revision: number;
            /**
             * Direction
             * @enum {string}
             */
            direction: "clean" | "wait" | "clarify";
        };
        /** SupabaseConfig */
        SupabaseConfig: {
            /** Name */
            name: string;
            /**
             * Kind
             * @constant
             */
            kind: "supabase";
            /**
             * Project Ref
             * @description Chosen after sign-in from the account's projects.
             */
            project_ref?: string | null;
            /**
             * Auth
             * @default oauth
             * @enum {string}
             */
            auth: "oauth" | "token";
        };
        /** SupabaseConnector */
        SupabaseConnector: {
            /** Id */
            id: string;
            /** Name */
            name: string;
            /**
             * Kind
             * @default supabase
             * @constant
             */
            kind: "supabase";
            /** Revision */
            revision: number;
            /** Configuration Revision */
            configuration_revision: number;
            config: components["schemas"]["SupabaseConfig"];
            /** Endpoint */
            endpoint: string;
            /** Signed In */
            signed_in: boolean;
            /** Enabled */
            enabled: boolean;
            /**
             * Health
             * @enum {string}
             */
            health: "untested" | "healthy" | "failed";
            /** Resources */
            resources: string[];
            /**
             * Assets
             * @description The farm and its top-level assets that a grant can name.
             */
            assets: string[];
            /** Grants */
            grants: components["schemas"]["SnapshotGrant"][];
            last_test: components["schemas"]["SupabaseTest"] | null;
            runtime_issue?: components["schemas"]["ConnectorFailure"] | null;
        };
        /**
         * SupabaseProject
         * @description One project the signed-in account can see, offered when choosing what to connect.
         */
        SupabaseProject: {
            /** Ref */
            ref: string;
            /** Name */
            name: string;
            /** Region */
            region?: string | null;
            /** Status */
            status?: string | null;
        };
        /**
         * SupabaseSetup
         * @description Setup input. A personal access token is write-only and never serialized back.
         */
        SupabaseSetup: {
            /** Name */
            name: string;
            /**
             * Kind
             * @constant
             */
            kind: "supabase";
            /**
             * Project Ref
             * @description Chosen after sign-in from the account's projects.
             */
            project_ref?: string | null;
            /**
             * Auth
             * @default oauth
             * @enum {string}
             */
            auth: "oauth" | "token";
            /** Token */
            token?: string | null;
        };
        /** SupabaseSignIn */
        SupabaseSignIn: {
            /** Authorization Url */
            authorization_url: string;
        };
        /** SupabaseTest */
        SupabaseTest: {
            /** Revision */
            revision: number;
            /** Configuration Revision */
            configuration_revision: number;
            /**
             * Tested At
             * Format: date-time
             */
            tested_at: string;
            /** Passed */
            passed: boolean;
            /** Server Name */
            server_name?: string | null;
            /** Server Version */
            server_version?: string | null;
            /** Protocol */
            protocol?: string | null;
            /** Capabilities */
            capabilities?: components["schemas"]["MCPCapability"][];
            /** Tables */
            tables?: string[];
            issue?: components["schemas"]["ConnectorFailure"] | null;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /**
         * VsfAnomaly
         * @description A platform detection. While recovery is partial it stays open with recovered/remaining targets.
         */
        VsfAnomaly: {
            /** Anomaly Id */
            anomaly_id: string;
            /** Rule */
            rule: string;
            /** Targets */
            targets: string[];
            /** Started At */
            started_at: string | null;
            /** Detected At */
            detected_at: string | null;
            /** Status */
            status: string;
            /** Incident Id */
            incident_id: string | null;
            /** Ended At */
            ended_at?: string | null;
            /** Recovered Targets */
            recovered_targets?: string[] | null;
            /** Remaining Targets */
            remaining_targets?: string[] | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfAnomalyPageReply */
        VsfAnomalyPageReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfPage_VsfAnomaly_"];
        } & {
            [key: string]: unknown;
        };
        /** VsfAnyReply */
        VsfAnyReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            /** Data */
            data: unknown;
        } & {
            [key: string]: unknown;
        };
        /** VsfApproval */
        VsfApproval: {
            /** Approval Id */
            approval_id: string;
            subject: components["schemas"]["VsfSubject"];
            /** Requested By */
            requested_by: string;
            /** Approver Role */
            approver_role: string;
            /** Summary */
            summary: string;
            /** Cost */
            cost: number | null;
            benefit: components["schemas"]["VsfBenefit"] | null;
            /** Status */
            status: string;
            decision: components["schemas"]["VsfDecision"] | null;
            /** Created At */
            created_at: string;
            /** Incident Id */
            incident_id: string | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfApprovalDecisionInput */
        VsfApprovalDecisionInput: {
            /**
             * Decision
             * @enum {string}
             */
            decision: "approve" | "reject";
            /** Comment */
            comment?: string | null;
        };
        /** VsfApprovalPageReply */
        VsfApprovalPageReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfPage_VsfApproval_"];
        } & {
            [key: string]: unknown;
        };
        /** VsfApprovalReply */
        VsfApprovalReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfApproval"];
        } & {
            [key: string]: unknown;
        };
        /** VsfBenefit */
        VsfBenefit: {
            /** Projected 30D Benefit */
            projected_30d_benefit?: number | null;
            /** Payback Days */
            payback_days?: number | null;
            /** Loss Per Day */
            loss_per_day?: number | null;
        } & {
            [key: string]: unknown;
        };
        /**
         * VsfClockInput
         * @description Pause, resume, change speed or move forward; the UI never rewinds or jumps to a set time.
         */
        VsfClockInput: {
            /** Advance Minutes */
            advance_minutes?: number | null;
            /** Speed */
            speed?: number | null;
            /** Paused */
            paused?: boolean | null;
        };
        /** VsfClockReply */
        VsfClockReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfPlayback"];
        } & {
            [key: string]: unknown;
        };
        /** VsfCommand */
        VsfCommand: {
            /** Command Id */
            command_id: string;
            /** Type */
            type: string;
            /** Targets */
            targets: string[];
            /** Params */
            params: {
                [key: string]: unknown;
            };
            /** Reason */
            reason: string;
            /** Incident Id */
            incident_id: string | null;
            /** Status */
            status: string;
            /** Verification */
            verification: {
                [key: string]: unknown;
            } | null;
            /** Created By */
            created_by: string;
            /** Created At */
            created_at: string;
            /** Approval Id */
            approval_id: string | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfCommandReply */
        VsfCommandReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfCommand"];
        } & {
            [key: string]: unknown;
        };
        /** VsfDecision */
        VsfDecision: {
            /** By */
            by: string;
            /**
             * Decision
             * @enum {string}
             */
            decision: "approve" | "reject";
            /** Comment */
            comment: string | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfDevice */
        VsfDevice: {
            /** Device Id */
            device_id: string;
            /** Name */
            name: string | null;
            /** Type */
            type: string;
            /** Plant Id */
            plant_id: string | null;
            /** Parent Id */
            parent_id: string | null;
            /** Model */
            model: string | null;
            /** Rated Power Kw */
            rated_power_kw: number | null;
            /** String Count */
            string_count: number | null;
            /** Optimizer Count */
            optimizer_count: number | null;
        } & {
            [key: string]: unknown;
        };
        /**
         * VsfDeviceMeta
         * @description One device's metadata; a string also names its inverter, MPPT and module count.
         */
        VsfDeviceMeta: {
            /** Device Id */
            device_id: string;
            /** Type */
            type: string;
            /** Plant Id */
            plant_id: string | null;
            /** Parent Id */
            parent_id: string | null;
            /** Name */
            name?: string | null;
            /** Inverter Id */
            inverter_id?: string | null;
            /** Mppt */
            mppt?: number | null;
            /** Modules */
            modules?: number | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfDeviceMetaReply */
        VsfDeviceMetaReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfDeviceMeta"];
        } & {
            [key: string]: unknown;
        };
        /** VsfDevicePageReply */
        VsfDevicePageReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfPage_VsfDevice_"];
        } & {
            [key: string]: unknown;
        };
        /** VsfFailure */
        VsfFailure: {
            /**
             * Ok
             * @constant
             */
            ok: false;
            error: components["schemas"]["VsfProblem"];
        } & {
            [key: string]: unknown;
        };
        /** VsfHealth */
        VsfHealth: {
            /** Ok */
            ok: boolean;
            /** Status */
            status: string;
            playback: components["schemas"]["VsfPlayback"];
        } & {
            [key: string]: unknown;
        };
        /** VsfIncident */
        VsfIncident: {
            /** Incident Id */
            incident_id: string;
            /** Title */
            title: string;
            /** Status */
            status: string;
            trigger: components["schemas"]["VsfTrigger"] | null;
            /** Targets */
            targets: string[];
            /** Assignee */
            assignee: string | null;
            /** Root Cause */
            root_cause: {
                [key: string]: unknown;
            } | null;
            /** Est Loss Kwh */
            est_loss_kwh: number | null;
            /** Est Loss Value */
            est_loss_value: number | null;
            /** Created At */
            created_at: string;
            /** Updated At */
            updated_at: string | null;
            /** Resolved At */
            resolved_at: string | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfIncidentDetail */
        VsfIncidentDetail: {
            /** Incident Id */
            incident_id: string;
            /** Title */
            title: string;
            /** Status */
            status: string;
            trigger: components["schemas"]["VsfTrigger"] | null;
            /** Targets */
            targets: string[];
            /** Assignee */
            assignee: string | null;
            /** Root Cause */
            root_cause: {
                [key: string]: unknown;
            } | null;
            /** Est Loss Kwh */
            est_loss_kwh: number | null;
            /** Est Loss Value */
            est_loss_value: number | null;
            /** Created At */
            created_at: string;
            /** Updated At */
            updated_at: string | null;
            /** Resolved At */
            resolved_at: string | null;
            linked: components["schemas"]["VsfLinked"];
            /**
             * Timeline
             * @description The latest 50 entries only.
             */
            timeline: components["schemas"]["VsfTimelineEntry"][];
        } & {
            [key: string]: unknown;
        };
        /** VsfIncidentDetailReply */
        VsfIncidentDetailReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfIncidentDetail"];
        } & {
            [key: string]: unknown;
        };
        /** VsfIncidentPageReply */
        VsfIncidentPageReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfPage_VsfIncident_"];
        } & {
            [key: string]: unknown;
        };
        /**
         * VsfInverterRealtime
         * @description One inverter's realtime reading; other device types carry other fields.
         */
        VsfInverterRealtime: {
            /** Device Id */
            device_id: string;
            /** As Of */
            as_of: string | null;
            /** Data Age S */
            data_age_s: number | null;
            /** Online */
            online: boolean | null;
            /** Ac Power Kw */
            ac_power_kw: number | null;
            /** Dc Power Kw */
            dc_power_kw: number | null;
            /** Efficiency */
            efficiency: number | null;
            /** Internal Temp C */
            internal_temp_c: number | null;
            /** Energy Today Kwh */
            energy_today_kwh: number | null;
            /** State */
            state: string | null;
            /** State Code */
            state_code: number | null;
            strings_summary?: components["schemas"]["VsfStringsSummary"] | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfInverterRealtimeListReply */
        VsfInverterRealtimeListReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfItems_VsfInverterRealtime_"];
        } & {
            [key: string]: unknown;
        };
        /** VsfIsolation */
        VsfIsolation: {
            /** Isolation Id */
            isolation_id: string;
            /** Target */
            target: string;
            /** Incident Id */
            incident_id: string | null;
            /** Reason */
            reason: string;
            /** Duration Minutes */
            duration_minutes: number;
            /** Status */
            status: string;
            /** Decision */
            decision: {
                [key: string]: unknown;
            } | null;
            /** Started At */
            started_at: string | null;
            /** Expires At */
            expires_at: string | null;
            /** Estimated Energy Impact Kwh */
            estimated_energy_impact_kwh: number | null;
            /** Replacement */
            replacement: {
                [key: string]: unknown;
            } | null;
            /** Created By */
            created_by: string;
            /** Created At */
            created_at: string;
        } & {
            [key: string]: unknown;
        };
        /** VsfIsolationDecisionInput */
        VsfIsolationDecisionInput: {
            /**
             * Decision
             * @enum {string}
             */
            decision: "approve" | "reject";
            /** Comment */
            comment?: string | null;
            /** Idempotency Key */
            idempotency_key?: string | null;
        };
        /** VsfIsolationReply */
        VsfIsolationReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfIsolation"];
        } & {
            [key: string]: unknown;
        };
        /** VsfItems[VsfInverterRealtime] */
        VsfItems_VsfInverterRealtime_: {
            /** Items */
            items: components["schemas"]["VsfInverterRealtime"][];
        } & {
            [key: string]: unknown;
        };
        /** VsfItems[VsfStringReading] */
        VsfItems_VsfStringReading_: {
            /** Items */
            items: components["schemas"]["VsfStringReading"][];
        } & {
            [key: string]: unknown;
        };
        /** VsfLinked */
        VsfLinked: {
            /** Tasks */
            tasks: string[];
            /** Commands */
            commands: string[];
            /** Approvals */
            approvals: string[];
            /** Vendor Tickets */
            vendor_tickets: string[];
            /** Isolations */
            isolations: string[];
        } & {
            [key: string]: unknown;
        };
        /** VsfPage[VsfAnomaly] */
        VsfPage_VsfAnomaly_: {
            /** Items */
            items: components["schemas"]["VsfAnomaly"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Total */
            total: number;
            /** Truncated */
            truncated: boolean;
        } & {
            [key: string]: unknown;
        };
        /** VsfPage[VsfApproval] */
        VsfPage_VsfApproval_: {
            /** Items */
            items: components["schemas"]["VsfApproval"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Total */
            total: number;
            /** Truncated */
            truncated: boolean;
        } & {
            [key: string]: unknown;
        };
        /** VsfPage[VsfDevice] */
        VsfPage_VsfDevice_: {
            /** Items */
            items: components["schemas"]["VsfDevice"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Total */
            total: number;
            /** Truncated */
            truncated: boolean;
        } & {
            [key: string]: unknown;
        };
        /** VsfPage[VsfIncident] */
        VsfPage_VsfIncident_: {
            /** Items */
            items: components["schemas"]["VsfIncident"][];
            /** Next Cursor */
            next_cursor: string | null;
            /** Total */
            total: number;
            /** Truncated */
            truncated: boolean;
        } & {
            [key: string]: unknown;
        };
        /**
         * VsfPlant
         * @description Plant metadata: name, capacity and the currency revenue is reported in.
         */
        VsfPlant: {
            /** Plant Id */
            plant_id: string;
            /** Name */
            name: string | null;
            /** Capacity Kwp */
            capacity_kwp: number | null;
            /** Timezone */
            timezone: string | null;
            /** Currency */
            currency: string | null;
            /** Tariff Per Kwh */
            tariff_per_kwh?: number | null;
            /** Device Counts */
            device_counts?: {
                [key: string]: number;
            } | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfPlantReply */
        VsfPlantReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfPlant"];
        } & {
            [key: string]: unknown;
        };
        /** VsfPlantStatus */
        VsfPlantStatus: {
            /** Plant Id */
            plant_id: string;
            /** As Of */
            as_of: string | null;
            /** Data Age S */
            data_age_s: number | null;
            /** Health */
            health: string | null;
            /** Grid Connection State */
            grid_connection_state: string | null;
            /** Ac Power Kw */
            ac_power_kw: number | null;
            /** Export Power Kw */
            export_power_kw: number | null;
            /** Irradiance W M2 */
            irradiance_w_m2: number | null;
            /** Energy Today Kwh */
            energy_today_kwh: number | null;
            /** Revenue Today */
            revenue_today: number | null;
            /** Performance Ratio Today */
            performance_ratio_today: number | null;
            /** Open Alarms */
            open_alarms: number | null;
            /** Open Incidents */
            open_incidents: number | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfPlantStatusReply */
        VsfPlantStatusReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfPlantStatus"];
        } & {
            [key: string]: unknown;
        };
        /** VsfPlayback */
        VsfPlayback: {
            /** Time */
            time: string;
            /** Paused */
            paused: boolean;
            /** Speed */
            speed: number;
            /** Data End */
            data_end: string | null;
            /** End Of Data */
            end_of_data?: boolean | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfProblem */
        VsfProblem: {
            /** Code */
            code: string;
            /** Message */
            message: string;
            /** Hint */
            hint?: string | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfStatus */
        VsfStatus: {
            /**
             * Platform
             * @enum {string}
             */
            platform: "ready" | "unavailable" | "disabled";
            /** Plant Id */
            plant_id?: string | null;
            playback?: components["schemas"]["VsfPlayback"] | null;
            /** Model */
            model?: ("configured" | "missing") | null;
        };
        /** VsfStringListReply */
        VsfStringListReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfItems_VsfStringReading_"];
        } & {
            [key: string]: unknown;
        };
        /** VsfStringReading */
        VsfStringReading: {
            /** String Id */
            string_id: string;
            /** Inverter Id */
            inverter_id: string;
            /** Mppt */
            mppt: number | null;
            /** Voltage V */
            voltage_v: number | null;
            /** Current A */
            current_a: number | null;
            /** Power Kw */
            power_kw: number | null;
            /** Peer Ratio */
            peer_ratio: number | null;
            /** Baseline Ratio */
            baseline_ratio: number | null;
            /** Status */
            status: string | null;
            /** Low Since */
            low_since: string | null;
            /** Est Loss Today Kwh */
            est_loss_today_kwh: number | null;
            /** Comparable */
            comparable: boolean | null;
            /** As Of */
            as_of: string | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfStringsSummary */
        VsfStringsSummary: {
            /** Total */
            total: number | null;
            /** Normal */
            normal: number | null;
            /** Low */
            low: number | null;
            /** Zero */
            zero: number | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfSubject */
        VsfSubject: {
            /** Kind */
            kind: string;
            /** Id */
            id: string;
        } & {
            [key: string]: unknown;
        };
        /** VsfTask */
        VsfTask: {
            /** Task Id */
            task_id: string;
            /** Type */
            type: string;
            /** Targets */
            targets: string[];
            /** Asset Id */
            asset_id: string | null;
            /** Incident Id */
            incident_id: string | null;
            /** Status */
            status: string;
            /** Progress */
            progress: number | null;
            /** Eta */
            eta: string | null;
            /** Started At */
            started_at: string | null;
            /** Completed At */
            completed_at: string | null;
            /** Result */
            result: {
                [key: string]: unknown;
            } | null;
            /** Created By */
            created_by: string;
            /** Created At */
            created_at: string;
            /** Approval Id */
            approval_id: string | null;
            /** Waiting Reason */
            waiting_reason?: string | null;
            /** Reason */
            reason?: string | null;
            /** Est Cost */
            est_cost?: number | null;
            /** Currency */
            currency?: string | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfTaskReply */
        VsfTaskReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfTask"];
        } & {
            [key: string]: unknown;
        };
        /**
         * VsfTimelineEntry
         * @description kind is status, step, handoff, action, observation or link; the other fields depend on it.
         *
         *     A handoff also carries `from` (a Python keyword, so it is left to the extra fields).
         */
        VsfTimelineEntry: {
            /** Time */
            time: string;
            /** Kind */
            kind: string;
            /** Agent */
            agent?: string | null;
            /** Text */
            text?: string | null;
            /** Status */
            status?: string | null;
            /** Step Kind */
            step_kind?: string | null;
            /** To */
            to?: string | null;
            /** Type */
            type?: string | null;
            /** Summary */
            summary?: string | null;
            /** Task Id */
            task_id?: string | null;
            /** Anomaly Id */
            anomaly_id?: string | null;
            /** Tool Call */
            tool_call?: {
                [key: string]: unknown;
            } | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfTrigger */
        VsfTrigger: {
            /** Kind */
            kind: string;
            /** Id */
            id: string | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfVendorTicket */
        VsfVendorTicket: {
            /** Ticket Id */
            ticket_id: string;
            /** Target */
            target: string;
            /** Incident Id */
            incident_id: string | null;
            /** Symptom */
            symptom: string;
            /** Status */
            status: string;
            /** Reply */
            reply: {
                [key: string]: unknown;
            } | null;
            /** Visit At */
            visit_at: string | null;
            /** Visited At */
            visited_at: string | null;
            /** Created By */
            created_by: string;
            /** Created At */
            created_at: string;
            /** Closed At */
            closed_at: string | null;
        } & {
            [key: string]: unknown;
        };
        /** VsfVendorTicketReply */
        VsfVendorTicketReply: {
            /**
             * Ok
             * @constant
             */
            ok: true;
            /** Summary */
            summary: string;
            /** As Of */
            as_of: string | null;
            data: components["schemas"]["VsfVendorTicket"];
        } & {
            [key: string]: unknown;
        };
        /** Workspace */
        Workspace: {
            /** Id */
            id: string;
            /** Label */
            label: string;
            /**
             * Mode
             * @constant
             */
            mode: "controlled_demo";
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    get_settings_api_agents__role_id__settings_get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                role_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentSettings"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_settings_api_agents__role_id__settings_patch: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                role_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SettingsEdit"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentSettings"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_profile_api_agents__role_id__profile_get: {
        parameters: {
            query?: {
                conversation_id?: string;
                asset_id?: string;
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                role_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentProfile"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_runs_api_agents__role_id__runs_get: {
        parameters: {
            query?: {
                limit?: number;
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                role_id: "farm_manager" | "platform_engineer" | "field_ops_manager";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentRunPage"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_feed_api_agents_feed_get: {
        parameters: {
            query?: {
                limit?: number;
                before?: number | null;
                demo_persona_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FeedPage"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_messages_api_conversations__conversation_id__messages_get: {
        parameters: {
            query?: {
                before_message_id?: string | null;
                limit?: number;
                message_ids?: string[] | null;
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                conversation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChatPage"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    post_message_api_conversations__conversation_id__messages_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                conversation_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MessageCommand"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MessageAccepted"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_evidence_api_evidence__artifact_id__content_get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                artifact_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": Record<string, never>;
                    "image/jpeg": string;
                    "application/octet-stream": string;
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    stop_reply_api_conversations__conversation_id__tasks__task_id__stop_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                conversation_id: string;
                task_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChatTask"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    connectors_api_connectors_get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": (components["schemas"]["InspectionImportConnector"] | components["schemas"]["SupabaseConnector"] | components["schemas"]["RemoteMCPConnector"])[];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Timeout */
            408: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
        };
    };
    create_api_connectors_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InspectionImportConfig"] | components["schemas"]["SupabaseSetup"] | components["schemas"]["RemoteMCPSetup"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InspectionImportConnector"] | components["schemas"]["SupabaseConnector"] | components["schemas"]["RemoteMCPConnector"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Timeout */
            408: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
        };
    };
    inspection_imports_api_inspection_media_imports_get: {
        parameters: {
            query: {
                asset_id: string;
                demo_persona_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ImportedCapture"][];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Timeout */
            408: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
        };
    };
    remove_api_connectors__source_id__delete: {
        parameters: {
            query: {
                revision: number;
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Timeout */
            408: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
        };
    };
    edit_api_connectors__source_id__patch: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConnectorEdit"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InspectionImportConnector"] | components["schemas"]["SupabaseConnector"] | components["schemas"]["RemoteMCPConnector"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Timeout */
            408: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
        };
    };
    test_api_connectors__source_id__test_post: {
        parameters: {
            query: {
                config_revision: number;
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/octet-stream": string;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InspectionImportPreview"] | components["schemas"]["SupabaseTest"] | components["schemas"]["RemoteMCPTest"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Timeout */
            408: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
        };
    };
    preview_media_api_connectors__source_id__preview__artifact_id__get: {
        parameters: {
            query: {
                revision: number;
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                source_id: string;
                artifact_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "image/jpeg": string;
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Timeout */
            408: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
        };
    };
    supabase_sign_in_api_connectors__source_id__sign_in_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SupabaseSignIn"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Timeout */
            408: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
        };
    };
    supabase_projects_api_connectors__source_id__projects_get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SupabaseProject"][];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Timeout */
            408: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectorApiError"];
                };
            };
        };
    };
    vsf_status_api_vsf_status_get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    vsf_health_api_vsf_health_get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfHealth"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_events_api_vsf_events_get: {
        parameters: {
            query?: {
                since?: number | null;
                demo_persona_id?: string;
            };
            header?: {
                "last-event-id"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/event-stream": unknown;
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_plant_api_vsf_plants__plant_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                plant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfPlantReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_plant_status_api_vsf_plants__plant_id__realtime_get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                plant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfPlantStatusReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_devices_api_vsf_plants__plant_id__devices_get: {
        parameters: {
            query?: {
                type?: string | null;
                state?: string | null;
                limit?: number | null;
                cursor?: string | null;
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                plant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfDevicePageReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_devices_realtime_api_vsf_plants__plant_id__devices_realtime_get: {
        parameters: {
            query?: {
                type?: string | null;
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                plant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfInverterRealtimeListReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_device_api_vsf_devices__device_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                device_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfDeviceMetaReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_inverter_strings_api_vsf_devices__device_id__strings_get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                device_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfStringListReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_incidents_api_vsf_incidents_get: {
        parameters: {
            query?: {
                status?: string | null;
                assignee?: string | null;
                limit?: number | null;
                cursor?: string | null;
                demo_persona_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfIncidentPageReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_anomalies_api_vsf_analytics_anomalies_get: {
        parameters: {
            query: {
                plant_id: string;
                status?: string | null;
                limit?: number | null;
                cursor?: string | null;
                demo_persona_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfAnomalyPageReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_incident_api_vsf_incidents__incident_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                incident_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfIncidentDetailReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_task_api_vsf_tasks__task_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                task_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfTaskReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_command_api_vsf_commands__command_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                command_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfCommandReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_approvals_api_vsf_approvals_get: {
        parameters: {
            query?: {
                status?: string | null;
                limit?: number | null;
                cursor?: string | null;
                demo_persona_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfApprovalPageReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_approval_api_vsf_approvals__approval_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                approval_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfApprovalReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_vendor_ticket_api_vsf_vendor_tickets__ticket_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                ticket_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfVendorTicketReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_isolation_api_vsf_isolations__isolation_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                isolation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfIsolationReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_decide_approval_api_vsf_approvals__approval_id__decision_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                approval_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VsfApprovalDecisionInput"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfApprovalReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_decide_isolation_api_vsf_isolations__isolation_id__decision_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                isolation_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VsfIsolationDecisionInput"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfIsolationReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_cancel_task_api_vsf_tasks__task_id__cancel_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                task_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfTaskReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_clock_api_vsf_admin_clock_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VsfClockInput"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfClockReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    vsf_read_api_vsf__path__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                path: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfAnyReply"];
                };
            };
            /** @description Bad Request */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VsfFailure"];
                };
            };
        };
    };
    get_bootstrap_api_bootstrap_get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Bootstrap"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_events_api_events_get: {
        parameters: {
            query?: {
                after?: number;
                demo_persona_id?: string;
            };
            header?: {
                "last-event-id"?: number | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/event-stream": components["schemas"]["FarmEvent"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
