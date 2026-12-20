"""Single resumable entry point. Executed with the user's regular provider and CLI access."""
import argparse,subprocess,sys,time
from pathlib import Path
BASE=Path(__file__).resolve().parent

def execute(*args):
    print('Running',' '.join(args),flush=True)
    return subprocess.run([sys.executable,'-B','-X','utf8',str(BASE/args[0]),*args[1:]],cwd=BASE.parent).returncode

def await_previous(names):
    # Check an actual OS file lock, not the existence of a lock file.
    from run import lock,Hold,guard
    for name in names:
        last=0
        while True:
            guard()
            try:
                with lock(name):break
            except Hold:
                if time.monotonic()-last>=60:
                    print('Waiting for active',name,'worker to finish',flush=True)
                    last=time.monotonic()
                time.sleep(5)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('run','resume','status','offline','finish'))
    parser.add_argument('--workers',type=int,default=6,choices=range(1,17))
    args=parser.parse_args()
    if args.action=='status':return execute('judge.py','status')
    if args.action=='offline':
        steps=['validate.py','test_study.py','evidence.py','panel.py','analysis.py','oracle.py']
        if (BASE/'ratings'/'transfer.json').is_file():
            steps.extend(['verify_ratings.py','sensitivity.py'])
        for step in steps+['report.py']:
            ret=execute(step)
            if ret:return ret
        return 0
    if args.action=='resume':
        from run import lock,Hold
        try:
            with lock('continuation'):
                await_previous(('groq','cohere'))
                return after_previous(args)
        except Hold as e:
            print('HOLD',e,flush=True)
            return 2
    return after_previous(args)

def after_previous(args):
    if args.action in ('run','resume'):
        # Do not bypass the provider preflight or start the final judge on partial data.
        ret=execute('run.py','run')
        if ret:
            execute('report.py')
            return ret
    if args.action=='resume':await_previous(('judge',))
    ret=execute('judge.py','full','--workers',str(args.workers))
    if not ret:
        ret=execute('analysis.py') or execute('oracle.py')
    return execute('report.py') or ret

if __name__=='__main__':sys.exit(main())
