import subprocess,sys
from pathlib import Path
if __name__=="__main__":
    root=Path(__file__).resolve().parents[2]
    raise SystemExit(subprocess.call([sys.executable,"-m","unittest","discover","-s","tests","-p","test_omega_domains.py"],cwd=root))
