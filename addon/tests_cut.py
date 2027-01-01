"""The cutout's rules on drawn shapes, without any AI file: python addon/tests_cut.py (needs numpy and opencv)."""
import ast
import os

import cv2
import numpy as np

src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "liminal", "ai", "cutout.py"), encoding="utf8").read()
want = ("is_leg", "shelved", "face", "enter", "see_through", "alike", "third", "between", "stacked", "same_one", "together", "doubted", "calm", "threads", "steady", "halves", "laid", "clearer", "spurs", "back_again", "present", "apart_from", "twice", "skin", "pale", "alone", "framed", "spared", "unlit")
from concurrent.futures import ThreadPoolExecutor
SEEN = {}
SHELF = None
say = lambda *a: None
exec("\n".join(ast.get_source_segment(src, n) for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name in want))
is_face = face
bad = 0


def check(name, ok, say=""):
    global bad
    bad += not ok
    print("ok  " if ok else "BAD ", name, say)


def disc(x, y, r, h=540, w=720):
    return cv2.circle(np.zeros((h, w), np.uint8), (x, y), r, 255, -1)


# a finger in front of a face that one model saw and that ended up with nobody
finger = cv2.line(np.zeros((540, 720), np.uint8), (120, 300), (400, 300), 255, 34)
face, hand = disc(430, 280, 130), disc(100, 300, 70)
film = np.full((540, 720, 3), 225, np.uint8)
film[face > 0], film[(hand > 0) | (finger > 0)] = (90, 110, 160), (130, 160, 215)
seen, _ = stacked({0: (face * (finger == 0)).astype(np.float32) / 255, 1: hand.astype(np.float32) / 255}, {0: 1., 1: .5})
every = np.maximum(np.maximum(face, hand), finger)
got = between(film, seen, {0: 1., 1: .5}, every)
all_ = np.clip(sum(seen.values()) + sum(got.values()), 0, 1)
check("a lost finger comes back", all_[finger > 0].mean() > .97, "%.3f" % all_[finger > 0].mean())
check("and belongs to the hand", got.get(1, all_ * 0)[300, 260] > .9)
check("the wall stays out", all_[cv2.dilate(every, np.ones((15, 15), np.uint8)) == 0].max() < .02)
far = np.maximum(every, disc(650, 480, 30))  # something claimed that hangs on nobody
got = between(film, seen, {0: 1., 1: .5}, far)
check("a loose spot stays out", (sum(got.values()) if got else all_ * 0)[480, 650] < .05)

# an arm that leaves, and a hand somewhere else a little later
arm = {i: disc(650, 450, 90) for i in range(20, 28)}
swing = {i: disc(80 + 4 * (i - 60), 150, 60) for i in range(60, 90)}
check("somebody else is not carried on", sorted(same_one({**arm, **swing}, 24, 60)) == sorted(arm))
check("also not backwards", sorted(same_one({**arm, **swing}, 80, 60)) == sorted(swing))
hidden = {i: disc(300 + i, 200, 80) for i in list(range(10, 30)) + list(range(55, 80))}
check("the same person after a moment stays", len(same_one(hidden, 15, 60)) == len(hidden))
# joining the outlines: the third model knows a couch from a leg, and closes a gap in the middle of people
def joined(two, sure, other=(), one=None, film=None):
    """two: the outline that counts, sure: where the third model sees people. Both 960 lines high."""
    SEEN.clear()
    SEEN[0] = cv2.resize(sure, (160, 120), interpolation=cv2.INTER_AREA)
    q = {0: (two if one is None else one).copy()}
    together({0: np.zeros((960, 1280, 3), np.uint8) if film is None else film}, q, {0: two}, [{0: o} for o in other], [0], 60, 0, 0)
    return q[0]


body = cv2.rectangle(np.zeros((960, 1280), np.uint8), (400, 200), (800, 959), 255, -1)
couch = cv2.rectangle(np.zeros((960, 1280), np.uint8), (860, 700), (1200, 940), 255, -1)
got = joined(np.maximum(body, couch), body, one=body)
check("a couch goes away", got[720:920, 900:1180].max() < 5)
check("and the body next to it stays as it was", (np.abs(got.astype(int) - body)[:, 390:830] > 25).mean() < .002)
stripe = cv2.line(np.zeros((960, 1280), np.uint8), (380, 400), (700, 600), 255, 60)
got = joined(np.where(stripe > 0, 0, body).astype(np.uint8), body, one=body)
check("a gap in the middle of somebody is closed", got[480:560, 520:640].min() > 240)
line_ = np.where(cv2.line(np.zeros((960, 1280), np.uint8), (480, 400), (700, 600), 255, 26) > 0, 0, body).astype(np.uint8)
check("a line that both miss in the middle of somebody is closed", joined(line_, body, one=line_)[490:510, 580:600].min() > 240)
half = np.where(cv2.line(np.zeros((960, 1280), np.uint8), (480, 400), (700, 600), 255, 26) > 0, 150, body).astype(np.uint8)
check("a streak that is half there in the middle of somebody is filled", joined(half, body, one=half)[490:510, 580:600].min() > 240)
legs = cv2.rectangle(body.copy(), (560, 600), (640, 900), 0, -1)
check("the space between two legs stays open though the third model fills it", joined(legs, body, one=legs)[620:880, 575:625].max() < 5)
keep_ = cv2.rectangle(np.zeros((480, 640), np.float32), (300, 200), (340, 300), 1., -1)
check("what is surely somebody is not taken away later", doubted(cv2.resize(body, (640, 480)), keep_, np.full((120, 160), 255, np.uint8)).max() == 0 and doubted(cv2.resize(body, (640, 480)), keep_, np.zeros((120, 160), np.uint8)).max() == 1)
edge_ = cv2.rectangle(np.zeros((480, 640), np.uint8), (200, 100), (400, 479), 255, -1)
strip = cv2.rectangle(np.zeros((480, 640), np.float32), (380, 100), (398, 479), 1., -1)
check("no thread stays where a strip went away", (edge_ * (1 - threads(edge_, strip)))[130:450, 395:].max() < 20 and (edge_ * (1 - threads(edge_, strip)))[130:450, 210:370].min() == 255)
got = joined(body, cv2.dilate(body, np.ones((61, 61), np.uint8)))
check("a third model that is too generous changes no edge", np.abs(got.astype(int) - body).max() < 3)
arm = cv2.GaussianBlur(cv2.line(np.zeros((960, 1280), np.uint8), (0, 900), (1000, 200), 255, 160), (0, 0), 22)
more_ = cv2.GaussianBlur(cv2.line(np.zeros((960, 1280), np.uint8), (0, 890), (1000, 185), 255, 210), (0, 0), 8)
more_ = np.where(np.random.default_rng(1).random((30, 40)).repeat(32, 0).repeat(32, 1) > .5, more_, arm).astype(np.uint8)
check("no bumps on the soft edge of a fast arm", (joined(arm, cv2.dilate(arm, np.ones((41, 41), np.uint8)), one=more_).astype(int) - arm).max() < 25)
leg = cv2.rectangle(np.zeros((960, 1280), np.uint8), (600, 200), (640, 800), 255, -1)
torn = leg.copy()
torn[500:516] = 0
check("a thin break in a leg that both others see is closed", joined(torn, cv2.dilate(leg, np.ones((9, 9), np.uint8)), one=leg)[495:520, 608:632].min() > 200)
check("and stays when the first does not see a leg there either", joined(torn, np.zeros_like(leg), one=torn)[503:513, 608:632].max() < 30)
room_ = [np.full((960, 1280, 3), 90, np.uint8) for _ in range(12)]
still = {2 * i: leg.copy() for i in range(12)}
still[10][400:460, 640:680] = 255
calm({i: room_[i // 2] for i in still}, still, 60.)
check("a bump that is there in one picture only goes away where nothing moves", still[10][415:445, 660:680].max() < 30 and still[10][415:445, 605:630].min() > 230)
going = {2 * i: np.roll(leg, 30 * i, 1) for i in range(12)}
film_ = {i: cv2.merge([a // 2 + 60] * 3) for i, a in going.items()}
was = {i: a.copy() for i, a in going.items()}
calm(film_, going, 60.)
check("somebody who moves is left alone", all((cv2.absdiff(going[i], was[i]) > 40).sum() < 200 for i in was))
palm = cv2.rectangle(np.zeros((960, 1280), np.uint8), (400, 500), (700, 800), 255, -1)
apart = palm.copy()
for x_ in (400, 480, 560, 640):
    cv2.rectangle(apart, (x_, 300), (x_ + 50, 510), 255, -1)
smear = palm.copy()
smear[300:500, 400:700] = 120
hand_ = joined(smear, cv2.dilate(apart, np.ones((41, 41), np.uint8)), one=apart)
check("waving fingers that the second smears together come apart", hand_[330:470, 492:518].min() > 230 and hand_[330:470, 460:470].max() < 40, "%d %d" % (hand_[330:470, 492:518].min(), hand_[330:470, 460:470].max()))
bite = body.copy()
bite[300:500, 700:] = 0
check("a third model that sees nobody at all takes no bite out of them", np.abs(joined(body, np.zeros_like(body), one=bite).astype(int) - body).max() < 3)
got = joined(body, body, one=np.maximum(body, couch))
check("what only the first model sees stays out", got[720:920, 900:1180].max() < 5)
ghost = body.copy()
ghost[200:500] = np.where(body[200:500] > 0, 80, 0)
got = joined(ghost, body, one=body)
check("a head that is there as a ghost becomes solid", got[230:470, 430:770].min() > 200)
wrong = cv2.dilate(body, np.ones((1, 121), np.uint8))
got = joined(body, wrong, one=wrong)
check("a strip of floor along a leg stays out though both others want it", (got[:, 820:850] > 127).mean() < .01)
def coloured(place, them, more, what):
    """A film: the place, somebody in front of it, and something more, with a little noise."""
    f = np.full((960, 1280, 3), place, np.float32)
    f[more > 127] = what
    f[body > 127] = them
    return np.clip(f + np.random.default_rng(3).normal(0, 2, f.shape), 0, 255).astype(np.uint8)


tip_ = cv2.line(np.zeros((960, 1280), np.uint8), (790, 400), (900, 340), 255, 40)
whole_ = np.maximum(body, tip_)
got = joined(body, whole_, one=whole_, film=coloured((60, 120, 180), (110, 120, 190), tip_, (112, 124, 192)))
on_ = (cv2.erode(tip_, np.ones((13, 13), np.uint8)) > 0) & (np.arange(1280) > 815)
check("the tip of a finger that only the second misses comes back", got[on_].min() > 230, "%d" % got[on_].min())
crook = cv2.rectangle(np.zeros((960, 1280), np.uint8), (800, 400), (830, 640), 255, -1)
film_ = coloured((170, 175, 180), (110, 120, 190), crook, (48, 50, 66))
film_[620:960][body[620:960] > 127] = (46, 48, 64)  # further down the sleeve has the colour of that thing
got = joined(body, np.maximum(body, crook), one=np.maximum(body, crook), film=film_)
check("a dark thing beside a hand stays out, though a sleeve near it has its colour", (got[420:600, 812:826] > 127).mean() < .02, "%.3f" % (got[420:600, 812:826] > 127).mean())
shade = coloured((170, 175, 180), (110, 120, 190), tip_, (62, 72, 128))
got = joined(body, whole_, one=whole_, film=shade)
check("a finger in the shade is still a finger", got[on_].min() > 230, "%d" % got[on_].min())
cold = coloured((176, 167, 157), (117, 124, 149), crook, (79, 83, 101))  # cold light: a pale hand, and a brown curtain that is a little red as well
cold[620:960][body[620:960] > 127] = (78, 82, 99)
got = joined(body, np.maximum(body, crook), one=np.maximum(body, crook), film=cold)
check("a brown curtain in cold light is no finger", (got[420:600, 812:826] > 127).mean() < .02, "%.3f" % (got[420:600, 812:826] > 127).mean())
side = cv2.rectangle(np.zeros((960, 1280), np.uint8), (800, 300), (835, 900), 255, -1)
got = joined(body, np.maximum(body, side), one=np.maximum(body, side), film=coloured((200, 205, 210), (32, 30, 30), side, (22, 29, 38)))
check("the side of a dark couch beside black trousers stays out", (got[320:880, 812:830] > 127).mean() < .02, "%.3f" % (got[320:880, 812:830] > 127).mean())
left_, right_ = body.copy(), body.copy()
left_[:, 580:], right_[:, :660] = 0, 0
got = joined(left_, body, [right_], one=body), joined(right_, body, [left_], one=body)
check("a gap between two people is closed by one of them", np.maximum(*got)[300:900, 590:650].min() > 240)
check("and nobody takes what belongs to the other", got[0][300:900, 690:].max() < 5 and got[1][300:900, :550].max() < 5)
SEEN.clear()
soft = np.clip((np.arange(1280) - 500) / 50 * 255, 0, 255)[None].repeat(960, 0).astype(np.uint8)
check("the soft side of a fast hand stays soft", np.ptp(joined(soft, (soft > 5).astype(np.uint8) * 255)[480, 500:550]) > 200)
SEEN.clear()
# legs that fall apart in one blurred picture, whole just before and after, with the camera turning
def person(x, holes=0.):
    m = np.zeros((480, 640), np.float32)
    cv2.circle(m, (x, 90), 26, 255, -1)
    cv2.rectangle(m, (x - 45, 118), (x + 45, 260), 255, -1)
    for q in (-28, 28):
        cv2.rectangle(m, (x + q - 15, 260), (x + q + 15, 440), 255 * (1 - holes), -1)
    return cv2.GaussianBlur(m, (0, 0), 1.5).astype(np.uint8)


T = {i: person(200 + 12 * i, .7 if i == 5 else 0) for i in range(10)}
did = steady(T, 60)
check("legs come back from the pictures before and after", did == [5] and T[5][280:420, 222:242].mean() > 235, (did, T[5][350, 210:310:6].tolist()))
check("and nothing between the legs", T[5][290:420, 252:268].max() < 40)
soft = np.clip(1 - np.abs(np.arange(640) - 320) / 60., 0, 1)[None].repeat(480, 0) * 255
T = {i: np.roll(soft, 30 * i, 1).astype(np.uint8) for i in range(6)}
check("the soft sides of something fast stay as they are", not steady(T, 60))
# a hand before somebody, both outlines half sure where they meet: nothing of the room between them
x = np.arange(1200, dtype=np.float32)[None].repeat(900, 0)
hand, body = np.clip((x - 600) / 30 + .5, 0, 1), np.clip((600 - x) / 30 + .5, 0, 1)
seen, there = stacked({0: hand, 1: body}, {0: .5, 1: 3})
check("no line of the room between a hand and who is behind", ((1 - there[0]) * (1 - there[1])).max() < .06)
# somebody in front of a rod on the wall, which one model takes for a part of them; and a finger, which has to stay
def shot(i, stick, colour):
    m, film = person(300 + i), np.full((480, 640, 3), (200, 170, 140), np.uint8)
    b = cv2.line(m.copy(), (300 + i, 88), (252, 88), 255, 7) if stick else m
    film[b > 127] = colour
    film[m > 127] = (60, 60, 60)
    return film, m, b


for what, colour, gone in (("a rod behind the head goes", (50, 50, 55), True), ("a finger there stays", (130, 160, 215), False)):
    Q = [shot(i, 20 <= i < 40, colour) for i in range(60)]
    T = {i: q[2].copy() for i, q in enumerate(Q)}
    did = spurs([q[0] for q in Q], {i: q[1] for i, q in enumerate(Q)}, T, 60)
    left = max(int(T[i][86:91, 254:264].max()) for i in range(22, 38))
    check(what, (left < 60 and set(did) >= set(range(22, 38))) if gone else not did, (len(did), left))
Q = [shot(i, True, (50, 50, 55)) for i in range(60)]
check("what is always there stays", not spurs([q[0] for q in Q], {i: q[1] for i, q in enumerate(Q)}, {i: q[2].copy() for i, q in enumerate(Q)}, 60))
# followed from a blurred picture without a head, whole a moment later
T = {i: person(200 + 4 * i) for i in range(60)}
for i in range(26, 36):
    T[i][:118] = (T[i][:118] * .3).astype(np.uint8)
check("starts again from the next clear picture", clearer(T, 30, 60) in (24, 37), clearer(T, 30, 60))
check("a good start stays", clearer(T, 10, 60) is None)
# out of sight for a while, then back, first blurred and then clear
T = {i: person(200) if i < 20 else cv2.GaussianBlur(person(300), (0, 0), 9) if 40 <= i < 45 else person(300) if 45 <= i < 60 else np.zeros((480, 640), np.uint8) for i in range(70)}
got = back_again(T, 5, 60)
check("who comes back is followed again from the clearest picture", len(got) == 1 and got[0][0][0] == 40 and got[0][0][-1] == 59 and 45 <= got[0][1] < 60, [(r[0], r[-1], k) for r, k in got])
shots = {k: ((k - 1) * 2, [(k - 1) * 2]) for k in range(1, 41)}
size = {i: 0 for i in range(80)}
size.update({i: .01 for i in range(20, 40)})
size.update({18: .0004, 16: .0001, 40: .0003, 42: .00002, 60: .0004})
check("whoever leaves the picture is there to the last bit, a speck is nobody", present(size, shots) == list(range(9, 22)), present(size, shots))
# a blurred hand, hardly recognised: real numbers of a hand that swings past, next to somebody found for sure
sure = [(.89, [337, 2, 850, 932])]
one = apart_from([(.25, [337, 11, 499, 543]), (.2, [790, 749, 1088, 955]), (.16, [795, 753, 1017, 953])], sure, (960, 1280, 3))
check("only what lies outside of everybody", [b for _, b in one] == [[790, 749, 1088, 955]], one)
two = [(.21, [982, 471, 1273, 763])]
check("a faint hand counts when seen twice", sorted(twice({628: one, 632: two}, 4, (960, 1280, 3))) == [628, 632])
check("once is a mistake", not twice({628: one, 640: two}, 4, (960, 1280, 3)))
# skin under bluish light, under orange light, and as it is (numbers as sRGB, red green blue)
lin = lambda *v: np.array([(q / 255) ** 2.2 for q in v[::-1]])
for what, c in (("grey skin gets its colour back", (205, 193, 181)), ("orange skin loses the lamp", (182, 119, 85)), ("skin that is right stays", (200, 160, 135))):
    was = lin(*c)
    got = was * skin(range(1, 31), [(k, was) for k in range(5, 20)], 30)[29]
    b, g, r = got
    y = np.array([.07, .72, .21])
    check(what, 1.44 < r / g < 2.21 and .49 < b / g < .79 and abs(got @ y / (was @ y) - 1) < .01 and ("stays" not in what or np.allclose(got, was, rtol=.01)), [int(255 * v ** (1 / 2.2)) for v in got[::-1]])
# a body whose head is only a ghost
b = np.zeros((480, 640), np.uint8)
cv2.ellipse(b, (300, 330), (60, 90), 0, 0, 360, 255, -1)
check("a whole person has no ghost", pale(b, b > 999) is None)
soft = cv2.GaussianBlur(b, (0, 0), 3)
check("a soft edge is no ghost", pale(soft, b > 999) is None)
c = b.copy()
cv2.circle(c, (300, 215), 28, 40, -1)
c = np.maximum(c, b)
got = pale(c, b > 999)
check("a head that is there only faintly is found, box round everything", got is not None and got[0][200, 300] and got[1][1] < 190 and got[1][3] > 418, got and got[1])
other = np.zeros(b.shape, bool)
other[:245] = True
check("the faint trace of somebody else is no ghost of this one", pale(c, other) is None)
rng = np.random.default_rng(1)
wall = cv2.GaussianBlur(rng.integers(0, 255, (480, 640)).astype(np.uint8), (0, 0), 6)
wall = cv2.normalize(wall, None, 0, 255, cv2.NORM_MINMAX)
turn = [(np.roll(wall, d * 8, 1), d) for d in (-1, 1)]
head, body = np.zeros(b.shape, bool), b > 0
head[190:240, 275:325] = True
check("a head that goes along with the body is solid", alone(wall, turn, head, body) < .05, round(alone(wall, turn, head, body), 3))
swing = []
for g, d in turn:
    g = g.copy()
    g[170:260, 230:370] = np.roll(wall, d * 16, 0)[170:260, 230:370]
    swing.append((g, d))
check("a finger that swings by itself stays see-through", alone(wall, swing, head, body) > .2, round(alone(wall, swing, head, body), 3))
# a photo on a wall is nobody, a person is somebody
photo, somebody_ = {}, {}
for i in range(30):
    m = np.zeros((480, 640), np.uint8)
    cv2.fillPoly(m, [np.int32([(200 + i, 100), (330 + i, 108), (326 + i, 270), (198 + i, 262)])], 255)
    photo[i], somebody_[i] = m, person(300 + i).astype(np.uint8)
check("a framed photo is left out", framed(photo))
check("a person is not taken for a photo", not framed(somebody_))
# lifting a dark moment
pic, mask = np.full((480, 640, 3), 60, np.uint8), np.full((480, 640), 255, np.uint8)
light = np.zeros((40, 3))
light[15:25] = -np.log(4.)
check("a dark moment is lifted when there is room", spared([pic] * 40, [mask] * 40, light).max() < .01)
pic[:, :200] = 235
less = spared([pic] * 40, [mask] * 40, light)
check("but not until it burns out", less[20] > .9 and less[0] < .05, "%.2f" % less[20])
# skin in the light of a weak warm lamp, lifted
dark = np.dstack([np.full((240, 320), v, np.float32) for v in (.02 ** (1 / 2.2), .05 ** (1 / 2.2), .14 ** (1 / 2.2))])
one = np.ones((240, 320), np.float32)
out = unlit(dark, one, np.ones(3), 5., 5.)[120, 160] ** 2.2
check("lifted skin does not glow like an orange", out[2] / out[1] < 2 and out[0] / out[1] > .44, (out / out[1]).round(2))
same = unlit(dark, one, np.ones(3), 1., 1.)[120, 160] ** 2.2
check("skin in good light keeps its colour", abs(same[2] / same[1] - 2.8) < .1, (same / same[1]).round(2))
night = np.dstack([np.full((240, 320), v / 255, np.float32) for v in (42, 10, 22)])
out = unlit(night, one, np.ones(3), 5., 1.)[120, 160] ** 2.2
check("almost black trousers do not turn purple", out[0] / out[1] < 1.5 and out[2] / out[1] < 1.4, (out / out[1]).round(2))
blue = np.dstack([np.full((240, 320), v / 255, np.float32) for v in (110, 70, 50)])
out = unlit(blue, one, np.ones(3), 1., 1.)[120, 160]
check("blue trousers stay blue", np.abs(out / out[1] - np.array([110, 70, 50]) / 70).max() < .02, (out / out[1]).round(2))
# only feet that were filmed say where the floor is
pose = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "liminal", "ai", "pose.py"), encoding="utf8").read()
exec("\n".join(ast.get_source_segment(pose, n) for n in ast.parse(pose).body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and (n.name in ("treads", "soles", "tread", "even", "flat") or n.name == "Shot")))
P = np.zeros((70, 3))
P[:, 2], P[13:21, 1] = 2., .6
P[13:17, 0], P[17:21, 0] = -.2, .2
legs = np.zeros((480, 640), np.uint8)
legs[:, 230:300] = 1
check("a foot in the outline counts, a guessed one does not", treads(P, legs, .75) == {13, 14, 15, 16}, treads(P, legs, .75))
# the shadow begins where the sole meets the floor
SOLE = .018
LEFT, RIGHT = dict(knee=11, ankle=13, foot=(15, 16, 17)), dict(knee=12, ankle=14, foot=(18, 19, 20))
N, ahead = 30, np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)  # the phone stands on the floor and looks along +Y
shot = Shot(np.tile([0, 0, .3], (N, 1)), np.tile(ahead.ravel(), (N, 1)), .75, .75)
body = np.zeros((N, 70, 3))
body[:, :, 1], body[:, :, 2] = 2., 1.
for foot, side in ((LEFT, -.15), (RIGHT, .15)):
    big, small, heel = foot["foot"]
    body[:, [big, small, heel, foot["knee"], foot["ankle"]], 0] = side + np.array([-.04, .04, 0, 0, 0])
    body[:, [big, small, heel], 1] = 1.9, 1.9, 2.1
    body[:, [big, small, heel], 2], body[:, foot["knee"], 2], body[:, foot["ankle"], 2] = SOLE, .5, .09
edge = {}
for k in range(1, N + 1):  # the outline of these feet, drawn
    m = np.zeros((960, 1280), np.uint8)
    for foot in (LEFT, RIGHT):
        a = np.linspace(0, 2 * np.pi, 40)
        rim = np.concatenate([e + .025 * np.stack([np.cos(a), np.sin(a)], 1) for e in body[k - 1, list(foot["foot"]), :2]])
        x, y, _ = shot.into(k, np.concatenate([np.c_[rim, np.full(len(rim), v)] for v in (0, .1)]))
        cv2.fillConvexPoly(m, cv2.convexHull(np.float32(np.stack([x * 1280, y * 960], 1))).astype(np.int32), 1)
    q = (body[k - 1] - shot.at[0]) @ ahead * np.array([1, -1, -1])
    edge[k] = soles(q, m, .75, set(range(13, 21)))
check("the lower edge of both feet is found", all(len(v) == 2 for v in edge.values()))
wrong = shot.at[0] + (body - shot.at[0]) * 1.12  # guessed an eighth too far away
wrong[..., 2] = body[..., 2]
right = tread(wrong, np.arange(1, N + 1), edge, shot, lambda X: X * [1, 1, 0] + body * [0, 0, 1])
off = lambda X: np.linalg.norm((X - body)[:, 15:21, :2], axis=-1).max()
check("feet that were guessed too far away are put where the sole is seen", off(wrong) > .2 and off(right) < .03, "%.3f -> %.3f m" % (off(wrong), off(right)))
twice = shot.at[0] + (body - shot.at[0]) * 2.  # only a shin was seen, and it was guessed twice as far away
twice[..., 2] = body[..., 2]
twice = body + (twice - body)[:, 15:21].mean(1)[:, None] * [1, 1, 0]
near = tread(twice, np.arange(1, N + 1), edge, shot, lambda X: X * [1, 1, 0] + body * [0, 0, 1])
size = np.linalg.norm(near[:, 15] - near[:, 18], axis=-1).mean() / np.linalg.norm(body[:, 15] - body[:, 18], axis=-1).mean()
check("feet that were guessed twice as far away come back too, and nobody shrinks", off(twice) > 1 and off(near) < .1 and .7 < size < 1.3, "%.2f -> %.3f m, size %.2f" % (off(twice), off(near), size))
edge[15] = {q: (c, r - .06) for q, (c, r) in edge[15].items()}
once = tread(wrong, np.arange(1, N + 1), edge, shot, lambda X: X * [1, 1, 0] + body * [0, 0, 1])
check("one wrong outline does not make them jump", off(once) < .03, "%.3f m" % off(once))
# somebody in a photo on the wall is not there, somebody in front of the wall is
rng = np.random.default_rng(3)
wall, coat = (cv2.GaussianBlur(rng.integers(0, 255, (900, 1400), dtype=np.uint8), (0, 0), 3) for _ in range(2))
wall, coat = (cv2.cvtColor(cv2.normalize(q, None, 0, 255, cv2.NORM_MINMAX), cv2.COLOR_GRAY2BGR) for q in (wall, coat))
M, w, h = 30, 480, 360
shot = Shot(np.stack([np.linspace(0, .9, M), np.zeros(M), np.ones(M)], 1), np.tile(ahead.ravel(), (M, 1)), .75, .75)
for name, away, wants in (("a photo on the wall", 2., True), ("somebody in front of the wall", 1.2, False)):
    film, outline = {}, {}
    for k in range(1, M + 1):
        x = shot.at[k - 1, 0]
        f = cv2.warpAffine(wall, np.float32([[1, 0, -200 - x / 2 * .75 * w], [0, 1, -200]]), (w, h))
        g = cv2.warpAffine(coat, np.float32([[1, 0, -200 - x / away * .75 * w], [0, 1, -200]]), (w, h))
        m = np.zeros((h, w), np.uint8)
        cv2.ellipse(m, (int(w * .5 + (.5 - x) / away * .75 * w), h // 2), (45, 80), 0, 0, 360, 255, -1)
        film[k], outline[k] = np.where(m[..., None] > 0, g, f), {0: m}
    size = 5. if wants else 1.2  # how far away the size of the head says
    X = np.zeros((M, 70, 3))
    X[:, :, 1], X[:, :, 2] = size, 1.
    found = flat(film, outline, [(0, np.arange(1, M + 1), X)], shot)
    check(name + (" is left out" if wants else " stays"), bool(found) == wants, {n: len(v) for n, v in found.items()})
# a piece of the wall that belongs to somebody for three pictures goes away, a hand that is there for three pictures stays
import importlib.util
spec = importlib.util.spec_from_file_location("pose", os.path.join(os.path.dirname(os.path.abspath(__file__)), "liminal", "ai", "pose.py"))
limbs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(limbs)
M, w, h = 40, 640, 480
shot = Shot(np.tile([0, 0, 1.], (M, 1)), np.tile(ahead.ravel(), (M, 1)), .75, .75)
wall = np.dstack([cv2.normalize(cv2.GaussianBlur(rng.integers(0, 255, (h, w), dtype=np.uint8), (0, 0), 6), None, 90, 230, cv2.NORM_MINMAX) for _ in range(3)])
X = np.zeros((M, 70, 3))
X[:, :, 1], X[:, :, 2] = 3., 1.
X[:, 0, 2], X[:, 69, 2], X[:, 5:7, 2], X[:, 9:11, 2], X[:, 11:13, 2], X[:, 13:21, 2] = 1.6, 1.4, 1.35, .9, .5, .05
at = lambda q: (int(w * (.5 + q[0] / q[1] * .75)), int(h / 2 - (q[2] - 1.) / q[1] * .75 * w))
film, outline, piece, hand = {}, {}, np.zeros((h, w), np.uint8), np.zeros((h, w), np.uint8)
cv2.rectangle(piece, (350, 250), (420, 330), 255, -1)
cv2.rectangle(hand, (240, 250), (290, 330), 255, -1)
for k in range(1, M + 1):
    m = np.zeros((h, w), np.uint8)
    cv2.line(m, at(X[0, 0]), at(X[0, 13]), 255, 60)
    f = np.where(m[..., None] > 0, np.uint8([50, 40, 40]), wall)
    now = 19 <= k <= 21
    if now:
        f = np.where(hand[..., None] > 0, np.uint8([110, 140, 200]), f)
        m = np.maximum(np.maximum(m, piece), hand)
    film[k], outline[k] = np.clip(f + rng.normal(0, 3, f.shape), 0, 255).astype(np.uint8), {0: m}
gone = limbs.popped(film, outline, [(0, np.arange(1, M + 1), X)], shot)
free = (piece > 0) & (cv2.dilate(outline[1][0], np.ones((9, 9), np.uint8)) == 0)
check("a piece of the wall that is there for a moment goes away", sorted(gone) == [19, 20, 21] and gone[20][0][free].mean() > .95, (sorted(gone), round(float(gone[20][0][free].mean()), 3) if 20 in gone else ""))
check("a hand that is there for a moment stays", all(g[0][(hand > 0) | (outline[1][0] > 0)].mean() < .02 for g in gone.values()), [round(float(g[0][(hand > 0) | (outline[1][0] > 0)].mean()), 3) for g in gone.values()])
# after a new cutout only the pictures that look different are rendered again
marks_ = {"floor": 0., "count": 9, "true": {(4, 0)}, "seen": {(k, 0): (np.full((120, 160, 4), 90, np.uint8), np.full((30, 40), 2., np.float32)) for k in range(1, 9)}, "limbs": {(k, 0): np.ones((70, 3)) for k in range(1, 9)}}
exec("\n".join(ast.get_source_segment(src, n) for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "news"))
other = {**marks_, "true": {(4, 0), (7, 0)}, "seen": dict(marks_["seen"]), "limbs": dict(marks_["limbs"])}
a, d = (q.copy() for q in marks_["seen"][3, 0])
a[60:63, 80:83] = 120
other["seen"][3, 0] = a, d
other["seen"][5, 0] = marks_["seen"][5, 0][0], d + .1
other["limbs"][6, 0] = np.ones((70, 3)) * 1.03
other["seen"][9, 0] = marks_["seen"][1, 0]
other["seen"][2, 0] = marks_["seen"][2, 0][0] + 2, d + .01
check("only the pictures that changed are rendered again", news(marks_, other) == [3, 5, 6, 7, 9], news(marks_, other))
check("nothing changed, nothing to render", news(marks_, marks_) == [] and news(None, marks_) is None)
# somebody comes in at the corner: the first scrap is found from the picture after it, a door frame of the same colour is not
def corner(k, frame=False):
    f = np.full((960, 1280, 3), (150, 170, 185), np.uint8)
    y, x = np.mgrid[:960, :1280]
    if frame:
        f[:, 1270:] = (25, 22, 20)
    m = cv2.GaussianBlur(((1279 - x) + (959 - y) < 40 * (k - 4)).astype(np.float32), (0, 0), 3) if k > 4 else np.zeros((960, 1280), np.float32)
    return (f * (1 - m[..., None]) + np.array([25, 22, 20.]) * m[..., None]).astype(np.uint8), (m * 255).astype(np.uint8)
seq = [corner(k) for k in range(12)]
have = {k: seq[k][1] for k in range(7, 12)}
got = enter([q[0] for q in seq], have)
check("the first scrap in the corner is found", got == [5, 6] and all(abs(have[k].astype(int) - seq[k][1]).max() < 70 for k in got), got)
seq = [corner(k, True) for k in range(12)]
have = {k: seq[k][1] for k in range(7, 12)}
got = enter([q[0] for q in seq], have)
check("a door frame of the same colour is not", not any(have[k][:600].max() > 60 for k in got), got)
# a black sock is no face, whatever the models say. A face is one in every colour of skin
ask = lambda c, what, t: [(.9, None)] if what == "a face." else [(.1, None)]
def shown(bgr, noise=6):
    f = np.full((400, 400, 3), (90, 110, 130), np.uint8)
    f[100:300, 120:280] = np.clip(np.array(bgr) + np.random.default_rng(1).normal(0, noise, (200, 160, 1)), 0, 255).astype(np.uint8)
    return f
box = (120, 100, 280, 300)
check("a black or grey sock is no face", not any(is_face(ask, shown(c), box) for c in ((12, 12, 13), (22, 20, 19), (48, 46, 45))))
check("faces of light and dark skin are, also in dim light", all(is_face(ask, shown(c), box) for c in ((150, 175, 215), (95, 120, 165), (45, 62, 92), (24, 33, 50), (14, 19, 29), (150, 150, 160))))
check("one's own leg from above is a leg though the models are not sure", is_leg([.07, .02, .1, -.1, .08], 79) and is_leg([.04, .06, -.04], 67) and is_leg([.16, .2], 0))
check("a hand over the floor and a faint finger stay a hand", not is_leg([-.11, -.2, .09], 81) and not is_leg([.02, .01], 27) and not is_leg([], 80))
print("done,", bad, "bad")
raise SystemExit(bad > 0)
