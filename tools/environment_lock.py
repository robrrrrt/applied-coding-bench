"""Record local guest and qualification fingerprints without starting inference."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from bench import load_config,sha
from catalog import catalog
from fixture import write_json
from fixture_qualification import input_pins


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    if a.output.exists():raise FileExistsError('Choose a new environment lock; existing locks are immutable')
    cfg=load_config(a.config);env=cfg['environment'];root=Path(os.environ.get('TART_HOME',str(Path.home()/'.tart')))/'vms'
    record={'schema':1,'tart_version':subprocess.check_output([env.get('tart','tart'),'--version'],text=True).strip(),'guests':{},'qualifications':{}}
    # Include the extra-compiler guests that some fixtures require, when they exist.
    required={value for row in catalog()['fixtures'] for key,value in row.get('overrides',{}).items() if key.endswith('_base') and (root/value).is_dir()}
    for name in sorted({env['linux_base'],env['darwin_base']}|required):
        folder=root/name
        files=[f for f in folder.iterdir() if f.is_file() and f.name in ('config.json','disk.img','nvram.bin')]
        if not {'config.json','disk.img'}.issubset({f.name for f in files}):raise ValueError('Incomplete guest: '+name)
        config=json.loads((folder/'config.json').read_text())
        if config.get('cpuCount')!=4 or config.get('memorySize')!=4096*1024*1024:raise ValueError('Expected 4 CPUs and 4 GiB in '+name)
        record['guests'][name]={f.name:sha(f) for f in files}
    for summary in Path(env['qualification']).glob('*/summary.json'):
        rows=json.loads(summary.read_text())
        if not rows or not all(r.get('qualified') for r in rows):raise ValueError('Unqualified starter or reference: '+str(summary))
        record['qualifications'][summary.parent.name]={'summary_sha256':sha(summary),'inputs':input_pins(summary.parent.name)}
    a.output.parent.mkdir(parents=True,exist_ok=True);write_json(a.output,record)
if __name__=='__main__':main()
