from pathlib import Path
import secrets
import subprocess

if __name__=="__main__":
    secret=Path("workspace/stack.env")
    secret.parent.mkdir(exist_ok=True)
    if not secret.exists():
        with secret.open("x",encoding="ascii") as f:
            f.write("BENCH_PASSWORD="+secrets.token_hex(24)+"\n")
    subprocess.run(["docker","compose","--env-file",str(secret),"up","-d","--wait"],check=True)
