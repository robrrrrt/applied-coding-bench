def read_records(text):
    return [line.split(',') for line in text.splitlines()]
def write_records(rows):
    return ''.join(','.join(row)+'\r\n' for row in rows)
