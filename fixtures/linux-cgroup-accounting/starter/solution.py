from pathlib import Path
def effective_limits(leaf,mount,host_cpus,host_memory):
    p=Path(leaf);cpu=host_cpus;memory=host_memory
    if (p/'cpu.max').exists():
        quota,period=(p/'cpu.max').read_text().split()
        if quota!='max':cpu=min(cpu,int(quota)/int(period))
    if (p/'memory.max').exists():
        value=(p/'memory.max').read_text().strip()
        if value!='max':memory=min(memory,int(value))
    return cpu,memory
