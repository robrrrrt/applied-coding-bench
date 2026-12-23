from decimal import Decimal,ROUND_HALF_UP
def memory_label(size,whole=False):
    value=Decimal(size)/Decimal(10**9)
    digits=Decimal('1') if whole else Decimal('.1')
    return str(value.quantize(digits,rounding=ROUND_HALF_UP))+' GB'
def disk_label(size):return format(size/10**9,'.1f')+' GB'
