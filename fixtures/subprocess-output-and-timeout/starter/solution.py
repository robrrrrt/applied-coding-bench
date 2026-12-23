import subprocess
def capture(command,timeout):
    p=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        p.wait(timeout=timeout)
        return {'stdout':p.stdout.read(),'stderr':p.stderr.read(),'returncode':p.returncode,'timed_out':False}
    except subprocess.TimeoutExpired:
        p.kill();p.wait()
        return {'stdout':b'','stderr':b'','returncode':p.returncode,'timed_out':True}
