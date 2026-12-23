import struct
def decode_notifications(buffer):
    out=[];pos=0
    while pos<len(buffer):
        offset,action,length=struct.unpack_from('<III',buffer,pos)
        name=buffer[pos+12:pos+12+length*2].decode('utf-16-le')
        out.append((action,name));pos+=12+length*2
        if offset==0:break
    return out
