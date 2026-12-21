"""Single-read artificial trial, never a path to a real source or detector.

The caller owns an isolated parent and its cleanup. This function only creates
a fresh child, leaves all residue on failure, and delegates private SQLite
scratch cleanup to the disk reader. Filesystem checks are observations, not
an atomic snapshot against concurrent replacement.
"""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path

from traffic_anomaly import _release_disk as disk, release_example as example
from traffic_anomaly import release_example_cli as builder, release_minute_cli as aggregate
from traffic_anomaly import release_input_package as prepared_store, release_inputs as inputs
from traffic_anomaly import release_minute_package as raw_store
from traffic_anomaly._release_file_reader import ReleaseFileSource
from traffic_anomaly._release_minutes import ReleaseSegment
from traffic_anomaly.release_minute_contract import _same

from . import gate_binding, gate_contrasts, gate_design
from .gate_trial_statistics import RAW_MANIFEST_SHA as _RAW_MANIFEST_SHA, verify_fixed_views

_ERROR = 'ARTIFICIAL_TRIAL_FAILED'
_CSV_SHA = 'e11538582584118e8d0e94605d8136ee09de9485e5a9420853f1cd9b57af11da'
_RECIPE_SHA = 'a53eb84394fce8aceee7d9a73a4d00b74afe96a5d058eb4f79fcef7456f60918'
_BYTES = 47631
_ROWS = 176


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _fixed_qualifications():
    # The first three segments are entirely normal. The last 18 test targets
    # include one attack, one Attempted and one unknown source label.
    test = {'P_U': (15, 1, 2), 'P_B': (16, 1, 1), 'P_A': (15, 2, 1)}
    return {policy: dict(train_full_history_normal=18, calibration_full_history_normal=10,
                         validation_current_normal=10, validation_current_attack=0, validation_current_unknown=0,
                         test_current_normal=normal, test_current_attack=attack, test_current_unknown=unknown)
            for policy, (normal, attack, unknown) in test.items()}


def _fixed_example(directory):
    _require(type(directory) is type(Path()))
    prepared_store._lexical(directory)
    if os.name == 'nt':
        import ctypes
        _require(ctypes.windll.kernel32.GetDriveTypeW(directory.anchor) in (2, 3, 6))
    _require(builder._preflight(str(directory)) == directory)
    path = directory / 'artificial.csv'
    members = dict(builder._members(example.build_release_example(source_csv_path=path)))
    csv = members['artificial.csv']
    _require(len(csv) == _BYTES and sha256(csv).hexdigest() == _CSV_SHA
             and sha256(members['recipe.json']).hexdigest() == _RECIPE_SHA)
    sources, specs, limits = aggregate._spec(members['aggregate-spec.json'])
    _require(sources == [dict(path=str(path), bytes=_BYTES, sha256=_CSV_SHA)]
             and limits == dict(max_total_source_bytes=1048576, max_rows=512, max_database_bytes=8388608,
                                max_elapsed_seconds=30, max_minutes=240))
    segments = tuple(ReleaseSegment(*values) for values in specs)
    recipe = json.loads(members['recipe.json'])
    _require([dict(id=s.id, role=s.role, start=s.start.isoformat(), end=s.end.isoformat())
              for s in segments] == recipe['segments'])
    budget = disk.ReleaseDiskBudget(**{k: v for k, v in limits.items() if k != 'max_minutes'})
    return ReleaseFileSource(path, _BYTES, _CSV_SHA), csv, segments, budget


def _write_csv(directory, source, data):
    # The example CLI reads its file back. Here the hash-checking streaming
    # reader itself owns that single read, so only do an exclusive write.
    directory.mkdir(mode=0o700)
    root = builder._directory_check(directory)
    builder._inventory(directory, root, {})
    with source.path.open('xb') as stream:
        signature = prepared_store._signature(os.fstat(stream.fileno()))
        _require(signature == builder._owned_signature(source.path))
        builder._directory_check(directory, root)
        _require(stream.write(data) == _BYTES)
        stream.flush()
        written = prepared_store._signature(os.fstat(stream.fileno()))
        _require(written[:4] == signature[:4] and written[4] == _BYTES)
    builder._inventory(directory, root, {source.path.name: written})
    return root, written


def _check_disk(result, segments, budget):
    stats = result.resources
    receipts = stats.reader_receipts
    _require(type(result) is disk.ReleaseDiskResult and len(receipts.sources) == 1)
    _require(_same(asdict(receipts.sources[0]), dict(source_ordinal=0, source_bytes=_BYTES,
        source_sha256=_CSV_SHA, logical_rows=_ROWS)))
    _require(_same((receipts.source_content_open_count, receipts.source_bytes_consumed, receipts.logical_rows,
                    stats.unique_fingerprints, stats.cross_file_duplicate_groups), (1, _BYTES, _ROWS, _ROWS, 0)))
    _require(stats.cleanup_status == 'CLEANED' and receipts.source_authentication == 'NOT_AUTHENTICATED'
             and 0 < stats.database_bytes_at_close <= stats.observed_database_high_water_bytes <= budget.max_database_bytes
             and 0 <= receipts.elapsed_seconds <= stats.elapsed_seconds < budget.max_elapsed_seconds)
    # Pin the aggregate from the independent in-memory parser before fitting
    # any artificial preprocessing state. Never fit a substituted result.
    members = dict(raw_store.encode_release_minute_package(result.minutes, segments))
    _require(sha256(members['manifest.json']).hexdigest() == _RAW_MANIFEST_SHA)
    try:
        gate_binding.verify_before_save(result, segments)
    except ValueError as error:
        _require(type(error) is ValueError and error.args == ('GATE_BINDING_MISMATCH',))
    else:
        raise ValueError(_ERROR)


def _round_trip(directory, root, result, segments, design):
    raw_path, prepared_path = directory / 'raw', directory / 'prepared'
    builder._directory_check(directory, root)
    raw_id = raw_store.save_release_minute_package(result.minutes, segments, raw_path)
    raw = raw_store.load_release_minute_package(raw_path)
    _require(raw_id == raw.identity and raw_id.manifest_sha256 == _RAW_MANIFEST_SHA
             and raw.segments == segments and raw.minutes == result.minutes)
    params = design['preparation'].copy()
    for key in ('feature_names', 'windows'):
        params[key] = tuple(params[key])
    config = inputs.ReleasePreparationConfig(**params)
    _require(inputs._config_sha(config) == design['preparation_sha256'])
    prepared = inputs.prepare_release_inputs(raw, config)
    # Check independent statistics and the narrowed common views before
    # saving. The v1 replay intentionally uses a tolerance and saved state.
    _require(verify_fixed_views(raw, prepared) is None)
    builder._directory_check(directory, root)
    prepared_id = prepared_store.save_release_input_package(prepared, prepared_path)
    reloaded = prepared_store.load_release_input_package(prepared_path)
    _require(prepared.identity == prepared_id == reloaded.identity and prepared == reloaded)
    builder._directory_check(directory, root)
    return raw, reloaded


def _verify_reports(derivation, contrasts, raw, prepared, design):
    """Check the two inner claims without relabelling the v1 replay as a refit."""
    expected = _fixed_qualifications()
    for item, counts_key in ((derivation, 'qualifications'), (contrasts, 'qualification_counts')):
        _require(item['gate'] == 'BLOCKED' and item['execution_permitted'] is False
                 and item['model_common_valid_minutes'] is None and item['replay_status'] == 'MATCHED'
                 and item['source_authentication'] == 'NOT_AUTHENTICATED'
                 and item['registered_source_check'] == 'NOT_PERFORMED'
                 and item['fit_parameters'] == 'NOT_REESTIMATED'
                 and _same(item['raw_identity'], asdict(raw.identity))
                 and _same(item['prepared_identity'], asdict(prepared.identity))
                 and item['configuration_sha256'] == design['preparation_sha256']
                 and _same(item['validation_full_history_normal'], dict.fromkeys(expected, 10))
                 and _same(item[counts_key], expected)
                 and _same((item['input_common_minutes'], item['training_count'], item['calibration_count']),
                           (56, 18, 10)))
    _require(derivation['scope'] == 'SAVED_PARAMETER_DERIVATION_ONLY'
             and _same(derivation['operations'], gate_binding._status()['operations'])
             and _same(derivation['preprocessing_count'], prepared.preprocessing.n_samples_seen))
    labels = prepared.labels
    selected = labels.qualification_masks[labels.policies.index(prepared.context.configuration.audit_fit_policy)]
    _require(contrasts['schema'] == 'G13U_AE_CONTRAST_REVIEW_V1'
             and contrasts['scope'] == 'SAVED_INPUT_AND_TEMPLATE_REVIEW_ONLY'
             and contrasts['design_sha256'] == design['design_sha256']
             and contrasts['status'] == 'INPUTS_REVIEWED' and contrasts['model_execution'] == 'NOT_RUN'
             and _same(contrasts['missing_supply'], [])
             and contrasts['common_mask_sha256'] == inputs._mask_sha(prepared.minutes.common_valid)
             and contrasts['train_mask_sha256'] == inputs._mask_sha(selected.train_full_history_normal)
             and contrasts['calibration_mask_sha256'] == inputs._mask_sha(selected.calibration_full_history_normal))


def run_artificial(directory: Path) -> dict:
    """Run the fixed 176-row example in a non-existing local child directory."""
    try:
        source, data, segments, budget = _fixed_example(directory)
        design = gate_design.review()
        root, signature = _write_csv(directory, source, data)
        result = disk._aggregate_release_files((source,), segments,
            scratch_directory=directory / 'scratch', budget=budget)
        builder._inventory(directory, root, {source.path.name: signature})
        _check_disk(result, segments, budget)
        raw, prepared = _round_trip(directory, root, result, segments, design)
        derivation = gate_binding.verify_derivation(result, segments, raw, prepared)
        contrasts = gate_contrasts.review_ae_contrasts(raw, prepared)
        _verify_reports(derivation, contrasts, raw, prepared, design)
        builder._directory_check(directory, root)
        _require(builder._owned_signature(source.path) == signature
                 and builder._names(directory) == {source.path.name, 'raw', 'prepared'})
        summary = aggregate._summary(result, raw.identity)
        return dict(schema='G13U_ARTIFICIAL_TRIAL_V1', status='ARTIFICIAL_REPLAY_MATCHED',
            scope='FIXED_ARTIFICIAL_176_ONLY', gate='BLOCKED', execution_permitted=False,
            registered_source_check='REJECTED_AS_EXPECTED', source_authentication='NOT_AUTHENTICATED',
            model_execution='NOT_RUN', model_common_valid_minutes=None, segment_count=len(segments),
            source_sha256=_CSV_SHA, source_bytes=_BYTES, raw_identity=summary['identity'],
            prepared_identity=asdict(prepared.identity), counts=summary['counts'], resources=summary['resources'],
            derivation=derivation, contrasts=contrasts)
    except Exception:
        raise ValueError(_ERROR) from None
