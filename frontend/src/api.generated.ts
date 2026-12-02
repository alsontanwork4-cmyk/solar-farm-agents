// Generated from FastAPI OpenAPI by npm run api:generate.

export interface paths {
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
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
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
        /** Bootstrap */
        Bootstrap: {
            workspace: components["schemas"]["Workspace"];
            /** Personas */
            personas: components["schemas"]["Persona"][];
            selected: components["schemas"]["Persona"];
            /** Roles */
            roles: components["schemas"]["Role"][];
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
        /** EventPayload */
        EventPayload: {
            /** Farm Id */
            farm_id: string;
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
            kind: "farm.seeded" | "resources.seeded";
            /**
             * Audience
             * @enum {string}
             */
            audience: "workspace" | "operator";
            /**
             * Source Id
             * @enum {string}
             */
            source_id: "farm-topology" | "synthetic-telemetry" | "field-resources";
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
            payload: components["schemas"]["EventPayload"];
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
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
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
            quality: "fixture" | "missing" | "not_instrumented";
            /** Observed At Farm */
            observed_at_farm: string | null;
            /** Arrived At */
            arrived_at: string | null;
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
        /** Role */
        Role: {
            /** Id */
            id: string;
            /** Label */
            label: string;
        };
        /** Scope */
        Scope: {
            /** Task Id */
            task_id: string;
            /** Source Ids */
            source_ids: ("farm-topology" | "synthetic-telemetry" | "field-resources")[];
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
}
