#!/usr/bin/env python3
"""Package compiled WPMIP tracks without changing their contents.
Example: python package_tracks.py --dataset JRA3Q --projection S0_new --output /glade/work/mingshiy/WPMIP/extratropical_cyclone_tracker/data
Existing reference catalogs are preserved. Diagnostics are printed only.
"""
import argparse
import os
import datetime as dt
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

DEFAULT_DATA_ROOT = Path(os.environ.get('WPMIP_DATA_ROOT', '/glade/work/mingshiy/WPMIP/wpmip_data'))
MODEL_PARENT = re.compile(r'model_tracks_(1day|3day)_shift(\d+)h_(fixed|variable)$')
REFERENCE_PARENT = r'{dataset}_retracked_(1day|3day)_shift(\d+)h$'
CONFIG_RE = re.compile(r'mks_(circle|square)-mfs_(\d+)-pm_(\d+)-gt_([\d.eE+\-]+)$')
TRACK_FILE, INDEX_FILE = '_all_tracks.txt', '_all_tracks_idxs.txt'
COLS = ('time', 'original_step_index', 'track_step', 'lat', 'lon', 'value')


PROJECTION_EXPORT_NAMES = {
    'N0': 'NH_v0',
    #'N0_new': 'NH_v1',
    'S0_new': 'SH_v1',
}

def parse_config(config):
    m = CONFIG_RE.fullmatch(config)
    if m is None: return None
    kernel, size, pred, gt = m.groups()
    return dict(configuration=config, pred_mode=int(pred), minima_kernel=kernel,
                filter_size=int(size), gradient_threshold_pa=float(gt))


def accepts(exp, args):
    cfg = exp['config_parts']
    return ((not args.cadences or exp['cadence'] in args.cadences) and
            (not args.shifts or exp['shift_hours'] in args.shifts) and
            (not args.init_modes or exp['init_mode'] == 'shared' or exp['init_mode'] in args.init_modes) and
            (not args.pred_modes or cfg['pred_mode'] in args.pred_modes) and
            (not args.configs or cfg['configuration'] in args.configs) and
            (not args.models or exp['dataset'] == 'reference_retracked' or exp['model'] in args.models))


def discover(root, args):
    experiments = []
    for parent in sorted(root.iterdir()):
        if not parent.is_dir(): continue
        mm, em = MODEL_PARENT.fullmatch(parent.name), re.fullmatch(REFERENCE_PARENT.format(dataset=args.dataset.lower()), parent.name)
        if not mm and not em: continue
        if mm:
            cadence, shift, init_mode = mm.group(1), int(mm.group(2)), mm.group(3)
            for folder in sorted(parent.iterdir()):
                if not folder.is_dir() or '-mks_' not in folder.name: continue
                model, suffix = folder.name.rsplit('-mks_', 1)
                cfg = parse_config('mks_' + suffix)
                if cfg is None: continue
                exp = dict(dataset='model', cadence=cadence, shift_hours=shift,
                           init_mode=init_mode, model=model, config_parts=cfg, source=folder)
                if accepts(exp, args): experiments.append(exp)
        else:
            cadence, shift = em.group(1), int(em.group(2))
            for folder in sorted(parent.iterdir()):
                if not folder.is_dir(): continue
                cfg = parse_config(folder.name)
                if cfg is None: continue
                exp = dict(dataset='reference_retracked', cadence=cadence, shift_hours=shift,
                           init_mode='shared', model=args.dataset, config_parts=cfg, source=folder)
                if accepts(exp, args): experiments.append(exp)
    return sorted(experiments, key=lambda e: (e['cadence'], e['config_parts']['configuration'],
                  e['shift_hours'], e['dataset'] != 'reference_retracked', e['init_mode'], e['model']))


def release_path(exp, args):
    cfg = exp['config_parts']['configuration']
    base = Path('data') / f'{args.dataset}_{PROJECTION_EXPORT_NAMES[args.projection]}' / exp['cadence'] / cfg / f"shift{exp['shift_hours']:02d}h"
    if exp['dataset'] == 'reference_retracked': return base / f'{args.dataset}_retracked'
    return base / exp['init_mode'] / exp['model']


def _load_compiled(txt, idx, expected_cols=6):
    rows = np.loadtxt(txt, dtype=np.float64, ndmin=2)
    indexes = np.loadtxt(idx, dtype=np.int64, ndmin=2)
    if (rows.shape[1] != expected_cols if expected_cols is not None else rows.shape[1] < 3) or indexes.shape[1] != 2 or not len(indexes) or not len(rows):
        raise ValueError(f'Bad track/index shapes: {rows.shape}, {indexes.shape}')
    if int(indexes[0, 0]) != 0 or int(indexes[-1, 1]) != len(rows):
        raise ValueError('Indices must start at zero and end at number of track rows')
    if np.any(indexes[:, 0] < 0) or np.any(indexes[:, 1] <= indexes[:, 0]):
        raise ValueError('Track indices must have positive length')
    if np.any(indexes[1:, 0] != indexes[:-1, 1]):
        raise ValueError('Track slices must be adjacent, ordered, and non-overlapping')
    return rows, indexes


def validate_pair(txt, idx):
    rows, indexes = _load_compiled(txt, idx)
    counts = Counter()
    for i, (begin, end) in enumerate(indexes):
        seg = rows[begin:end]
        if len(seg) == 1 and np.isfinite(seg[0, 2]) and seg[0, 2] < 0:
            status = int(seg[0, 2])
            if status == -1 and seg[0, 1] < 0: counts['missing_or_bad_csv'] += 1
            elif status == -1: counts['not_detected'] += 1
            elif status == -2: counts['no_shifted_reference'] += 1
            elif status == -3: counts['no_valid_init_or_time'] += 1
            else: raise ValueError(f'Track ID {i}: unrecognized placeholder status {status}')
            continue
        if not np.isfinite(seg).all() or np.any(np.abs(seg[:, 3]) > 90):
            raise ValueError(f'Track ID {i}: invalid latitudes or non-finite track values')
        if np.any(seg[:, 2].astype(np.int64) != np.arange(len(seg))):
            raise ValueError(f'Track ID {i}: track_step is not 0,1,...')
        # Check valid YYYYMMDDHH values and 6-hourly strictly increasing timestamps.
        try:
            tt = [dt.datetime.strptime(str(int(x)), '%Y%m%d%H') for x in seg[:, 0]]
        except ValueError as exc:
            raise ValueError(f'Track ID {i}: invalid YYYYMMDDHH time') from exc
        if any(b - a != dt.timedelta(hours=6) for a, b in zip(tt, tt[1:])):
            raise ValueError(f'Track ID {i}: nonconsecutive 6-hourly valid times')
        counts['detected'] += 1
        counts['valid_center_rows'] += len(seg)
    return dict(n_reference_ids=len(indexes), n_detected=counts['detected'],
                n_not_detected=counts['not_detected'],
                n_no_shifted_reference=counts['no_shifted_reference'],
                n_no_valid_init_or_time=counts['no_valid_init_or_time'],
                n_missing_or_bad_csv=counts['missing_or_bad_csv'],
                n_valid_center_rows=counts['valid_center_rows'])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--dataset', type=str.upper, choices=['ERA5', 'JRA3Q', 'MERRA2'], default=os.environ.get('DATASET', 'ERA5').upper())
    p.add_argument('--projection', choices=['N0', 'N0_new', 'S0_new'], default=os.environ.get('PROJECTION', 'N0'))
    p.add_argument('--tracking-root', type=Path, help='Override the full dataset/projection tracking directory')
    p.add_argument('--output', type=Path, default=Path('./wpmip_cyclone_tracks_release'))
    p.add_argument('--cadences', nargs='+', choices=['1day', '3day'])
    p.add_argument('--shifts', nargs='+', type=int)
    p.add_argument('--pred-modes', nargs='+', type=int)
    p.add_argument('--init-modes', nargs='+', choices=['fixed', 'variable'])
    p.add_argument('--models', nargs='+', help='Restrict forecast models; Selected reference retracking is always included')
    p.add_argument('--configs', nargs='+', help='Select exact mks_...-mfs_...-pm_...-gt_... strings')
    p.add_argument('--include-original-era5', action='store_true', help='Opt in to bundling original ERA5 catalog (check permission/attribution)')
    p.add_argument('--code-files', type=Path, nargs='+', help='Optional exact tracking/organizing scripts and job files to snapshot into code/; audit them for secrets first')
    p.add_argument('--allow-incomplete', action='store_true', help='Skip incomplete/bad experiments; never recommended for a final release')
    p.add_argument('--dry-run', action='store_true', help='Validate and summarize, without creating the release')
    p.add_argument('--require-coverage', action='store_true', help='Error if a model is missing at any requested shift/mode within a discovered cadence/config')
    args = p.parse_args()
    root = (args.tracking_root or DEFAULT_DATA_ROOT / f'_tracking_{args.dataset}_{args.projection}').expanduser().resolve()
    out = args.output.expanduser().resolve()
    if args.dataset not in ('ERA5', 'JRA3Q', 'MERRA2') or args.projection not in ('N0', 'N0_new', 'S0_new'): p.error('Invalid dataset or projection')
    if not root.is_dir(): p.error(f'Tracking root not found: {root}')
    if out == root or root in out.parents: p.error('Output cannot be inside the tracking source tree')
    if args.shifts and any(x < 0 or x % 6 for x in args.shifts): p.error('All genesis shifts must be nonnegative multiples of 6 hours')
    code_files = [f.expanduser().resolve() for f in (args.code_files or [])]
    if any(not f.is_file() for f in code_files): p.error('Every --code-files entry must be an existing file')
    if len({f.name for f in code_files}) != len(code_files): p.error('--code-files filenames must be distinct')
    experiments = discover(root, args)
    if not experiments: p.error('No matching experiments found; check filters and compiled directory paths')
    print(f'Discovered {len(experiments)} experiment directories beneath {root}', flush=True)

    # A model's compiled tracks must match the retracked reference catalog for the SAME shift/config/cadence.
    reference_map = {(e['cadence'], e['shift_hours'], e['config_parts']['configuration']): e
                     for e in experiments if e['dataset'] == 'reference_retracked'}
    observed_model_keys = {(e['cadence'], e['shift_hours'], e['config_parts']['configuration'])
                           for e in experiments if e['dataset'] == 'model'}
    issues = []
    for cadence, shift, cfg in sorted(observed_model_keys):
        if (cadence, shift, cfg) not in reference_map:
            issues.append(dict(issue='missing_reference_retracking', cadence=cadence, shift_hours=shift,
                               init_mode='shared', model=args.dataset, configuration=cfg, source=''))

    # Validation before copying: abort by default rather than silently publish incomplete tracking.
    checked, ref_counts = [], {}
    for j, e in enumerate(experiments, 1):
        track, index = e['source'] / TRACK_FILE, e['source'] / INDEX_FILE
        label = f"{e['cadence']} {e['shift_hours']:02d}h {e['init_mode']:8s} {e['model']:19s} {e['config_parts']['configuration']}"
        if not track.is_file() or not index.is_file():
            reason = 'missing_compiled_pair'
            issues.append(dict(issue=reason, cadence=e['cadence'], shift_hours=e['shift_hours'],
                               init_mode=e['init_mode'], model=e['model'],
                               configuration=e['config_parts']['configuration'], source=str(e['source'])))
            print(f'[{j}/{len(experiments)}] SKIP {label} ({reason})', flush=True)
            continue
        try:
            stats = validate_pair(track, index)
            if stats['n_missing_or_bad_csv']:
                raise ValueError(f"{stats['n_missing_or_bad_csv']} missing/bad source CSV placeholder(s)")
        except (ValueError, OSError) as exc:
            issues.append(dict(issue=f'invalid_compiled_data: {exc}', cadence=e['cadence'],
                               shift_hours=e['shift_hours'], init_mode=e['init_mode'],
                               model=e['model'], configuration=e['config_parts']['configuration'],
                               source=str(e['source'])))
            print(f'[{j}/{len(experiments)}] SKIP {label} ({exc})', flush=True)
            continue
        key = (e['cadence'], e['shift_hours'], e['config_parts']['configuration'])
        if e['dataset'] == 'reference_retracked': ref_counts[key] = stats['n_reference_ids']
        checked.append((e, stats))
        print(f"[{j}/{len(experiments)}] OK   {label} ({stats['n_detected']} detected / {stats['n_reference_ids']} IDs)", flush=True)

    final_checked = []
    for e, stats in checked:
        if e['dataset'] == 'model':
            key = (e['cadence'], e['shift_hours'], e['config_parts']['configuration'])
            if key not in ref_counts or ref_counts[key] != stats['n_reference_ids']:
                issues.append(dict(issue='missing_reference_or_id_count_mismatch',
                                   cadence=e['cadence'], shift_hours=e['shift_hours'],
                                   init_mode=e['init_mode'], model=e['model'],
                                   configuration=e['config_parts']['configuration'], source=str(e['source'])))
                continue
        final_checked.append((e, stats))
    # Coverage matrix: requested shifts/init modes must be represented even when a
    # source folder was never created. Model IDs are inferred separately by cadence,
    # or supplied explicitly with --models. We do not invent unrequested configurations.
    model_groups = defaultdict(set)
    config_groups = defaultdict(set)
    for e in experiments:
        config_groups[e['cadence']].add(e['config_parts']['configuration'])
        if e['dataset'] == 'model':
            model_groups[(e['cadence'], e['config_parts']['configuration'])].add(e['model'])
    seen = {(e['cadence'], e['config_parts']['configuration'], e['shift_hours'], e['init_mode'], e['model'])
            for e, stats in final_checked if e['dataset'] == 'model'}
    coverage = []
    cadences = sorted(set(args.cadences or config_groups))
    for cadence in cadences:
        configs = sorted(set(args.configs or config_groups.get(cadence, set())))
        if not configs and args.require_coverage:
            issues.append(dict(issue='missing_requested_cadence', cadence=cadence, shift_hours='',
                               init_mode='', model='', configuration='', source=''))
        for config in configs:
            observed = [e for e in experiments if e['cadence'] == cadence and e['config_parts']['configuration'] == config]
            if not observed and args.require_coverage:
                issues.append(dict(issue='missing_requested_configuration', cadence=cadence, shift_hours='',
                                   init_mode='', model='', configuration=config, source=''))
            model_universe = sorted(args.models if args.models else model_groups[(cadence, config)])
            shifts = sorted(set(args.shifts or [e['shift_hours'] for e in observed]))
            modes = sorted(set(args.init_modes or ['fixed', 'variable']))
            for shift in shifts:
                if args.require_coverage and (cadence, shift, config) not in reference_map:
                    issues.append(dict(issue='missing_expected_reference_retracking', cadence=cadence,
                                       shift_hours=shift, init_mode='shared', model=args.dataset, configuration=config, source=''))
                for mode in modes:
                    for model in model_universe:
                        present = (cadence, config, shift, mode, model) in seen
                        coverage.append(dict(cadence=cadence, configuration=config, shift_hours=shift,
                                             init_mode=mode, model=model, present=present))
            if not model_universe and args.require_coverage:
                issues.append(dict(issue='no_model_universe_for_configuration', cadence=cadence,
                                   shift_hours='', init_mode='', model='', configuration=config, source=''))
    missing_coverage = [r for r in coverage if not r['present']]
    if missing_coverage:
        print(f'WARNING: {len(missing_coverage)} absent experiments in model/shift/mode coverage matrix', flush=True)
    if not args.require_coverage:
        for r in missing_coverage: print('  MISSING COVERAGE:', r, file=sys.stderr, flush=True)
    if args.require_coverage:
        for r in missing_coverage:
            issues.append(dict(issue='missing_expected_experiment', source='', **{k: r[k] for k in
                               ('cadence', 'shift_hours', 'init_mode', 'model', 'configuration')}))

    if args.include_original_era5:
        if args.dataset != 'ERA5': p.error('--include-original-era5 requires --dataset ERA5')
        original_dir = root.parent / 'era5_tracks' / 'processed_data'
        original_track, original_index = original_dir / 'all_tracks_v2.txt', original_dir / 'all_tracks_idxs_v2.txt'
        if not (original_track.is_file() and original_index.is_file()):
            issues.append(dict(issue='missing_original_era5_catalog', cadence='', shift_hours='',
                               init_mode='', model='ERA5_original', configuration='', source=str(original_dir)))
        else:
            try:
                raw_rows, raw_idx = _load_compiled(original_track, original_index, expected_cols=None)
                if raw_rows.shape[1] < 3: raise ValueError('Original ERA5 track record needs time/lat/lon')
                if any(lenidx != len(raw_idx) for lenidx in ref_counts.values()):
                    raise ValueError('Original ERA5 catalog count differs from retracked reference counts')
            except (ValueError, OSError) as exc:
                issues.append(dict(issue=f'invalid_original_era5: {exc}', cadence='', shift_hours='',
                                   init_mode='', model='ERA5_original', configuration='', source=str(original_dir)))

    print(f'Validated {len(final_checked)} datasets; issues: {len(issues)}', flush=True)
    if issues:
        for issue in issues: print('  ISSUE:', issue, file=sys.stderr, flush=True)
    if args.dry_run:
        print('Dry run complete. No files created.', flush=True)
        if issues and not args.allow_incomplete: sys.exit(2)
        return
    if issues and not args.allow_incomplete:
        sys.exit('Release not created: invalid/incomplete inputs. Fix the issues, or use --allow-incomplete for a draft only.')
    if not final_checked: sys.exit('No complete track/index pairs available')

    # Existing release directories are allowed; only selected track pairs are updated.
    for e, stats in final_checked:
        dest = out / release_path(e, args)
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(e['source'] / TRACK_FILE, dest / 'tracks.txt')
        shutil.copy2(e['source'] / INDEX_FILE, dest / 'track_indices.txt')
    if args.include_original_era5 and not any(i['issue'].startswith(('missing_original', 'invalid_original')) for i in issues):
        base = out / 'reference' / 'original_era5'
        base.mkdir(parents=True, exist_ok=True)
        for fname in ('all_tracks_v2.txt', 'all_tracks_idxs_v2.txt'):
            shutil.copy2(original_dir / fname, base / fname)
    for src in code_files:
        dest = out / 'code' / src.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src != dest.resolve(): shutil.copy2(src, dest)
    print(f'Packaged {len(final_checked)} track pairs at {out / "data" / f"{args.dataset}_{PROJECTION_EXPORT_NAMES[args.projection]}"}; issues: {len(issues)}', flush=True)
    if issues: print('WARNING: This is an incomplete DRAFT release.', flush=True)


if __name__ == '__main__': main()
