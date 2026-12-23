def parse_status(data):
    rows=[]
    for line in data.decode('utf-8',errors='surrogateescape').splitlines():
        if line:
            path=line[3:].strip('\0');old=None
            if ' -> ' in path:old,path=path.split(' -> ',1)
            rows.append({'status':line[:2],'path':path,'original':old})
    return rows
