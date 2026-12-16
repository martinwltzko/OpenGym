"""Internal scene images, written completely before they become visible."""
import io
import json


def stage_images(images, record, directory):
    directory.mkdir(parents=True, exist_ok=True)
    def write(path, raw):
        temporary=path.with_suffix(path.suffix+'.tmp')
        try:
            temporary.write_bytes(raw)
            temporary.replace(path)
        finally:temporary.unlink(missing_ok=True)
    paths=[]
    for index,image in enumerate(images):
        buffer=io.BytesIO();image.save(buffer,format='PNG')
        path=directory/(str(index)+'.png');write(path,buffer.getvalue());paths.append(str(path))
    metadata=directory/'parameters.json'
    write(metadata,json.dumps(record,ensure_ascii=False).encode('utf-8'))
    return paths,str(metadata)
