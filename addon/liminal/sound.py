"""What it sounds like there: every lamp hums from where it hangs. Its sound reaches one ear a little sooner and louder than the
other, gets duller behind walls and swells and fades as the camera walks past. The rooms answer with an echo, and lamps that fail crackle."""
import math
import os
import random
import wave

import bpy
import numpy as np
from mathutils import Vector

from . import echo as answers

RATE = 48000
HUM = ((120, .5), (240, .22), (360, .16), (480, .07), (600, .09), (840, .035), (1200, .022))
EAR = .0875  # half a head


def filt(x, lo=None, hi=None, soft=.35):
    """Keeps what lies between two pitches."""
    n = len(x)
    f = np.fft.rfftfreq(n, 1 / RATE)
    g = np.ones(len(f))
    if lo:
        g *= 1 / (1 + (lo / np.maximum(f, 1e-3)) ** (2 / soft))
    if hi:
        g *= 1 / (1 + (f / hi) ** (2 / soft))
    return np.fft.irfft(np.fft.rfft(x) * g, n)


def convolve(x, h):
    n = 1 << (len(x) + len(h) - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(h, n), n)[:len(x)]


def level(h):
    """A steady tone finds the peaks and holes of an echo and would lean to one ear for good: the lamps' tones pass evenly instead."""
    n = 1 << (len(h) * 2).bit_length()
    H, f = np.fft.rfft(h, n), np.fft.rfftfreq(n, 1 / RATE)
    for t, _ in HUM:
        g = 1 / max(.05, abs(H[np.argmin(np.abs(f - t))]))
        H *= 1 + (min(6, g) - 1) * np.exp(-((f - t) / 3) ** 2)
    return np.fft.irfft(H, n)[:len(h)]


def curve(scene, ch):
    from .volume import bags
    path = '["liminal_flick_%s"]' % ch
    ad = scene.animation_data
    if ad and ad.action:
        for b in bags(ad.action):
            for f in b.fcurves:
                if f.data_path == path:
                    return f
    return None


def listen(scene, a, b, cam, step=2):
    """Where the ears are, every other picture, and where the voice comes from and how far that is."""
    at, out, says, known = scene.frame_current, [], [], answers.speakers(scene, cam)
    F = np.unique(np.r_[np.arange(a, b + 1, step), b])
    for f in F:
        scene.frame_set(int(f))
        m = cam.matrix_world
        out.append((m.translation.copy(), m.to_3x3() @ Vector((1, 0, 0)), m.to_3x3() @ Vector((0, 0, -1))))
        says.append(answers.mouth(scene, cam, int(f), a, known))
    scene.frame_set(at)
    return F, out, says


def bake(scene, path, hum=1., air=1., echo=1., clip=None, clip_level=1., seed=1, tell=None, shots=None):
    """shots: (first picture, last picture, camera, its clip or None) for each clip of a stack. Without it, the camera of the scene from start to end."""
    fps = scene.render.fps / scene.render.fps_base
    shots = shots or [(scene.frame_start, scene.frame_end, scene.camera, clip)]
    J = int(RATE * .012)  # at a hard cut one sound goes over into the next this quickly, so nothing clicks
    first = shots[0][0]
    mix, used = np.zeros((2, int((shots[-1][1] + 1 - first) / fps * RATE))), 0
    for n, (a, b, cam, own) in enumerate(shots):
        x, y = int((a - first) / fps * RATE), int((b + 1 - first) / fps * RATE)
        more = J if n < len(shots) - 1 else 0
        m, k = hear(scene, a, b, cam, y - x + more, hum, air, echo, own, clip_level, seed + n, tell)
        if n:
            m[:, :J] *= np.linspace(0, 1, J)
        if more:
            m[:, -J:] *= np.linspace(1, 0, J)
        mix[:, x:x + m.shape[1]] += m[:, :mix.shape[1] - x]
        used = max(used, k)
    peak = np.abs(mix).max()
    mix *= min(1., .89 / max(peak, 1e-6))
    f = int(RATE * .03)
    mix[:, :f] *= np.linspace(0, 1, f)
    mix[:, -f:] *= np.linspace(1, 0, f)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((mix.T * 32767).astype("<i2").tobytes())
    return used


def hear(scene, first, last, cam, N, hum, air, echo, clip, clip_level, seed, tell):
    """What one camera hears from its first to its last picture, N samples of it, and how many lamps there were."""
    fps = scene.render.fps / scene.render.fps_base
    rng = np.random.default_rng(seed)
    F, ears, says = listen(scene, first, last, cam)
    tf = (F - first) / fps * RATE
    T = np.arange(N, dtype=np.float64)
    L = [o for o in scene.objects if o.get("part_of") == "light" and o.get("now", 0) > 0 and not o.hide_render]
    P = np.array([o.matrix_world.translation for o in L]).reshape(-1, 3)
    E = np.array([e[0] for e in ears])
    dry = np.zeros((2, N))
    used = 0
    if len(P):
        near = np.min(np.linalg.norm(P[:, None] - E[None], axis=2), 1)
        pick = [k for k in np.argsort(near)[:40] if near[k] < 16]
        dg = bpy.context.evaluated_depsgraph_get()
        noise = filt(rng.standard_normal(N), 3800, 7000)
        noise /= np.abs(noise).max()
        flick = {}
        for ch in "abc":
            c = curve(scene, ch)
            if c:
                v = np.array([1 + c.evaluate(f) for f in range(first, last + 2)])
                k = np.minimum((T / RATE * fps).astype(int), len(v) - 1)
                flick[ch] = np.convolve(v[k], np.ones(240) / 240, "same")
        for n, k in enumerate(pick):
            o, p = L[k], Vector(P[k])
            r = random.Random(o.name)
            ch = o.get("flicker")
            loud = min(1.6, max(.35, (o["now"] / 25) ** .3)) * (1 if o.data.type == "AREA" else .55) * r.choice((.45, .6, .8, 1., 1.3, 2.))  # some hum louder than others
            tone = [.45 + 1.1 * r.random() for _ in HUM]
            gl, gr, hl, hr, dl, dr, cl = [], [], [], [], [], [], []
            for e, right, ahead in ears:
                d = p - e
                dist = max(.35, d.length)
                u = d / d.length if d.length > 1e-4 else Vector((0, 0, 1))
                hit = scene.ray_cast(dg, e, u, distance=max(.01, dist - .25))
                own = hit[0] and (hit[4] == o.parent or hit[4].get("part_of") == "lamps" or hit[4].get("liminal_person") or hit[4].get("liminal_double"))
                clear = .28 if hit[0] and not own else 1.
                side = max(-1., min(1., u.dot(right)))
                back = .82 + .18 * u.dot(ahead)
                g = clear * back * loud * 2 / (dist + .3) ** 1.6  # a little steeper than in the open, so the nearest ones can be told apart
                gl.append(g * (1 - .45 * max(0, side)))  # the head is in the way of low notes a little, of high ones a lot
                gr.append(g * (1 - .45 * max(0, -side)))
                hl.append(1 - .7 * max(0, side))
                hr.append(1 - .7 * max(0, -side))
                th = math.asin(side)
                dl.append((dist + EAR * (side + th * max(0, side))) / 343)
                dr.append((dist - EAR * (side + th * min(0, side) * -1)) / 343)
                cl.append(clear)
            w = np.hanning(5)[1:-1]
            sm = lambda v: np.interp(T, tf, np.convolve(np.pad(v, 1, "edge"), w / w.sum(), "valid"))
            cl = sm(cl)
            fm, ph, det = flick.get(ch, 1.), [r.random() * 6.283 for _ in HUM], 1 + (r.random() - .5) * .0009
            am = 1 + .05 * np.sin(T / RATE * 6.283 * (.13 + r.random() * .3) + r.random() * 6)
            roll = int(r.random() * N)
            for e, (g, d, far) in enumerate(((sm(gl), sm(dl), sm(hl)), (sm(gr), sm(dr), sm(hr)))):
                t = T / RATE - d
                s = np.zeros(N)
                for (f, a), q, c in zip(HUM, ph, tone):  # high notes do not come through walls
                    s += a * c * np.sin(6.283185 * f * det * t + q) * (cl * far if f > 300 else 1)
                s = np.tanh(s * 1.5) / 1.5
                bz = np.interp(T - d * RATE, T, np.roll(noise, roll)) * np.maximum(0, np.sin(6.283185 * 120 * t)) ** 3 * cl * far
                dry[e] += g * am * (s * (.25 + .75 * fm) + bz * (.22 + (.9 * np.abs(fm - 1) + .25 if ch else 0)))
                if ch in flick:  # each time it catches again, a small tick
                    j = np.flatnonzero(np.diff((fm > .6).astype(np.int8)) > 0)
                    for x in j:
                        m = min(900, N - x)
                        dry[e][x:x + m] += g[x] * .9 * np.exp(-np.arange(m) / 90) * noise[x:x + m]
            used += 1
            if tell:
                tell(n / max(1, len(pick)))
    mix = dry * .13 * hum
    # air that moves somewhere far off, different in each ear, and what one feels more than hears
    a, b, c = (rng.standard_normal(N) for _ in range(3))
    breath = 1 + .25 * np.sin(T / RATE * 6.283 * .07 + 1)
    for e, q in enumerate((a, b)):
        z = filt(.7 * q + .7 * c, 40, 240)
        y = filt(.4 * q + c, 18, 55)
        mix[e] += air * breath * (.016 * z / z.std() + .020 * y / y.std())
    rooms = answers.Rooms(scene, E) if echo else None
    keys = answers.along(rooms, ears, [q for q, _ in says], tf) if rooms and rooms.tree else []
    if any(h for _, h in keys):
        def hums(h):
            e = np.sqrt((h ** 2).sum(1).mean())
            return np.stack([level(q / e) for q in h]) * .42 * min(1.5, max(.6, (e / .6) ** .5)) * echo

        def speaks(h):
            e = np.sqrt((h ** 2).sum(1).mean())
            return h * .85 * min(3., (e / .6) ** -.35) * echo  # a wide hall answers far more softly than a closet; a little of that is evened out, so it is still heard
        mix += answers.play(mix, keys, hums)
        if clip and os.path.exists(clip):
            v = voice(clip, N) * clip_level * .9
            far = np.convolve(np.pad([min(3., max(.3, d)) for _, d in says], 7, "edge"), np.ones(15) / 15, "valid")
            mix += v + answers.play(v * np.interp(T, tf, far), keys, speaks)  # somebody far from the phone is heard more through the room than straight
        return mix, used
    send = mix.copy()
    if clip and os.path.exists(clip):
        v = voice(clip, N) * clip_level
        mix += v * .9
        send += v * .8
    if echo:  # no rooms anywhere near: an echo as of some hall
        n = int(RATE * 1.5)
        t = np.arange(n) / RATE
        for e in range(2):  # hard walls close by first, then a dull tail
            h = rng.standard_normal(n) * np.exp(-t / .26) * (1 - np.exp(-t / .012))
            h = .55 * filt(h, 120, 2600) + .45 * filt(h, 120, 900) * np.exp(-t / .5)
            for k in range(7):
                h[int(RATE * (.006 + .034 * rng.random()))] += .5 * rng.choice((-1, 1)) * .8 ** k
            h = level(h / np.sqrt((h ** 2).sum()))
            mix[e] += convolve(send[e] * .7 + send[1 - e] * .3, h) * .42 * echo
    return mix, used


def voice(path, N):
    """What the phone recorded itself."""
    import aud
    try:
        s = aud.Sound(path).resample(RATE, 1).data()
    except (aud.error, OSError, RuntimeError):
        return np.zeros((2, N))
    s = s.reshape(len(s), -1).astype(np.float64)
    s = np.repeat(s[:, :1], 2, 1) if s.shape[1] == 1 else s[:, :2]
    out = np.zeros((2, N))
    m = min(N, len(s))
    out[:, :m] = s[:m].T
    return np.stack([filt(q, 110, 9000) for q in out])


def lay(scene, path, name="Backrooms sound"):
    """Puts the sound on the timeline, so it plays in Blender and goes into the video."""
    ed = scene.sequence_editor or scene.sequence_editor_create()
    st = ed.strips if hasattr(ed, "strips") else ed.sequences
    for s in [s for s in st if s.name.startswith(name)]:
        d = s.sound
        st.remove(s)
        if d and not d.users:
            bpy.data.sounds.remove(d)
    s = st.new_sound(name, path, 1, scene.frame_start)
    scene.use_audio = False  # not muted
    return s
