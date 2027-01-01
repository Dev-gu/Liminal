"""How somebody walks, worked out from nothing but the way they take: where each foot is set down, how the hips ride over it, how the back and the arms answer.

The feet come first: a foot that is on the floor stays exactly where it is until it is lifted, so nobody ever slides.
When and how far to step follows from the speed, as measured on people: the quicker, the longer the step and the quicker the next one, both by about the
same share. What hips, back, shoulders, head and arms do over a stride is measured: mean curves of many strides of real people, out of the free motion capture
of Carnegie Mellon University (mocap.cs.cmu.edu, made with funding from NSF EIA-0196217), laid over the steps worked out here. Lengths are shares of the height of the body, after Drillis and Contini.

Only numpy: no Blender in here, so it can be tried out by itself. Metres, seconds, z is up, turns are counted from +x. Side 0 is left, 1 is right."""
import json
import math
import os

import numpy as np

# shares of the height
HIP, SHOULDER, HEAD, EYE, ANKLE = .534, .818, .930, .936, .045
THIGH, SHANK, UPPER, FORE = .245, .246, .186, .150
HIPW, SHW = .052, .097
HEEL, BALL = .035, .085  # behind the ankle, ahead of it


class Shares:
    """How long everything is as shares of the height. These are usual ones; a real figure brings its own."""
    HIP, SHOULDER, HEAD, EYE, ANKLE, THIGH, SHANK, UPPER, FORE, HIPW, SHW, HEEL, BALL = HIP, SHOULDER, HEAD, EYE, ANKLE, THIGH, SHANK, UPPER, FORE, HIPW, SHW, HEEL, BALL


JOINTS = 74  # the same points that the limbs of a cut out person have, so the same body can be bent by them
L_, R_ = (5, 7, 62, 9, 11, 13, 15, 16, 17, 42), (6, 8, 41, 10, 12, 14, 18, 19, 20, 21)  # shoulder, elbow, wrist, hip, knee, ankle, big toe, small toe, heel, first point of the hand


def soft(x, s):
    """Gaussian smoothing along the pictures, s in pictures. The ends keep what they have."""
    x = np.asarray(x, float)
    n = int(math.ceil(3 * s))
    if s < .3 or len(x) < 2:
        return x.copy()
    k = np.exp(-.5 * (np.arange(-n, n + 1) / s) ** 2)
    k /= k.sum()
    flat = x.reshape(len(x), -1)
    # mirrored through the end point: a steady walk stays a steady walk up to the last picture
    i = np.arange(1, n + 1)
    a, b = 2 * flat[:1] - flat[np.minimum(i[::-1], len(x) - 1)], 2 * flat[-1:] - flat[np.maximum(len(x) - 1 - i, 0)]
    q = np.concatenate([a, flat, b])
    return np.stack([np.convolve(q[:, j], k, "valid") for j in range(q.shape[1])], 1).reshape(x.shape)


def ease(u):
    u = np.clip(u, 0, 1)
    return u * u * u * (u * (6 * u - 15) + 10)


def wander(n, fps, seed, slow=.23):
    """Slow small movement that never repeats, about -1 to 1: nobody stands like a post."""
    r, t = np.random.RandomState(seed % 2 ** 31), np.arange(n) / fps
    return sum(a * np.sin(2 * np.pi * (slow * f * t + r.rand())) for a, f in ((.5, 1), (.32, 1.73), (.22, 2.91), (.12, 5.3)))


# ways of walking: how much of the speed is steps rather than reach, how far one leans, how the head hangs, how far the arms are bent
KINDS = {"CALM": (1., .0, .0, .0), "SLOW": (.94, .01, .03, .0), "BRISK": (1.06, .03, -.02, .18), "CAREFUL": (1.12, .07, .02, .30), "TIRED": (.90, .11, .42, -.08), "COOL": (.90, -.05, -.05, .0)}
CURVES = {}


def curves(kind):
    """What a body does over a stride: {name: (mean, cosines, sines)}, the speed it was measured at. Phase 0 is where the left foot lands."""
    if not CURVES:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "walks.json")
        CURVES.update(json.load(open(p)))
    q = CURVES[kind]
    c = np.array(q["c"])
    h = len(c) // 2
    return {n: (c[0, i], c[1:h + 1, i], c[h + 1:, i]) for i, n in enumerate(CURVES["names"])}, q["speed"]


def cadence(v):
    """Steps a second at v metres a second. Step length over steps a second stays nearly the same for one person at any speed: about .39 m s in adults, a little more here, which looks calmer."""
    return float(np.clip(math.sqrt(max(v, 1e-6) / .41), .85, 3.1))


def parts(at, fps, most=7.):
    """A film is cut: where whoever films jumps to another place, a new walk begins. [(first, last + 1)]"""
    if len(at) < 2:
        return [(0, len(at))]
    d = np.linalg.norm(np.diff(at, axis=0), axis=1)
    usual = np.array([np.median(d[max(0, i - 6):i + 7]) for i in range(len(d))])
    cut = [i + 1 for i in np.nonzero(d > np.maximum(most / fps, 6 * usual + .15))[0]]
    return list(zip([0, *cut], [*cut, len(at)]))


class Walk:
    """One walk without a cut. root: (n, 2) where the middle of the body is meant to be, yaw: which way the hips face, ground(x, y, z): height of the
    floor there, seen from height z, or None. high: how high the eyes may be over the floor (crouching), or None."""

    def __init__(self, root, yaw, fps, ground, near, tall=1.75, seed=1, low=None, body=None, kind="CALM"):
        self.kind = kind
        self.b = body or Shares()
        self.n, self.fps, self.H, self.seed = len(root), fps, tall, seed
        self.root, self.yaw, self.ground, self.near = np.asarray(root, float), np.unwrap(yaw), ground, near
        self.low = np.zeros(self.n) if low is None else low  # 0 upright, 1 squatting
        v = np.gradient(self.root, axis=0) * fps if self.n > 1 else np.zeros((1, 2))
        self.v = soft(v, .12 * fps)
        self.speed = np.linalg.norm(self.v, axis=1)
        self.steps()
        self.feet()
        self.body()

    def at(self, a, t):
        """Value of a row per picture at time t in seconds."""
        x = min(max(t * self.fps, 0), self.n - 1)
        i = int(x)
        j = min(i + 1, self.n - 1)
        return a[i] + (a[j] - a[i]) * (x - i)

    def spot(self, s, t):
        """Where foot s would be if somebody stood still there at time t: x, y, turn."""
        p, y, v = self.at(self.root, t), float(self.at(self.yaw, t)), float(self.at(self.speed, t))
        w = self.H * (self.b.HIPW + .012 - .018 * min(1, v / 1.1) + .05 * float(self.at(self.low, t))) * (1 if s == 0 else -1)
        return np.array([p[0] - math.sin(y) * w, p[1] + math.cos(y) * w]), y + (.12 if s == 0 else -.12) * (1 - .6 * min(1, v))

    def floor(self, p, yaw, t, other):
        """Height and slope of the floor under a foot, moved a little where there is none: (x, y, height, slope)"""
        z = float(self.at(self.near, t))
        d = np.array([math.cos(yaw), math.sin(yaw)])
        for go in (0, .1, -.1, .2, -.2, .3):
            q = p + d * go
            a, b = (self.ground(*(q + d * self.H * k), z) for k in (-self.b.HEEL, self.b.BALL))
            if a is None or b is None or max(abs(a - other), abs(b - other)) > .5:
                continue
            tilt = math.atan2(b - a, self.H * (self.b.HEEL + self.b.BALL)) if abs(b - a) < .09 else 0.
            if tilt == 0. and abs(b - a) > .02:
                continue  # half over an edge
            return q, a + (b - a) * self.b.HEEL / (self.b.HEEL + self.b.BALL) if tilt else max(a, b), tilt
        a = self.ground(*p, z)
        return p, other if a is None or abs(a - other) > .5 else a, 0.

    def steps(self):
        """Every time a foot is set down: [lifted, set down, x, y, height, turn, slope]. One list for each foot."""
        end, t = (self.n - 1) / self.fps, 0.
        self.down = [[], []]
        z = self.ground(*self.root[0], float(self.near[0]))
        z = float(self.near[0]) - 1.5 if z is None else z
        for s in (0, 1):
            p, y = self.spot(s, 0)
            q, h, tilt = self.floor(p, y, 0, z)
            self.down[s].append([-9., -9., *q, h, y, tilt])
        last, rest = 1, 0.
        r = np.random.RandomState((self.seed * 7 + 3) % 2 ** 31)
        dt = .01
        while t < end + .6:
            v = float(self.at(self.speed, t + .3))
            f = cadence(max(v, float(self.at(self.speed, t + .6))) if v > .05 else v) * KINDS[self.kind][0]
            swing = min(.8 / f, .62) if v > .25 else .46
            ahead = self.at(self.v, t + .3)
            best = None
            moving = v > .13
            for s in ((1 - last,) if moving else (1 - last, last)):
                foot = self.down[s][-1]
                (p, y), here = self.spot(s, t), np.array(foot[2:4])
                turn = abs(math.remainder(y - foot[5], 2 * math.pi))
                off = p - here
                if moving:
                    # a foot is done when the body is past it by half of what it covers while the foot stands
                    way = ahead / max(v, 1e-6)
                    # and it has to be lifted in time for the other one not to be left too far behind: that is how somebody sets off, too
                    late = self.spot(1 - s, t + swing)[0] - np.array(self.down[1 - s][-1][2:4])
                    need = max(float(off @ way) / max(.72 * v / f, .045), float(late @ way) / max(.53 * v / f, .05), np.linalg.norm(off - way * float(off @ way)) / .17, turn / .55)
                else:
                    dist = float(np.linalg.norm(off))
                    need = max(dist / .15, turn / .5)
                    if rest > .45 and (dist > .055 or turn > .3):
                        need = max(need, 1.)  # comes to stand properly
                if need >= 1 and (best is None or need > best[0]):
                    best = need, s
            rest = 0. if moving else rest + dt
            if best is None:
                t += dt
                continue
            s = best[1]
            lift, land = t, t + swing * (1 + .04 * (r.rand() - .5))
            then = float(self.at(self.speed, land + .2))
            stand = (1.2 / cadence(then) if then > .25 else .3)
            mid = land + (.4 if v > .25 else .5) * stand  # the body is never in the middle between the feet: nearer to the one in front
            p, y = self.spot(s, mid)
            now = self.spot(s, land)[0]
            go, most = p - now, .5 * then / cadence(then) + .04  # not farther than the leg reaches when the body is still behind
            p = now + go * min(1., most / max(float(np.linalg.norm(go)), 1e-6))
            other = self.down[1 - s][-1]
            # feet do not cross
            o, yy = np.array(other[2:4]), float(self.at(self.yaw, land))
            left = np.array([-math.sin(yy), math.cos(yy)]) * (1 if s == 0 else -1)
            side, least = float((p - o) @ left), self.H * .045
            if side < least:
                p = p + left * (least - side)
            p = p + (r.rand(2) - .5) * .02
            q, h, tilt = self.floor(p, y, land, self.down[s][-1][4] if abs(self.down[s][-1][4] - other[4]) < .05 else other[4])
            self.down[s].append([lift, land, *q, h, y, tilt])
            last = s
            t = land + (.2 / f if v > .25 else .12)  # both are down for a moment

    def feet(self):
        """Ankle, heel, ball and toe of both feet in every picture, and how much of the weight each one carries."""
        n, H, fps = self.n, self.H, self.fps
        self.ankle, self.heel, self.ball, self.toe = (np.zeros((2, n, 3)) for _ in range(4))
        self.load, self.pitch, self.turn = np.ones((2, n)), np.zeros((2, n)), np.zeros((2, n))
        T = np.arange(n) / fps
        up_, back, fore = H * self.b.ANKLE, H * self.b.HEEL, H * self.b.BALL
        for s in (0, 1):
            D = self.down[s]
            j = 0
            for k, t in enumerate(T):
                while j + 1 < len(D) and t >= D[j + 1][1]:
                    j += 1
                a, b = D[j], D[j + 1] if j + 1 < len(D) else None
                size = lambda p, q: min(1., math.hypot(q[2] - p[2], q[3] - p[3]) / (.78 * H)) if p and q else 0.
                off, hit = size(a, b), size(D[j - 1], a) if j else 0.
                lift = b[0] if b else 1e9
                if t < lift:  # stands
                    x, y, z, yaw, tilt = a[2:7]
                    since, left = t - a[1], lift - t
                    stood = max(.15, lift - a[1]) if b else 1.
                    th = -.34 * hit * (1 - ease(since / (.16 * min(stood, .8))))  # comes down heel first
                    th += .80 * off * float(np.clip(1 - left / (.42 * min(stood, .8)), 0, 1)) ** 1.8  # and rolls off over the ball
                    w, roll, low = 0., 1. if th > 0 else 0., 0.
                    load = 1.
                else:
                    u = (t - b[0]) / (b[1] - b[0])
                    w = float(ease(u * .96 + .02))
                    x, y = (a[i] + (b[i] - a[i]) * w for i in (2, 3))
                    yaw = a[5] + math.remainder(b[5] - a[5], 2 * math.pi) * w
                    tilt = a[6] + (b[6] - a[6]) * w
                    rise = float(ease(u * 1.5)) if b[4] > a[4] else float(ease(u * 1.35 - .35))  # first up, then over: nobody kicks a step
                    z = a[4] + (b[4] - a[4]) * rise
                    high = (.022 + .045 * off) * H / 1.75 + .02 * min(1, abs(b[4] - a[4]) / .2)
                    low = high * math.sin(math.pi * min(1, u * 1.02)) ** 1.3 if u < 1 else 0.
                    th = .80 * off * (1 - float(ease(u / .62))) * (1 + 1.1 * u) - .34 * off * float(ease((u - .45) / .5))
                    roll, load = 1 - float(ease(u / .8)), 0.
                f = np.array([math.cos(yaw), math.sin(yaw), 0])
                up = np.array([0, 0, 1.])
                c_, s_ = math.cos(tilt), math.sin(tilt)
                f, up = f * c_ + up * s_, up * c_ - f * s_
                base = np.array([x, y, z + low])
                lean = lambda v_, th_: f * (v_[0] * math.cos(th_) + v_[1] * math.sin(th_)) + up * (v_[1] * math.cos(th_) - v_[0] * math.sin(th_))
                # the foot turns about the ball when the heel comes up and about the heel when the toes do
                hub = roll * fore - (1 - roll) * back
                p = base + f * hub
                self.ankle[s, k] = p + lean((-hub, up_), th)
                self.heel[s, k] = p + lean((-hub - back, .004), th)
                self.ball[s, k] = p + lean((fore - hub, .004), th)
                self.toe[s, k] = self.ball[s, k] + (f * .040 * H if th > 0 else lean((.040 * H, 0), th))
                self.load[s, k], self.pitch[s, k], self.turn[s, k] = load, th, yaw
        # the weight goes over while both are down
        self.load = np.stack([soft(q, .055 * fps) for q in self.load])
        self.load /= np.maximum(self.load.sum(0), 1e-3)

    def body(self):
        n, H, fps = self.n, self.H, self.fps
        f = np.stack([np.cos(self.yaw), np.sin(self.yaw)], 1)
        left = np.stack([-f[:, 1], f[:, 0]], 1)
        idle = np.clip(1 - self.speed / .5, 0, 1)
        w = [wander(n, fps, self.seed + i) for i in range(6)]
        fa = np.stack([((self.ankle[s, :, :2] - self.root) * f).sum(1) for s in (0, 1)])
        split = np.clip(soft(fa[0] - fa[1], .03 * fps), -.9, .9)  # how far the left foot is ahead of the right one
        # the hips go over whichever foot carries
        over = (self.load[:, :, None] * self.ankle[:, :, :2]).sum(0)
        side = np.clip(((over - self.root) * left).sum(1), -.13, .13)
        side = soft(side, .07 * fps) * .36
        along_ = soft(np.clip(((over - self.root) * f).sum(1), -.1, .1), .2 * fps) * idle * .5
        self.hip = np.zeros((n, 3))
        self.hip[:, :2] = self.root + left * (side + .012 * idle * w[0])[:, None] + f * (along_ + .008 * idle * w[1] - .16 * H * self.low * .5)[:, None]
        stance = np.stack([self.ankle[s] for s in (0, 1)])
        leg = (self.b.THIGH + self.b.SHANK) * H
        hw = self.b.HIPW * H
        best = self.b.HIP * H - self.low * .350 * H
        reach = np.full(n, 1e9)
        feet = soft((self.load * self.ankle[:, :, 2]).sum(0), .16 * fps)
        for s in (0, 1):
            h = self.hip[:, :2] + left * (hw if s == 0 else -hw)
            d = np.linalg.norm(stance[s, :, :2] - h, axis=1)
            bend = .9975 - .004 * np.clip(self.speed / 1.3, 0, 1)
            top = stance[s, :, 2] + np.sqrt(np.maximum((leg * bend) ** 2 - d ** 2, (.45 * leg) ** 2))
            reach = np.minimum(reach, np.where(self.load[s] > .04, top, 1e9))
        reach = np.where(reach > 1e8, feet + best - self.b.ANKLE * H, reach)
        z = np.minimum(reach, feet - self.b.ANKLE * H + best)
        k = max(1, int(.085 * fps))
        low = np.array([z[max(0, i - k):i + k + 1].min() for i in range(n)])
        self.hip[:, 2] = np.minimum(soft(low, .05 * fps), reach) + .003 * idle * w[2]
        # where in a stride every picture is: whole when the left foot lands, half when the right one does
        marks = sorted([(q[1], 0) for q in self.down[0][1:]] + [(q[1], 1) for q in self.down[1][1:]])
        T, at, ph = np.arange(n) / fps, [], []
        for t, s in marks:
            x = .5 * s if not ph else ph[-1] + (.5 if (ph[-1] % 1 > .25) != bool(s) else 1.)
            at.append(t)
            ph.append(x)
        if at:
            f = .5 * cadence(float(self.speed.mean()))
            self.phase = np.interp(T, [at[0] - 9, *at, at[-1] + 9], [ph[0] - 9 * f, *ph, ph[-1] + 9 * f])
            self.phase = soft(self.phase, .06 * fps)
        else:
            self.phase = np.zeros(n)
        C, at_speed = curves(self.kind)
        much = np.clip(soft(self.speed, .12 * fps) / at_speed, 0, 1.5) ** .8 * (1 + .10 * wander(n, fps, self.seed + 31, .4))  # no two strides are the same
        self.stride = lambda name, s=0: much * self.wave(C[name], self.phase + .5 * s)
        self.twist, self.list, self.counter = -self.stride("twist"), self.stride("list"), -self.stride("ctwist")
        self.split, self.w, self.idle = split, w, idle

    @staticmethod
    def wave(c, phase):
        k = 2 * math.pi * np.arange(1, len(c[1]) + 1)[None] * phase[:, None]
        return (np.cos(k) * c[1] + np.sin(k) * c[2]).sum(1)


def rot(yaw):
    c, s = np.cos(yaw), np.sin(yaw)
    o, z = np.ones_like(c), np.zeros_like(c)
    return np.stack([np.stack([c, s, z], -1), np.stack([-s, c, z], -1), np.stack([z, z, o], -1)], -2)  # rows: ahead, left, up


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def bend(a, c, l1, l2, pole):
    """The joint between a and c, towards pole, and c itself pulled in if it is too far."""
    d = c - a
    far = np.linalg.norm(d, axis=-1, keepdims=True)
    u = d / np.maximum(far, 1e-9)
    far = np.clip(far, abs(l1 - l2) + 1e-3, (l1 + l2) * .9995)
    x = (l1 * l1 - l2 * l2 + far * far) / (2 * far)
    y = np.sqrt(np.maximum(l1 * l1 - x * x, 0))
    p = unit(pole - u * (pole * u).sum(-1, keepdims=True))
    return a + u * x + p * y, a + u * far


def points(W, chest, look, arms="swing", hold=None, own=None):
    """All points of the body for every picture of a walk, (n, 74, 3). chest: which way the shoulders face, look: (turn, tilt) of the head.
    arms: "swing", "hold" (hold: where the camera is, and its directions ahead, left, up) or "none". own: how far the camera is turned to whoever holds it, 0 to 1: one hand holds it out then, the other one is free."""
    n, H, fps = W.n, W.H, W.fps
    P = np.zeros((n, JOINTS, 3))
    M = rot(W.yaw + W.twist)
    _, more, hang, flexed = KINDS[W.kind]
    free = 1. if arms == "swing" else .6  # who holds something keeps the shoulders still
    up = np.array([0, 0, 1.])
    C = rot(chest + W.counter * free)
    lean = .035 + .035 * np.clip(W.speed / 1.4, 0, 1.6) + .62 * W.low + .012 * W.idle * W.w[3] + more + W.stride("tip")
    spine = unit(up * np.cos(lean)[:, None] + rot(W.yaw)[:, 0] * np.sin(lean)[:, None] + M[:, 1] * (.012 * W.idle * W.w[4] - .25 * W.list)[:, None])
    sh = W.hip + spine * ((W.b.SHOULDER - W.b.HIP) * H) + up * (.0025 * np.sin(2 * np.pi * .27 * np.arange(n) / fps))[:, None]  # breathes
    acr = unit(C[:, 1] - spine * (C[:, 1] * spine).sum(1, keepdims=True) * .6 + up * (W.stride("clist") * free)[:, None])
    hips = unit(M[:, 1] + up * W.list[:, None])
    Hd = rot(look[0])
    neck = sh + spine * .05 * H + up * (W.b.HEAD - W.b.SHOULDER - .05) * H + Hd[:, 0] * .018 * H
    drop = np.clip(-look[1] + hang + .5 * W.stride("nod") * (arms == "swing"), -.6, .9)[:, None]
    neck = neck + Hd[:, 0] * .03 * H * drop - up * .018 * H * np.abs(drop)
    for s, ids in ((0, L_), (1, R_)):
        k = 1 if s == 0 else -1
        a = W.hip + hips * (k * W.b.HIPW * H)
        foot = rot(W.turn[s])
        knee, an = bend(a, W.ankle[s], W.b.THIGH * H, W.b.SHANK * H, unit(foot[:, 0] * .8 + M[:, 0] * .5 + foot[:, 1] * (k * (.07 + .35 * W.low))[:, None]))
        d = (an - W.ankle[s])[:, None]  # too far away for the leg: the foot is pulled along
        P[:, ids[3]], P[:, ids[4]], P[:, ids[5]] = a, knee, an
        lat = foot[:, 1] * k
        P[:, ids[6]], P[:, ids[7]], P[:, ids[8]] = (q + d[:, 0] for q in (W.toe[s] - lat * .012 * H, W.toe[s] + lat * .030 * H - foot[:, 0] * .012 * H, W.heel[s]))
        b = sh + acr * (k * W.b.SHW * H)
        P[:, ids[0]] = b
        swing = W.stride("arm", s) - .07 * np.clip(W.speed, 0, 1) + .03 * W.idle * W.w[5 - s]
        out = .13 + .03 * W.low + .6 * W.stride("out", s)
        arm = unit(-up * np.cos(swing)[:, None] + C[:, 0] * np.sin(swing)[:, None] + C[:, 1] * (k * out)[:, None])
        flex = np.maximum(.07, .19 + flexed + .16 * np.clip(W.speed, 0, 1.3) + W.stride("elb", s) + .12 * np.clip(W.speed - 1.3, 0, 1.5) + .5 * W.low)
        elbow = b + arm * (W.b.UPPER * H)
        fwd = unit(np.cross(C[:, 1], arm))
        fwd = fwd * np.sign((fwd * C[:, 0]).sum(1, keepdims=True))
        fore = unit(arm * np.cos(flex)[:, None] + fwd * np.sin(flex)[:, None] - C[:, 1] * (k * .10))
        wrist = elbow + fore * (W.b.FORE * H)
        finger, palm = unit(fore + fwd * .12), unit(-C[:, 1] * k)
        loose = wrist, finger, palm
        out_ = np.zeros((n, 1)) if own is None or hold is None else own[:, None]

        def turned(want, finger, palm, pole):
            """The same arm while the camera looks at its owner. The right hand is at its side and round its back, the left one hangs."""
            if own is None or not own.any():
                return want, finger, palm, pole
            at, K = hold
            if s == 1:
                w_, f2, p2 = at + K[:, 1] * .050 - K[:, 2] * .070 - K[:, 0] * .060, unit(K[:, 2] * .60 - K[:, 0] * .75), unit(-K[:, 1] + K[:, 2] * .15)
            else:
                w_, f2, p2 = loose
            over = np.sin(np.pi * out_) * (.10 if s == 0 else .04)  # not through the body on its way
            return want + (w_ - want) * out_ + C[:, 0] * over, unit(finger + (f2 - finger) * out_), unit(palm + (p2 - palm) * out_), unit(pole + (unit(-up + C[:, 1] * (k * .25) - C[:, 0] * (.35 if s == 0 else .05)) - pole) * out_)
        if arms == "CAMCORDER":  # the right hand in the strap, the left one carries it from below
            at, K = hold
            f_, l_, u_ = K[:, 0], K[:, 1], K[:, 2]
            if s == 1:
                want, finger, palm = at - f_ * .165 - l_ * .062 - u_ * .030, unit(f_ * .9 + u_ * .30 + l_ * .12), unit(l_ - u_ * .15)
            else:
                want, finger, palm = at - f_ * .150 + l_ * .045 - u_ * .092, unit(f_ * .85 - l_ * .40 + u_ * .12), unit(u_ - f_ * .1)
            want, finger, palm, pole = turned(want, finger, palm, unit(-up + C[:, 1] * (k * .40) - C[:, 0] * .25))
            elbow, wrist = bend(b, want, W.b.UPPER * H, W.b.FORE * H, pole)
        elif arms in ("hold", "PHONE"):
            at, K = hold
            want = at - K[:, 0] * .055 - K[:, 2] * .075 + K[:, 1] * (k * .085)
            want, finger, palm, pole = turned(want, unit(K[:, 2] * .8 + K[:, 0] * .35 - K[:, 1] * (k * .35)), unit(-K[:, 1] * k + K[:, 0] * .2), unit(-up + C[:, 1] * (k * .45) - C[:, 0] * .25))
            elbow, wrist = bend(b, want, W.b.UPPER * H, W.b.FORE * H, pole)
        P[:, ids[1]], P[:, ids[2]] = elbow, wrist
        hand(P, ids[9], wrist, finger, palm, k, H / 1.75, {"hold": 1.1, "PHONE": .75, "CAMCORDER": .95 if s else .80}.get(arms, .42))
    ear = Hd[:, 1] * .04 * H
    P[:, 3], P[:, 4] = neck + ear, neck - ear
    P[:, 0] = neck + Hd[:, 0] * .06 * H
    P[:, 1], P[:, 2] = P[:, 0] + ear * .4, P[:, 0] - ear * .4
    P[:, 63:70] = sh[:, None]
    P[:, 70], P[:, 71], P[:, 72], P[:, 73] = W.hip, sh, neck, (W.hip + sh) / 2
    return P


def hand(P, at, wrist, ahead, palm, k, size, curl):
    """Twenty points: thumb, then four fingers, each from its tip back to the knuckle. palm: where the inside of the hand faces."""
    side = unit(np.cross(palm, ahead)) * k  # towards the thumb
    side = np.where((side * np.cross(palm, ahead)).sum(1, keepdims=True) * k < 0, -side, side)
    c = [1, math.cos(curl), math.cos(1.9 * curl)], [0, math.sin(curl), math.sin(1.9 * curl)]
    for q, (x, y, ln) in enumerate(((.030, .034, .9), (.092, .026, 1.), (.095, .004, 1.1), (.090, -.018, 1.), (.080, -.038, .8))):
        p = wrist + (ahead * x + side * y) * size
        P[:, at + 4 * q + 3] = p
        for j, l in enumerate((.040, .025, .020)):
            d = ahead * c[0][j] + palm * c[1][j] + (side * .7 if q == 0 else 0)
            p = p + unit(d) * l * ln * size
            P[:, at + 4 * q + 2 - j] = p


def heading(ahead, up):
    """Which way somebody faces who holds a camera like this; straight down it is where the top of the picture points."""
    h = ahead[:, :2] - up[:, :2] * ahead[:, 2:3]
    return np.unwrap(np.arctan2(h[:, 1], h[:, 0]))


OUT = .30  # how far an arm reaches ahead of the chest that holds a camera at its owner, as a share of the height


def to_self(p, yaw, fps, back, tall, high=None):
    """When somebody turns the camera to themself. A camera that is carried round when its owner turns swings back past them by twice its distance; one that
    only turns in the hand stays ahead of them. Returns how far it is turned, 0 to 1, and which way the body faces meanwhile. high: how far over the floor the camera is; one that was put down is in nobody's hand."""
    n, t = len(p), np.arange(len(p)) / fps
    own = np.zeros(n)
    y = soft(yaw, .06 * fps)
    rate = np.abs(np.gradient(y) * fps) if n > 2 else np.zeros(n)
    i, state, shift, turns = 0, 0., 0., []
    while i < n:  # every quick turn from where it begins to where it ends
        if rate[i] < .9:
            i += 1
            continue
        j = i
        while j + 1 < n and (rate[j + 1] > .5 or rate[j + 1:j + 1 + max(1, int(.15 * fps))].max() > .9):
            j += 1
        turns.append((i, j))
        i = j + 1
    for i, j in turns:
        by = y[j] - y[i]
        if high is not None and min(high[i:j + 1].min(), np.median(high[j:j + int(fps) + 1])) < .42 * tall and not state:
            continue
        if not 1.9 < abs(by) < 4.4 or t[j] - t[i] > 3.2:
            continue
        a = max(0, i - int(.5 * fps))
        v = (p[i, :2] - p[a, :2]) / max(t[i] - t[a], 1e-3) if i > a else np.zeros(2)  # how they were walking goes on for a moment
        v = v * min(1, 1.6 / max(np.linalg.norm(v), 1e-6))
        d = np.array([math.cos(y[i]), math.sin(y[i])])
        went = p[j, :2] - p[i, :2]
        gone = min(float(went @ d), float((went - v * (t[j] - t[i]) * .8) @ d))
        reach = OUT * tall
        inhand = gone > -back * .95 if not state else went @ d < reach * 1.15 + back * .3
        if not inhand:
            continue
        new, turn = 1. - state, math.copysign(math.pi, by)
        u = ease((t - t[i]) / max(t[j] - t[i], 1e-3))
        own += (new - state) * u
        shift = shift - turn * u
        state = new
    if high is not None and np.any(own):
        low = soft((soft(high, .1 * fps) < .36 * tall).astype(float), .12 * fps)
        own = own * (1 - np.clip(low, 0, 1))
    return own, soft(yaw + shift, .10 * fps) if turns and np.any(own) else yaw


def holder(at, ahead, left, up, fps, ground, wall=None, tall=1.75, arms="hold", seed=1, back=.34, body=None, walks=None, own="OFF"):
    """Whoever holds the camera. at, ahead, left, up: (n, 3) of the camera in every picture. wall(x, y, z, dx, dy): how much room there is that way, in metres.
    Returns the points of the body, (n, 74, 3)."""
    at = np.asarray(at, float)
    out = np.zeros((len(at), JOINTS, 3))
    for a, b in parts(at, fps):
        p, f, l, u = at[a:b], ahead[a:b], left[a:b], up[a:b]
        yaw = heading(f, u)
        n = b - a
        mine = None
        if own == "ON":
            mine, yaw = np.ones(n), yaw + math.pi
        elif own == "AUTO" and arms != "none":
            mine, yaw = to_self(p, yaw, fps, back, tall, p[:, 2] - heights(p, ground, fps))
            mine = mine if mine.any() else None
        calm = soft(np.stack([np.cos(yaw), np.sin(yaw)], 1), .22 * fps)
        face = np.unwrap(np.arctan2(calm[:, 1], calm[:, 0]))
        d = np.stack([np.cos(face), np.sin(face)], 1)
        hold = np.full(n, back)
        if mine is not None:  # held out with one arm
            hold = back + (max(back, OUT * tall) - back) * mine
        far = hold.copy()
        if wall:
            every = max(1, int(fps / 6))
            ks = np.unique(np.r_[np.arange(0, n, every), n - 1])
            hold = np.interp(np.arange(n), ks, [min(far[k], max(.06, wall(*p[k], -d[k, 0], -d[k, 1]) - .2)) for k in ks])
            hold = soft(hold, .2 * fps)
        g = heights(p, ground, fps)
        over = soft(p[:, 2] - g, .25 * fps) / tall
        low = np.clip((.66 - over) / .50, 0, 1)
        root = soft(p[:, :2] - d * hold[:, None], .20 * fps)
        v = np.gradient(root, axis=0) * fps if n > 1 else np.zeros((1, 2))
        v = soft(v, .25 * fps)
        sp = np.linalg.norm(v, axis=1)
        # the hips turn partly to where one goes: forwards, or backwards
        go = np.arctan2(v[:, 1], v[:, 0])
        off = np.angle(np.exp(1j * (go - face)))
        off = np.where(np.abs(off) > math.pi / 2, off - np.sign(off) * math.pi, off)
        w = np.clip(sp / .7 - .3, 0, 1) * np.clip((math.pi / 2 - np.abs(off)) / .5, 0, 1)
        hips = soft(face, .18 * fps) + soft(np.clip(off, -.7, .7) * w * .75, .22 * fps)
        W = Walk(root, hips, fps, ground, p[:, 2], tall, seed + a, low, body)
        tilt = soft(np.arcsin(np.clip(f[:, 2], -1, 1)), .1 * fps)
        K = np.stack([f, l, u], 1)
        if mine is not None:  # one looks into the lens
            tilt = tilt + (np.arctan2(p[:, 2] - g - .93 * tall, hold) * .8 - tilt) * mine
        out[a:b] = points(W, hips + .75 * np.angle(np.exp(1j * (face - hips))), (face, tilt), arms, (p, K), mine)
        W.own = mine
        if walks is not None:
            walks.append((W, out[a:b]))
    return out


class Filmed:
    """A walk that was not made up but followed in a film: the same things a figure wants to know of a Walk."""

    def __init__(self, P, b, tall, fps):
        """P: (n, 74, 3) in the room, b: how long everything is on the figure, tall: its height."""
        P = soft(P, .035 * fps)
        self.n, self.H, self.b, self.own = len(P), tall, b, None
        up = np.array([0, 0, 1.])
        side = lambda ids: (ids[3], ids[4], ids[5])
        ln = lambda a, c: np.linalg.norm(P[:, a] - P[:, c], axis=1)
        # as long as the legs of the figure are, so that its feet are where the real ones were
        legs = [float(np.median(ln(h, k) + ln(k, a))) for h, k, a in (side(L_), side(R_))]
        k = (b.THIGH + b.SHANK) * tall / max(.3, sum(legs) / 2)
        low = np.minimum(P[:, 13, 2], P[:, 14, 2])
        lift = b.ANKLE * tall - float(np.percentile(low - np.minimum(np.minimum(P[:, 17, 2], P[:, 20, 2]), low), 50)) - .018
        hip = P[:, 70].copy()
        hip[:, 2] = low + (hip[:, 2] - low) * k + lift
        move = hip - P[:, 70]
        legs_ = set(range(11, 21))
        for i in range(P.shape[1]):
            if i not in legs_:
                P[:, i] += move
        wide = unit(P[:, 9] - P[:, 10])
        self.ankle, self.ball, self.toe, self.turn = np.zeros((2, self.n, 3)), np.zeros((2, self.n, 3)), np.zeros((2, self.n, 3)), np.zeros((2, self.n))
        for s, ids in ((0, L_), (1, R_)):
            h, kn, an, big, small, heel = ids[3:9]
            knee, foot = P[:, kn].copy(), P[:, an] + up * lift
            P[:, h] = hip + wide * (b.HIPW * tall * (1 if s == 0 else -1))
            way = (P[:, big] + P[:, small]) / 2 - P[:, heel]
            P[:, kn], P[:, an] = bend(P[:, h], foot, b.THIGH * tall, b.SHANK * tall, knee - (P[:, h] + foot) / 2)
            f = unit(way)
            rise = np.arcsin(np.clip(f[:, 2], -.99, .99))  # toes up for longer than a step takes, with the heel on the floor: the foot was not seen, it stands
            w = max(1, int(.3 * fps))
            over = np.lib.stride_tricks.sliding_window_view
            base = over(np.pad(over(np.pad(rise, w, "edge"), 2 * w + 1).min(1), w, "edge"), 2 * w + 1).max(1)
            rise = rise - soft(np.maximum(base, 0) * smooth(.24, .15, P[:, heel, 2]), .1 * fps)
            f = unit(f * (1, 1, 0)) * np.cos(rise)[:, None] + up * np.sin(rise)[:, None]
            flat = f * (1, 1, 0)
            self.turn[s] = np.unwrap(np.arctan2(soft(flat[:, 1], .05 * fps), soft(flat[:, 0], .05 * fps)))
            self.ankle[s] = P[:, an]
            # from the ankle down to the sole, then ahead along it
            down = unit(-up + f * (f @ up)[:, None])
            sole = P[:, an] + down * (b.ANKLE * tall - .004)
            self.ball[s], self.toe[s] = sole + f * b.BALL * tall, sole + f * (b.BALL + .040) * tall
            P[:, big], P[:, small], P[:, heel] = self.toe[s], self.toe[s], sole - f * b.HEEL * tall
        self.P = P


def size_of(P, b):
    """How tall a figure of these proportions has to be to be as large as somebody who was filmed."""
    ln = lambda a, c: np.linalg.norm(P[:, a] - P[:, c], axis=1)
    got = [float(np.median(ln(x[0], x[1]) + ln(x[1], x[2]) + ln(x[3], x[4]) + ln(x[4], x[5]))) for x in (L_, R_)]
    return float(np.clip(sum(got) / 2 / (b.UPPER + b.FORE + b.THIGH + b.SHANK), 1.2, 2.3))


def heights(p, ground, fps):
    """The floor under every picture, a few times a second and filled in between. Over a hole it stays what it was."""
    n = len(p)
    ks = np.unique(np.r_[np.arange(0, n, max(1, int(fps / 8))), n - 1])
    z = [ground(*p[k]) for k in ks]
    have = [(k, q) for k, q in zip(ks, z) if q is not None]
    if not have:
        return p[:, 2] - 1.5
    return np.interp(np.arange(n), *zip(*have))


def walker(way, fps, ground, near, tall=1.75, seed=1, face=None, body=None, kind="CALM"):
    """Somebody who walks by themselves. way: (n, 2) where they are in every picture, near: a height above the floor to look down from."""
    way = soft(way, .10 * fps)
    v = soft(np.gradient(way, axis=0) * fps, .15 * fps)
    sp = np.linalg.norm(v, axis=1)
    yaw = np.arctan2(v[:, 1], v[:, 0])
    ok = np.nonzero(sp > .12)[0]
    n = len(way)
    if len(ok):  # standing still they go on looking where they went
        yaw = np.unwrap(yaw[ok])[np.clip(np.searchsorted(ok, np.arange(n)), 0, len(ok) - 1)]
    else:
        yaw = np.full(n, 0. if face is None else face)
    yaw = soft(yaw, .22 * fps)
    W = Walk(way, yaw, fps, ground, near, tall, seed, None, body, kind)
    # the head turns first: it already looks where one will be in a moment
    lead = np.interp(np.arange(n) + .35 * fps, np.arange(n), yaw)
    idle = soft(W.idle, .3 * fps)
    look = soft(lead, .12 * fps) + (.10 + .55 * idle) * wander(n, fps, seed + 11, .11)
    tilt = -.10 + .05 * wander(n, fps, seed + 12, .15)
    return W, points(W, yaw + .25 * (look - yaw), (look, tilt), "swing")
