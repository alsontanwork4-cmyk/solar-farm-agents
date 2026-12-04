// Generated from FastAPI OpenAPI by npm run api:generate.

export interface paths {
    "/api/scenarios/{scenario_id}/recovery": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Recovery */
        get: operations["get_recovery_api_scenarios__scenario_id__recovery_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scenarios/{scenario_id}/history": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get History */
        get: operations["get_history_api_scenarios__scenario_id__history_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scenarios/{scenario_id}/{action}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Change State */
        post: operations["change_state_api_scenarios__scenario_id___action__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scenarios/{scenario_id}/mode": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Change Mode */
        put: operations["change_mode_api_scenarios__scenario_id__mode_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Cases */
        get: operations["get_cases_api_cases_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Case */
        get: operations["get_case_api_cases__case_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/diagnostic/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Stop Diagnostic */
        post: operations["stop_diagnostic_api_cases__case_id__diagnostic_stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/decisions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Queue Decision */
        post: operations["queue_decision_api_cases__case_id__decisions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/decisions/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Stop Decision */
        post: operations["stop_decision_api_cases__case_id__decisions_stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/decisions/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resume Decision */
        post: operations["resume_decision_api_cases__case_id__decisions_resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/weather/{episode_id}/investigations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Investigate Drop */
        post: operations["investigate_drop_api_cases_weather__episode_id__investigations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Stop Case */
        post: operations["stop_case_api_cases__case_id__stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resume Case */
        post: operations["resume_case_api_cases__case_id__resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/operator-decisions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Answer Operator Request */
        post: operations["answer_operator_request_api_cases__case_id__operator_decisions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/cap": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Increase Case Cap */
        post: operations["increase_case_cap_api_cases__case_id__cap_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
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
    "/api/portfolio": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** View */
        get: operations["view_api_portfolio_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/portfolio/reports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Report */
        post: operations["report_api_portfolio_reports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/portfolio/priorities": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Priority */
        post: operations["priority_api_portfolio_priorities_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/portfolio/schedule": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Schedule */
        post: operations["schedule_api_portfolio_schedule_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/inspections": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Inspect Case */
        get: operations["inspect_case_api_cases__case_id__inspections_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/inspections/jobs/by-action/{action_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Read Job */
        get: operations["read_job_api_cases__case_id__inspections_jobs_by_action__action_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/inspections/demo-assignments": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Assign Demo */
        post: operations["assign_demo_api_cases__case_id__inspections_demo_assignments_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/inspections/{assignment_id}/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Stop Work */
        post: operations["stop_work_api_cases__case_id__inspections__assignment_id__stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/cases/{case_id}/inspections/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resume Work */
        post: operations["resume_work_api_cases__case_id__inspections_resume_post"];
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
    "/api/farm/observations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Observations */
        get: operations["observations_api_farm_observations_get"];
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
    "/api/farm/snapshot": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Farm Snapshot */
        get: operations["get_farm_snapshot_api_farm_snapshot_get"];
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
    "/api/field-ops/runs/latest": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Latest */
        get: operations["latest_api_field_ops_runs_latest_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/field-ops/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Start */
        post: operations["start_api_field_ops_runs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/field-ops/runs/{run_id}/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Stop */
        post: operations["stop_api_field_ops_runs__run_id__stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/field-ops/fixtures": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Fixtures */
        get: operations["get_fixtures_api_field_ops_fixtures_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/field-ops/frames/{frame_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Frame */
        get: operations["get_frame_api_field_ops_frames__frame_id__get"];
        put?: never;
        post?: never;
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
        /** Imports */
        get: operations["imports_api_inspection_media_imports_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/inspection-media/captures": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Captures */
        get: operations["list_captures_api_inspection_media_captures_get"];
        put?: never;
        /** Capture */
        post: operations["capture_api_inspection_media_captures_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/inspection-media/captures/{capture_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Capture */
        get: operations["get_capture_api_inspection_media_captures__capture_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/inspection-media/captures/{capture_id}/frames/{frame_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Frame */
        get: operations["get_frame_api_inspection_media_captures__capture_id__frames__frame_id__get"];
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
        /** Action */
        Action: {
            /** Id */
            id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "inspection" | "cleaning" | "service";
            /**
             * Delay Hours
             * @default 0
             */
            delay_hours: number | null;
            /**
             * Work Hours
             * @default 0
             */
            work_hours: number;
            /** Benefit Hours */
            benefit_hours: number;
            /** Downtime Hours */
            downtime_hours: number | null;
            /**
             * Offline Fraction
             * @default 1
             */
            offline_fraction: number;
            /**
             * Offline Inverter
             * @default false
             */
            offline_inverter: boolean;
            /** Intervention Usd */
            intervention_usd: number | null;
            /** Setup Usd */
            setup_usd: number | null;
            /** Travel Usd */
            travel_usd: number | null;
            /**
             * Decay To
             * @default 1
             */
            decay_to: number;
            /**
             * Effect
             * @default [
             *       1,
             *       1,
             *       1
             *     ]
             */
            effect: [
                number,
                number,
                number
            ];
            /**
             * Missing Inputs
             * @default []
             */
            missing_inputs: string[];
        };
        /** AgentProfile */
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
        /** Asset */
        Asset: {
            /** Id */
            id: string;
            /** Parent Id */
            parent_id: string | null;
            /**
             * Kind
             * @enum {string}
             */
            kind: "farm" | "block" | "inverter" | "mppt" | "string" | "module" | "weather_station" | "grid_meter" | "plant_controller";
            /** Label */
            label: string;
            position: components["schemas"]["Position"];
            /** Dc Kw */
            dc_kw: number | null;
            /** Ac Kw */
            ac_kw: number | null;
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
            /**
             * Execution
             * @constant
             */
            execution: "inactive";
            /** Farm Id */
            farm_id: string;
            /** Revision */
            revision: number;
            /** Event Cursor */
            event_cursor: number;
        };
        /** CandidateHypothesis */
        CandidateHypothesis: {
            /** Cause */
            cause: string;
            /**
             * State
             * @enum {string}
             */
            state: "proposed" | "supported" | "refuted" | "inconclusive";
            /**
             * Evidence For
             * @description Bare exact evidence IDs only. No explanations, prefixes, or suffixes.
             */
            evidence_for: string[];
            /**
             * Evidence Against
             * @description Bare exact evidence IDs only. No explanations, prefixes, or suffixes.
             */
            evidence_against: string[];
            /** Uncertainty */
            uncertainty: string;
            /** Next Discriminating Test */
            next_discriminating_test: string;
        };
        /** CapIncrease */
        CapIncrease: {
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /** Case Revision */
            case_revision: number;
            /** Steering Revision */
            steering_revision: number;
            /** Command Id */
            command_id: string;
            /**
             * Ceiling
             * @enum {string}
             */
            ceiling: "physical_usd" | "case_ai_microusd";
            /** Amount */
            amount: number;
        };
        /** Capacity */
        Capacity: {
            /** Dc Kw */
            dc_kw: number;
            /** Ac Kw */
            ac_kw: number;
            /**
             * Mount
             * @constant
             */
            mount: "fixed_tilt";
        };
        /** CaptureFieldOpsRun */
        CaptureFieldOpsRun: {
            /** Id */
            id: string;
            /** Trace Id */
            trace_id: string;
            /**
             * Agent Id
             * @default field_ops_manager
             * @constant
             */
            agent_id: "field_ops_manager";
            /** Evidence Ids */
            evidence_ids: string[];
            /**
             * Revision
             * @default 1
             */
            revision: number;
            /**
             * Status
             * @default running
             * @enum {string}
             */
            status: "running" | "stopping" | "completed" | "failed" | "blocked" | "stopped" | "timed_out";
            /**
             * Started At
             * Format: date-time
             */
            started_at: string;
            /** Finished At */
            finished_at: string | null;
            /**
             * Observation
             * @default
             */
            observation: string;
            /**
             * Delta Count
             * @default 0
             */
            delta_count: number;
            /** Problem */
            problem: string | null;
            /** Tool Call Id */
            tool_call_id: string | null;
            /** Requests */
            requests: components["schemas"]["ModelRequestReceipt"][];
            usage: components["schemas"]["FieldOpsUsage"];
            /**
             * Context
             * @default simulation_capture
             * @constant
             */
            context: "simulation_capture";
            /** Capture Id */
            capture_id: string;
            /** Simulation Run Id */
            simulation_run_id: string;
            /** Context Epoch */
            context_epoch: number;
            /**
             * Captured At Farm
             * Format: date-time
             */
            captured_at_farm: string;
        };
        /** CaptureMetadata */
        CaptureMetadata: {
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: 1;
            /** Capture Id */
            capture_id: string;
            /** Simulation Run Id */
            simulation_run_id: string;
            /** Context Epoch */
            context_epoch: number;
            /** Asset Ids */
            asset_ids: string[];
            /** Reference Asset Id */
            reference_asset_id: string;
            target_footprint: components["schemas"]["FootprintBounds"];
            reference_footprint: components["schemas"]["FootprintBounds"];
            /**
             * Captured At Farm
             * Format: date-time
             */
            captured_at_farm: string;
            views: components["schemas"]["Views"];
            frame_geometry: components["schemas"]["Geometry"];
            /**
             * Media Provenance
             * @enum {string}
             */
            media_provenance: "generated" | "prerecorded";
            /**
             * Radiometry Provenance
             * @enum {string}
             */
            radiometry_provenance: "simulated" | "measured" | "unavailable";
            /** Radiometry Scope */
            radiometry_scope: "ir_detail_roi_1" | null;
            /** Radiometry Roi */
            radiometry_roi: [
                number,
                number,
                number,
                number
            ] | null;
            /** Radiometry Asset Ids */
            radiometry_asset_ids: string[] | null;
            /** T Min C */
            t_min_c: number | null;
            /** T Max C */
            t_max_c: number | null;
            /** T Ref Median C */
            t_ref_median_c: number | null;
            /** Delta T C */
            delta_t_c: number | null;
            /** Emissivity */
            emissivity: number | null;
            /** Poa W M2 */
            poa_w_m2: number | null;
            /** Wind M S */
            wind_m_s: number | null;
            /** Viewing Angle Deg */
            viewing_angle_deg: number | null;
            thermal_operating_point?: components["schemas"]["ThermalOperatingPoint"] | null;
            /**
             * Quality
             * @enum {string}
             */
            quality: "usable" | "inconclusive";
            /** Quality Caveats */
            quality_caveats: string[];
        };
        /** CaptureRequest */
        CaptureRequest: {
            /** Asset Id */
            asset_id: string;
            /** Simulation Run Id */
            simulation_run_id: string;
            /** Context Epoch */
            context_epoch: number;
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
        /** CaseControl */
        CaseControl: {
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /** Case Revision */
            case_revision: number;
            /** Steering Revision */
            steering_revision: number;
            /** Command Id */
            command_id: string;
        };
        /** CaseDetail */
        CaseDetail: {
            /** Id */
            id: string;
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /**
             * Revision
             * @default 1
             */
            revision: number;
            /**
             * Steering Revision
             * @default 0
             */
            steering_revision: number;
            /**
             * Assignment Revision
             * @default 0
             */
            assignment_revision: number;
            /** Operator Direction */
            operator_direction?: ("clean" | "wait") | null;
            /** Operator Direction Id */
            operator_direction_id?: string | null;
            /** Asset Id */
            asset_id: string;
            /** Asset Path */
            asset_path: string[];
            /**
             * Category
             * @enum {string}
             */
            category: "equipment" | "reference" | "telemetry" | "meter" | "weather";
            /**
             * Stage
             * @enum {string}
             */
            stage: "triage" | "investigating" | "decision_ready" | "awaiting_work" | "work_in_progress" | "awaiting_verification" | "resolved" | "closed_unresolved";
            /** Onset Tick */
            onset_tick: number;
            /** Last Tick */
            last_tick: number;
            /** Title */
            title: string;
            /**
             * Evidence Quality
             * @enum {string}
             */
            evidence_quality: "usable" | "stale" | "missing" | "incomplete" | "inconclusive";
            /**
             * Owner Id
             * @default farm_manager
             */
            owner_id: string;
            /** Actor Id */
            actor_id: string;
            /** Causation Id */
            causation_id: string;
            /** Rules Version */
            rules_version: string;
            /** Reference Version */
            reference_version: string;
            /** Recurrence Of */
            recurrence_of?: string | null;
            /**
             * Recurrence From Prior Replay
             * @default false
             */
            recurrence_from_prior_replay: boolean;
            /** Budget Id */
            budget_id: string;
            /**
             * Physical Cap Usd
             * @default 800
             */
            physical_cap_usd: number;
            /** Weather Episode Id */
            weather_episode_id?: string | null;
            milestones: components["schemas"]["Milestones"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Evidence */
            evidence: components["schemas"]["CaseEvidence"][];
            /** Recovery */
            recovery?: components["schemas"]["RecoveryRecord"][];
            /** Tasks */
            tasks: components["schemas"]["CaseTask"][];
            /** Hypotheses */
            hypotheses?: components["schemas"]["Hypothesis"][];
            /** Holds */
            holds?: components["schemas"]["CaseHold"][];
            /** Decisions */
            decisions?: components["schemas"]["ManagerDecision"][];
            /**
             * Manager Available
             * @default false
             */
            manager_available: boolean;
            /** Instructions */
            instructions?: components["schemas"]["HumanInstruction"][];
            /** Operator Requests */
            operator_requests?: components["schemas"]["OperatorRequest"][];
            /** Steering Audit */
            steering_audit?: components["schemas"]["SteeringAudit"][];
            /** Ai Cap Microusd */
            ai_cap_microusd?: number | null;
        };
        /** CaseEvidence */
        CaseEvidence: {
            /**
             * Rule
             * @enum {string}
             */
            rule: "loss" | "unexpected_zero" | "alarm" | "stale" | "missing" | "reference_disagreement" | "reference_inconclusive" | "meter_discrepancy" | "meter_coverage" | "weather_drop" | "weather_residual" | "operator_request";
            /** Tick */
            tick: number;
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
            /** Asset Id */
            asset_id: string;
            /**
             * Quality
             * @enum {string}
             */
            quality: "usable" | "stale" | "missing" | "incomplete" | "inconclusive";
            /** Summary */
            summary: string;
            /**
             * Subject
             * @default
             */
            subject: string;
            /** Samples */
            samples?: components["schemas"]["SampleLink"][];
            /** Metrics */
            metrics?: {
                [key: string]: number;
            };
            /** Trusted Reference */
            trusted_reference?: string | null;
            /** Id */
            readonly id: string;
        };
        /** CaseHold */
        CaseHold: {
            /** Id */
            id: string;
            /**
             * Kind
             * @default evidence
             * @enum {string}
             */
            kind: "user_stop" | "instruction_conflict" | "budget" | "repeated_failure" | "evidence";
            /** Reason */
            reason: string;
            /** Clearing Condition */
            clearing_condition: string;
            /**
             * Affects
             * @default [
             *       "field_work",
             *       "closure"
             *     ]
             */
            affects: [
                "field_work",
                "closure"
            ];
            /** Actor Id */
            actor_id: string;
            /** Causation Id */
            causation_id: string;
            /**
             * Applied At
             * Format: date-time
             */
            applied_at: string;
            /** Released At */
            released_at?: string | null;
            /** Stop Generation */
            stop_generation?: string | null;
            /** Limit Code */
            limit_code?: string | null;
            /** Required Microusd */
            required_microusd?: number | null;
        };
        /** CaseOutcome */
        CaseOutcome: {
            /** Case Id */
            case_id: string;
            /** Asset Id */
            asset_id: string;
            /**
             * Stage
             * @enum {string}
             */
            stage: "triage" | "investigating" | "decision_ready" | "awaiting_work" | "work_in_progress" | "awaiting_verification" | "resolved" | "closed_unresolved";
            /** Lost Energy Kwh */
            lost_energy_kwh?: number | null;
            /** Loss Boundary */
            loss_boundary?: ("AC" | "DC") | null;
            /**
             * Lost Minutes
             * @default 0
             */
            lost_minutes: number;
            /** Loss Window Minutes */
            loss_window_minutes?: number | null;
            /** Recovered Energy Kwh */
            recovered_energy_kwh?: number | null;
            /** Recovery Asset Id */
            recovery_asset_id?: string | null;
            /** Recovery Boundary */
            recovery_boundary?: ("AC" | "DC") | null;
            /**
             * Recovered Minutes
             * @default 0
             */
            recovered_minutes: number;
            /** Restored Fraction */
            restored_fraction?: number | null;
            /** Export Comparison Asset Id */
            export_comparison_asset_id?: string | null;
            /** Measured Incremental Export Kw */
            measured_incremental_export_kw?: number | null;
            /** Evidence */
            evidence?: components["schemas"]["EvidenceRef"][];
        };
        /** CasePriority */
        CasePriority: {
            /** Case Id */
            case_id: string;
            /** Asset Id */
            asset_id: string;
            /**
             * Stage
             * @enum {string}
             */
            stage: "triage" | "investigating" | "decision_ready" | "awaiting_work" | "work_in_progress" | "awaiting_verification" | "resolved" | "closed_unresolved";
            /** Budget Id */
            budget_id: string;
            /** Cap Usd */
            cap_usd: number;
            /** Incurred Usd */
            incurred_usd: number;
            /** Reserved Usd */
            reserved_usd: number;
            /** Remaining Usd */
            remaining_usd: number;
            /** Next Trigger */
            next_trigger?: string | null;
            /** Next Trigger At Farm */
            next_trigger_at_farm?: string | null;
            /**
             * Evidence Ids
             * @default []
             */
            evidence_ids: string[];
        };
        /** CaseQueue */
        CaseQueue: {
            /** Run Id */
            run_id: string;
            /** Cases */
            cases: components["schemas"]["CaseSummary"][];
            /** Weather Episodes */
            weather_episodes: components["schemas"]["WeatherEpisode"][];
            meter_reconciliation: components["schemas"]["MeterReconciliation"] | null;
        };
        /** CaseSummary */
        CaseSummary: {
            /** Id */
            id: string;
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /**
             * Revision
             * @default 1
             */
            revision: number;
            /**
             * Steering Revision
             * @default 0
             */
            steering_revision: number;
            /**
             * Assignment Revision
             * @default 0
             */
            assignment_revision: number;
            /** Operator Direction */
            operator_direction?: ("clean" | "wait") | null;
            /** Operator Direction Id */
            operator_direction_id?: string | null;
            /** Asset Id */
            asset_id: string;
            /** Asset Path */
            asset_path: string[];
            /**
             * Category
             * @enum {string}
             */
            category: "equipment" | "reference" | "telemetry" | "meter" | "weather";
            /**
             * Stage
             * @enum {string}
             */
            stage: "triage" | "investigating" | "decision_ready" | "awaiting_work" | "work_in_progress" | "awaiting_verification" | "resolved" | "closed_unresolved";
            /** Onset Tick */
            onset_tick: number;
            /** Last Tick */
            last_tick: number;
            /** Title */
            title: string;
            /**
             * Evidence Quality
             * @enum {string}
             */
            evidence_quality: "usable" | "stale" | "missing" | "incomplete" | "inconclusive";
            /**
             * Owner Id
             * @default farm_manager
             */
            owner_id: string;
            /** Actor Id */
            actor_id: string;
            /** Causation Id */
            causation_id: string;
            /** Rules Version */
            rules_version: string;
            /** Reference Version */
            reference_version: string;
            /** Recurrence Of */
            recurrence_of?: string | null;
            /**
             * Recurrence From Prior Replay
             * @default false
             */
            recurrence_from_prior_replay: boolean;
            /** Budget Id */
            budget_id: string;
            /**
             * Physical Cap Usd
             * @default 800
             */
            physical_cap_usd: number;
            /** Weather Episode Id */
            weather_episode_id?: string | null;
            milestones: components["schemas"]["Milestones"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** CaseTask */
        CaseTask: {
            /** Id */
            id: string;
            /** Case Id */
            case_id: string;
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /** Causation Id */
            causation_id: string;
            /** Recipient */
            recipient: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "diagnostic" | "decision" | "verification_wait" | "recovery_interpretation" | "inspection_order" | "inspection_interpretation" | "inspection_synthesis";
            /**
             * State
             * @enum {string}
             */
            state: "ready" | "running" | "waiting" | "blocked" | "done" | "cancelled";
            /** Brief */
            brief: string;
            operator_request?: components["schemas"]["OperatorInvestigationRequest"] | null;
            /** Parent Id */
            parent_id?: string | null;
            /** Dependency Ids */
            dependency_ids?: string[];
            /** Deadline */
            deadline?: string | null;
            /** Result Contract */
            result_contract: string;
            /** Checkpoint */
            checkpoint?: string | null;
            /** Checkpoint Invalidated By */
            checkpoint_invalidated_by?: string | null;
            /** Wait Condition */
            wait_condition?: string | null;
            last_outcome?: components["schemas"]["TaskOutcome"] | null;
            assignee_account?: components["schemas"]["PlatformAssessment"] | null;
            inspection_account?: components["schemas"]["InspectionReport"] | null;
            /** Manager Trigger */
            manager_trigger?: ("reconsideration" | "operator_request" | "operator_review" | "escalation" | "inspection_synthesis") | null;
            /** Manager Review Source Id */
            manager_review_source_id?: string | null;
            /** Manager Repeat Assignment Id */
            manager_repeat_assignment_id?: string | null;
            /**
             * Manager Resume Pending
             * @default false
             */
            manager_resume_pending: boolean;
            /**
             * Inspection Resume Pending
             * @default false
             */
            inspection_resume_pending: boolean;
            runtime_observed?: components["schemas"]["PlatformObserved"] | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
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
        /** Comparison */
        Comparison: {
            /**
             * Version
             * @default export-counterfactual-v3
             */
            version: string;
            /** Horizon Hours */
            horizon_hours: number;
            /** Incurred Usd */
            incurred_usd: number;
            /** Options */
            options: components["schemas"]["OptionEstimate"][];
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
            config?: components["schemas"]["SnapshotConfig"] | components["schemas"]["InspectionImportConfig"] | components["schemas"]["SupabaseSetup"] | components["schemas"]["RemoteMCPSetup"] | null;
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
        /** ControlReceipt */
        ControlReceipt: {
            /** Case Id */
            case_id: string;
            /** Case Revision */
            case_revision: number;
            /** Steering Revision */
            steering_revision: number;
            /** Assignment Revision */
            assignment_revision: number;
            audit: components["schemas"]["SteeringAudit"];
        };
        /** CrewReport */
        CrewReport: {
            /** Available */
            available: boolean;
            /** Expected Revision */
            expected_revision?: number | null;
        };
        /** DecisionEstimate */
        DecisionEstimate: {
            /** Id */
            id: string;
            /**
             * Issued At Farm
             * Format: date-time
             */
            issued_at_farm: string;
            /** Case Revision */
            case_revision: number;
            comparison: components["schemas"]["Comparison"];
            /** Options */
            options: components["schemas"]["PlanningOption"][];
            /** Evidence Ids */
            evidence_ids: string[];
            forecast: components["schemas"]["PlanningForecast"] | null;
            /** Assumptions */
            assumptions: string[];
            /** Export Value Usd Per Kwh */
            export_value_usd_per_kwh: number;
            /** Repeating Profile */
            repeating_profile: components["schemas"]["Hour"][];
            /** Action Profiles */
            action_profiles?: {
                [key: string]: components["schemas"]["Hour"][];
            };
            /** Action Inputs */
            action_inputs: components["schemas"]["Action"][];
            /** Modeled Rain */
            modeled_rain: components["schemas"]["Rain"][];
            /** Remaining Simulated Case Usd */
            remaining_simulated_case_usd: number;
            /** Remaining Simulated Workspace Usd */
            remaining_simulated_workspace_usd: number;
            /**
             * Original Simulated Case Cap Usd
             * @default 800
             */
            original_simulated_case_cap_usd: number;
            /**
             * Original Simulated Replay Cap Usd
             * @default 2400
             */
            original_simulated_replay_cap_usd: number;
            /** Remaining Ai */
            remaining_ai: {
                [key: string]: number;
            };
        };
        /** DecisionOption */
        DecisionOption: {
            /**
             * Id
             * @enum {string}
             */
            id: "clean" | "wait" | "cancel";
            /** Label */
            label: string;
            /** Consequence */
            consequence: string;
        };
        /** DecisionTrigger */
        DecisionTrigger: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "reconsideration" | "inspection_result" | "verification_result" | "operator_review" | "closed";
            /** Due At Farm */
            due_at_farm: string | null;
            /** Cadence Version */
            cadence_version: string;
            /** Reconsider Minutes */
            reconsider_minutes: number;
            /** Source Task Id */
            source_task_id?: string | null;
        };
        /** DemoInspectionRequest */
        DemoInspectionRequest: {
            /** Command Id */
            command_id: string;
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /** Case Revision */
            case_revision: number;
            /**
             * Inspection Type
             * @enum {string}
             */
            inspection_type: "drone_rgb" | "drone_thermal" | "ground_visual" | "string_current_clamp" | "iv_curve_test" | "insulation_test" | "sensor_check" | "cleaning_test_section" | "cleaning_block" | "connector_repair" | "module_replace" | "inverter_reset" | "inverter_cooling_service" | "inverter_component_repair" | "sensor_recalibrate";
            /** Target Id */
            target_id: string;
            /**
             * Quantity
             * @default 1
             */
            quantity: number;
            /**
             * Expires In Farm Minutes
             * @default 120
             */
            expires_in_farm_minutes: number;
            /**
             * Queue If Busy
             * @default false
             */
            queue_if_busy: boolean;
        };
        /** DiagnosisStop */
        DiagnosisStop: {
            /** Run Id */
            run_id: string;
            /** Task Id */
            task_id: string;
        };
        /** EventPayload */
        EventPayload: {
            /** Farm Id */
            farm_id: string;
            replay?: components["schemas"]["ReplayClock"] | null;
            /** Run Id */
            run_id?: string | null;
            /** Case Id */
            case_id?: string | null;
            /** Causation Id */
            causation_id?: string | null;
            /** Asset Id */
            asset_id?: string | null;
            /** Inspection Transition */
            inspection_transition?: ("assigned" | "scheduled" | "rescheduled" | "attending" | "completed" | "returned" | "cancelled" | "failed" | "reasoning" | "stopped" | "resumed") | null;
            /** Inspection Job Id */
            inspection_job_id?: string | null;
            /** Inspection Assignment Id */
            inspection_assignment_id?: string | null;
            /** Manager Task Id */
            manager_task_id?: string | null;
            /** Manager Decision Id */
            manager_decision_id?: string | null;
            /** Steering Revision */
            steering_revision?: number | null;
            /** Assignment Revision */
            assignment_revision?: number | null;
        };
        /** EvidenceRef */
        EvidenceRef: {
            /** Id */
            id: string;
            /**
             * Source Id
             * @enum {string}
             */
            source_id: "synthetic-telemetry" | "field-ledger" | "manager-ledger" | "operations-group" | "operator-ledger";
            /** Evidence Kind */
            evidence_kind?: ("operator_report" | "simulated_observation" | "ledger_record") | null;
            /** Author Id */
            author_id: string;
            /** Asset Id */
            asset_id: string;
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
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
            tick: number;
            /** Case Revision */
            case_revision?: number | null;
            /** Evidence Ids */
            evidence_ids: string[];
            /** Version */
            version: string;
        };
        /** FarmEvent */
        FarmEvent: {
            /** Id */
            id: number;
            /** Workspace Id */
            workspace_id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "farm.seeded" | "resources.seeded" | "scenario.state_changed" | "scenario.skipped" | "farm.observed" | "field_ops.run" | "case.opened" | "case.evidence_added" | "case.diagnostic_activity" | "case.inspection_changed" | "case.manager_decision" | "case.steering_changed" | "case.operator_request" | "conversation.activity" | "farm.operational_fact" | "portfolio.changed" | "case.verification_registered" | "case.verification_started" | "case.verification_evidence" | "case.verification_window_ready" | "case.verification_window_expired" | "case.verification_window_scenario_ended";
            /**
             * Audience
             * @enum {string}
             */
            audience: "workspace" | "operator" | "alice" | "bob";
            /**
             * Source Id
             * @enum {string}
             */
            source_id: "farm-topology" | "synthetic-telemetry" | "field-resources" | "field-ops-fixtures" | "inspection-media" | "operations-group" | "vsf-platform";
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
            /** Payload */
            payload: components["schemas"]["EventPayload"] | components["schemas"]["RecoveryEventPayload"] | components["schemas"]["FieldOpsRun"] | components["schemas"]["CaptureFieldOpsRun"] | components["schemas"]["ChatEvent"] | components["schemas"]["OperationalFactEvent"] | components["schemas"]["PortfolioEvent"];
        };
        /** FarmReport */
        FarmReport: {
            /** Id */
            id: string;
            /** Run Id */
            run_id: string;
            /** Context Epoch */
            context_epoch: number;
            /**
             * Kind
             * @enum {string}
             */
            kind: "daily" | "on_demand";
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
            /** Actor Id */
            actor_id: string;
            /**
             * Audience
             * @default workspace
             * @constant
             */
            audience: "workspace";
            /** Explanation Task Id */
            explanation_task_id?: string | null;
            /**
             * From Farm
             * Format: date-time
             */
            from_farm: string;
            /**
             * Through Farm
             * Format: date-time
             */
            through_farm: string;
            /** Unresolved Count */
            unresolved_count: number;
            /** Case Count */
            case_count: number;
            /** Case Outcomes */
            case_outcomes: components["schemas"]["CaseOutcome"][];
            /** Charged Work Usd */
            charged_work_usd: number;
            /** Charged Job Count */
            charged_job_count: number;
            /** Work Evidence */
            work_evidence: components["schemas"]["WorkCharge"][];
            /** Limitations */
            limitations: string[];
        };
        /** FarmSnapshot */
        FarmSnapshot: {
            /** Revision */
            revision: number;
            asset: components["schemas"]["Asset"];
            /** Ancestry */
            ancestry: components["schemas"]["Asset"][];
            /** Children */
            children: components["schemas"]["Asset"][];
            /** Map Peers */
            map_peers: components["schemas"]["Asset"][];
            capacity: components["schemas"]["Capacity"];
            site: components["schemas"]["Site"];
            /** Counts */
            counts: {
                [key: string]: number;
            };
            /** Export Meter Id */
            export_meter_id: string;
            /** Resources */
            resources: components["schemas"]["Resource"][];
            /** Observations */
            observations: components["schemas"]["Observation"][];
            /** Imported Observations */
            imported_observations?: components["schemas"]["ImportedObservation"][];
            replay?: components["schemas"]["ReplayClock"] | null;
        };
        /** FieldOpsRun */
        FieldOpsRun: {
            /** Id */
            id: string;
            /** Trace Id */
            trace_id: string;
            /**
             * Agent Id
             * @default field_ops_manager
             * @constant
             */
            agent_id: "field_ops_manager";
            /** Evidence Ids */
            evidence_ids: string[];
            /**
             * Revision
             * @default 1
             */
            revision: number;
            /**
             * Status
             * @default running
             * @enum {string}
             */
            status: "running" | "stopping" | "completed" | "failed" | "blocked" | "stopped" | "timed_out";
            /**
             * Started At
             * Format: date-time
             */
            started_at: string;
            /** Finished At */
            finished_at: string | null;
            /**
             * Observation
             * @default
             */
            observation: string;
            /**
             * Delta Count
             * @default 0
             */
            delta_count: number;
            /** Problem */
            problem: string | null;
            /** Tool Call Id */
            tool_call_id: string | null;
            /** Requests */
            requests: components["schemas"]["ModelRequestReceipt"][];
            usage: components["schemas"]["FieldOpsUsage"];
            /**
             * Context
             * @default standalone_fixture
             * @constant
             */
            context: "standalone_fixture";
            /**
             * Fixture Id
             * @enum {string}
             */
            fixture_id: "F-017" | "F-041";
        };
        /** FieldOpsUsage */
        FieldOpsUsage: {
            /**
             * Requests
             * @default 0
             */
            requests: number;
            /**
             * Input Tokens
             * @default 0
             */
            input_tokens: number;
            /**
             * Output Tokens
             * @default 0
             */
            output_tokens: number;
            /**
             * Total Tokens
             * @default 0
             */
            total_tokens: number;
            /**
             * Complete
             * @default true
             */
            complete: boolean;
            /** Billed Cost Usd */
            billed_cost_usd: number | null;
        };
        /** Fixture */
        Fixture: {
            /**
             * Id
             * @enum {string}
             */
            id: "F-017" | "F-041";
            /**
             * Asset Id
             * @default B02-I03-M04-S01
             */
            asset_id: string;
            /**
             * Source Id
             * @default field-ops-fixtures
             * @constant
             */
            source_id: "field-ops-fixtures";
            /**
             * Captured At
             * @default 2026-12-02T09:00:00+08:00
             */
            captured_at: string;
            /**
             * Capture View
             * @default overhead
             * @constant
             */
            capture_view: "overhead";
            /**
             * Provenance
             * @default synthetic_fixture
             * @constant
             */
            provenance: "synthetic_fixture";
            /** Frames */
            frames: components["schemas"]["Frame"][];
        };
        /** FootprintBounds */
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
        /** Frame */
        Frame: {
            /** Id */
            id: string;
            /**
             * Modality
             * @enum {string}
             */
            modality: "RGB" | "IR";
            /**
             * Media Type
             * @enum {string}
             */
            media_type: "image/jpeg" | "image/png";
            /**
             * Width Px
             * @default 480
             */
            width_px: number;
            /**
             * Height Px
             * @default 320
             */
            height_px: number;
            /**
             * Roi
             * @default [
             *       0,
             *       0,
             *       480,
             *       320
             *     ]
             */
            roi: [
                number,
                number,
                number,
                number
            ];
            /** Radiometry */
            radiometry?: null;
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
        /** Geometry */
        Geometry: {
            rgb_wide: components["schemas"]["FrameGeometry"];
            rgb_detail: components["schemas"]["FrameGeometry"];
            ir_wide?: components["schemas"]["FrameGeometry"] | null;
            ir_detail?: components["schemas"]["FrameGeometry"] | null;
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
        /** Hour */
        Hour: {
            /** Available Kw */
            available_kw: number | null;
            /** Recoverable Kw */
            recoverable_kw: number | null;
            /** Inverter Kw */
            inverter_kw: number | null;
            /** Export Kw */
            export_kw: number | null;
            /** Curtailment Kw */
            curtailment_kw: number | null;
            /** Target Export Contribution Kw */
            target_export_contribution_kw?: number | null;
            /**
             * Inverter Recovery
             * @default []
             */
            inverter_recovery: components["schemas"]["InverterRecovery"][];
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
        /** Hypothesis */
        Hypothesis: {
            /** Id */
            id: string;
            /** Cause */
            cause: string;
            /** Asset Id */
            asset_id: string;
            /**
             * State
             * @enum {string}
             */
            state: "proposed" | "supported" | "refuted" | "inconclusive";
            /** Evidence For */
            evidence_for: string[];
            /** Evidence Against */
            evidence_against: string[];
            /** Limitations */
            limitations: string[];
            /** Next Discriminating Test */
            next_discriminating_test: string | null;
            /** Author Id */
            author_id: string;
            /** Revision */
            revision: number;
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
            target_footprint: components["schemas"]["FootprintBounds"];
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
        /** ImportedObservation */
        ImportedObservation: {
            /** Id */
            id: string;
            /** Source Id */
            source_id: string;
            /** Source Name */
            source_name: string;
            /** Configuration Revision */
            configuration_revision: number;
            /** Row */
            row: number;
            /** Asset Id */
            asset_id: string;
            /**
             * Metric
             * @enum {string}
             */
            metric: "power_ac" | "energy_ac" | "voltage_dc" | "current_dc" | "irradiance" | "temperature" | "wind_speed" | "rainfall";
            /** Value */
            value: number | null;
            /** Unit */
            unit: string;
            /** Original Unit */
            original_unit: string;
            /** Original Value */
            original_value: number | null;
            /**
             * Source Kind
             * @default snapshot
             * @constant
             */
            source_kind: "snapshot";
            /**
             * Provenance
             * @enum {string}
             */
            provenance: "operator_upload" | "synthetic" | "public";
            /** Source Reference */
            source_reference: string;
            /**
             * Quality
             * @enum {string}
             */
            quality: "good" | "missing" | "stale";
            /** Reported Quality */
            reported_quality?: ("good" | "missing" | "stale") | null;
            /**
             * Measured At
             * Format: date-time
             */
            measured_at: string;
            /** Measured At Original */
            measured_at_original: string;
            /** Captured At */
            captured_at?: string | null;
            /** Captured At Original */
            captured_at_original?: string | null;
            /** Timezone */
            timezone?: string | null;
            /**
             * Retrieved At
             * Format: date-time
             */
            retrieved_at: string;
            /**
             * Fresh Until
             * Format: date-time
             */
            fresh_until: string;
        };
        /** InspectionAssignment */
        InspectionAssignment: {
            /** Id */
            id: string;
            /**
             * Version
             * @default 1
             * @constant
             */
            version: 1;
            /**
             * Origin
             * @default controlled_demo
             * @enum {string}
             */
            origin: "controlled_demo" | "farm_manager";
            /** Authorized By */
            authorized_by: string;
            /** Case Id */
            case_id: string;
            /** Run Id */
            run_id: string;
            /** Context Epoch */
            context_epoch: number;
            /** Target Ids */
            target_ids: string[];
            /** Allowed Types */
            allowed_types: ("drone_rgb" | "drone_thermal" | "ground_visual" | "string_current_clamp" | "iv_curve_test" | "insulation_test" | "sensor_check" | "cleaning_test_section" | "cleaning_block" | "connector_repair" | "module_replace" | "inverter_reset" | "inverter_cooling_service" | "inverter_component_repair" | "sensor_recalibrate")[];
            /** Quantity Cap */
            quantity_cap: number;
            /** Cost Cap Usd */
            cost_cap_usd: number;
            /**
             * Expires At Farm
             * Format: date-time
             */
            expires_at_farm: string;
            /** Objective */
            objective: string;
            /**
             * Queue If Busy
             * @default false
             */
            queue_if_busy: boolean;
            /** Case Revision */
            case_revision?: number | null;
            /** Replay Version */
            replay_version?: number | null;
            /** Quote Version */
            quote_version?: number | null;
            /** Evidence Condition */
            evidence_condition?: string | null;
            /** Completion Condition */
            completion_condition?: string | null;
            repeat_basis?: components["schemas"]["InspectionRepeatBasis"] | null;
            /** Recovery Contract Id */
            recovery_contract_id?: string | null;
            /** Recovery Contract Version */
            recovery_contract_version?: number | null;
        };
        /** InspectionCaseView */
        InspectionCaseView: {
            /** Assignments */
            assignments: components["schemas"]["InspectionAssignment"][];
            /** Jobs */
            jobs: components["schemas"]["InspectionJob"][];
            /** Calendar */
            calendar: components["schemas"]["ResourceAvailability"][];
            /** Options */
            options: components["schemas"]["InspectionOption"][];
            /** Case Cap Usd */
            case_cap_usd: number;
            /** Replay Cap Usd */
            replay_cap_usd: number;
            /** Incurred Case Usd */
            incurred_case_usd: number;
            /** Reserved Case Usd */
            reserved_case_usd: number;
            /** Remaining Case Usd */
            remaining_case_usd: number;
            /** Remaining Replay Usd */
            remaining_replay_usd: number;
        };
        /** InspectionClaim */
        InspectionClaim: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "surface_deposit_like" | "surface_shadow_like" | "surface_damage_like" | "surface_no_distinct_pattern" | "thermal_pattern" | "thermal_readings" | "current_readings" | "current_difference" | "inverter_test_readings" | "iv_readings" | "connector_seating" | "module_test_readings" | "insulation_readings" | "reference_readings" | "reference_difference" | "uncertain";
            /** Asset Ids */
            asset_ids: string[];
        };
        /** InspectionControl */
        InspectionControl: {
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
        };
        /** InspectionEvidence */
        InspectionEvidence: {
            /** Id */
            id: string;
            /**
             * Source Id
             * @enum {string}
             */
            source_id: "inspection-media" | "synthetic-telemetry";
            /**
             * Captured At Farm
             * Format: date-time
             */
            captured_at_farm: string;
            /**
             * Quality
             * @enum {string}
             */
            quality: "usable" | "inconclusive" | "unavailable";
            /** Covered Asset Ids */
            covered_asset_ids: string[];
            /** Conditions */
            conditions?: components["schemas"]["InspectionReading"][];
            /** Readings */
            readings?: components["schemas"]["InspectionReading"][];
            /** Limitations */
            limitations: string[];
            capture?: components["schemas"]["SurveyCapture"] | null;
            /** Comparison Capture Id */
            comparison_capture_id?: string | null;
            /** Reference Pairs */
            reference_pairs?: components["schemas"]["ReferencePair"][];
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
        /** InspectionJob */
        InspectionJob: {
            /** Id */
            id: string;
            /** Case Id */
            case_id: string;
            /** Run Id */
            run_id: string;
            /** Assignment Id */
            assignment_id: string;
            /** Action Id */
            action_id: string;
            /** Target Id */
            target_id: string;
            quote: components["schemas"]["InspectionQuote"];
            /**
             * Requested By
             * @default field_ops_manager
             * @constant
             */
            requested_by: "field_ops_manager";
            /**
             * Status
             * @default scheduled
             * @enum {string}
             */
            status: "scheduled" | "attending" | "completed" | "failed" | "cancelled";
            /** Reserved Usd */
            reserved_usd: number;
            /**
             * Charged Usd
             * @default 0
             */
            charged_usd: number;
            /**
             * Starts At Farm
             * Format: date-time
             */
            starts_at_farm: string;
            /**
             * Due At Farm
             * Format: date-time
             */
            due_at_farm: string;
            /** Attended At Farm */
            attended_at_farm?: string | null;
            /** Completed At Farm */
            completed_at_farm?: string | null;
            /** Returned At Farm */
            returned_at_farm?: string | null;
            evidence?: components["schemas"]["InspectionEvidence"] | null;
            /** Problem */
            problem?: string | null;
            /** Recovery Problem */
            recovery_problem?: string | null;
            /** Recovery Contract Id */
            recovery_contract_id?: string | null;
            /** Recovery Contract Version */
            recovery_contract_version?: number | null;
            /**
             * Quantity
             * @default 1
             */
            quantity: number;
            /**
             * Assignment Version
             * @default 1
             */
            assignment_version: number;
            /** Case Revision */
            case_revision?: number | null;
            /** Replay Version */
            replay_version?: number | null;
            service_comparison?: components["schemas"]["ServiceComparison"] | null;
        };
        /** InspectionOption */
        InspectionOption: {
            /** Target Id */
            target_id: string;
            quote: components["schemas"]["InspectionQuote"];
        };
        /** InspectionQuote */
        InspectionQuote: {
            /**
             * Version
             * @default 1
             * @constant
             */
            version: 1;
            /**
             * Inspection Type
             * @enum {string}
             */
            inspection_type: "drone_rgb" | "drone_thermal" | "ground_visual" | "string_current_clamp" | "iv_curve_test" | "insulation_test" | "sensor_check" | "cleaning_test_section" | "cleaning_block" | "connector_repair" | "module_replace" | "inverter_reset" | "inverter_cooling_service" | "inverter_component_repair" | "sensor_recalibrate";
            /** Label */
            label: string;
            /** Target Unit */
            target_unit: string;
            /** Farm Minutes */
            farm_minutes: number;
            /** Cost Usd */
            cost_usd: number;
            /**
             * Resource
             * @enum {string}
             */
            resource: "drone" | "crew";
            /**
             * Isolation
             * @default false
             */
            isolation: boolean;
            /** Observes */
            observes: string;
            /** Limitations */
            limitations: string;
            /** Id */
            readonly id: string;
        };
        /** InspectionReading */
        InspectionReading: {
            /** Asset Id */
            asset_id: string;
            /** Channel */
            channel: string;
            /** Unit */
            unit: string;
            /** Value */
            value: number | string | null;
            /**
             * Quality
             * @default usable
             * @enum {string}
             */
            quality: "usable" | "inconclusive" | "unavailable";
            /** Source Quality */
            source_quality?: ("good" | "fixture" | "stale" | "missing" | "not_instrumented") | null;
            /** Observed At Farm */
            observed_at_farm?: string | null;
        };
        /** InspectionRepeatBasis */
        InspectionRepeatBasis: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "operator_authorization" | "changed_irradiance" | "recurrent_trip";
            /** Prior Assignment Id */
            prior_assignment_id: string;
            /** Previous Poa W M2 */
            previous_poa_w_m2?: number | null;
            /** Current Poa W M2 */
            current_poa_w_m2?: number | null;
        };
        /** InspectionReport */
        InspectionReport: {
            /** Evidence Id */
            evidence_id: string;
            /** Observation */
            observation: string;
            /** Limitations */
            limitations: string;
            /** Next Evidence */
            next_evidence: string;
            /** Disposition */
            disposition?: ("scoped_observation" | "inconclusive") | null;
            /** Claims */
            claims?: components["schemas"]["InspectionClaim"][] | null;
        };
        /** InspectionResume */
        InspectionResume: {
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /** Stop Generation */
            stop_generation: string;
        };
        /** InverterRecovery */
        InverterRecovery: {
            /** Baseline Kw */
            baseline_kw: number;
            /** Cap Kw */
            cap_kw: number;
            /** Loss Kw */
            loss_kw: number;
        };
        /** IrradiancePlane */
        IrradiancePlane: {
            /** Tilt Deg */
            tilt_deg: number;
            /** Azimuth Deg */
            azimuth_deg: number;
        };
        /** MCPCapability */
        MCPCapability: {
            /** Name */
            name: string;
            /** Reviewed */
            reviewed: boolean;
        };
        /** ManagerAuthorization */
        ManagerAuthorization: {
            /** Target Id */
            target_id: string;
            /** Quantity */
            quantity: number;
            /** Quote Version */
            quote_version: number;
            /** Cost Cap Usd */
            cost_cap_usd: number;
            /** Expires In Farm Minutes */
            expires_in_farm_minutes: number;
            /** Case Revision */
            case_revision: number;
            /** Recovery Contract Id */
            recovery_contract_id: string | null;
        };
        /** ManagerDecision */
        ManagerDecision: {
            /** Option Id */
            option_id: string;
            /** Estimate Id */
            estimate_id: string;
            /** Evidence Ids */
            evidence_ids: string[];
            /** Rationale */
            rationale: string;
            /** Unresolved Questions */
            unresolved_questions: string[];
            authorization: components["schemas"]["ManagerAuthorization"] | null;
            /** Id */
            id: string;
            /**
             * Author Id
             * @default farm_manager
             * @constant
             */
            author_id: "farm_manager";
            /** Task Id */
            task_id: string;
            /**
             * Decided At Farm
             * Format: date-time
             */
            decided_at_farm: string;
            estimate: components["schemas"]["DecisionEstimate"];
            chosen: components["schemas"]["PlanningOption"];
            next_trigger: components["schemas"]["DecisionTrigger"];
            /** Assignment Id */
            assignment_id: string | null;
        };
        /** ManagerRequest */
        ManagerRequest: {
            /** Command Id */
            command_id: string;
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /** Case Revision */
            case_revision: number;
            /** Repeat Assignment Id */
            repeat_assignment_id?: string | null;
        };
        /** ManagerResume */
        ManagerResume: {
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /** Stop Generation */
            stop_generation: string;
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
        /** MeterReconciliation */
        MeterReconciliation: {
            /** Tick */
            tick: number;
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
            /**
             * State
             * @enum {string}
             */
            state: "consistent" | "incomplete" | "discrepant";
            /** Covered Inverters */
            covered_inverters: number;
            /** Total Inverters */
            total_inverters: number;
            /** Missing Inverter Ids */
            missing_inverter_ids: string[];
            /** Measured Export Kw */
            measured_export_kw: number | null;
            /** Expected Export Kw */
            expected_export_kw: number | null;
            /** Residual Fraction */
            residual_fraction: number | null;
            /** Interval Start Farm */
            interval_start_farm?: string | null;
            /** Meter Quality */
            meter_quality?: string | null;
            /** Inverter Exclusions */
            inverter_exclusions?: {
                [key: string]: string;
            };
        };
        /** Milestones */
        Milestones: {
            /**
             * Detected At
             * Format: date-time
             */
            detected_at: string;
            /** Attended At */
            attended_at?: string | null;
            /** Work Completed At */
            work_completed_at?: string | null;
            /** Returned To Service At */
            returned_to_service_at?: string | null;
            /** Verified Outcome At */
            verified_outcome_at?: string | null;
        };
        /** ModelRequestReceipt */
        ModelRequestReceipt: {
            /** Model */
            model: string;
            /** Effort */
            effort: string;
            /** Service Tier Requested */
            service_tier_requested: string | null;
            /** Max Output Tokens */
            max_output_tokens: number;
            /** Input Token Ceiling */
            input_token_ceiling: number;
            /**
             * Input Path
             * @enum {string}
             */
            input_path: "selection" | "mcp_tool_output";
            /** Images */
            images: components["schemas"]["ImageReceipt"][];
            /** Tool Call Id */
            tool_call_id: string | null;
            /** Http Status */
            http_status: number | null;
            /** Response Status */
            response_status: string | null;
            /** Response Id */
            response_id: string | null;
            /** Model Returned */
            model_returned: string | null;
            /** Service Tier Returned */
            service_tier_returned: string | null;
            /** Input Tokens */
            input_tokens: number | null;
            /** Output Tokens */
            output_tokens: number | null;
            /** Total Tokens */
            total_tokens: number | null;
            /** Cached Input Tokens */
            cached_input_tokens: number | null;
            /** Reasoning Tokens */
            reasoning_tokens: number | null;
        };
        /** Observation */
        Observation: {
            /** Id */
            id: string;
            /** Asset Id */
            asset_id: string;
            /** Channel */
            channel: string;
            /** Label */
            label: string;
            /** Value */
            value: number | string | null;
            /**
             * Unit
             * @enum {string}
             */
            unit: "V" | "A" | "kW" | "kWh" | "°C" | "W/m²" | "m/s" | "mm" | "state";
            /**
             * Source Id
             * @constant
             */
            source_id: "synthetic-telemetry";
            /**
             * Provenance
             * @enum {string}
             */
            provenance: "synthetic" | "unavailable";
            /**
             * Quality
             * @enum {string}
             */
            quality: "fixture" | "good" | "missing" | "stale" | "not_instrumented";
            /** Observed At Farm */
            observed_at_farm: string | null;
            /** Arrived At */
            arrived_at: string | null;
            /** Interval Start Farm */
            interval_start_farm?: string | null;
            /** Scheduled At Farm */
            scheduled_at_farm?: string | null;
            irradiance_plane?: components["schemas"]["IrradiancePlane"] | null;
            /** Calibration Group */
            calibration_group?: string | null;
        };
        /** ObservationFrame */
        ObservationFrame: {
            /** Tick */
            tick: number;
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
            /** Solar Time */
            solar_time: string;
            /** Observations */
            observations: components["schemas"]["Observation"][];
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
        /** OperationalFactEvent */
        OperationalFactEvent: {
            fact: components["schemas"]["OperationalFact"];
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
        /** OperatorChoice */
        OperatorChoice: {
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /** Case Revision */
            case_revision: number;
            /** Steering Revision */
            steering_revision: number;
            /** Command Id */
            command_id: string;
            /** Request Id */
            request_id: string;
            /** Request Revision */
            request_revision: number;
            /**
             * Choice
             * @enum {string}
             */
            choice: "clean" | "wait" | "cancel";
        };
        /** OperatorInvestigationRequest */
        OperatorInvestigationRequest: {
            /** Message Id */
            message_id: string;
            /** Actor Id */
            actor_id: string;
            /** Asset Id */
            asset_id: string;
            /** Question */
            question: string;
            /** Truncated */
            truncated: boolean;
        };
        /** OperatorRequest */
        OperatorRequest: {
            /** Id */
            id: string;
            /**
             * State
             * @enum {string}
             */
            state: "pending" | "answered" | "cancelled";
            /** Revision */
            revision: number;
            /** Reason */
            reason: string;
            /**
             * Operator Id
             * @default alice
             * @constant
             */
            operator_id: "alice";
            /** Options */
            options: components["schemas"]["DecisionOption"][];
            /** Instruction Ids */
            instruction_ids: string[];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Decided At */
            decided_at?: string | null;
            /** Decided By */
            decided_by?: "alice" | null;
            /** Choice */
            choice?: ("clean" | "wait" | "cancel") | null;
            /** Assignment Revision */
            assignment_revision?: number | null;
        };
        /** OptionEstimate */
        OptionEstimate: {
            /** Id */
            id: string;
            /**
             * Missing Fields
             * @default []
             */
            missing_fields: string[];
            /** Physical Recovery Kwh */
            physical_recovery_kwh?: number | null;
            /** Recoverable Export Kwh */
            recoverable_export_kwh?: number | null;
            /** Downtime Export Kwh */
            downtime_export_kwh?: number | null;
            /** Downtime Cost Usd */
            downtime_cost_usd?: number | null;
            /** Export Value Usd */
            export_value_usd?: number | null;
            /** Future Cost Usd */
            future_cost_usd?: number | null;
            /** Net Usd */
            net_usd?: number | null;
            /** Net Range Usd */
            net_range_usd?: [
                number,
                number
            ] | null;
            /** Rain Sensitivity Usd */
            rain_sensitivity_usd?: [
                number,
                number
            ] | null;
            /** Break Even Hour */
            break_even_hour?: number | null;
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
            calculation: components["schemas"]["RecoveryCalculation"];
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
        /** PlanningForecast */
        PlanningForecast: {
            /** Source Id */
            source_id: string;
            /**
             * Issued At
             * Format: date-time
             */
            issued_at: string;
            /**
             * Valid Through
             * Format: date-time
             */
            valid_through: string;
            /**
             * Quality
             * @enum {string}
             */
            quality: "usable" | "uncertain";
            /**
             * Rain
             * @default []
             */
            rain: components["schemas"]["PublishedRain"][];
        };
        /** PlanningOption */
        PlanningOption: {
            /** Id */
            id: string;
            /** Label */
            label: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "wait" | "request_evidence" | "escalate" | "close" | "inspection" | "restoration";
            /** Target Id */
            target_id?: string | null;
            /** Action */
            action?: string | null;
            /** Quote Version */
            quote_version?: number | null;
            /** Quote Usd */
            quote_usd?: number | null;
            /** Duration Minutes */
            duration_minutes?: number | null;
            /** Resource Delay Minutes */
            resource_delay_minutes?: number | null;
            /**
             * Implemented
             * @default true
             */
            implemented: boolean;
            /** Unavailable Reason */
            unavailable_reason?: string | null;
            /** Benefit Hours */
            benefit_hours?: number | null;
            /** Evidence Condition */
            evidence_condition?: string | null;
            /** Recovery Contract Id */
            recovery_contract_id?: string | null;
            /** Closure Evidence Ids */
            closure_evidence_ids?: string[] | null;
        };
        /** PlatformAssessment */
        PlatformAssessment: {
            /**
             * Disposition
             * @enum {string}
             */
            disposition: "assessed" | "inconclusive";
            /** Findings */
            findings: string;
            /** Hypotheses */
            hypotheses: components["schemas"]["CandidateHypothesis"][];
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
        /** PortableIrradianceReading */
        PortableIrradianceReading: {
            /** Source Id */
            source_id: string;
            /** Observed At Farm */
            observed_at_farm: string | null;
            /** Arrived At */
            arrived_at: string | null;
            /** Value */
            value: number | null;
            /**
             * Quality
             * @enum {string}
             */
            quality: "good" | "missing" | "suspect";
        };
        /** PortfolioCommand */
        PortfolioCommand: {
            /** Command Id */
            command_id: string;
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
        };
        /** PortfolioEvent */
        PortfolioEvent: {
            /** Conversation Id */
            conversation_id: string;
            /** Run Id */
            run_id: string;
            /** Context Epoch */
            context_epoch: number;
            /** Record Id */
            record_id: string;
            /**
             * Record Kind
             * @enum {string}
             */
            record_kind: "priority" | "daily" | "on_demand" | "schedule";
            /** Actor Id */
            actor_id: string;
        };
        /** PortfolioView */
        PortfolioView: {
            /** Run Id */
            run_id: string;
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
            priority?: components["schemas"]["PriorityRecord"] | null;
            /**
             * Priority Stale
             * @default false
             */
            priority_stale: boolean;
            /** Reports */
            reports: components["schemas"]["FarmReport"][];
            /** Schedule Changes */
            schedule_changes: components["schemas"]["ScheduleRecord"][];
            /** Recent Cases */
            recent_cases: components["schemas"]["CaseSummary"][];
            /** Calendar */
            calendar?: components["schemas"]["ResourceCalendar"][] | null;
        };
        /** Position */
        Position: {
            /** X */
            x: number;
            /** Y */
            y: number;
            /** Width */
            width: number;
            /** Height */
            height: number;
            /** Row Id */
            row_id: string | null;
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
        /** PriorityRecord */
        PriorityRecord: {
            /** Id */
            id: string;
            /** Run Id */
            run_id: string;
            /** Context Epoch */
            context_epoch: number;
            /**
             * Kind
             * @default priority
             * @constant
             */
            kind: "priority";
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
            /** Actor Id */
            actor_id: string;
            /**
             * Audience
             * @default workspace
             * @constant
             */
            audience: "workspace";
            /** Explanation Task Id */
            explanation_task_id?: string | null;
            /**
             * Trigger
             * @enum {string}
             */
            trigger: "material_evidence" | "cadence" | "schedule" | "operator";
            /**
             * Next Review At Farm
             * Format: date-time
             */
            next_review_at_farm: string;
            /** Case Count */
            case_count: number;
            /** Cases */
            cases: components["schemas"]["CasePriority"][];
            /** Ranked Options */
            ranked_options: components["schemas"]["RankedOption"][];
            /** Ranked Reservations */
            ranked_reservations: components["schemas"]["RankedOption"][];
            /** Other Options */
            other_options: components["schemas"]["RankedOption"][];
            /** Original Replay Cap Usd */
            original_replay_cap_usd: number;
            /** Remaining Replay Usd */
            remaining_replay_usd: number;
            /** Limitations */
            limitations: string[];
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
        /** ProfileCheckpoint */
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
            case_microusd: number;
            /** Workspace Microusd */
            workspace_microusd: number;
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
        /** PublishedRain */
        PublishedRain: {
            /**
             * At Farm
             * Format: date-time
             */
            at_farm: string;
            /** Partial Cleaning */
            partial_cleaning: [
                number,
                number,
                number
            ];
        };
        /** Rain */
        Rain: {
            /** Hour */
            hour: number;
            /** Cleaning Fraction */
            cleaning_fraction: [
                number,
                number,
                number
            ];
        };
        /** RankedOption */
        RankedOption: {
            /** Case Id */
            case_id: string;
            /** Asset Id */
            asset_id: string;
            /** Estimate Id */
            estimate_id?: string | null;
            /** Estimate Issued At Farm */
            estimate_issued_at_farm?: string | null;
            /** Option Id */
            option_id: string;
            /** Label */
            label: string;
            economics?: components["schemas"]["OptionEstimate"] | null;
            /** Delay Minutes */
            delay_minutes?: number | null;
            /** Benefit Hours */
            benefit_hours?: number | null;
            /** Comparison Horizon Hours */
            comparison_horizon_hours?: number | null;
            /** Comparison Version */
            comparison_version?: string | null;
            /** Blocked Reason */
            blocked_reason?: string | null;
            /**
             * Assumptions
             * @default []
             */
            assumptions: string[];
        };
        /** RecoveryCalculation */
        RecoveryCalculation: {
            /** Id */
            id: string;
            /** Version */
            version: string;
            /** Pi Ref */
            pi_ref: number | null;
            /** Pi Before */
            pi_before: number | null;
            /** Pi After */
            pi_after: number | null;
            /** Deficit */
            deficit?: number | null;
            /** Gain */
            gain?: number | null;
            /** Allowed Residual */
            allowed_residual?: number | null;
            /** Residual */
            residual?: number | null;
            /** Restored Fraction */
            restored_fraction?: number | null;
            /** Minimum Gain */
            minimum_gain?: number | null;
            /** Tau */
            tau?: number | null;
            /** Deficit Noise */
            deficit_noise?: number | null;
            /** Healthy Scatter */
            healthy_scatter: number | null;
            /** N Eff Ref */
            n_eff_ref: number;
            /** N Eff Pre */
            n_eff_pre: number;
            /** N Eff Post */
            n_eff_post: number;
        };
        /** RecoveryCheck */
        RecoveryCheck: {
            /** Id */
            id: string;
            /** Check */
            check: string;
            /** Run Id */
            run_id: string;
            /** Asset Id */
            asset_id: string;
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
            /**
             * Outcome
             * @enum {string}
             */
            outcome: "pass" | "fail";
            /** Evidence Id */
            evidence_id: string;
        };
        /** RecoveryComponentProtocol */
        RecoveryComponentProtocol: {
            /** Check */
            check: string;
            /** Unit */
            unit: string;
            /** Lower */
            lower: number;
            /** Upper */
            upper: number;
        };
        /** RecoveryContract */
        RecoveryContract: {
            /** Id */
            id: string;
            /** Case Id */
            case_id: string;
            /** Run Id */
            run_id: string;
            /** Version */
            version: number;
            /**
             * Registered At
             * Format: date-time
             */
            registered_at: string;
            /**
             * Registered By
             * @enum {string}
             */
            registered_by: "platform_engineer" | "trusted_adapter";
            /** Registration Task Id */
            registration_task_id?: string | null;
            draft: components["schemas"]["RecoveryDraft"];
            criteria: components["schemas"]["RecoveryCriteria"];
            /**
             * Calculation Version
             * @default d4-matched-mean-v1
             * @enum {string}
             */
            calculation_version: "d4-matched-mean-v1" | "d4-matched-mean-v2";
            /** Poa Anchor Wm2 */
            poa_anchor_wm2?: number | null;
            /** Episode Onset At */
            episode_onset_at?: string | null;
            /**
             * Effective Sample Recipe
             * @default one-per-correlation-group-and-time-bucket-v1
             * @constant
             */
            effective_sample_recipe: "one-per-correlation-group-and-time-bucket-v1";
            /** Sources */
            sources: components["schemas"]["RecoverySource"][];
            /** Component Checks */
            component_checks: string[];
            /** Pre Evidence */
            pre_evidence: components["schemas"]["SampleEligibility"][];
            /** Pi Ref */
            pi_ref: number | null;
            /** Pi Before */
            pi_before: number | null;
            /** Deficit */
            deficit: number | null;
            /** Deficit Noise */
            deficit_noise: number | null;
            /** Healthy Scatter */
            healthy_scatter: number | null;
            /** N Eff Ref */
            n_eff_ref: number;
            /** N Eff Pre */
            n_eff_pre: number;
            /** Limitations */
            limitations: string[];
        };
        /** RecoveryCriteria */
        RecoveryCriteria: {
            /**
             * Version
             * @default d4-demo-v1
             */
            version: string;
            /**
             * Pre Samples
             * @default 10
             */
            pre_samples: number;
            /**
             * Post Samples
             * @default 15
             */
            post_samples: number;
            /**
             * Reference Samples
             * @default 10
             */
            reference_samples: number;
            /**
             * Settling Minutes
             * @default 5
             */
            settling_minutes: number;
            /**
             * Expiry Minutes
             * @default 1440
             */
            expiry_minutes: number;
            /**
             * Minimum Poa
             * @default 300
             */
            minimum_poa: number;
            /**
             * Maximum Poa Difference
             * @default 150
             */
            maximum_poa_difference: number;
            /**
             * Minimum Restored
             * @default 0.8
             */
            minimum_restored: number;
            /**
             * Reference Residual Fraction
             * @default 0.02
             */
            reference_residual_fraction: number;
            /**
             * Deficit Residual Fraction
             * @default 0.2
             */
            deficit_residual_fraction: number;
            /**
             * Residual Noise Floor
             * @default 0.02
             */
            residual_noise_floor: number;
            /**
             * Minimum Gain Floor
             * @default 0.03
             */
            minimum_gain_floor: number;
            /**
             * Scatter Multiplier
             * @default 3
             */
            scatter_multiplier: number;
            /**
             * Independence Minutes
             * @default 1
             */
            independence_minutes: number;
            /**
             * Consistency Tolerance
             * @default 0.03
             */
            consistency_tolerance: number;
        };
        /** RecoveryDraft */
        RecoveryDraft: {
            /** Asset Id */
            asset_id: string;
            /**
             * Measurement
             * @enum {string}
             */
            measurement: "ac_pi" | "dc_pi" | "reference_consistency" | "weather_consistency" | "irradiance_channel_agreement";
            /**
             * Reference Kind
             * @enum {string}
             */
            reference_kind: "healthy_history" | "unaffected_peer" | "portable_transfer";
            /** Reference Source Ids */
            reference_source_ids: string[];
            /** Baseline Source Ids */
            baseline_source_ids: string[];
            /** Post Source Ids */
            post_source_ids: string[];
            /**
             * Component Source Ids
             * @default []
             */
            component_source_ids: string[];
            /**
             * Reference From
             * Format: date-time
             */
            reference_from: string;
            /**
             * Reference Until
             * Format: date-time
             */
            reference_until: string;
            /**
             * Baseline From
             * Format: date-time
             */
            baseline_from: string;
            /**
             * Baseline Until
             * Format: date-time
             */
            baseline_until: string;
            /** Expected Effect */
            expected_effect: string;
            /** Calibration */
            calibration: string;
            /**
             * Regime
             * @default normal
             */
            regime: string;
            /**
             * Max Poa
             * @default 2000
             */
            max_poa: number;
            /**
             * Max Poa Difference
             * @default 150
             */
            max_poa_difference: number;
            /**
             * Required Checks
             * @default []
             */
            required_checks: string[];
            /** Supersedes Id */
            supersedes_id?: string | null;
            service_target?: components["schemas"]["RecoveryServiceTarget"] | null;
            /**
             * Weather Scope
             * @default []
             */
            weather_scope: string[];
        };
        /** RecoveryEventPayload */
        RecoveryEventPayload: {
            /** Farm Id */
            farm_id: string;
            replay?: components["schemas"]["ReplayClock"] | null;
            /** Run Id */
            run_id?: string | null;
            /** Case Id */
            case_id?: string | null;
            /** Causation Id */
            causation_id?: string | null;
            /** Asset Id */
            asset_id?: string | null;
            /** Inspection Transition */
            inspection_transition?: ("assigned" | "scheduled" | "rescheduled" | "attending" | "completed" | "returned" | "cancelled" | "failed" | "reasoning" | "stopped" | "resumed") | null;
            /** Inspection Job Id */
            inspection_job_id?: string | null;
            /** Inspection Assignment Id */
            inspection_assignment_id?: string | null;
            /** Manager Task Id */
            manager_task_id?: string | null;
            /** Manager Decision Id */
            manager_decision_id?: string | null;
            /** Steering Revision */
            steering_revision?: number | null;
            /** Assignment Revision */
            assignment_revision?: number | null;
            /** Recovery Contract Id */
            recovery_contract_id: string;
            /** Recovery Verdict Id */
            recovery_verdict_id?: string | null;
        };
        /** RecoveryInterpretation */
        RecoveryInterpretation: {
            /** Contract Id */
            contract_id: string;
            /** Verdict Id */
            verdict_id: string;
            /** Calculation Id */
            calculation_id: string;
            /**
             * Finding
             * @enum {string}
             */
            finding: "thresholds_met" | "excess_residual" | "failed_checks" | "normalized_consistency" | "insufficient_evidence" | "pre_effect_rebound";
            /** Evidence Ids */
            evidence_ids: string[];
            /** Next Test */
            next_test: ("inspect_failed_component" | "verify_footprint" | "obtain_trusted_reference" | "collect_eligible_samples" | "repeat_component_checks" | "review_contradictory_evidence" | "check_electrical_boundary") | null;
        };
        /** RecoveryIrradianceOrigin */
        RecoveryIrradianceOrigin: {
            /** Observation Id */
            observation_id: string;
            /** Source Id */
            source_id: string;
            /**
             * Provenance
             * @enum {string}
             */
            provenance: "synthetic" | "unavailable";
            /**
             * Quality
             * @enum {string}
             */
            quality: "fixture" | "good" | "missing" | "stale" | "not_instrumented";
            /** Observed At Farm */
            observed_at_farm: string | null;
        };
        /** RecoveryObservation */
        RecoveryObservation: {
            /** Id */
            id: string;
            /** Source Id */
            source_id: string;
            /** Run Id */
            run_id: string;
            /** Asset Id */
            asset_id: string;
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
            /** Measured */
            measured: number | null;
            /** Expected */
            expected: number | null;
            /** Poa Wm2 */
            poa_wm2: number | null;
            /** Poa Reference Id */
            poa_reference_id: string | null;
            /**
             * Poa Quality
             * @enum {string}
             */
            poa_quality: "trusted" | "suspect" | "missing";
            poa_origin?: components["schemas"]["RecoveryIrradianceOrigin"] | null;
            /**
             * Quality
             * @enum {string}
             */
            quality: "usable" | "stale" | "incomplete" | "contradictory";
            /** Regime */
            regime: string;
            /** Correlation Group */
            correlation_group: string;
            /** Clipped */
            clipped: boolean;
            /** Curtailed */
            curtailed: boolean;
            reference_pair?: components["schemas"]["ReferencePair"] | null;
            weather?: components["schemas"]["WeatherObservation"] | null;
        };
        /** RecoveryPreEffect */
        RecoveryPreEffect: {
            /** Id */
            id: string;
            /**
             * Method
             * @default matched-pre-effect-v1
             * @constant
             */
            method: "matched-pre-effect-v1";
            /**
             * Start
             * Format: date-time
             */
            start: string;
            /**
             * Effect At
             * Format: date-time
             */
            effect_at: string;
            /** Evidence */
            evidence: components["schemas"]["SampleEligibility"][];
            /** Required Independent Samples */
            required_independent_samples: number;
            /** Independent Samples */
            independent_samples: number;
            /** Support Sample Ids */
            support_sample_ids: string[];
            /** Strongest Pi */
            strongest_pi: number | null;
            /** Minimum Gain */
            minimum_gain: number | null;
            /** Material Rebound */
            material_rebound: boolean;
        };
        /** RecoveryRecord */
        RecoveryRecord: {
            contract: components["schemas"]["RecoveryContract"];
            /**
             * State
             * @enum {string}
             */
            state: "registered" | "waiting" | "superseded" | "ready" | "expired" | "scenario_ended";
            /** Window Start */
            window_start?: string | null;
            /** Expires At */
            expires_at?: string | null;
            service?: components["schemas"]["RecoveryServiceReceipt"] | null;
            pre_effect?: components["schemas"]["RecoveryPreEffect"] | null;
            verdict?: components["schemas"]["RecoveryVerdict"] | null;
            /**
             * Post Evidence
             * @default []
             */
            post_evidence: components["schemas"]["SampleEligibility"][];
            interpretation?: components["schemas"]["RecoveryInterpretation"] | null;
        };
        /** RecoveryServiceReceipt */
        RecoveryServiceReceipt: {
            /** Id */
            id: string;
            /** Asset Id */
            asset_id: string;
            /**
             * Attended At
             * Format: date-time
             */
            attended_at: string;
            /**
             * Work Completed At
             * Format: date-time
             */
            work_completed_at: string;
            /**
             * Returned To Service At
             * Format: date-time
             */
            returned_to_service_at: string;
        };
        /** RecoveryServiceTarget */
        RecoveryServiceTarget: {
            /**
             * Action
             * @enum {string}
             */
            action: "connector_repair" | "module_replace" | "inverter_reset" | "inverter_cooling_service" | "inverter_component_repair" | "sensor_recalibrate";
            /** Target Id */
            target_id: string;
            /** Evidence Ids */
            evidence_ids: string[];
        };
        /** RecoverySource */
        RecoverySource: {
            /** Id */
            id: string;
            /** Run Id */
            run_id: string;
            /** Asset Id */
            asset_id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "healthy_history" | "unaffected_peer" | "faulted_baseline" | "follow_up" | "component_test";
            /**
             * Measurement
             * @enum {string}
             */
            measurement: "ac_pi" | "dc_pi" | "reference_consistency" | "weather_consistency" | "irradiance_channel_agreement";
            /** Calibration */
            calibration: string;
            /** Poa Reference Id */
            poa_reference_id: string;
            component_protocol?: components["schemas"]["RecoveryComponentProtocol"] | null;
        };
        /** RecoveryVerdict */
        RecoveryVerdict: {
            /** Id */
            id: string;
            /** Contract Id */
            contract_id: string;
            /**
             * Trigger
             * @enum {string}
             */
            trigger: "ready" | "expired" | "scenario_ended";
            /**
             * Verified At
             * Format: date-time
             */
            verified_at: string;
            window: components["schemas"]["RecoveryWindow"];
            /** Pre Effect Id */
            pre_effect_id?: string | null;
        };
        /** RecoveryWindow */
        RecoveryWindow: {
            /** Ready */
            ready: boolean;
            /**
             * Status
             * @enum {string}
             */
            status: "recovered" | "not_recovered" | "inconclusive" | "consistent";
            /** Limitations */
            limitations: string[];
            calculation: components["schemas"]["RecoveryCalculation"];
            /** Post Evidence */
            post_evidence: components["schemas"]["SampleEligibility"][];
            /** Checks */
            checks: components["schemas"]["RecoveryCheck"][];
            weather_counterevidence?: components["schemas"]["WeatherCounterevidence"] | null;
        };
        /** ReferencePair */
        ReferencePair: {
            /** Target Id */
            target_id: string;
            installed: components["schemas"]["Observation"];
            reference: components["schemas"]["PortableIrradianceReading"];
            /** Calibration */
            calibration: string;
            /** Independent */
            independent: boolean;
            /** Qualified */
            qualified: boolean;
            /**
             * Limitations
             * @default []
             */
            limitations: string[];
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
        /** ReplayClock */
        ReplayClock: {
            /**
             * Scenario Id
             * @default healthy-day
             * @enum {string}
             */
            scenario_id: "healthy-day" | "soiling-recovery" | "string-fault" | "inverter-trip" | "weather-drop";
            /** Run Id */
            run_id: string;
            /** Context Epoch */
            context_epoch: number;
            /** Version */
            version: number;
            /**
             * State
             * @enum {string}
             */
            state: "ready" | "running" | "paused" | "finished";
            /** Tick */
            tick: number;
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
            /** Solar Time */
            solar_time: string;
            /** Solar Date */
            solar_date?: string | null;
            /**
             * Farm Seconds Per Wall Second
             * @default 60
             * @constant
             */
            farm_seconds_per_wall_second: 60;
            /**
             * Mode
             * @default adaptive
             * @enum {string}
             */
            mode: "adaptive" | "interactive";
            /** Skipping */
            skipping?: ("adaptive" | "manual") | null;
            last_skip?: components["schemas"]["ReplaySkip"] | null;
            /** Diagnostic Hold Task Id */
            diagnostic_hold_task_id?: string | null;
            /**
             * Conversation Inference Held
             * @default false
             */
            conversation_inference_held: boolean;
            /**
             * Restart Pending
             * @default false
             */
            restart_pending: boolean;
        };
        /** ReplayCommand */
        ReplayCommand: {
            /** Run Id */
            run_id: string;
            /** Version */
            version: number;
        };
        /** ReplayHistory */
        ReplayHistory: {
            /**
             * Dataset
             * @enum {string}
             */
            dataset: "run" | "calibration";
            /** Dataset Id */
            dataset_id: string;
            /** Frames */
            frames: components["schemas"]["ObservationFrame"][];
        };
        /** ReplayModeCommand */
        ReplayModeCommand: {
            /** Run Id */
            run_id: string;
            /** Version */
            version: number;
            /**
             * Mode
             * @enum {string}
             */
            mode: "adaptive" | "interactive";
        };
        /** ReplayRecovery */
        ReplayRecovery: {
            /** Run Id */
            run_id: string;
            /** Version */
            version: number;
            /** Cases */
            cases: components["schemas"]["RetainedCase"][];
        };
        /** ReplaySkip */
        ReplaySkip: {
            /**
             * Trigger
             * @enum {string}
             */
            trigger: "adaptive" | "manual";
            /** From Tick */
            from_tick: number;
            /** Through Tick */
            through_tick: number;
            /**
             * From Farm Time
             * Format: date-time
             */
            from_farm_time: string;
            /**
             * Through Farm Time
             * Format: date-time
             */
            through_farm_time: string;
            /** Reasons */
            reasons: ("detector_case" | "resource_event" | "operator_decision" | "manager_decision" | "sunrise" | "verification_eligible" | "verification_ready" | "verification_expired" | "verification_scenario_ended" | "scenario_end" | "inference" | "paused" | "stopped" | "reset" | "restarted" | "mode_changed")[];
        };
        /** ReservationChange */
        ReservationChange: {
            /** Job Id */
            job_id: string;
            /** Case Id */
            case_id: string;
            /**
             * Old Start Farm
             * Format: date-time
             */
            old_start_farm: string;
            /**
             * Old Due Farm
             * Format: date-time
             */
            old_due_farm: string;
            /**
             * Start Farm
             * Format: date-time
             */
            start_farm: string;
            /**
             * Due Farm
             * Format: date-time
             */
            due_farm: string;
            /** Estimate Id */
            estimate_id?: string | null;
            before_economics?: components["schemas"]["OptionEstimate"] | null;
            after_economics?: components["schemas"]["OptionEstimate"] | null;
        };
        /** ReservationSlot */
        ReservationSlot: {
            /** Job Id */
            job_id: string;
            /** Case Id */
            case_id: string;
            /** Asset Id */
            asset_id: string;
            /** Action */
            action: string;
            /**
             * Status
             * @enum {string}
             */
            status: "scheduled" | "attending";
            /**
             * Starts At Farm
             * Format: date-time
             */
            starts_at_farm: string;
            /**
             * Due At Farm
             * Format: date-time
             */
            due_at_farm: string;
            /** Reserved Usd */
            reserved_usd: number;
        };
        /** Resource */
        Resource: {
            /** Id */
            id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "drone" | "crew";
            /** Label */
            label: string;
        };
        /** ResourceAvailability */
        ResourceAvailability: {
            /**
             * Resource
             * @enum {string}
             */
            resource: "drone" | "crew";
            /**
             * Next Available At Farm
             * Format: date-time
             */
            next_available_at_farm: string;
            /** Scheduled Job Id */
            scheduled_job_id?: string | null;
        };
        /** ResourceCalendar */
        ResourceCalendar: {
            /**
             * Resource
             * @enum {string}
             */
            resource: "crew" | "drone";
            /** Revision */
            revision: number;
            /**
             * Next Available At Farm
             * Format: date-time
             */
            next_available_at_farm: string;
            /** Reservations */
            reservations: components["schemas"]["ReservationSlot"][];
            /** Truncated */
            truncated: boolean;
        };
        /** RetainedCase */
        RetainedCase: {
            /** Id */
            id: string;
            /** Asset Id */
            asset_id: string;
            /** Title */
            title: string;
            /** Jobs */
            jobs: components["schemas"]["RetainedJob"][];
            /** Holds */
            holds: string[];
            /** Interrupted Steps */
            interrupted_steps: string[];
        };
        /** RetainedJob */
        RetainedJob: {
            /** Action Id */
            action_id: string;
            /** Label */
            label: string;
            /** Status */
            status: string;
            /** Reserved Usd */
            reserved_usd: number;
            /** Charged Usd */
            charged_usd: number;
            /** Problem */
            problem?: string | null;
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
        /** SampleEligibility */
        SampleEligibility: {
            sample: components["schemas"]["RecoveryObservation"];
            /**
             * Phase
             * @enum {string}
             */
            phase: "reference" | "baseline" | "pre_effect" | "post";
            /** Reasons */
            reasons: string[];
            /** Pi */
            pi?: number | null;
        };
        /** SampleLink */
        SampleLink: {
            /** Sample Id */
            sample_id: string;
            /** Dataset Id */
            dataset_id?: string | null;
            /** Observed At */
            observed_at: string | null;
            /** Scheduled At */
            scheduled_at: string | null;
            /** Interval Start */
            interval_start?: string | null;
            /** Source Id */
            source_id?: string | null;
            /** Source Quality */
            source_quality?: string | null;
            /** Arrived At */
            arrived_at?: string | null;
        };
        /** ScheduleCommand */
        ScheduleCommand: {
            /** Command Id */
            command_id: string;
            /** Run Id */
            run_id: string;
            /** Replay Version */
            replay_version: number;
            /**
             * Resource
             * @enum {string}
             */
            resource: "crew" | "drone";
            /** Expected Revision */
            expected_revision: number;
            /** First Job Id */
            first_job_id: string;
        };
        /** ScheduleRecord */
        ScheduleRecord: {
            /** Id */
            id: string;
            /** Run Id */
            run_id: string;
            /** Context Epoch */
            context_epoch: number;
            /**
             * Kind
             * @default schedule
             * @constant
             */
            kind: "schedule";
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
            /** Actor Id */
            actor_id: string;
            /**
             * Audience
             * @default workspace
             * @constant
             */
            audience: "workspace";
            /** Explanation Task Id */
            explanation_task_id?: string | null;
            /**
             * Resource
             * @enum {string}
             */
            resource: "crew" | "drone";
            /** Revision */
            revision: number;
            /** Changes */
            changes: components["schemas"]["ReservationChange"][];
        };
        /** Scope */
        Scope: {
            /** Task Id */
            task_id: string;
            /** Source Ids */
            source_ids: ("farm-topology" | "synthetic-telemetry" | "field-resources" | "field-ops-fixtures" | "inspection-media" | "operations-group" | "vsf-platform")[];
        };
        /** ServiceComparison */
        ServiceComparison: {
            /**
             * Version
             * @default simulated-same-minute-v1
             * @constant
             */
            version: "simulated-same-minute-v1";
            /**
             * Measured At Farm
             * Format: date-time
             */
            measured_at_farm: string;
            /** Footprint Id */
            footprint_id: string;
            /** Physical Dc Delta Kw */
            physical_dc_delta_kw: number;
            /** Delivered Export Delta Kw */
            delivered_export_delta_kw: number;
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
        /** SimulatorConnector */
        SimulatorConnector: {
            /**
             * Id
             * @default solar-simulator
             * @constant
             */
            id: "solar-simulator";
            /**
             * Name
             * @default Solar Simulator
             * @constant
             */
            name: "Solar Simulator";
            /**
             * Kind
             * @default simulator
             * @constant
             */
            kind: "simulator";
            /**
             * Configuration Revision
             * @default 1
             * @constant
             */
            configuration_revision: 1;
            /**
             * Enabled
             * @default true
             * @constant
             */
            enabled: true;
            /**
             * Health
             * @default built_in
             * @constant
             */
            health: "built_in";
            /** Resources */
            resources: string[];
            /** Grants */
            grants: components["schemas"]["SimulatorGrant"][];
        };
        /** SimulatorGrant */
        SimulatorGrant: {
            /**
             * Role
             * @enum {string}
             */
            role: "farm_manager" | "platform_engineer" | "field_ops_manager";
            /** Reads */
            reads: string[];
            /** Assigned Actions */
            assigned_actions: string[];
        };
        /** Site */
        Site: {
            /** Latitude Deg */
            latitude_deg: number;
            /** Longitude Deg */
            longitude_deg: number;
            /** Tilt Deg */
            tilt_deg: number;
            /** Azimuth Deg */
            azimuth_deg: number;
            /** Timezone */
            timezone: string;
        };
        /** SnapshotConfig */
        SnapshotConfig: {
            /** Name */
            name: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "telemetry" | "weather";
            /**
             * Format
             * @enum {string}
             */
            format: "csv" | "json";
            /**
             * Provenance
             * @enum {string}
             */
            provenance: "operator_upload" | "synthetic" | "public";
            /** Source Reference */
            source_reference: string;
            mapping: components["schemas"]["SnapshotMapping"];
        };
        /** SnapshotConnector */
        SnapshotConnector: {
            /** Id */
            id: string;
            /** Name */
            name: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "telemetry" | "weather";
            /** Revision */
            revision: number;
            /** Configuration Revision */
            configuration_revision: number;
            config: components["schemas"]["SnapshotConfig"];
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
             *       "read_observations"
             *     ]
             */
            capabilities: "read_observations"[];
            /** Resources */
            resources: string[];
            /** Grants */
            grants: components["schemas"]["SnapshotGrant"][];
            last_test: components["schemas"]["SnapshotPreview"] | null;
            ingestion: components["schemas"]["SnapshotIngestion"] | null;
        };
        /** SnapshotEvidence */
        SnapshotEvidence: {
            /** Source Id */
            source_id: string;
            /** Asset Id */
            asset_id: string;
            /** Start */
            start?: string | null;
            /** End */
            end?: string | null;
            /** Truncated */
            truncated: boolean;
            /** Observations */
            observations: components["schemas"]["ImportedObservation"][];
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
        /** SnapshotMapping */
        SnapshotMapping: {
            /** Asset */
            asset: string;
            /** Measured At */
            measured_at: string;
            /** Value */
            value: string;
            /** Unit */
            unit: string;
            /**
             * Metric
             * @enum {string}
             */
            metric: "power_ac" | "energy_ac" | "voltage_dc" | "current_dc" | "irradiance" | "temperature" | "wind_speed" | "rainfall";
            /** Captured At */
            captured_at?: string | null;
            /** Quality */
            quality?: string | null;
            /** Timezone */
            timezone?: string | null;
            /** Asset Ids */
            asset_ids?: {
                [key: string]: string;
            };
            /**
             * Max Age Seconds
             * @default 86400
             */
            max_age_seconds: number;
        };
        /** SnapshotPreview */
        SnapshotPreview: {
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
            /** Row Count */
            row_count: number;
            /** Issue Count */
            issue_count: number;
            /** Issues */
            issues: components["schemas"]["PreviewIssue"][];
            /** Observations */
            observations: components["schemas"]["ImportedObservation"][];
            /** Discovered Assets */
            discovered_assets: string[];
        };
        /** SpecialistClaim */
        SpecialistClaim: {
            /** Statement */
            statement: string;
            /** Evidence Ids */
            evidence_ids: string[];
        };
        /** StartCaptureFieldOpsRun */
        StartCaptureFieldOpsRun: {
            /** Capture Id */
            capture_id: string;
        };
        /** StartFieldOpsRun */
        StartFieldOpsRun: {
            /**
             * Fixture Id
             * @enum {string}
             */
            fixture_id: "F-017" | "F-041";
        };
        /** SteeringAudit */
        SteeringAudit: {
            /** Revision */
            revision: number;
            /**
             * Kind
             * @enum {string}
             */
            kind: "instruction_submitted" | "instruction_state" | "operator_request" | "operator_decision" | "cap_increase" | "stop" | "resume";
            /** Actor Id */
            actor_id: string;
            /**
             * At
             * Format: date-time
             */
            at: string;
            /** Subject Id */
            subject_id: string;
            /** Assignment Revision */
            assignment_revision: number;
            instruction?: components["schemas"]["HumanInstruction"] | null;
            request?: components["schemas"]["OperatorRequest"] | null;
            /** Ceiling */
            ceiling?: ("physical_usd" | "case_ai_microusd") | null;
            /** Previous Amount */
            previous_amount?: number | null;
            /** Amount */
            amount?: number | null;
        };
        /** SteeringError */
        SteeringError: {
            detail: components["schemas"]["SteeringFailure"];
        };
        /** SteeringFailure */
        SteeringFailure: {
            /** Code */
            code: string;
            /** Message */
            message: string;
            /** Case Revision */
            case_revision?: number | null;
            /** Steering Revision */
            steering_revision?: number | null;
            /** Replay Version */
            replay_version?: number | null;
            /** Hold Ids */
            hold_ids?: string[];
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
        /** SurveyCapture */
        SurveyCapture: {
            /** Capture Id */
            capture_id: string;
            /** Quality */
            quality?: ("usable" | "inconclusive") | null;
            /** Asset Ids */
            asset_ids: string[];
            /** Reference Asset Id */
            reference_asset_id: string;
            /**
             * Captured At Farm
             * Format: date-time
             */
            captured_at_farm: string;
            target_footprint: components["schemas"]["FootprintBounds"];
            reference_footprint: components["schemas"]["FootprintBounds"];
            views: components["schemas"]["SurveyViews"];
            /** Frame Geometry */
            frame_geometry: {
                [key: string]: components["schemas"]["FrameGeometry"];
            };
            /**
             * Media Provenance
             * @enum {string}
             */
            media_provenance: "generated" | "prerecorded";
            /**
             * Radiometry Provenance
             * @enum {string}
             */
            radiometry_provenance: "simulated" | "measured" | "unavailable";
            /** Radiometry Scope */
            radiometry_scope: string | null;
            /** Radiometry Roi */
            radiometry_roi: [
                number,
                number,
                number,
                number
            ] | null;
            /** Radiometry Asset Ids */
            radiometry_asset_ids: string[] | null;
            /** T Min C */
            t_min_c: number | null;
            /** T Max C */
            t_max_c: number | null;
            /** T Ref Median C */
            t_ref_median_c: number | null;
            /** Delta T C */
            delta_t_c: number | null;
            /** Emissivity */
            emissivity: number | null;
            thermal_operating_point?: components["schemas"]["ThermalOperatingPoint"] | null;
            /** Quality Caveats */
            quality_caveats: string[];
        };
        /** SurveyViews */
        SurveyViews: {
            /** Rgb Wide */
            rgb_wide: string;
            /** Rgb Detail */
            rgb_detail: string;
            /** Ir Wide */
            ir_wide?: string | null;
            /** Ir Detail */
            ir_detail?: string | null;
        };
        /** TaskOutcome */
        TaskOutcome: {
            /**
             * Status
             * @enum {string}
             */
            status: "validated_success" | "failed" | "timed_out" | "unvalidated" | "cancelled";
            /** Detail */
            detail: string;
            /**
             * Recorded At
             * Format: date-time
             */
            recorded_at: string;
            /** Code */
            code?: ("validated" | "missing_input" | "invalid_output" | "provider_refusal" | "provider_unavailable" | "context_limit" | "output_limit" | "timeout" | "root_limit" | "tool_limit" | "case_limit" | "workspace_limit" | "failure_breaker" | "repeat_limit" | "out_of_scope" | "stopped" | "superseded" | "interrupted" | "paused" | "provider_error" | "usage_over_reserve") | ("assignment_expired" | "failed_prerequisite" | "resource_busy" | "action_conflict" | "logical_action_conflict" | "case_hold" | "case_closed" | "replay_not_running" | "replay_ending" | "quote_invalid" | "physical_budget" | "invalid_arguments" | "assignment_missing" | "invalid_read" | "read_result_limit" | "transient_read" | "recovery_contract_required" | "restoration_unavailable" | "closure_held" | "assignment_conflict" | "repeat_without_new_basis" | "unresolved_job" | "notification_registration_failed") | null;
        };
        /** ThermalOperatingPoint */
        ThermalOperatingPoint: {
            /** State */
            state: string;
            /** Target Current A */
            target_current_a: number;
            /** Reference Current A */
            reference_current_a: number;
            /** Qualified */
            qualified: boolean;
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
        /** Views */
        Views: {
            /** Rgb Wide */
            rgb_wide: string;
            /** Rgb Detail */
            rgb_detail: string;
            /** Ir Wide */
            ir_wide?: string | null;
            /** Ir Detail */
            ir_detail?: string | null;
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
        /** WeatherBlockPerformance */
        WeatherBlockPerformance: {
            /** Asset Id */
            asset_id: string;
            /** Actual Kw */
            actual_kw: number | null;
            /** Expected Kw */
            expected_kw: number | null;
            /** Normalized */
            normalized: number | null;
        };
        /** WeatherChannelObservation */
        WeatherChannelObservation: {
            /** Id */
            id: string;
            /** Channel */
            channel: string;
            /** Unit */
            unit: string;
            /** Value */
            value: number | string | null;
            /**
             * Quality
             * @enum {string}
             */
            quality: "fixture" | "good" | "missing" | "stale" | "not_instrumented";
            /** Observed At Farm */
            observed_at_farm: string | null;
            /**
             * Scheduled At Farm
             * Format: date-time
             */
            scheduled_at_farm: string;
            /** Arrived At */
            arrived_at: string | null;
            /** Source Id */
            source_id: string;
        };
        /** WeatherCounterevidence */
        WeatherCounterevidence: {
            /** Id */
            id: string;
            /** Tick */
            tick: number;
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
            /** Observation Ids */
            observation_ids: string[];
        };
        /** WeatherEpisode */
        WeatherEpisode: {
            /** Id */
            id: string;
            /** Run Id */
            run_id: string;
            /** Onset Tick */
            onset_tick: number;
            /**
             * Started At
             * Format: date-time
             */
            started_at: string;
            /** Ended At */
            ended_at?: string | null;
            /** Affected Blocks */
            affected_blocks: string[];
            /**
             * Explanation
             * @enum {string}
             */
            explanation: "consistent" | "inconclusive" | "unexplained";
            /** Case Id */
            case_id?: string | null;
            /** Evidence */
            evidence: components["schemas"]["CaseEvidence"][];
        };
        /** WeatherInvestigation */
        WeatherInvestigation: {
            /** Run Id */
            run_id: string;
            /** Version */
            version: number;
            /** Command Id */
            command_id: string;
        };
        /** WeatherObservation */
        WeatherObservation: {
            /** Tick */
            tick: number;
            /** References */
            references: components["schemas"]["WeatherChannelObservation"][];
            /** Projected Ghi Wm2 */
            projected_ghi_wm2: number | null;
            controller: components["schemas"]["WeatherChannelObservation"];
            export_limit: components["schemas"]["WeatherChannelObservation"];
            grid_export: components["schemas"]["WeatherChannelObservation"];
            /**
             * Export Quality
             * @enum {string}
             */
            export_quality: "consistent" | "incomplete" | "discrepant";
            /** Blocks */
            blocks: components["schemas"]["WeatherBlockPerformance"][];
            /** Contradictions */
            contradictions: string[];
            /** Reasons */
            reasons: string[];
        };
        /** WorkCharge */
        WorkCharge: {
            /** Id */
            id: string;
            /**
             * Source Id
             * @enum {string}
             */
            source_id: "synthetic-telemetry" | "field-ledger" | "manager-ledger" | "operations-group" | "operator-ledger";
            /** Evidence Kind */
            evidence_kind?: ("operator_report" | "simulated_observation" | "ledger_record") | null;
            /** Author Id */
            author_id: string;
            /** Asset Id */
            asset_id: string;
            /**
             * Farm Time
             * Format: date-time
             */
            farm_time: string;
            /** Charged Usd */
            charged_usd: number;
            /**
             * Outcome
             * @enum {string}
             */
            outcome: "completed" | "failed" | "cancelled" | "scheduled" | "attending";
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
    get_recovery_api_scenarios__scenario_id__recovery_get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                scenario_id: string;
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
                    "application/json": components["schemas"]["ReplayRecovery"];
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
    get_history_api_scenarios__scenario_id__history_get: {
        parameters: {
            query?: {
                dataset?: "run" | "calibration";
                run_id?: string | null;
                asset_ids?: string[] | null;
                from_tick?: number | null;
                through_tick?: number | null;
                limit?: number;
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                scenario_id: string;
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
                    "application/json": components["schemas"]["ReplayHistory"];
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
    change_state_api_scenarios__scenario_id___action__post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                scenario_id: string;
                action: "start" | "pause" | "resume" | "reset" | "skip";
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReplayCommand"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReplayClock"];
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
    change_mode_api_scenarios__scenario_id__mode_put: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                scenario_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReplayModeCommand"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReplayClock"];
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
    get_cases_api_cases_get: {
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
                    "application/json": components["schemas"]["CaseQueue"];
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
    get_case_api_cases__case_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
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
                    "application/json": components["schemas"]["CaseDetail"];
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
    stop_diagnostic_api_cases__case_id__diagnostic_stop_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DiagnosisStop"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseTask"];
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
    queue_decision_api_cases__case_id__decisions_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ManagerRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseTask"];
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
    stop_decision_api_cases__case_id__decisions_stop_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DiagnosisStop"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseTask"];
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
    resume_decision_api_cases__case_id__decisions_resume_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ManagerResume"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseTask"] | null;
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
    investigate_drop_api_cases_weather__episode_id__investigations_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                episode_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WeatherInvestigation"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseSummary"];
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
    stop_case_api_cases__case_id__stop_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CaseControl"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ControlReceipt"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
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
    resume_case_api_cases__case_id__resume_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CaseControl"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ControlReceipt"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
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
    answer_operator_request_api_cases__case_id__operator_decisions_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OperatorChoice"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ControlReceipt"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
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
    increase_case_cap_api_cases__case_id__cap_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CapIncrease"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ControlReceipt"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SteeringError"];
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
                case_id?: string | null;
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
                    "application/json": components["schemas"]["ApiError"] | components["schemas"]["SteeringError"];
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
                    "application/json": components["schemas"]["ImportedObservation"];
                    "text/plain": string;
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
    view_api_portfolio_get: {
        parameters: {
            query?: {
                asset_id?: string | null;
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
                    "application/json": components["schemas"]["PortfolioView"];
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
    report_api_portfolio_reports_post: {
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
                "application/json": components["schemas"]["PortfolioCommand"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FarmReport"];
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
    priority_api_portfolio_priorities_post: {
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
                "application/json": components["schemas"]["PortfolioCommand"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PriorityRecord"];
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
    schedule_api_portfolio_schedule_post: {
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
                "application/json": components["schemas"]["ScheduleCommand"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScheduleRecord"];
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
    inspect_case_api_cases__case_id__inspections_get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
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
                    "application/json": components["schemas"]["InspectionCaseView"];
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
    read_job_api_cases__case_id__inspections_jobs_by_action__action_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
                action_id: string;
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
                    "application/json": components["schemas"]["InspectionJob"];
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
    assign_demo_api_cases__case_id__inspections_demo_assignments_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DemoInspectionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InspectionAssignment"];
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
    stop_work_api_cases__case_id__inspections__assignment_id__stop_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
                assignment_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InspectionControl"];
            };
        };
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
    resume_work_api_cases__case_id__inspections_resume_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InspectionResume"];
            };
        };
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
                    "application/json": (components["schemas"]["SnapshotConnector"] | components["schemas"]["InspectionImportConnector"] | components["schemas"]["SupabaseConnector"] | components["schemas"]["RemoteMCPConnector"] | components["schemas"]["SimulatorConnector"])[];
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
                "application/json": components["schemas"]["SnapshotConfig"] | components["schemas"]["InspectionImportConfig"] | components["schemas"]["SupabaseSetup"] | components["schemas"]["RemoteMCPSetup"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SnapshotConnector"] | components["schemas"]["InspectionImportConnector"] | components["schemas"]["SupabaseConnector"] | components["schemas"]["RemoteMCPConnector"];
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
                    "application/json": components["schemas"]["SnapshotConnector"] | components["schemas"]["InspectionImportConnector"] | components["schemas"]["SupabaseConnector"] | components["schemas"]["RemoteMCPConnector"];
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
                    "application/json": components["schemas"]["SnapshotPreview"] | components["schemas"]["InspectionImportPreview"] | components["schemas"]["SupabaseTest"] | components["schemas"]["RemoteMCPTest"];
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
    observations_api_farm_observations_get: {
        parameters: {
            query: {
                asset_id: string;
                start?: string | null;
                end?: string | null;
                limit?: number;
                source_id: string;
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
                    "application/json": components["schemas"]["SnapshotEvidence"];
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
    get_farm_snapshot_api_farm_snapshot_get: {
        parameters: {
            query?: {
                asset_id?: string;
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
                    "application/json": components["schemas"]["FarmSnapshot"];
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
    latest_api_field_ops_runs_latest_get: {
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
                    "application/json": components["schemas"]["FieldOpsRun"] | components["schemas"]["CaptureFieldOpsRun"] | null;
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
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    start_api_field_ops_runs_post: {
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
                "application/json": components["schemas"]["StartFieldOpsRun"] | components["schemas"]["StartCaptureFieldOpsRun"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FieldOpsRun"] | components["schemas"]["CaptureFieldOpsRun"];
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
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    stop_api_field_ops_runs__run_id__stop_post: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                run_id: string;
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
                    "application/json": components["schemas"]["FieldOpsRun"] | components["schemas"]["CaptureFieldOpsRun"];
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
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_fixtures_api_field_ops_fixtures_get: {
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
                    "application/json": components["schemas"]["Fixture"][];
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
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_frame_api_field_ops_frames__frame_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                frame_id: string;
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
                    "image/png": string;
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
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    imports_api_inspection_media_imports_get: {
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
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_captures_api_inspection_media_captures_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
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
                    "application/json": components["schemas"]["CaptureMetadata"][];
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
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    capture_api_inspection_media_captures_post: {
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
                "application/json": components["schemas"]["CaptureRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaptureMetadata"];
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
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_capture_api_inspection_media_captures__capture_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                capture_id: string;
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
                    "application/json": components["schemas"]["CaptureMetadata"];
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
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_frame_api_inspection_media_captures__capture_id__frames__frame_id__get: {
        parameters: {
            query?: {
                demo_persona_id?: string;
            };
            header?: never;
            path: {
                capture_id: string;
                frame_id: string;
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
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
}
