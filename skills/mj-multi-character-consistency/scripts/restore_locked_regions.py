"""Deterministic, same-grid compositing of approved RGBA anchors over MJ output.

No face generation, pose estimation, resizing, relighting, or network. Guarantees
only decoded RGB equality in the frozen canvas's opaque mask, not visual quality.
Requires Pillow. Refuses existing output/report paths and mismatched inputs.
"""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageChops


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def equal_pixels(a, b, mask):
    diff = ImageChops.difference(a.convert('RGB'), b.convert('RGB'))
    r, g, blue = diff.split()
    maximum = ImageChops.lighter(ImageChops.lighter(r, g), blue)
    histogram = maximum.histogram(mask=mask)
    return {'pixels': sum(histogram), 'identical_rgb_pixels': histogram[0],
            'all_identical': histogram[0] == sum(histogram)}


def composite(canvas, candidate, mask):
    if canvas.mode != 'RGBA':
        raise ValueError('Frozen canvas must be RGBA')
    if len({canvas.size, candidate.size, mask.size}) != 1:
        raise ValueError('Same-grid dimensions required; no automatic resize')
    if mask.mode != 'L' or sum(mask.histogram()[1:255]):
        raise ValueError('Mask must be binary L mode (0 or 255)')
    alpha = canvas.getchannel('A')
    core = alpha.point(lambda v: 255 if v == 255 else 0)
    if not core.getbbox():
        raise ValueError('No opaque locked pixels')
    if ImageChops.difference(core, mask).getbbox():
        raise ValueError('Mask must exactly match all opaque canvas pixels')
    if candidate.mode not in ('RGB', 'RGBA'):
        raise ValueError('Candidate must be RGB or opaque RGBA')
    if candidate.mode == 'RGBA' and candidate.getchannel('A').getextrema() != (255, 255):
        raise ValueError('Candidate must be fully opaque')
    result = Image.alpha_composite(candidate.convert('RGBA'), canvas).convert('RGB')
    outside = alpha.point(lambda v: 255 if v == 0 else 0)
    return result, outside


def restore(canvas_path, candidate_path, mask_path, output_path, report_path, expected=None):
    canvas_path, candidate_path, mask_path, output_path, report_path = map(
        lambda p: Path(p).resolve(), (canvas_path, candidate_path, mask_path, output_path, report_path))
    if len({canvas_path, candidate_path, mask_path, output_path, report_path}) != 5:
        raise ValueError('Source, mask, output, and report paths must be distinct')
    if output_path.suffix.lower() != '.png':
        raise ValueError('Lossless PNG output required')
    if output_path.exists() or report_path.exists():
        raise FileExistsError('Output/report exists; use a new versioned path')
    inputs = {'canvas': canvas_path, 'candidate': candidate_path, 'mask': mask_path}
    hashes = {k: sha256(v) for k, v in inputs.items()}
    for key, value in (expected or {}).items():
        if key not in hashes or hashes[key] != value.lower():
            raise ValueError('Frozen input SHA256 mismatch: '+key)
    with Image.open(canvas_path) as source, Image.open(candidate_path) as base, Image.open(mask_path) as protected:
        canvas, candidate, mask = source.copy(), base.copy(), protected.copy()
    result, outside = composite(canvas, candidate, mask)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open('xb') as stream:
        result.save(stream, format='PNG')
    with Image.open(output_path) as saved:
        reopened = saved.convert('RGB')
    core_check = equal_pixels(canvas, reopened, mask)
    outside_check = equal_pixels(candidate, reopened, outside)
    if not core_check['all_identical'] or not outside_check['all_identical']:
        raise RuntimeError('Saved output did not preserve required pixels')
    if any(sha256(path) != hashes[key] for key, path in inputs.items()):
        raise RuntimeError('Input changed during execution')
    report = {
        'status': 'PIXEL_CONTRACT_PASS',
        'method': 'MJ original output plus deterministic approved RGBA anchor compositing',
        'scope': 'Frozen working-canvas opaque pixels only; NOT source master native-resolution identity, arbitrary new angles, or visual seam acceptance.',
        'size': list(result.size),
        'inputs': {k: {'path': str(p), 'sha256': hashes[k]} for k,p in inputs.items()},
        'output': {'path': str(output_path), 'sha256': sha256(output_path)},
        'core_check': core_check, 'outside_check': outside_check,
        'visual_seam_review': 'NOT_RUN', 'scene_or_props_review': 'NOT_RUN',
        'resizing_or_warping': False, 'new_generation_jobs': 0,
    }
    with report_path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('canvas', 'candidate', 'mask', 'output', 'report'):
        parser.add_argument('--'+flag, required=True, type=Path)
    for flag in ('canvas-sha256', 'candidate-sha256', 'mask-sha256'):
        parser.add_argument('--'+flag, required=True)
    args = parser.parse_args()
    expected = {k: getattr(args,k+'_sha256') for k in ('canvas','candidate','mask')}
    report = restore(args.canvas,args.candidate,args.mask,args.output,args.report,expected)
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
