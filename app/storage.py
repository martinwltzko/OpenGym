"""Idempotent storage upgrade, run before starting any model-owning backend."""
import json
from pathlib import Path
from app.paths import PROJECT
from app.model_files import installation_manifest

MOVES={'MOSS/models/MOSS-Image-SFT':'models/MOSS','Qwen-Image/models':'models/Qwen-Image',
       'LLM/models':'models/Qwen','TTS/models':'models/Qwen3-TTS',
       'Audio/ACE-Step/models':'models/ACE-Step','Audio/Stable-Audio/models':'models/Stable-Audio'}


def migrate(root=PROJECT):
    root=Path(root).resolve();models=(root/'models').resolve();changes=[]
    for old,new in MOVES.items():
        source=(root/old).resolve();target=(root/new).resolve()
        if not source.is_relative_to(root) or not target.is_relative_to(models):raise RuntimeError('Storage path escaped OpenWeights.')
        if not source.is_dir():continue
        if not any(source.iterdir()):source.rmdir();continue
        if target.exists():raise RuntimeError('Both old and new model directories exist: '+old+' / '+new)
        target.parent.mkdir(parents=True,exist_ok=True)
        source.rename(target)  # Same volume: no duplicate multi-GB copy or download.
        changes.append({'from':old,'to':new})
    for receipt in (root/'models').glob('**/opengym-manifest.json'):
        if not receipt.resolve().is_relative_to(models):raise RuntimeError('Invalid model receipt path.')
        target=installation_manifest(receipt.parent,root)
        target.parent.mkdir(parents=True,exist_ok=True)
        receipt.replace(target)
    config=root/'data/models.json'
    if config.is_file():
        value=json.loads(config.read_text(encoding='utf-8'))
        def rewrite(item):
            if isinstance(item,str):
                for old,new in MOVES.items():
                    if item==old or item.startswith(old+'/'):return new+item[len(old):]
                return item
            if isinstance(item,list):return [rewrite(child) for child in item]
            if isinstance(item,dict):return {key:rewrite(child) for key,child in item.items()}
            return item
        updated=rewrite(value)
        if updated!=value:config.write_text(json.dumps(updated,ensure_ascii=False,indent=2),encoding='utf-8')
    (root/'models').mkdir(exist_ok=True)
    if changes:
        log=root/'data/logs/storage-migration.json';log.parent.mkdir(parents=True,exist_ok=True)
        log.write_text(json.dumps(changes,indent=2),encoding='utf-8')
    return changes
