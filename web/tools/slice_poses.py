#!/usr/bin/env python3
"""Cut a mascot pose sheet into one transparent PNG per pose.

A pose sheet is one row of poses on a flat background (default #0E3B2E), all the
same size, feet on one baseline. Poses are found by scanning for columns that are
pure background, so a pose may touch its neighbours vertically but never
horizontally.

Every frame is written on the same canvas, anchored on the feet, so the mascot
does not jump between frames: the feet centroid sits at the same x and the
baseline at the same y in every file.

    python3 tools/slice_poses.py --station paste --in refs/poses-paste.png
    python3 tools/slice_poses.py --station send --in refs/poses-send.png \
        --out public/mascot/poses --bg 0E3B2E --tol 18

Writes <station>-1.png ... <station>-N.png, a row sprite sheet
<station>-sheet.png that repeats each pose enough times to give it its hold, and
the station's entry in the app manifest (src/lib/poses.json) that the player
reads. The sheet is the asset the player animates: background-position-x with
steps(slots), so frames snap and no opacity stacking is needed.
"""
import argparse, json, os, sys
from PIL import Image
import numpy as np


# One loop per station: the pose order the loop plays, the loop length, where it
# starts (negative delay so the four stations are never in phase), the rest pose
# shown when animation is off, and the height the rest pose is fitted to (the
# height the old cut-out art had at that station). Slots are equal steps, so a
# pose that appears more than once is held longer.
PLAN = {
    'paste':    dict(loop=5.2,  delay=-0.3, rest=0, fit=187,
                     slots=[0, 1, 1, 1, 2, 0]),
    'annotate': dict(loop=5.6,  delay=-1.3, rest=0, fit=171,
                     slots=[0, 1, 2, 2, 1, 0]),
    'resolve':  dict(loop=4.6,  delay=-0.7, rest=0, fit=184,
                     slots=[0, 1, 1, 2, 2, 0]),
    'send':     dict(loop=6.4,  delay=-1.6, rest=0, fit=223,
                     slots=[0, 1, 2, 3, 2, 1, 0]),
}


def sample_background(px, ring=20):
    """The sheet's own flat background, taken from the outer border.

    His sheets are not a fixed hex and differ from one another, so the colour is
    sampled rather than assumed: quantise the border pixels, take the commonest
    bucket, and average the pixels inside it.
    """
    h, w = px.shape[:2]
    edge = np.concatenate([
        px[:ring].reshape(-1, px.shape[2]),
        px[-ring:].reshape(-1, px.shape[2]),
        px[:, :ring].reshape(-1, px.shape[2]),
        px[:, -ring:].reshape(-1, px.shape[2]),
    ])[:, :3]
    q = (edge // 4).astype(np.int32)
    keys = q[:, 0] * 100000 + q[:, 1] * 400 + q[:, 2]
    vals, counts = np.unique(keys, return_counts=True)
    mode = vals[counts.argmax()]
    near = edge[keys == mode]
    return near.mean(axis=0)


def parse_colour(text):
    t = text.strip().lstrip('#')
    if len(t) == 3:
        t = ''.join(c * 2 for c in t)
    if len(t) != 6:
        raise SystemExit(f'bad colour: {text}')
    return np.array([int(t[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.int16)


def find_poses(mask, gap):
    cols = mask.any(axis=0)
    runs, start = [], None
    empty = 0
    for x, on in enumerate(cols):
        if on:
            if start is None:
                start = x
            empty = 0
        else:
            if start is not None:
                empty += 1
                if empty >= gap:
                    runs.append((start, x - empty))
                    start = None
    if start is not None:
        runs.append((start, len(cols) - 1))
    return [r for r in runs if r[1] > r[0]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--station', required=True, help='paste | annotate | resolve | send')
    ap.add_argument('--in', dest='src', required=True, help='pose sheet PNG')
    ap.add_argument('--out', default='public/mascot/poses', help='output folder')
    ap.add_argument('--bg', default=None,
                    help='sheet background colour, hex; omit to sample it from the sheet border')
    ap.add_argument('--tol', type=float, default=18.0, help='colour distance treated as background')
    ap.add_argument('--gap', type=int, default=8, help='empty columns that separate two poses')
    ap.add_argument('--pad', type=int, default=6, help='transparent padding around the shared canvas')
    ap.add_argument('--feeth', type=float, default=0.12, help='bottom fraction used to find the feet')
    ap.add_argument('--slots', default=None,
                    help='comma-separated pose index per slot, overrides the built-in plan')
    ap.add_argument('--fit', type=float, default=None,
                    help='height in px the rest pose (pose 1) is scaled to; default from the plan')
    ap.add_argument('--loop', type=float, default=None, help='loop length in seconds')
    ap.add_argument('--delay', type=float, default=None, help='negative animation delay in seconds')
    ap.add_argument('--scale', type=float, default=1.0,
                    help='display scale for the sheet (use 0.5 for a 2x sheet, 1 for 1:1)')
    ap.add_argument('--rest', type=int, default=None,
                    help='pose index shown when animation is off (reduced motion)')
    ap.add_argument('--manifest', default='src/lib/poses.json',
                    help='app manifest the player reads; the station is filled in there')
    args = ap.parse_args()

    sheet = Image.open(args.src).convert('RGBA')
    px = np.array(sheet).astype(np.float32)
    if args.bg:
        bg = parse_colour(args.bg).astype(np.float32)
        print(f'  background {args.bg} (given)')
    else:
        bg = sample_background(px).astype(np.float32)
        print(f'  background sampled from the sheet border: #'
              + ''.join(f'{int(round(c)):02x}' for c in bg))
    dist = np.sqrt(((px[:, :, :3] - bg) ** 2).sum(axis=2))
    solid = (dist > args.tol) & (px[:, :, 3] > 8)
    if not solid.any():
        raise SystemExit('no pose found: every pixel matches the background colour')

    boxes = find_poses(solid, args.gap)
    if not boxes:
        raise SystemExit('no poses found: the sheet is a single connected shape')

    poses = []
    for i, (x0, x1) in enumerate(boxes, start=1):
        sub = solid[:, x0:x1 + 1]
        rows = np.where(sub.any(axis=1))[0]
        y0, y1 = int(rows.min()), int(rows.max())
        band = max(1, int(round((y1 - y0 + 1) * args.feeth)))
        feet = sub[max(0, y1 - band + 1):y1 + 1]
        fx = np.where(feet.any(axis=0))[0]
        anchor_x = x0 + (float(fx.mean()) if len(fx) else (x0 + x1) / 2.0)
        poses.append(dict(i=i, box=(x0, y0, x1, y1), anchor_x=anchor_x, base_y=float(y1)))
        print(f'  pose {i}: x {x0}-{x1}  y {y0}-{y1}  feet anchor x={anchor_x:.1f}  baseline y={y1}')

    half = max(max(p['anchor_x'] - p['box'][0], p['box'][2] - p['anchor_x']) for p in poses)
    top = max(p['base_y'] - p['box'][1] for p in poses)
    W = int(np.ceil(half * 2)) + args.pad * 2
    H = int(np.ceil(top)) + args.pad * 2
    cx = W / 2.0
    base = H - args.pad

    os.makedirs(args.out, exist_ok=True)
    frames = []
    for p in poses:
        canvas = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        x0, y0, x1, y1 = p['box']
        crop = px[y0:y1 + 1, x0:x1 + 1]
        cd = np.sqrt(((crop[:, :, :3] - bg) ** 2).sum(axis=2))
        alpha = np.clip((cd - args.tol * 0.4) / (args.tol * 0.9), 0, 1)
        alpha = np.minimum(alpha, crop[:, :, 3] / 255.0)
        rgb = crop[:, :, :3].copy().astype(np.float32)
        fg = alpha > 0.01
        if fg.any():
            safe = np.where(alpha[..., None] > 0.01, alpha[..., None], 1.0)
            rgb = np.clip(bg + (rgb - bg) / safe, 0, 255)
        tile = np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8)
        dx = int(round(cx - (p['anchor_x'] - x0)))
        dy = int(round(base - (y1 - y0)))
        canvas.paste(Image.fromarray(tile), (dx, dy), Image.fromarray(tile))
        name = f'{args.station}-{p["i"]}.png'
        canvas.save(os.path.join(args.out, name))
        frames.append(name)
        print(f'  wrote {name}  canvas {W}x{H}')

    plan = PLAN.get(args.station, dict(loop=10.0, delay=0.0, rest=0, fit=None, slots=list(range(len(frames)))))
    fit = args.fit if args.fit is not None else plan.get('fit')
    art_h = poses[0]['box'][3] - poses[0]['box'][1] + 1
    if fit:
        k = fit / float(art_h)
        if abs(k - 1.0) > 0.01:
            W2, H2 = max(1, int(round(W * k))), max(1, int(round(H * k)))
            for f in frames:
                fp = os.path.join(args.out, f)
                Image.open(fp).resize((W2, H2), Image.LANCZOS).save(fp)
            print(f'  rest pose {art_h}px -> {fit}px (scale {k:.3f}), canvas {W2}x{H2}')
            W, H, base, cx = W2, H2, H2 - args.pad * k, W2 / 2.0
    union = None
    for f in frames:
        a = np.array(Image.open(os.path.join(args.out, f)))[:, :, 3]
        rows, cols = np.where(a > 8)
        if not len(rows):
            continue
        bb = (int(cols.min()), int(rows.min()), int(cols.max()), int(rows.max()))
        union = bb if union is None else (min(union[0], bb[0]), min(union[1], bb[1]),
                                          max(union[2], bb[2]), max(union[3], bb[3]))
    right_inset = float(W - 1 - union[2]) if union else 0.0
    foot_pad = float(H - 1 - union[3]) if union else 0.0
    art_w = float(union[2] - union[0] + 1) if union else float(W)
    print(f'  art {art_w:.0f}px wide, right inset {right_inset:.0f}px, foot pad {foot_pad:.0f}px')

    plan_loop = plan.get('loop')
    loop = args.loop if args.loop is not None else plan_loop
    delay = args.delay if args.delay is not None else plan['delay']
    rest = args.rest if args.rest is not None else plan['rest']
    n = len(frames)
    if args.slots:
        slots = [int(v) for v in args.slots.split(',')]
    else:
        slots = list(plan['slots'])
    if len(set(slots)) != n:
        # the sheet has a different number of poses than the plan was written
        # for: spread the same number of slots evenly over what did arrive.
        total = max(len(slots), n)
        slots = [min(n - 1, int(round(i * n / total))) for i in range(total)]
        print(f'  {n} poses but plan had {len(set(plan["slots"]))}: even slots {slots}')
    slots = [max(0, min(n - 1, s_)) for s_ in slots]
    rest = max(0, min(n - 1, rest))

    sheet_img = Image.new('RGBA', (W * len(slots), H), (0, 0, 0, 0))
    for i, s_ in enumerate(slots):
        sheet_img.paste(Image.open(os.path.join(args.out, frames[s_])), (i * W, 0))
    sheet_name = f'{args.station}-sheet.png'
    sheet_img.save(os.path.join(args.out, sheet_name))
    print(f'  wrote {sheet_name}  {sheet_img.width}x{sheet_img.height}  {len(slots)} slots')

    manifest = dict(station=args.station, canvas=[W, H], baseline=base, anchor_x=cx,
                    frames=frames, sheet=sheet_name, slots=slots, loop=loop,
                    delay=delay, rest=rest, right_inset=right_inset, foot_pad=foot_pad,
                    source=os.path.basename(args.src))
    if args.manifest:
        app = {}
        if os.path.exists(args.manifest):
            try:
                app = json.load(open(args.manifest))
            except Exception:
                app = {}
        app[args.station] = dict(
            frames=[f'/mascot/poses/{f}' for f in frames],
            sheet=f'/mascot/poses/{sheet_name}',
            frameWidth=W, frameHeight=H, baseline=base,
            slots=slots, loop=loop, delay=delay, rest=rest, scale=args.scale,
            rightInset=right_inset, footPad=foot_pad, artWidth=art_w,
        )
        os.makedirs(os.path.dirname(args.manifest) or '.', exist_ok=True)
        json.dump(app, open(args.manifest, 'w'), indent=2)
        print(f'wired {args.station} into {args.manifest}')

    mpath = os.path.join(args.out, 'poses.json')
    existing = {}
    if os.path.exists(mpath):
        try:
            existing = json.load(open(mpath))
        except Exception:
            existing = {}
    if isinstance(existing, dict) and existing.get('stations'):
        existing['stations'][args.station] = manifest
    else:
        existing = {'stations': {args.station: manifest}}
    json.dump(existing, open(mpath, 'w'), indent=2)
    print(f'{n} poses, {len(slots)} slots -> {args.out} ({W}x{H}, feet at x={cx:.1f}, baseline y={base}, loop {loop}s)')


if __name__ == '__main__':
    main()
