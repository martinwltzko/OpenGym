"""Opt-in offline GPU comparison; uses temporary synthetic images, no user state."""
import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--size', type=int, default=1024)
    parser.add_argument('--steps', type=int, default=50)
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--modes', nargs='+', choices=['auto', 'balanced', 'sequential', 'model', 'none'],
                        default=['sequential', 'balanced'])
    parser.add_argument('--output', type=Path, default=ROOT/'inference/MOSS/logs/moss-benchmark.json')
    args = parser.parse_args()
    if args.size <= 0 or args.size % 16 or args.steps < 1 or args.repeats < 1:
        parser.error('Use a positive size divisible by 16, and positive steps/repeats.')
    args.output = args.output.expanduser().resolve()
    sys.path.insert(0, str(ROOT/'inference/MOSS'))
    from local_paths import MODEL_DIR, configure
    configure()
    sys.path.insert(0, str(ROOT/'app/models/moss_source'))
    import torch
    from gradio_app import GenerationConfig, ModelRunner
    if not torch.cuda.is_available():
        parser.error('CUDA is required. Run with the installed private MOSS Python on the GPU PC.')
    results = {'gpu': torch.cuda.get_device_name(0), 'size': args.size, 'steps': args.steps,
               'seed': 4291, 'runs': []}
    with tempfile.TemporaryDirectory(prefix='moss-benchmark-') as temporary:
        runner = ModelRunner(temporary, local_files_only=True)
        try:
            for mode in args.modes:
                runner.unload()
                for repeat in range(args.repeats):
                    config = GenerationConfig(prompt='A red ceramic teapot beside a green plant, soft window light.',
                        width=args.size, height=args.size, steps=args.steps, seed=4291, offload=mode)
                    phase, since, phases = None, None, {}

                    def progress(value, desc='', **kwargs):
                        nonlocal phase, since
                        current = ('load' if desc == 'Loading model' else 'encode' if desc == 'Encoding prompt'
                            else 'denoise' if desc.startswith('Sampling') else 'decode' if desc == 'Decoding image'
                            else 'save' if desc == 'Saving images and parameters' else None)
                        if current is None or current == phase:
                            return
                        torch.cuda.synchronize()
                        now = time.perf_counter()
                        if phase is not None:
                            phases[phase] = phases.get(phase, 0) + now - since
                        phase, since = current, now
                        print(f'{mode} run {repeat+1}: {current}', flush=True)

                    torch.cuda.empty_cache()
                    torch.cuda.reset_peak_memory_stats()
                    started = time.perf_counter()
                    row = {'requested_mode': mode, 'repeat': repeat+1}
                    try:
                        _, metadata, _ = runner.generate(str(MODEL_DIR), config, progress)
                        row['effective_mode'] = json.loads(Path(metadata).read_text(encoding='utf-8'))['memory_mode']
                        row['status'] = 'completed'
                    except (ValueError, RuntimeError) as exc:
                        row.update(status='failed', error=str(exc))
                        runner.unload()
                    torch.cuda.synchronize()
                    now = time.perf_counter()
                    if phase is not None:
                        phases[phase] = phases.get(phase, 0) + now - since
                    row.update(seconds=round(now-started, 3), phases={k: round(v, 3) for k, v in phases.items()},
                        peak_allocated_gib=round(torch.cuda.max_memory_allocated()/1024**3, 3),
                        peak_reserved_gib=round(torch.cuda.max_memory_reserved()/1024**3, 3))
                    results['runs'].append(row)
                    args.output.parent.mkdir(parents=True, exist_ok=True)
                    args.output.write_text(json.dumps(results, indent=2)+'\n', encoding='utf-8')
                    print(json.dumps(row), flush=True)
        finally:
            runner.unload()
    print(f'Report: {args.output}', flush=True)
    return 1 if any(row['status'] == 'failed' for row in results['runs']) else 0


if __name__ == '__main__':
    raise SystemExit(main())
