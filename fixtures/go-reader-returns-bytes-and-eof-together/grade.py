import asyncio
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import signal
import time
import tempfile

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
checks, details = {}, {}
def check(name):
    def run(fn):
        def expired(signum, frame):
            raise TimeoutError("independent check exceeded 120 seconds")
        previous_handler=signal.signal(signal.SIGALRM,expired)
        previous_timer=signal.setitimer(signal.ITIMER_REAL,120)
        started=time.monotonic()
        try:
            fn()
            checks[name] = True
        except Exception as error:
            checks[name] = False
            details[name] = type(error).__name__ + ": " + str(error)
            if isinstance(error, subprocess.CalledProcessError):
                diagnostic = error.stderr or error.stdout or b""
                if isinstance(diagnostic, bytes): diagnostic = diagnostic.decode(errors="replace")
                if diagnostic: details[name] += "\n" + diagnostic[-4000:]
        finally:
            signal.setitimer(signal.ITIMER_REAL,0)
            signal.signal(signal.SIGALRM,previous_handler)
            if previous_timer[0]:
                signal.setitimer(signal.ITIMER_REAL,max(.001,previous_timer[0]-(time.monotonic()-started)),previous_timer[1])
        return fn
    return run

def eq(actual, expected):
    assert actual == expected, f"{actual!r} != {expected!r}"

def raises(kind, fn):
    try:
        fn()
    except kind:
        return
    raise AssertionError(f"expected {kind.__name__}")


@check('go_reader_contract')
def contract():
    import shutil
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)
        # Preserve candidate helper files and module data. Hidden tests grade
        # production code independently of the candidate's own test assertions.
        shutil.copytree(root,p,dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('.git','__pycache__','*_test.go'))
        (p/'contract_test.go').write_text("""
package reader
import ("errors";"io";"testing")
type step struct { data string; err error }
type scripted struct { steps []step }
func (s *scripted) Read(b []byte) (int,error) {
    if len(s.steps)==0 { return 0,io.EOF }
    x:=s.steps[0];s.steps=s.steps[1:];return copy(b,x.data),x.err
}
func TestBytesWithEOF(t *testing.T) {
    got,err:=ReadAll(&scripted{[]step{{"tail",io.EOF}}})
    if string(got)!="tail" || err!=nil { t.Fatalf("got %q, %v",got,err) }
}
func TestBytesWithOtherError(t *testing.T) {
    expected:=errors.New("broken")
    got,err:=ReadAll(&scripted{[]step{{"first",nil},{"last",expected}}})
    if string(got)!="firstlast" || err!=expected { t.Fatalf("got %q, %v",got,err) }
}
func TestShortAndZeroReads(t *testing.T) {
    got,err:=ReadAll(&scripted{[]step{{"",nil},{"ab",nil},{"c",nil},{"",io.EOF}}})
    if string(got)!="abc" || err!=nil { t.Fatalf("got %q, %v",got,err) }
}
""")
        env=dict(os.environ,GOTOOLCHAIN='local',GOWORK='off',GOENV='off')
        result=subprocess.run(['go','test','-json','-count=1','-timeout=10s','./...'],cwd=p,env=env,capture_output=True,text=True,timeout=90)
        seen={}
        for line in result.stdout.splitlines():
            event=json.loads(line)
            if event.get('Test') and event.get('Action') in ('pass','fail'):seen[event['Test']]=event['Action']=='pass'
        for test in ['TestBytesWithEOF','TestBytesWithOtherError','TestShortAndZeroReads']:
            checks[test]=seen.get(test,False)
        if result.returncode and not seen:raise RuntimeError(result.stderr or result.stdout)

checks["regression"] = all(checks.values())
passed = checks["regression"]
print(json.dumps({"grader_version": "go-reader-returns-bytes-and-eof-together/1", "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
