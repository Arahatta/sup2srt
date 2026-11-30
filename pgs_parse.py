"""Minimal Blu-ray PGS (.sup) subtitle parser.

Segment type bytes follow ffmpeg pgssubdec / pgsreader:
    PDS=0x14, ODS=0x15, PCS=0x16, WDS=0x17, END=0x80.
ODS run-length decoding follows the PGS spec (same table as ffmpeg).

Captions: karaoke tracks re-send the same glyph shapes (same alpha mask) with
different highlight states every few ms. Consecutive display-set states with
the same per-window shape signature are grouped into ONE caption whose span is
[first appearance, clear/replacement] and whose text is OCR-ed from the most
complete state.
"""

import bisect
import hashlib

import numpy as np
from PIL import Image

SEG_PDS, SEG_ODS, SEG_PCS, SEG_WDS, SEG_END = 0x14, 0x15, 0x16, 0x17, 0x80

MERGE_GAP_MS = 1000  # re-show of the same caption after <= this gap merges


def _u16(b, o):
    return (b[o] << 8) | b[o + 1]


def _u24(b, o):
    return (b[o] << 16) | (b[o + 1] << 8) | b[o + 2]


def _u32(b, o):
    return (b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]


def decode_rle(data, width, height):
    """Decode PGS RLE object data into a (height, width) palette-index array."""
    idx = np.zeros((height, width), dtype=np.uint8)
    y = x = i = 0
    n = len(data)
    while i < n and y < height:
        b = data[i]
        if b:
            if x < width:
                idx[y, x] = b
            x += 1
            i += 1
            continue
        if i + 1 >= n:
            break
        c = data[i + 1]
        if c == 0:  # 00 00 -> end of line
            x = 0
            y += 1
            i += 2
            continue
        if c < 0x40:  # 00 NN -> NN transparent pixels
            x += c
            i += 2
        elif c < 0x80:  # 00 NN MM -> long transparent run
            if i + 2 >= n:
                break
            x += ((c - 0x40) << 8) | data[i + 2]
            i += 3
        elif c < 0xC0:  # 00 NN MM -> run of (NN-0x80) pixels of color MM
            if i + 2 >= n:
                break
            run = c - 0x80
            col = data[i + 2]
            if x < width:
                idx[y, x:min(x + run, width)] = col
            x += run
            i += 3
        else:  # 00 NN MM QQ -> long colored run
            if i + 3 >= n:
                break
            run = ((c - 0xC0) << 8) | data[i + 2]
            col = data[i + 3]
            if x < width:
                idx[y, x:min(x + run, width)] = col
            x += run
            i += 4
        if x > width:  # missing end-of-line marker; treat as line break
            x = 0
            y += 1
    return idx


def _palette_rgb_alpha(pal):
    """Palette dict {id: (Y, Cr, Cb, A)} -> (rgb float array [256,3], alpha [256])."""
    rgb = np.zeros((256, 3), dtype=np.float32)
    alpha = np.zeros(256, dtype=np.float32)
    for pid, (Y, Cr, Cb, A) in pal.items():
        yv = Y - 16.0
        cbv = Cb - 128.0
        crv = Cr - 128.0
        # BT.709 limited-range YCbCr -> RGB
        r = 1.1644 * yv + 1.7927 * crv
        g = 1.1644 * yv - 0.2132 * cbv - 0.5329 * crv
        b = 1.1644 * yv + 2.1124 * cbv
        rgb[pid, 0] = min(max(r, 0.0), 255.0)
        rgb[pid, 1] = min(max(g, 0.0), 255.0)
        rgb[pid, 2] = min(max(b, 0.0), 255.0)
        alpha[pid] = A
    return rgb, alpha


def iter_segments(buf):
    """Yield (seg_type, pts_ms, data_bytes) for every PGS segment."""
    i = 0
    n = len(buf)
    while i + 13 <= n:
        if buf[i:i + 2] != b"PG":
            raise ValueError(f"bad 'PG' magic at offset {i}")
        size = _u16(buf, i + 11)
        yield buf[i + 10], _u32(buf, i + 2) / 90.0, buf[i + 13:i + 13 + size]
        i += 13 + size


def parse_sup(path):
    """Parse .sup into karaoke-grouped captions.

    Returns (captions, objects, stats). A caption is a dict:
      start, end, wid, sig, states: [(comps, palette_dict), ...]
    where comps = [(x, y, forced, crop, obj_tuple)] and obj_tuple is the
    immutable (w, h, rle, bmh, msh) captured at display time.
    """
    buf = open(path, "rb").read()

    objects = {}        # object_id -> (w, h, rle, bmh, msh)
    palettes = {}       # palette_id -> {entry_id: (Y, Cr, Cb, A)}
    frag = {}           # object_id -> [w, h, bytearray] under assembly
    captions = []
    open_caps = {}      # window_id -> caption dict
    stats = {"segments": 0, "display_sets": 0, "missing_objects": 0,
             "clears": 0, "states": 0}
    last_pts = 0.0

    def finalize(cap, end):
        cap["end"] = end
        captions.append(cap)

    dss = []
    for seg_type, pts, data in iter_segments(buf):
        stats["segments"] += 1
        last_pts = max(last_pts, pts)
        dss.append((seg_type, pts, data))
        if seg_type == SEG_END:
            _process_display_set(dss, objects, palettes, frag, open_caps,
                                 finalize, stats, pts)
            stats["display_sets"] += 1
            dss = []

    for wid, cap in list(open_caps.items()):
        finalize(cap, last_pts + 3000)

    # Merge adjacent captions of the same shape (same window) when the gap
    # between them is small: re-shows of one caption separated by a blink.
    captions.sort(key=lambda c: c["start"])
    merged = []
    for cap in captions:
        if (merged and merged[-1]["sig"] == cap["sig"]
                and merged[-1]["wid"] == cap["wid"]
                and cap["start"] - merged[-1]["end"] <= MERGE_GAP_MS):
            merged[-1]["end"] = cap["end"]
            merged[-1]["states"].extend(cap["states"])
        else:
            merged.append(cap)

    # Progressive reveals (animated title cards etc.): consecutive captions
    # in one window whose glyph masks grow monotonically are one animation,
    # not separate subtitles. Chain them and keep the final, complete state.
    merged = _merge_chains(merged)
    return merged, objects, stats


CHAIN_GAP_MS = 150   # replacement happens at the same instant
MICRO_MS = 300       # animation frames are this short; dialog cues are not
MICRO_OV = 0.80      # frame-to-frame glyph persistence inside an animation
LONG_OV = 0.85       # held animation frames vs. real dialog transitions
RUN_MIN = 5          # a run of >= N leftover micro frames is an animation
RUN_GAP_MS = 100


def _state_mask(wcomps):
    """Composite glyph-shape mask of one caption state in absolute coords.

    Returns (x0, y0, bool mask) or None if nothing is drawn.
    """
    x0 = y0 = 1 << 30
    x1 = y1 = 0
    patches = []
    for x, y, forced, crop, obj in wcomps:
        w, h, rle, _bmh, _msh = obj
        idx = decode_rle(rle, w, h)
        m = idx > 0
        if crop is not None:
            cx, cy, cw, ch = crop
            m = m[cy:cy + ch, cx:cx + cw]
            w, h = cw, ch
        if not m.any():
            continue
        patches.append((x, y, m))
        x0 = min(x0, x)
        y0 = min(y0, y)
        x1 = max(x1, x + w)
        y1 = max(y1, y + h)
    if not patches:
        return None
    canvas = np.zeros((y1 - y0, x1 - x0), dtype=bool)
    for x, y, m in patches:
        canvas[y - y0:y - y0 + m.shape[0], x - x0:x - x0 + m.shape[1]] |= m
    return x0, y0, canvas


def _pair_overlap(prev_state, next_state):
    """Fraction of the previous state's glyph pixels still present in the
    next state. None if either state draws nothing."""
    a = _state_mask(prev_state[0])
    b = _state_mask(next_state[0])
    if a is None or b is None:
        return None
    ax, ay, am = a
    bx, by, bm = b
    ux0, uy0 = min(ax, bx), min(ay, by)
    ux1 = max(ax + am.shape[1], bx + bm.shape[1])
    uy1 = max(ay + am.shape[0], by + bm.shape[0])
    fa = np.zeros((uy1 - uy0, ux1 - ux0), dtype=bool)
    fb = np.zeros_like(fa)
    fa[ay - uy0:ay - uy0 + am.shape[0], ax - ux0:ax - ux0 + am.shape[1]] = am
    fb[by - uy0:by - uy0 + bm.shape[0], bx - ux0:bx - ux0 + bm.shape[1]] = bm
    total = int(fa.sum())
    if total == 0:
        return None
    return (fa & fb).sum() / total


def _merge_chains(captions):
    # Pass 1: high-persistence replacements are the same on-screen content
    # (animation frames / karaoke states), not a new subtitle.
    out = []
    for cap in captions:
        if out:
            prev = out[-1]
            if (prev["wid"] == cap["wid"]
                    and 0 <= cap["start"] - prev["end"] <= CHAIN_GAP_MS):
                ov = _pair_overlap(prev["states"][-1], cap["states"][0])
                if ov is not None:
                    micro = (prev["end"] - prev["start"] <= MICRO_MS
                             and cap["end"] - cap["start"] <= MICRO_MS)
                    if ov >= (MICRO_OV if micro else LONG_OV):
                        prev["end"] = cap["end"]
                        prev["states"].extend(cap["states"])
                        continue
        out.append(cap)

    # Pass 2: leftover runs of micro frames (fast-changing animations whose
    # shapes never persist) collapse into a single caption.
    runs = []
    run = []
    for cap in out:
        if (run and run[-1]["wid"] == cap["wid"]
                and 0 <= cap["start"] - run[-1]["end"] <= RUN_GAP_MS
                and cap["end"] - cap["start"] <= MICRO_MS):
            run.append(cap)
        else:
            if len(run) >= RUN_MIN:
                runs.append(run)
            run = [cap] if cap["end"] - cap["start"] <= MICRO_MS else []
    if len(run) >= RUN_MIN:
        runs.append(run)
    dropped = set()
    for run in runs:
        base = run[0]
        for cap in run[1:]:
            base["end"] = cap["end"]
            base["states"].extend(cap["states"])
            dropped.add(id(cap))
    return [c for c in out if id(c) not in dropped]


def _process_display_set(segs, objects, palettes, frag, open_caps, finalize,
                         stats, ds_end_pts):
    epoch_pts = None
    epoch_reset = False
    for t, p, d in segs:
        if t == SEG_PCS and (d[7] & 0xC0) == 0x80:
            epoch_pts = p
            epoch_reset = True
            break
    if epoch_reset:
        objects.clear()
        palettes.clear()
        frag.clear()
        # everything on screen is replaced at an epoch start
        for wid, cap in list(open_caps.items()):
            finalize(cap, epoch_pts if epoch_pts is not None else segs[0][1])
            del open_caps[wid]

    pcs_list = []
    for seg_type, pts, data in segs:
        if seg_type == SEG_PDS:
            pid = data[0]
            pal = {}
            for o in range(2, len(data) - 4, 5):
                pal[data[o]] = (data[o + 1], data[o + 2], data[o + 3],
                                data[o + 4])
            if pal:
                palettes[pid] = pal
        elif seg_type == SEG_ODS:
            obj_id = _u16(data, 0)
            seq = data[3]
            first = bool(seq & 0x80)
            last = bool(seq & 0x40)
            if first:
                w = _u16(data, 7)
                h = _u16(data, 9)
                rle = bytearray(data[11:])
                frag[obj_id] = [w, h, rle]
            elif obj_id in frag:
                # Continuation ODS segments omit the length, width and height.
                frag[obj_id][2].extend(data[4:])
            if last and obj_id in frag:
                w, h, rle = frag.pop(obj_id)
                rle = bytes(rle)
                idx = decode_rle(rle, w, h)
                objects[obj_id] = (
                    w, h, rle,
                    hashlib.md5(idx.tobytes()).hexdigest(),          # exact
                    hashlib.md5((idx > 0).tobytes()).hexdigest(),    # shape
                )
        elif seg_type == SEG_PCS:
            ncomp = data[10]
            comps = []
            o = 11
            for _ in range(ncomp):
                obj_id = _u16(data, o)
                wid = data[o + 2]
                flags = data[o + 3]
                forced = bool(flags & 0x40)
                cropped = bool(flags & 0x80)
                x = _u16(data, o + 4)
                y = _u16(data, o + 6)
                o += 8
                crop = None
                if cropped:
                    crop = (_u16(data, o), _u16(data, o + 2),
                            _u16(data, o + 4), _u16(data, o + 6))
                    o += 8
                comps.append((obj_id, wid, x, y, forced, crop))
            pcs_list.append((pts, data[9], comps))
        elif seg_type == SEG_END:
            break

    for pts, palette_id, comps in pcs_list:
        if not comps:
            # explicit clear of the whole screen
            stats["clears"] += 1
            for wid, cap in list(open_caps.items()):
                finalize(cap, pts)
                del open_caps[wid]
            continue

        by_wid = {}
        for obj_id, wid, x, y, forced, crop in comps:
            obj = objects.get(obj_id)
            if obj is None:
                stats["missing_objects"] += 1
                continue
            by_wid.setdefault(wid, []).append((x, y, forced, crop, obj))
        if not by_wid:
            continue

        pal = palettes.get(palette_id)
        if not pal:
            continue

        for wid, wcomps in by_wid.items():
            sig = _shape_sig(wcomps)
            cap = open_caps.get(wid)
            if cap is not None and cap["sig"] == sig:
                cap["states"].append((wcomps, pal))
                stats["states"] += 1
                continue
            if cap is not None:
                finalize(cap, pts)
            open_caps[wid] = {
                "start": pts, "end": pts, "wid": wid, "sig": sig,
                "states": [(wcomps, pal)],
            }
            stats["states"] += 1


def _shape_sig(wcomps):
    h = hashlib.md5()
    for x, y, forced, crop, obj in wcomps:
        h.update(f"{int(forced)}|{crop}|{obj[4]}".encode())
    return h.hexdigest()


def render_state(wcomps, pal):
    """Composite one caption state (alpha over black) -> cropped RGB PIL image.

    Returns None if the state is fully transparent.
    """
    rgb, alpha = _palette_rgb_alpha(pal)
    x0 = y0 = 1 << 30
    x1 = y1 = 0
    patches = []
    for x, y, forced, crop, obj in wcomps:
        w, h, rle, _bmh, _msh = obj
        idx = decode_rle(rle, w, h)
        if crop is not None:
            cx, cy, cw, ch = crop
            idx = idx[cy:cy + ch, cx:cx + cw]
            w, h = cw, ch
        a = alpha[idx]
        if a.max() <= 0:
            continue
        patches.append((x, y, idx, a))
        x0 = min(x0, x)
        y0 = min(y0, y)
        x1 = max(x1, x + w)
        y1 = max(y1, y + h)
    if not patches:
        return None
    cw, ch = x1 - x0, y1 - y0
    canvas = np.zeros((ch, cw, 3), dtype=np.float32)
    for x, y, idx, a in patches:
        af = (a / 255.0)[:, :, None]
        src = rgb[idx] * af
        dst = canvas[y - y0:y - y0 + idx.shape[0],
                     x - x0:x - x0 + idx.shape[1], :]
        dst[:] = src + dst * (1.0 - af)
    return Image.fromarray(canvas.astype(np.uint8), "RGB")
