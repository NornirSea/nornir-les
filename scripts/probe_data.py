import subprocess, sys
for pt in ["145.3,-40.8", "147.9,-40.8"]:
    subprocess.run([sys.executable, "scripts/world_currents.py", "/tmp/cu", "--last-step", "6", "--debug", pt], check=True)
