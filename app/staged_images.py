"""Internal scene images, optionally encrypted before their first disk write."""
import io
import json


def stage_images(images, record, directory, seal=None):
    directory.mkdir(parents=True, exist_ok=True)
    def write(path, raw, mime):
        temporary=path.with_suffix(path.suffix+'.tmp')
        try:
            temporary.write_bytes(seal(raw,mime) if seal else raw)
            temporary.replace(path)
        finally:temporary.unlink(missing_ok=True)
    paths=[]
    for index,image in enumerate(images):
        buffer=io.BytesIO();image.save(buffer,format='PNG')
        path=directory/(str(index)+'.png');write(path,buffer.getvalue(),'image/png');paths.append(str(path))
    metadata=directory/'parameters.json'
    write(metadata,json.dumps(record,ensure_ascii=False).encode('utf-8'),'application/json')
    return paths,str(metadata)
