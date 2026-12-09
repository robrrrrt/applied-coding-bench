import re
def classify(path):
    text=path.replace('/','\\')
    if text.startswith('\\\\'):return 'unc'
    if re.match(r'^[A-Za-z]:',text):return 'drive-absolute'
    if text.startswith('\\'):return 'root-relative'
    return 'relative'
