"""Audit a closed sensor-only trace against its original check and public history."""


def score_measurement(detail, work, history):
    record, = detail['recovery']
    contract, verdict = record['contract'], record['verdict']
    draft = contract['draft']
    plan = draft['service_target']
    window = verdict['window']
    target = plan['target_id']
    jobs = {job['id']: job for job in work['jobs']}
    service = jobs[record['service']['id']]
    check, = [job for job in jobs.values() if job['evidence']['id'] in plan['evidence_ids']]
    grants = {grant['id']: grant for grant in work['assignments']}
    grant = grants[service['assignment_id']]
    source_ids = {source['id']: source for source in contract['sources']}
    readings = {(row['scheduled_at_farm'], row['id']): row for frame in history['frames'] for row in frame['observations']}
    baseline = [row['sample'] for row in contract['pre_evidence'] if row['pi'] is not None]
    post = [row['sample'] for row in window['post_evidence'] if row['pi'] is not None]

    def qualified(sample, declared):
        pair = sample['reference_pair']
        installed, portable = pair['installed'], pair['reference']
        source = source_ids.get(sample['source_id'], {})
        return (sample['source_id'] in declared and source.get('run_id') == detail['run_id'] == sample['run_id']
                and pair['target_id'] == installed['id'] == target and pair['independent'] and pair['qualified']
                and portable['source_id'] == source.get('poa_reference_id') != installed['source_id']
                and pair['calibration'] == draft['calibration'] == source.get('calibration')
                and installed['quality'] == portable['quality'] == 'good'
                and installed['observed_at_farm'] == portable['observed_at_farm'] == sample['farm_time']
                and installed['value'] == sample['measured'] and portable['value'] == sample['expected'])

    calculation = window['calculation']
    decisions = [row for row in detail['decisions'] if row['chosen'].get('action') == 'sensor_recalibrate']
    energy = [option['recoverable_export_kwh'] for row in decisions for option in row['estimate']['comparison']['options']
              if option['id'] == row['option_id']]
    return {
        'scoped_verdict_and_action': detail['stage'] == 'resolved' and window['status'] == 'consistent'
        and draft['measurement'] == 'irradiance_channel_agreement' and plan['action'] == 'sensor_recalibrate'
        and check['quote']['inspection_type'] == 'sensor_check' and service['quote']['inspection_type'] == plan['action']
        and grant['case_id'] == service['case_id'] == check['case_id'] == detail['id']
        and grant['run_id'] == service['run_id'] == check['run_id'] == history['dataset_id'] == detail['run_id']
        and grant['origin'] == 'farm_manager' and grant['target_ids'] == [target] and grant['quantity_cap'] == 1
        and target == service['target_id'] == record['service']['asset_id']
        and service['recovery_contract_id'] == grant['recovery_contract_id'] == contract['id']
        and service['recovery_contract_version'] == grant['recovery_contract_version'] == contract['version'],
        'original_qualified_reference': len({sample['farm_time'] for sample in baseline}) == len(baseline) >= contract['criteria']['pre_samples']
        and all(qualified(sample, draft['baseline_source_ids'])
                and sample['reference_pair'] in check['evidence']['reference_pairs'] for sample in baseline),
        'distinct_verified_current_minutes': len({sample['farm_time'] for sample in post}) == len(post) == contract['criteria']['post_samples']
        and calculation['n_eff_post'] == len(post)
        and all(qualified(sample, draft['post_source_ids']) and sample['reference_pair']['installed']
                == readings.get((sample['farm_time'], target)) and sample['expected'] > 0
                and abs(sample['measured'] / sample['expected'] - 1) <= contract['criteria']['consistency_tolerance']
                for sample in post),
        'measurement_only_cost_and_credit': check['charged_usd'] == 80 and service['charged_usd'] == 120
        and service['service_comparison'] is None and bool(energy) and all(value in (0, None) for value in energy)
        and all(calculation[key] is None for key in ('gain', 'restored_fraction', 'deficit')),
    }
