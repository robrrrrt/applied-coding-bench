import re
def percent_value(label):
    match = re.fullmatch(r'([+-]?\d+(?:[.,]\d+)?)%', label)
    if not match: raise ValueError('invalid percentage')
    return float(match[1].replace(',', '.'))
