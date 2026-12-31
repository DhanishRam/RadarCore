# Local macOS test run

Run with `RADARCORE_NATIVE_TEST=1 make test`. This log includes both native playback tests. The separate default run inside `make record` omits them for portability.

```text
"$HOME/AutoCore/.venv/bin/python" -B -m unittest discover -s tests -v
test_incomplete (test_boot.Boot.test_incomplete) ... ok
test_false_track_includes_coasts_and_duplicate (test_campaign.Scores.test_false_track_includes_coasts_and_duplicate) ... ok
test_recording_shape (test_campaign.Scores.test_recording_shape) ... ok
test_10k_descriptor_bank (test_campaign.Transport.test_10k_descriptor_bank) ... ok
test_bad_input (test_campaign.Transport.test_bad_input) ... ok
test_no_double_assignment (test_detection.Detection.test_no_double_assignment) ... ok
test_outside_gate (test_detection.Detection.test_outside_gate) ... ok
test_fail_closed (test_doctor.Doctor.test_fail_closed) ... ok
test_negative_velocity (test_dsp.Dsp.test_negative_velocity) ... ok
test_zero (test_dsp.Dsp.test_zero) ... ok
test_bad_sequence (test_faults.Faults.test_bad_sequence) ... ok
test_deadline_boundary_across_tick_rollover (test_faults.Faults.test_deadline_boundary_across_tick_rollover) ... ok
test_decoder_rejects_malformed (test_faults.Faults.test_decoder_rejects_malformed) ... ok
test_full_event_payload (test_faults.Faults.test_full_event_payload) ... ok
test_incomplete_profiling_fails (test_faults.Faults.test_incomplete_profiling_fails) ... ok
test_inconsistent_stage_counters_fail (test_faults.Faults.test_inconsistent_stage_counters_fail) ... ok
test_pressure_rejects_unaccounted_loss (test_faults.Faults.test_pressure_rejects_unaccounted_loss) ... ok
test_reconcile (test_faults.Faults.test_reconcile) ... ok
test_short (test_faults.Faults.test_short) ... ok
test_data (test_field.Field.test_data) ... ok
test_edge (test_field.Field.test_edge) ... ok
test_holdout_isolation (test_field.Field.test_holdout_isolation) ... ok
test_pair_once (test_field.Field.test_pair_once) ... ok
test_coast_and_reacquire (test_motion.Motion.test_coast_and_reacquire) ... ok
test_crossing (test_motion.Motion.test_crossing) ... ok
test_legacy_lag_includes_outliers (test_motion.Motion.test_legacy_lag_includes_outliers) ... ok
test_long_gap_expires_without_aborting (test_motion.Motion.test_long_gap_expires_without_aborting) ... ok
test_signed_acceleration_and_reversal (test_motion.Motion.test_signed_acceleration_and_reversal) ... ok
test_aggregate_cannot_hide_weak_module (test_quality.QualityGate.test_aggregate_cannot_hide_weak_module) ... ok
test_missing_or_duplicate_source_fails (test_quality.QualityGate.test_missing_or_duplicate_source_fails) ... ok
test_unmeasured_or_impossible_counts_fail (test_quality.QualityGate.test_unmeasured_or_impossible_counts_fail) ... ok
test_weights_branch_counts_and_omits_test_code (test_quality.QualityGate.test_weights_branch_counts_and_omits_test_code) ... ok
test_changed_negative_image (test_release.Integrity.test_changed_negative_image) ... ok
test_delete_and_mutate (test_release.Integrity.test_delete_and_mutate) ... ok
test_private_paths (test_release.Integrity.test_private_paths) ... ok
test_clip_frames_show_scene_and_faults (test_replay.TestReplay.test_clip_frames_show_scene_and_faults) ... ok
test_compared_maps_share_a_scale_and_preserve_both_records (test_replay.TestReplay.test_compared_maps_share_a_scale_and_preserve_both_records) ... ok
test_compared_playback_and_clip (test_replay.TestReplay.test_compared_playback_and_clip) ... ok
test_comparison_clip_follows_all_paired_frames_then_scene_and_faults (test_replay.TestReplay.test_comparison_clip_follows_all_paired_frames_then_scene_and_faults) ... ok
test_corrupt_evidence_cannot_replace_existing_replay (test_replay.TestReplay.test_corrupt_evidence_cannot_replace_existing_replay) ... ok
test_misaligned_or_invalid_comparisons_do_not_replace_a_recording (test_replay.TestReplay.test_misaligned_or_invalid_comparisons_do_not_replace_a_recording) ... ok
test_pairing_preserves_two_matches_and_limits_both_axes (test_replay.TestReplay.test_pairing_preserves_two_matches_and_limits_both_axes) ... ok
test_playback_and_clip (test_replay.TestReplay.test_playback_and_clip) ... ok
test_power_map_orientation_and_layers (test_replay.TestReplay.test_power_map_orientation_and_layers) ... ok
test_standalone_recording_round_trips_uart_and_signed_axes (test_replay.TestReplay.test_standalone_recording_round_trips_uart_and_signed_axes) ... ok
test_ambiguous (test_v3.Regression.test_ambiguous) ... ok
test_confidence (test_v3.Regression.test_confidence) ... ok
test_matched_noise (test_v3.Regression.test_matched_noise) ... ok
test_reverse (test_v3.Regression.test_reverse) ... ok
test_stationary_return (test_v3.Regression.test_stationary_return) ... ok
test_unconditional (test_v3.Regression.test_unconditional) ... ok
test_ci_check_preserves_existing_comparison (test_vectors.CommandTests.test_ci_check_preserves_existing_comparison) ... ok
test_unavailable_matlab_never_passes_release (test_vectors.CommandTests.test_unavailable_matlab_never_passes_release) ... ok
test_altered_numpy_map_fails_revalidation (test_vectors.ReferenceTests.test_altered_numpy_map_fails_revalidation) ... ok
test_batch_launch_failure_is_blocked_not_passed (test_vectors.ReferenceTests.test_batch_launch_failure_is_blocked_not_passed) ... ok
test_batch_log_redacts_home_and_project (test_vectors.ReferenceTests.test_batch_log_redacts_home_and_project) ... ok
test_matlab_qt_startup_error_blocks_gate (test_vectors.ReferenceTests.test_matlab_qt_startup_error_blocks_gate) ... ok
test_missing_receipt_cannot_pass (test_vectors.ReferenceTests.test_missing_receipt_cannot_pass) ... ok
test_nonfinite_and_wrong_complex_phase_fail_even_with_matching_power (test_vectors.ReferenceTests.test_nonfinite_and_wrong_complex_phase_fail_even_with_matching_power) ... ok
test_numpy_artifacts_have_correct_dimensions_and_signed_peaks (test_vectors.ReferenceTests.test_numpy_artifacts_have_correct_dimensions_and_signed_peaks) ... ok
test_receipt_rejects_stale_and_malformed_metadata (test_vectors.ReferenceTests.test_receipt_rejects_stale_and_malformed_metadata) ... ok
test_validation_cannot_overwrite_failed_status (test_vectors.ReferenceTests.test_validation_cannot_overwrite_failed_status) ... ok
test_burst_on_first_two_chirps_only (test_vectors.VectorTests.test_burst_on_first_two_chirps_only) ... ok
test_clipping_counts_components_before_saturation (test_vectors.VectorTests.test_clipping_counts_components_before_saturation) ... ok
test_exact_bin_multiples_and_normalization (test_vectors.VectorTests.test_exact_bin_multiples_and_normalization) ... ok
test_frame_length_must_be_exact (test_vectors.VectorTests.test_frame_length_must_be_exact) ... ok
test_frozen_manifest_catches_stale_inputs (test_vectors.VectorTests.test_frozen_manifest_catches_stale_inputs) ... ok
test_invalid_inputs (test_vectors.VectorTests.test_invalid_inputs) ... ok
test_known_iq_bytes_and_nearest_even (test_vectors.VectorTests.test_known_iq_bytes_and_nearest_even) ... ok
test_seed_and_complex_rms (test_vectors.VectorTests.test_seed_and_complex_rms) ... ok
test_signed_phase_and_interleaving (test_vectors.VectorTests.test_signed_phase_and_interleaving) ... ok

----------------------------------------------------------------------
Ran 71 tests in 198.949s

OK
bash tests/portable.sh
Host C tests with AddressSanitizer and UndefinedBehaviorSanitizer
PASS portable CFAR and Kalman
```
