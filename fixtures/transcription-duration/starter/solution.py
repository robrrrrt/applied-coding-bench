def transcription(path,backend):
    result=backend(path)
    return {'text':result['text'],'duration':result['total_time']}
