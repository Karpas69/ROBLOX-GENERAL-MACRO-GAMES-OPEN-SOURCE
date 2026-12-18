"""Replays an observe log (looks, your clicks and keys) through the macro's logic."""
import csv
import importlib.machinery
import importlib.util
import os
import shutil
import sys

sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("kokushibo_macro", sys.argv[1])
spec = importlib.util.spec_from_loader("kokushibo_macro", loader)
km = importlib.util.module_from_spec(spec)
sys.modules["kokushibo_macro"] = km
loader.exec_module(km)


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


class NoWatcher:
    def start(self):
        pass

    def stop(self):
        pass


rows = list(csv.DictReader(open(sys.argv[2], encoding="utf-8")))
events = []
for r in rows:
    t = float(r["time_s"])
    if r["event"] == "frame":
        counts = tuple(int(r[k] or 0) for k in ("yellow_left", "yellow_right", "blue_left", "blue_right", "yellow_px", "blue_px"))
        events.append((t, 2, counts))
    elif r["event"] == "your_click":
        events.append((t, 0, None))
    elif r["event"] == "your_key":
        events.append((t, 1, r["detail"]))
events.sort(key=lambda e: (e[0], e[1]))
folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "replay_work")
shutil.rmtree(folder, ignore_errors=True)
os.makedirs(folder)
clock = Clock()
app = km.App("observe", 0, folder, clock=clock, focus_check=lambda: None, watcher=NoWatcher())
last = None
for t, kind, data in events:
    if kind == 2:
        if last is not None:
            gap = last + 0.025
            while gap < t - 0.02:  # looks without moons were not logged
                clock.t = gap
                app.process_reading(km.MoonReading(), gap, gap)
                gap += 0.025
        clock.t = t
        yl, yr, bl, br, ypx, bpx = data
        area = 508.0 * 508.0  # half-size height of the 1920x1017 window, squared
        reading = km.MoonReading(yellow_left=yl, yellow_right=yr, blue_left=bl, blue_right=br,
                                 yellow_share=ypx / area, blue_share=bpx / area)
        app.process_reading(reading, t, t)
        last = t
    elif kind == 0:
        app.note_user_click(t)
    else:
        app.note_user_key(data, True, when=t)
        app.note_user_key(data, False)
for _ in range(40):
    clock.t += 0.025
    app.process_reading(km.MoonReading(), clock.t, clock.t)
print("wave  at_s    key  moons  result  your first click (ms after the wave appeared)")
for s in app.finished:
    click = f"{(s.user_click_at - s.onset) * 1000:.0f}" if s.user_click_at is not None else "-"
    extra = f" (+{s.user_clicks - 1} more)" if s.user_clicks > 1 else ""
    print(f"#{s.sid:<3} {s.onset:7.2f}  {s.move_key or '-':>3}  {s.max_yellow:>5}  {s.result:<6}  {click}{extra}")
print()
print("\n".join(app.summary_lines()))
app.logger.close()
