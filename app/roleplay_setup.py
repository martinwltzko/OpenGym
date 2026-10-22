"""Validated cast data. Clients cannot attach arbitrary files as character references."""
import copy
import re
import uuid


def characters(value, previous=()):
    if value is None:return copy.deepcopy(list(previous))
    if not isinstance(value,list) or len(value)>20:raise ValueError('Ein Rollenspiel erlaubt bis zu 20 Figuren.')
    existing={row['id']:row for row in previous};result=[];names=set();identities=set()
    for raw in value:
        if not isinstance(raw,dict):raise ValueError('Ungültige Figurenbeschreibung.')
        identity=raw.get('id') or uuid.uuid4().hex
        name=str(raw.get('name','')).strip();description=str(raw.get('description','')).strip()
        if not isinstance(identity,str) or not re.fullmatch('[a-f0-9]{32}',identity) or identity in identities:
            raise ValueError('Ungültige oder doppelte Figuren-ID.')
        if not 1<=len(name)<=80 or not 1<=len(description)<=1200 or name.casefold() in names:
            raise ValueError('Jede Figur braucht einen eindeutigen Namen und eine Beschreibung mit 1–1.200 Zeichen.')
        row={'id':identity,'name':name,'description':description}
        if existing.get(identity,{}).get('reference'):
            row['reference']=copy.deepcopy(existing[identity]['reference'])
        result.append(row);identities.add(identity);names.add(name.casefold())
    if sum(len(row['description']) for row in result)>12000:
        raise ValueError('Die Figurenbeschreibungen dürfen zusammen höchstens 12.000 Zeichen enthalten.')
    return result


def selected_characters(cast, request):
    selected=set(request.get('characters',[]))
    if 'characters' not in request:
        selected={row['id'] for row in cast if re.search(r'(?<!\w)'+re.escape(row['name'])+r'(?!\w)',request['prompt'],re.I)}
    return [copy.deepcopy(row) for row in cast if row['id'] in selected]


def scene_characters(cast, request):
    """Only server-owned finished portraits may be used for a scene."""
    return [row for row in selected_characters(cast,request) if row.get('reference',{}).get('status')=='complete']
