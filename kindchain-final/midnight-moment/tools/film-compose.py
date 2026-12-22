# Compose the KindChain night film from captured clips: camera drift, crossfades and a chain of lights.
# python3 -I film-compose.py OUT.mp4 [--frames 0,150,300]
import sys, os, math, json, subprocess
import numpy as np
from PIL import Image
from multiprocessing import Pool

S = os.environ.get('FILM_WORK', os.getcwd())
CL = S + '/out/film/clips'
FPS, W, H = 30, 1920, 1080
TOTAL = 170.0
XF = 1.5             # crossfade length

def clamp(x, a=0.0, b=1.0): return a if x < a else b if x > b else x
def smooth(x): x = clamp(x); return x * x * (3 - 2 * x)
def ease_out(x): x = clamp(x); return 1 - (1 - x) ** 2
def ease_in(x): x = clamp(x); return x * x

TRAVEL = [  # id, touch point, entry height, exit height, camera focus
    ('kyoto', (1632, 850), 600, 690, (1300, 700)),
    ('udaipur', (1180, 556), 650, 470, (1100, 560)),
    ('serengeti', (860, 622), 430, 520, (900, 560)),
    ('desert', (1380, 448), 700, 380, (1200, 500)),
    ('venice', (1560, 648), 520, 600, (1300, 600)),
    ('europe', (765, 248), 520, 360, (900, 400)),
    ('polar', (1051, 828), 560, 640, (960, 640)),
    ('louise', (768, 792), 600, 560, (900, 640)),
    ('forest', (977, 756), 560, 620, (960, 660)),
]
SCENES = [dict(id='ink', start=0.0, dur=26.0, focus=(1290, 700), z=(1.0, 1.07))]
t = 24.5
for k, (sid, P, yin, yout, focus) in enumerate(TRAVEL, start=1):
    SCENES.append(dict(id=sid, start=t, dur=15.0, P=P, yin=yin, yout=yout, focus=focus, z=(1.0, 1.045), k=k))
    t += 15.0 - XF
SCENES.append(dict(id='ocean', start=t, dur=TOTAL - t, focus=(960, 560), z=(1.0, 1.05)))
COUNTS = {s["id"]: (len(os.listdir(f"{CL}/{s['id']}")) if os.path.isdir(f"{CL}/{s['id']}") else 1) for s in SCENES}

# ---- paths -------------------------------------------------------------------------------
def catmull(points, n=1600):
    pts = [points[0]] + points + [points[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = map(np.array, pts[i - 1:i + 3])
        for j in range(n // (len(pts) - 3)):
            u = j / (n // (len(pts) - 3))
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
    out.append(np.array(points[-1], float))
    out = np.array(out, float)
    seg = np.r_[0, np.cumsum(np.hypot(*np.diff(out, axis=0).T))]
    return out, seg / seg[-1], seg[-1]

class Path:
    def __init__(self, points, mark=None):
        self.pts, self.frac, self.length = catmull(points)
        self.mark = None
        if mark is not None:
            d = np.hypot(*(self.pts - np.array(mark)).T)
            self.mark = float(self.frac[int(d.argmin())])
    def at(self, s):
        if s <= 0:
            a, b = self.pts[0], self.pts[1]; v = (a - b) / (np.hypot(*(a - b)) + 1e-9)
            return a + v * (-s) * self.length
        if s >= 1:
            a, b = self.pts[-1], self.pts[-2]; v = (a - b) / (np.hypot(*(a - b)) + 1e-9)
            return a + v * (s - 1) * self.length
        return np.array([np.interp(s, self.frac, self.pts[:, 0]), np.interp(s, self.frac, self.pts[:, 1])])

SPACE = 64.0                                  # px between lights along the path
T_ENTER, T_ARRIVE, T_LEAVE, T_EXIT = 0.4, 5.0, 6.6, 11.2
for sc in SCENES:
    if 'P' in sc:
        px, py = sc['P']; hp = (px, py - 30)
        A, D = (-90, sc['yin']), (W + 90, sc['yout'])
        B = ((A[0] + hp[0]) / 2, (A[1] + hp[1]) / 2 - 170)
        C = ((hp[0] + D[0]) / 2, (hp[1] + D[1]) / 2 - 170)
        sc['path'] = Path([A, B, hp, C, D], mark=hp); sc['hp'] = hp

def herm(u, u0, u1, d0, d1, v0, v1):
    h = u1 - u0; x = (u - u0) / h
    return (2*x**3 - 3*x**2 + 1) * d0 + (x**3 - 2*x**2 + x) * h * v0 + (-2*x**3 + 3*x**2) * d1 + (x**3 - x**2) * h * v1

def head(u, dP, L, t_enter=T_ENTER, t_arrive=T_ARRIVE, t_leave=T_LEAVE, t_exit=T_EXIT):
    """Distance along the path of the chain's head: glide in, rest at dP, glide out."""
    v_in = 1.5 * dP / (t_arrive - t_enter); v_out = 1.5 * (L - dP) / (t_exit - t_leave)
    if u < t_enter: return (u - t_enter) * v_in
    if u < t_arrive: return herm(u, t_enter, t_arrive, 0, dP, v_in, 0)
    if u < t_leave: return dP
    if u < t_exit: return herm(u, t_leave, t_exit, dP, L, 0, v_out)
    return L + (u - t_exit) * v_out

def flick(i, t): return 0.9 + 0.07 * math.sin(2 * math.pi * 0.9 * t + i * 1.7) + 0.03 * math.sin(2 * math.pi * 2.3 * t + i)
def bob(i, t): return 4.0 * math.sin(1.4 * t + i * 0.8)

# Lights for one scene at local time u: list of (x, y, intensity, scale) in source coordinates.
INK_LANTERN = (1267.0, 762.0)
INK_HOVER = (1205.0, 395.0)
INK_PATH = Path([INK_HOVER, (1450, 350), (1760, 310), (W + 90, 290)])
OCEAN_PATH = Path([(-90, 770), (500, 742), (1000, 736), (1560, 748), (W + 90, 770)])
OCEAN_STOP = 1530.0
STARS = [(470, 236), (590, 128), (720, 300), (812, 168), (1090, 120), (1188, 262), (1310, 170), (1424, 318), (1546, 118), (1650, 236)]

def lights(sc, u, t):
    out = []
    if sc['id'] == 'ink':
        if u >= 11.0:
            if u < 15.0:
                x = smooth((u - 11) / 4); p = np.array(INK_LANTERN) + (np.array(INK_HOVER) - INK_LANTERN) * x
                out.append((p[0], p[1] + bob(0, t) * x, 0.55 + 0.45 * x, 0.6 + 0.4 * x))
            elif u < 18.0:
                out.append((INK_HOVER[0], INK_HOVER[1] + bob(0, t), 1.0, 1.0))
            else:
                s = 0.5 * ease_in((u - 18) / 6.5) + 0.5 * (u - 18) / 6.5
                p = INK_PATH.at(s); out.append((p[0], p[1] + bob(0, t), 1.0, 1.0))
        return out
    if sc['id'] == 'ocean':
        L = OCEAN_PATH.length
        D = head(u, OCEAN_STOP, L, 0.4, 6.4, 1e6, 2e6)
        gap = SPACE + 56 * smooth((u - 5.0) / 4.0)           # the chain loosens into a line across the water
        for i in range(10):
            d = D - i * gap
            p = OCEAN_PATH.at(d / L); p = np.array([p[0], p[1] + bob(i, t)])
            inten = 1.0 + 0.7 * math.exp(-((u - 10.0 - (9 - i) * 0.28) / 0.45) ** 2)   # a pulse runs along it
            rise = smooth((u - 12.4 - abs(i - 4.5) * 0.32) / 5.2)
            p = p * (1 - rise) + np.array(STARS[i]) * rise
            out.append((p[0], p[1], inten * (1 - 0.3 * rise), 1.0 - 0.5 * rise))
        return out
    k, path = sc['k'], sc['path']
    L = path.length; dP = path.mark * L
    D = head(u, dP, L)
    wake = smooth((u - (T_ARRIVE - 1.3)) / 1.7)
    touch = math.exp(-((u - T_ARRIVE - 0.2) / 0.5) ** 2)
    p = path.at(max(dP, D) / L)                               # the person here, who becomes the new head
    out.append((p[0], p[1] + bob(0, t) * wake, 0.34 + 0.66 * wake + 0.5 * touch, 0.6 + 0.4 * wake))
    for i in range(1, k + 1):                                  # the chain that brought the light
        p = path.at((D - i * SPACE) / L)
        out.append((p[0], p[1] + bob(i, t), 1.0 + (0.3 * touch if i == 1 else 0), 0.9))
    return out

# ---- drawing -----------------------------------------------------------------------------
CORE = np.array([255, 250, 236], np.float32)
HALO = np.array([255, 196, 118], np.float32)
WIDE = np.array([255, 160, 84], np.float32)
def glow(img, x, y, inten, scale):
    R = int(150 * scale) + 2
    x0, x1, y0, y1 = int(x) - R, int(x) + R, int(y) - R, int(y) + R
    if x1 < 0 or y1 < 0 or x0 >= W or y0 >= H or inten <= 0.01: return
    cx0, cx1, cy0, cy1 = max(x0, 0), min(x1, W), max(y0, 0), min(y1, H)
    yy, xx = np.mgrid[cy0:cy1, cx0:cx1].astype(np.float32)
    d2 = (xx - x) ** 2 + (yy - y) ** 2
    c = np.exp(-d2 / (4.6 * scale) ** 2)[..., None] * CORE * 1.0
    h = np.exp(-d2 / (17 * scale) ** 2)[..., None] * HALO * 0.72
    w = np.exp(-d2 / (62 * scale) ** 2)[..., None] * WIDE * 0.24
    img[cy0:cy1, cx0:cx1] += (c + h + w) * inten

def camera(sc, u):
    z0, z1 = sc['z']; z = z0 + (z1 - z0) * clamp(u / sc['dur'])
    fx, fy = sc['focus']; cw, ch = W / z, H / z
    return fx - (fx / W) * cw, fy - (fy / H) * ch, z

def scene_frame(sc, t):
    u = t - sc['start']
    idx = int(round(clamp(u, 0, sc['dur']) * FPS)); idx = min(idx, COUNTS[sc['id']] - 1)
    src = Image.open(f"{CL}/{sc['id']}/f{idx:05d}.jpg").convert('RGB')
    x0, y0, z = camera(sc, u)
    img = src.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + W / z, y0 + H / z))
    arr = np.asarray(img, np.float32).copy()
    now = lights(sc, u, t)
    for back, weight in ((0.07, 0.22), (0.14, 0.12), (0.21, 0.06)):
        for (x, y, inten, scale), (px, py, _, _) in zip(now, lights(sc, u - back, t - back)):
            if math.hypot(x - px, y - py) > 4:
                glow(arr, (px - x0) * z, (py - y0) * z, inten * weight, scale * z * 0.7)
    for i, (x, y, inten, scale) in enumerate(now):
        glow(arr, (x - x0) * z, (y - y0) * z, inten * flick(i, t), scale * z)
    return arr

def frame(n):
    t = n / FPS
    active = [s for s in SCENES if s['start'] - 1e-9 <= t < s['start'] + s['dur']]
    if not active: active = [SCENES[-1]]
    out = None
    for s in active:
        a = scene_frame(s, t)
        if out is None: out = a
        else:
            alpha = smooth((t - s['start']) / XF)
            out = out * (1 - alpha) + a * alpha
    fade = smooth(t / 4.0) * (1 - smooth((t - (TOTAL - 4.2)) / 3.8))
    out *= fade
    return np.clip(out, 0, 255).astype(np.uint8)

if __name__ == '__main__':
    dest = sys.argv[1]
    if '--frames' in sys.argv:
        ns = [int(x) for x in sys.argv[sys.argv.index('--frames') + 1].split(',')]
        ims = [Image.fromarray(frame(n)).resize((480, 270)) for n in ns]
        cols = 4; G = Image.new('RGB', (cols * 486, ((len(ims) + cols - 1) // cols) * 276), 'white')
        for i, im in enumerate(ims): G.paste(im, ((i % cols) * 486, (i // cols) * 276))
        G.save(dest, quality=85); sys.exit()
    n = int(TOTAL * FPS)
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                           '-an', '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', dest], stdin=subprocess.PIPE)
    with Pool(4) as pool:
        for i, fr in enumerate(pool.imap(frame, range(n), chunksize=8)):
            ff.stdin.write(fr.tobytes())
            if i % 600 == 0: print('frame', i, flush=True)
    ff.stdin.close(); ff.wait(); print('done', dest)
