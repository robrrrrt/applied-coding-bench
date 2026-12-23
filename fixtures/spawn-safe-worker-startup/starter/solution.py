import json,os,sys
from multiprocessing import get_context
def work(value):return value*value,os.getpid()
POOL=get_context('spawn').Pool(2)
def run_jobs(values):return POOL.map(work,values)
if __name__=='__main__':print(json.dumps(run_jobs(json.loads(sys.argv[1]))))
