"""Pull the VM's daily detection exports into data/server/ (then run: python detect.py).

Usage:  python fetch_signals.py
Needs SSH to the VM (port 22: blocked on some campus networks, use a home network or hotspot).
Read-only on the VM: it tars /var/lib/cbtestbed/exports over SSH and unpacks it here.
"""
import io
import os
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).parent
KEY = os.getenv("VM_KEY", str(ROOT / "RISHISVM_key.pem"))
HOST = os.getenv("VM_HOST", "azureuser@mastodon.centralindia.cloudapp.azure.com")
DEST = ROOT / "data" / "server"


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    cmd = ["ssh", "-i", KEY, "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", HOST,
           "sudo tar -C /var/lib/cbtestbed/exports -cz ."]
    res = subprocess.run(cmd, capture_output=True, timeout=300)
    if res.returncode != 0:
        raise SystemExit(f"ssh failed ({res.returncode}): {res.stderr.decode(errors='replace')[:300]}")
    with tarfile.open(fileobj=io.BytesIO(res.stdout), mode="r:gz") as tar:
        tar.extractall(DEST, filter="data")
    days = sorted(p.name for p in DEST.iterdir() if p.is_dir())
    print(f"pulled {len(days)} export day(s) into {DEST}: {', '.join(days[-7:])}")


if __name__ == "__main__":
    main()
