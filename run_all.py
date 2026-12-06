#!/usr/bin/env python3
"""Запускает все три бота в одном процессе (удобно для хостинга)."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
bots = ["bot.py", "support_bot.py", "referral_bot.py"]
procs = []
for name in bots:
    path = os.path.join(HERE, name)
    if os.path.exists(path):
        procs.append(subprocess.Popen([sys.executable, "-u", path], cwd=HERE))
        print(f"started {name}", flush=True)

# ждём любой процесс; если упал — падаем целиком, чтобы хостинг перезапустил
try:
    while True:
        for i, p in enumerate(procs):
            code = p.poll()
            if code is not None:
                print(f"{bots[i]} exited with {code}", flush=True)
                for other in procs:
                    if other.poll() is None:
                        other.terminate()
                sys.exit(code or 1)
        import time
        time.sleep(2)
except KeyboardInterrupt:
    for p in procs:
        p.terminate()
    sys.exit(0)
