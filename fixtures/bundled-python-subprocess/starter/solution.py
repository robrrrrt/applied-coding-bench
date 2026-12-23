import subprocess
def run_child(interpreter,script,environment):
    return subprocess.run([interpreter,script],env=environment,check=True,capture_output=True,text=True,timeout=10).stdout
