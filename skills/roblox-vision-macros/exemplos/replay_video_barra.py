"""Replays the video through the bar macro at a given scale; reports tracking, clicks and timing vs real hits."""
import importlib.machinery, importlib.util, os, shutil, sys, time
sys.dont_write_bytecode = True
import cv2, numpy as np
loader = importlib.machinery.SourceFileLoader("bm", sys.argv[1])
spec = importlib.util.spec_from_loader("bm", loader); bm = importlib.util.module_from_spec(spec)
sys.modules["bm"] = bm; loader.exec_module(bm)
scale = float(sys.argv[3])
HITS = [435, 589, 684, 869, 1020, 1281, 1438, 1518]  # frames where the screen went black in the video (real hits)

class Clock:
    t = 0.0
    def __call__(self): return self.t

folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"replay_{scale}")
shutil.rmtree(folder, ignore_errors=True); os.makedirs(folder)
clock = Clock()
app = None
class Sched:
    def schedule_press(self, when, key, info=None):
        app._on_click_event("pressed", key, info, when, when)
    def start(self): pass
    def stop(self): pass
app = bm.App("play", 0, folder, clock=clock, scheduler=Sched(), focus_check=lambda: None)
app.loop_ema = 1 / 30.0
cap = cv2.VideoCapture(sys.argv[2]); i = 0; spent = []
while True:
    ok, frame = cap.read()
    if not ok: break
    if scale != 1.0:
        h, w = frame.shape[:2]
        small = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        canvas = np.full_like(frame, 200)
        y0, x0 = (h - small.shape[0]) // 2, (w - small.shape[1]) // 2
        canvas[y0:y0 + small.shape[0], x0:x0 + small.shape[1]] = small
        frame = canvas
    clock.t = i / 30.0
    s = time.perf_counter(); app.process_frame(frame, clock.t, clock.t); spent.append(time.perf_counter() - s)
    i += 1
if app.active: app._finish(app.active, clock.t)
clicks = [(bar.pressed_actual * 30.0, bar) for bar in app.finished if bar.pressed_actual is not None]
print(f"scale {scale}: bars followed {sum(1 for b in app.finished if len(b.samples) >= 3)}, clicks {len(clicks)}, passed {app.counters['passed']}")
for hit in HITS:
    near = [(f, b) for f, b in clicks if hit - 12 <= f <= hit]
    if near:
        f, b = near[-1]
        print(f"  real hit at frame {hit}: macro clicked at {f:.0f} ({hit - f:.0f} frames before), {b.left_at_click:.3f} of the bar to go, bar {b.length:.0f}px")
    else:
        cand = [b for b in app.finished if b.first_seen * 30 <= hit <= b.last_seen * 30 + 3]
        info = f"bar seen {len(cand[0].samples)} looks" if cand else "no bar seen"
        print(f"  real hit at frame {hit}: NO macro click ({info})")
other = [f for f, b in clicks if not any(h - 12 <= f <= h for h in HITS)]
print(f"  other clicks (bars you missed in the video, or wrong): {[round(f) for f in other]}")
print("  refused red marks:", dict(app.reject_reasons.most_common(5)))
print("  processing per frame: median %.1f ms, 95%% %.1f ms" % (np.median(spent) * 1000, np.percentile(spent, 95) * 1000))
