from statistics import median

from .analysis import frames
from .core import atomic, digest, read
from .panels import grid_decision, grid_graph


def track(samples, split):
    count = 2 if split else 1
    usable = [
        s
        for s in samples
        if len(s["faces"]) == count and (not split or s["faces"][1][0] - s["faces"][0][0] > 0.29)
    ]
    if len(usable) < max(2, len(samples) * 0.82):
        return []
    if any(s.get("scene") for s in samples):
        return []
    for s in samples:
        if len(s["faces"]) > count:
            centers = [box[0] for box in s["faces"]]
            if split or max(centers) - min(centers) > 0.10:
                return []
    if usable[0]["at"] - samples[0]["at"] > 500 or samples[-1]["at"] - usable[-1]["at"] > 500:
        return []
    if any(b["at"] - a["at"] > 850 for a, b in zip(usable, usable[1:])):
        return []
    curves = []
    for i in range(count):
        points = []
        # A centered filter anticipates movement without following detector jitter.
        for j, s in enumerate(usable):
            x, y, fw, fh = s["faces"][i]
            if fw > 0.45 or fh > 0.68 or fw < 0.055:
                return []
            if j:
                prev = usable[j - 1]["faces"][i]
                if abs(x - prev[0]) > 0.14 or abs(y - prev[1]) > 0.16:
                    return []
            window = [
                v["faces"][i][0] for v in usable[max(0, j - 2) : j + 3] if abs(v["at"] - s["at"]) <= 500
            ]
            target = median(window)
            t = s["at"] / 1000
            if points:
                then, last = points[-1]
                step = 0.08 * (t - then)
                # Hold a stationary camera until the subject exits the dead zone.
                delta = target - last
                target = last + max(-step, min(step, delta)) if abs(delta) > 0.014 else last
            points.append((t, round(target, 5)))
        # Bound FFmpeg expression size. The containment check below uses these
        # exact keyframes, including the final one, even for long clips.
        stride = max(1, (len(points) + 78) // 79)
        points = points[:-1:stride] + points[-1:]
        curves.append(
            [
                p
                for j, p in enumerate(points)
                if j == 0 or j == len(points) - 1 or points[j - 1][1] != p[1] or points[j + 1][1] != p[1]
            ]
        )
    return curves


def position(points, t):
    for (a, x), (b, y) in zip(points, points[1:]):
        if t <= b:
            return x + (y - x) * max(0, (t - a) / (b - a))
    return points[-1][1]


def framing_decision(samples, split, media, zoom, *, gutter=False):
    curves = track(samples, split)
    result = dict(
        samples=len(samples),
        detections=sum(len(s["faces"]) == (2 if split else 1) for s in samples),
        curves=[],
        height=1.0,
    )
    if not curves:
        return result
    native = (9 / (8 if split else 16)) * media["height"] / media["width"]
    # Tighten both panes equally when a half-height crop would show a
    # fragment of the neighboring speaker. Keep the scale fixed for the clip.
    pane_scale = 1
    pane_y = [0.5, 0.5]
    if split:
        available = min(
            min(s["faces"][1][0] - s["faces"][1][2] * 0.6, 1 - s["faces"][0][0] - s["faces"][0][2] * 0.6)
            for s in samples
            if len(s["faces"]) == 2
        )
        if available <= 0 or native > available * 1.28:
            return result
        # Keep a stable side-by-side feed on its own side of the divider.
        if 0.5 <= native <= 0.64 and available >= 0.5:
            available = 0.5
            curves = [[(0, 0.25)], [(0, 0.75)]]
        if gutter:
            # A 90px caption lane between two 275px panes on the 640px canvas.
            native *= 320 / 275
        pane_scale = max(1, native / available)
        native /= pane_scale
        # Allocate the vertical crop once per pane. For a high forehead,
        # discard the unused space below the subject instead of centering.
        loss = 1 - 1 / pane_scale
        if loss:
            for i in range(2):
                boxes = [s["faces"][i] for s in samples if len(s["faces"]) == 2]
                top = min(y - fh * 0.65 for _, y, _, fh in boxes)
                bottom = max(y + fh * 0.6 for _, y, _, fh in boxes)
                start = max(0, bottom - 1 + loss)
                if start > min(loss, top):
                    return result
                pane_y[i] = max(start, min(max(0, top - 0.04), loss / 2)) / loss
    needed = native
    for s in samples:
        if len(s["faces"]) != len(curves):
            continue
        for i, (curve, (x, y, fw, fh)) in enumerate(zip(curves, s["faces"])):
            center = position(curve, s["at"] / 1000)
            # Include lateral tracking error and room around the detected box.
            needed = max(needed, (2 * abs(x - center) + fw * 1.22) * zoom)
            if split:
                # A pane must not slice through the other speaker's face.
                other, _, width, _ = s["faces"][1 - i]
                edge = max(0, min(1 - native, center - native / 2))
                if edge - width / 2 < other < edge + native + width / 2:
                    return result
            if x < fw * 0.5 or x > 1 - fw * 0.5:
                return result
            if zoom > 1 and min(y, 1 - y) < fh * 0.6 + (1 - 1 / zoom) / 2:
                needed = max(needed, native * zoom * 1.04)
    if (split and needed > native) or (not split and (native > 1 or needed > min(1, native / 0.55))):
        return result
    if zoom > 1:
        loss = needed * (1 - 1 / zoom) / 2
        if any(min(x, 1 - x) < fw / 2 + loss for s in samples for x, _, fw, _ in s["faces"]):
            return result
    result.update(curves=curves, height=native / needed, pane_scale=pane_scale, pane_y=pane_y)
    return result


def expression(points):
    # Sum clamped linear ramps. Bound expression complexity on long tracks.
    terms = [str(points[0][1])]
    for (a, x), (b, y) in zip(points, points[1:]):
        if b > a:
            terms.append(f"({y - x:.5f})*clip((t-{a})/{b - a:.4f},0,1)")
    return "+".join(terms)


def focus(plan, source, report):
    zoom = max((z.scale for z in plan.events), default=1)
    group = plan.layout == "group"
    version = "panels3" if group else "framing9"
    path = source.parent / (digest([version, plan.spans(), plan.layout, zoom]) + ".json")
    if path.exists():
        return read(path)
    samples = []
    elapsed = 0
    complete = True
    for a, b in plan.spans():
        first = len(samples)
        observations = frames(source, a, b, 4, panels=True) if group else frames(source, a, b, 4)
        for i, s in enumerate(observations):
            s["at"] += elapsed - a
            if i % 5 == 0:
                report("Tracking faces", s["at"], plan.length())
            samples.append(s)
        # Missing leading/trailing proxy frames are invisible to track's
        # internal gap checks. Never extrapolate across an unobserved span.
        if (
            len(samples) == first
            or samples[first]["at"] - elapsed > 500
            or elapsed + b - a - samples[-1]["at"] > 500
        ):
            complete = False
        elapsed += b - a
    from .media import probe

    media = probe(source, decode=False)
    decision = framing_decision(samples, plan.layout in ("split", "group"), media, zoom, gutter=group)
    if group and complete:
        decision["grid"] = grid_decision(samples)
        # A failed grid must never silently become a crop of only two panels.
        if any(
            s.get("panels") or any(abs(y - 0.5) > 0.25 for _, y, _, _ in s["faces"]) for s in samples
        ):
            decision["curves"] = []
        pairs = [s["faces"] for s in samples if len(s["faces"]) == 2]
        if pairs and all(y > 0.61 for pair in pairs for _, y, *_ in pair):
            decision["curves"] = []
        if media["width"] <= media["height"]:
            decision.update(grid=None, curves=[])
    if not complete:
        decision["curves"] = []
    atomic(path, decision)
    return decision


def emphasis(plan):
    # Smoothstep rises to the requested scale, holds, and returns without a velocity jump.
    terms = []
    for z in plan.events:
        at = plan.output_time(z.at) / 1000
        ramp = z.ramp / 1000
        hold = z.hold / 1000
        x = f"clip(min((t-{at}+{ramp})/{ramp},({at}+{hold}+{ramp}-t)/{ramp}),0,1)"
        terms.append(f"{z.scale - 1:.5f}*({x})*({x})*(3-2*({x}))")
    return "(1" + "".join("+" + s for s in terms) + ")"


# Measure the scaled image before compositing. No pixels from this branch reach the output.
PROOF = (
    ",split[zoomed][measure];[measure]select='not(mod(n,3))',showinfo=checksum=0,nullsink;[zoomed]null"
)


def backdrop(w, h):
    return f"[bg]scale=90:160:force_original_aspect_ratio=increase,crop=90:160,boxblur=10:2,eq=brightness=-0.035:contrast=0.60:saturation=0.68,scale={w}:{h},setsar=1[matte]"


def stage(plan, w, h):
    # Keep the full screen visible. Reserve zoom headroom in the inset.
    split = plan.layout == "stream"
    panes = "split=3[bg][main][cam]" if split else "split=2[bg][main]"
    background = backdrop(w, h)
    scale = max((x.scale for x in plan.events), default=1)
    main = (
        f"[main]scale={w}:{h // 2}:force_original_aspect_ratio=decrease:force_divisible_by=2:reset_sar=1"
    )
    if scale > 1:
        factor = emphasis(plan)
        main += (
            f",scale=w='2*floor(iw*{factor}/{scale}/2)':h='2*floor(ih*{factor}/{scale}/2)':eval=frame,setsar=1"
            + PROOF
        )
    graph = f"{panes};{background};{main}[screen];[matte][screen]overlay=x=(W-w)/2:y=(H-h)/2:shortest=1"
    if split:
        r = plan.camera
        graph += f"[screenbase];[cam]crop=iw*{r.w}:ih*{r.h}:iw*{r.x}:ih*{r.y},scale={w}:{int(h * 0.22)}:force_original_aspect_ratio=decrease:force_divisible_by=2:reset_sar=1[face];[screenbase][face]overlay=x=(W-w)/2:y=(H*0.25-h)/2:shortest=1"
    return graph + ",setsar=1"


def compose(plan, w, h, source, report):
    """Resolve geometry and speech placement together, including the safe fallback."""
    decision = None
    center = None
    if plan.layout in ("track", "split", "group"):
        decision = focus(plan, source, report)
        if plan.layout == "group":
            grid = decision.get("grid")
            if grid:
                return grid_graph(grid, w, h), "grid", grid["caption_y"]
            if decision["curves"]:
                center = 640
    if (
        plan.speaker_auto
        and plan.layout in ("track", "group", "stage")
        and not (plan.layout == "track" and decision["curves"])
    ):
        from .media import probe
        from .speaker import resolve

        media = probe(source, decode=False)
        aspect = media["width"] / media["height"]
        if 1.5 <= aspect <= 1.9 and media["audio"]:
            direction = resolve(source, plan, media, report)
            if direction and (direction["multi"] or plan.layout != "group"):
                directed = directed_graph(plan, w, h, direction, aspect)
                if directed:
                    return directed
    graph, actual = standard_graph(plan, w, h, decision)
    return graph, actual, center


def standard_graph(plan, w, h, decision):
    mode = plan.layout
    if mode in ("stream", "stage"):
        return stage(plan, w, h), mode
    curves = []
    if decision is not None:
        if mode == "group":
            mode = "split"
        curves = decision["curves"]
        if not curves:
            if plan.preset or plan.events:
                return stage(plan, w, h), "stage"
            mode = "fit"
    if mode == "fit":
        return (
            f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:reset_sar=1,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1",
            mode,
        )

    def crop(height, idx):
        scaled = height
        y = plan.y
        if curves:
            x = f"clip(iw*({expression(curves[idx])})-ow/2,0,iw-ow)"
            if mode == "split":
                scaled = 2 * round(height * decision["pane_scale"] / 2)
                y = decision["pane_y"][idx]
        else:
            x = f"(iw-ow)*{plan.anchor if idx == 0 else plan.right}"
        return f"scale={w}:{scaled}:force_original_aspect_ratio=increase:reset_sar=1,crop={w}:{height}:'{x}':(ih-oh)*{y},setsar=1"

    if mode in ("split", "manual_split"):
        if plan.layout == "group":
            pane = 2 * round(h * 275 / 1280)
            return (
                f"split=2[top][bottom];[top]{crop(pane, 0)},pad={w}:{h - pane}:0:0:color=0x101216[aTop];"
                f"[bottom]{crop(pane, 1)}[aBottom];[aTop][aBottom]vstack=inputs=2",
                mode,
            )
        return (
            f"split=2[top][bottom];[top]{crop(h // 2, 0)}[aTop];[bottom]{crop(h // 2, 1)}[aBottom];[aTop][aBottom]vstack=inputs=2",
            mode,
        )
    if curves and decision["height"] < 1:
        # Widen tight shots with a blurred surround instead of clipping temples.
        # Scale the inset before compositing so zoom never removes the forehead.
        height = 2 * int(h * decision["height"] / 2)
        graph = "split=2[bg][speaker];" + backdrop(w, h) + ";[speaker]" + crop(height, 0)
        if plan.events:
            factor = emphasis(plan)
            graph += f",scale=w='2*ceil(iw*{factor}/2)':h='2*ceil(ih*{factor}/2)':eval=frame" + PROOF
        return graph + "[portrait];[matte][portrait]overlay=x=(W-w)/2:y=(H-h)*0.34:shortest=1", mode
    graph = crop(h, 0)
    if plan.events:
        factor = emphasis(plan)
        graph += (
            f",scale=w='2*ceil(iw*{factor}/2)':h='2*ceil(ih*{factor}/2)':eval=frame"
            + PROOF
            + f",crop={w}:{h},setsar=1"
        )
    offset = 0
    for a, b in plan.spans():
        if plan.zoom is not None and a <= plan.zoom < b and mode == "crop":
            at = (offset + plan.zoom - a) / 1000
            factor = f"(1+0.06*max(0,1-abs(t-{at})/0.8))"
            graph += f",scale=w='2*ceil(iw*{factor}/2)':h='2*ceil(ih*{factor}/2)':eval=frame,crop={w}:{h},setsar=1"
        offset += b - a
    return graph, mode


def directed_graph(plan, w, h, direction, aspect):
    """A stable insert above the uncut conversation, or a wider solo portrait."""
    multi = direction["multi"]
    pane = 2 * round(h * (340 if multi else 430) / 1280)
    fraction = 0.36 if multi else 0.455
    vertical = fraction * aspect * (340 if multi else 430) / 360
    if vertical > 1:
        return None
    shots = []
    for shot in direction["shots"]:
        left = max(0, min(1 - fraction, shot["x"] - fraction / 2))
        top = max(0, min(1 - vertical, shot["y"] - vertical * 0.43))
        zoom = max((z.scale for z in plan.events), default=1)
        dx, dy = fraction * (1 - 1 / zoom) / 2, vertical * (1 - 1 / zoom) / 2
        if any(
            x - fw * 0.55 < left + dx
            or x + fw * 0.55 > left + fraction - dx
            or y - fh * 0.55 < top + dy
            or y + fh * 0.55 > top + vertical - dy
            or (not multi and (fh < 0.2 or abs(x - 0.5) > 0.26))
            for x, y, fw, fh in shot["boxes"]
        ):
            continue
        enable = f"gte(t,{shot['start'] / 1000})*lt(t,{shot['end'] / 1000})"
        shots.append((enable, left, top))
    if not shots or len(shots) > 80:
        return None
    active = "+".join(s[0] for s in shots)
    x = "+".join(f"{s[1]:.6f}*{s[0]}" for s in shots)
    y = "+".join(f"{s[2]:.6f}*{s[0]}" for s in shots)
    # Keep the wide view for reactions. Only its position changes on a cut.
    wide = (
        f"[wide]scale={w}:{h // 2}:force_original_aspect_ratio=decrease:force_divisible_by=2:reset_sar=1"
    )
    if plan.events:
        scale = max(z.scale for z in plan.events)
        factor = emphasis(plan)
        wide += (
            f",scale=w='2*floor(iw*{factor}/{scale}/2)':h='2*floor(ih*{factor}/{scale}/2)':eval=frame,setsar=1"
            + PROOF
        )
    pos = f"if({active},H-h,({pane}-h)/2)" if multi else f"({pane}-h)/2"
    graph = (
        f"split=3[bg][wide][detail];{backdrop(w, h)};{wide}[context];"
        f"[matte][context]overlay=x=(W-w)/2:y='{pos}':shortest=1[base];"
        f"[detail]crop=iw*{fraction}:ih*{vertical}:'iw*({x})':'ih*({y})',scale={w}:{pane},setsar=1"
    )
    if plan.events:
        graph += f",scale=w='2*ceil(iw*{factor}/2)':h='2*ceil(ih*{factor}/2)':eval=frame,crop={w}:{pane}"
    return (
        graph + f"[insert];[base][insert]overlay=enable='{active}':shortest=1,setsar=1",
        "speaker",
        778 if multi else 994,
    )
