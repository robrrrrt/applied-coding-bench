import zlib
def decode_gzip(chunks):
    decoder=zlib.decompressobj(16+zlib.MAX_WBITS)
    return b''.join(decoder.decompress(c) for c in chunks)+decoder.flush()
