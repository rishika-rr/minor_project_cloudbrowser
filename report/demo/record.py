"""Record the narration from the laptop microphone.

    python report/demo/record.py S1       # one section  -> audio/S1.wav  (shows the text; Enter starts and stops)
    python report/demo/record.py          # everything   -> audio/narration.wav

An earlier recording is moved to audio/takes/, never overwritten. In a terminal, Enter stops; otherwise it stops when
audio/STOP appears. It always stops after 10 minutes.
"""
import re
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
HERE = Path(__file__).resolve().parent
AUDIO = HERE / "audio"
TAKES = AUDIO / "takes"
TAKES.mkdir(parents=True, exist_ok=True)
name = sys.argv[1].upper() if len(sys.argv) > 1 else "narration"
if name != "narration" and not re.fullmatch(r"S[1-9]", name):
    raise SystemExit("usage: record.py [S1..S9]")
STOP, OUT, MAX_S = AUDIO / "STOP", AUDIO / f"{name}.wav", 600
tty = sys.stdin.isatty() and "--chat" not in sys.argv

if name != "narration" and tty:
    import build_video
    print("\n" + textwrap.fill(build_video.script_text()[name], 90) + "\n")
    input("Press Enter to START recording... ")

r = subprocess.run([FF, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                   capture_output=True, encoding="utf-8", errors="replace")
# the alternative name avoids the (R) symbol in the friendly name
m = re.search(r'\(audio\)\s*\n.*Alternative name "([^"]+)"', r.stderr)
if not m:
    raise SystemExit("no microphone found")
if OUT.exists():
    OUT.rename(TAKES / f"{name}_{time.strftime('%H%M%S')}.wav")
STOP.unlink(missing_ok=True)
p = subprocess.Popen([FF, "-loglevel", "error", "-f", "dshow", "-i", f"audio={m.group(1)}", "-ac", "1", "-ar", "48000",
                      "-t", str(MAX_S), str(OUT)], stdin=subprocess.PIPE)
done = threading.Event()
if tty:
    threading.Thread(target=lambda: (input("RECORDING... press Enter to STOP "), done.set()), daemon=True).start()
else:
    print("RECORDING", flush=True)
try:
    while p.poll() is None and not STOP.exists() and not done.is_set():
        time.sleep(0.2)
except KeyboardInterrupt:
    pass
if p.poll() is None:
    p.communicate(b"q", timeout=15)
STOP.unlink(missing_ok=True)
print(f"saved {OUT.name}" if OUT.exists() else "nothing was saved", flush=True)
