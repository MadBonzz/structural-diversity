"""Read-only local Codex preflight; never changes authentication or permissions."""
import json, subprocess, shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis_run'/'preflight'
OUT.mkdir(parents=True,exist_ok=True)
launcher=Path(shutil.which('codex')).parent/'node_modules'/'@openai'/'codex'/'bin'/'codex.js'
cmd=[shutil.which('node'),str(launcher),'-a','never','exec','--model','gpt-6.1-sol','--ephemeral','--sandbox','read-only','--skip-git-repo-check','--json','-']
try:
 r=subprocess.run(cmd,input='Do not use tools. Reply with exactly READY.',text=True,encoding='utf-8',capture_output=True,timeout=45,cwd=ROOT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 (OUT/'cli_probe_stdout.jsonl').write_text(r.stdout,encoding='utf-8')
 (OUT/'cli_probe_stderr.txt').write_text(r.stderr,encoding='utf-8')
 print(json.dumps({'returncode':r.returncode,'stdout_tail':r.stdout[-2500:],'stderr_tail':r.stderr[-1500:]}))
except subprocess.TimeoutExpired as e:
 (OUT/'cli_probe_status.json').write_text(json.dumps({'status':'timeout','timeout_seconds':45}),encoding='utf-8')
 print('CLI preflight timed out; no permission or model changes made.')

if __name__ == "__main__":
 r=subprocess.run([shutil.which("node"),str(launcher),"login","status"],text=True,encoding="utf-8",capture_output=True,timeout=15,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
 print("LOGIN_STATUS:",r.stdout,r.stderr)
