#!/usr/bin/env bash
set -eu

cd "$(git rev-parse --show-toplevel)"
scratch=.scratch/sol28/evaluation
export PYTHONDONTWRITEBYTECODE=1 UV_NO_SYNC=1 RUFF_CACHE_DIR="$scratch/ruff"
export SOLAR_LIVE_VISION=0 SOLAR_LIVE_PLATFORM=0 SOLAR_LIVE_MANAGER=0 SOLAR_LIVE_SOILING=0 SOLAR_LIVE_OPERATIONS=0
export SOLAR_PLATFORM_AUTODISPATCH=0 SOLAR_MANAGER_AUTODISPATCH=0

case "${1:-focused}" in
  focused)
    suffix=""
    selectors=(
      tests/test_soiling_evaluation.py tests/test_recorded_runs.py
      tests/test_soiling_loop.py::test_cleaning_flows_through_roles_and_verification
      tests/test_soiling_loop.py::test_curtailed_return_keeps_physical_gain_and_expires_inconclusive
      tests/test_soiling_recovery_evidence.py
      tests/test_string_fault.py::test_authored_input_loss_opens_only_at_the_installed_mppt
      tests/test_string_fault.py::test_connector_repair_uses_ambiguous_pixels_and_exact_affected_scope
      tests/test_string_fault.py::test_authorized_service_does_not_clear_a_different_fault
      tests/test_string_fault.py::test_insulation_scope_and_peer_dc_verify_repair_while_ac_clips
      tests/test_inverter_scenario.py::test_authored_trip_routes_one_local_case_with_observed_operating_evidence
      tests/test_inverter_scenario.py::test_matching_cooling_service_uses_ground_readings_exact_quote_and_independent_verification
      tests/test_inverter_scenario.py::test_reset_retrips_preserving_case_history_budget_and_failed_screen
      tests/test_weather_scenario.py::test_sdk_manager_waits_for_code_and_interpretation_then_closes_without_work
      tests/test_weather_scenario.py::test_unqualified_observations_leave_bounded_gate_inconclusive
      tests/test_sensor_comms.py::test_scoped_sensor_service_verifies_measurements_without_recovering_energy
      tests/test_sensor_comms.py::test_common_calibration_keeps_absolute_irradiance_unknown_and_preserves_local_alarm
      tests/test_sensor_comms.py::test_sensor_watch_keeps_null_measurement_with_healthy_independent_export
      tests/test_case_queue.py::test_low_biased_poa_opens_a_reference_case_without_a_production_loss
      tests/test_case_queue.py::test_uncorroborated_poa_cannot_authorize_an_equipment_conclusion
      tests/test_case_queue.py::test_cloud_drop_forms_one_episode_and_requires_an_explicit_investigation
      tests/test_case_queue.py::test_healthy_day_with_spatial_weather_clipping_and_curtailment_stays_free_of_equipment_cases
      tests/test_detector_quality.py
      tests/test_recovery_numerics.py::test_recovery_can_restore_a_healthy_reference_below_one
      tests/test_recovery_numerics.py::test_ac_clipping_and_curtailment_do_not_count_as_gain_evidence
    )
    ;;
  extra)
    suffix="-extra"
    selectors=(
      tests/test_case_queue.py::test_unavailable_inverter_reduces_meter_coverage_without_inventing_zero_power
      tests/test_sensor_comms.py::test_whole_inverter_telemetry_gap_keeps_independent_grid_measurement
      tests/test_weather_scenario.py::test_clipped_follow_up_cannot_establish_normal_performance
      tests/test_weather_scoring.py::test_weather_recordings_expose_only_available_artifacts_and_reject_mutations
    )
    ;;
  *)
    printf 'Specify focused or extra.\n' >&2
    exit 2
    ;;
esac

pytest_status=0
uv run --locked --no-sync pytest -q --tb=short -p no:cacheprovider \
  --basetemp="$scratch/pytest$suffix" "${selectors[@]}" > "$scratch/pytest$suffix.log" 2>&1 || pytest_status=$?
lint_status=0
npm run lint > "$scratch/lint$suffix.log" 2>&1 || lint_status=$?
cat "$scratch/pytest$suffix.log" "$scratch/lint$suffix.log"
exit "$((pytest_status || lint_status))"
