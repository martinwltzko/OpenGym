"""Versioned RSA-OAEP/AES-GCM envelopes interoperable with the browser's Web Crypto API."""
import base64
import json
import os
import re
import struct

from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import padding,rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag

MAGIC=b'OGVAULT1\n'


def scope_id(scope):
    if not isinstance(scope,str) or not re.fullmatch(r'(?:chat|roleplay|space):[0-9a-f]{32}',scope):raise ValueError('Ungültiger privater Bereich.')
    return scope


def b64(data):return base64.b64encode(data).decode('ascii')


def unb64(value,maximum=20000):
    if not isinstance(value,str) or len(value)>maximum:raise ValueError('Ungültiger Schlüssel.')
    return base64.b64decode(value,validate=True)


def public_key(value):
    key=serialization.load_der_public_key(unb64(value))
    if not isinstance(key,rsa.RSAPublicKey) or not 2048<=key.key_size<=4096:raise ValueError('Ungültiger öffentlicher Schlüssel.')
    return key


def private_key(value,public):
    key=serialization.load_der_private_key(unb64(value),password=None)
    if not isinstance(key,rsa.RSAPrivateKey) or key.public_key().public_numbers()!=public_key(public).public_numbers():
        raise ValueError('Der Schlüssel passt nicht zu diesem Gespräch.')
    return key


def header(raw):
    if not raw.startswith(MAGIC) or len(raw)<len(MAGIC)+4:raise ValueError('Verschlüsseltes Medium nicht verfügbar.')
    length=struct.unpack('>I',raw[len(MAGIC):len(MAGIC)+4])[0]
    if not 20<=length<=16384 or len(raw)<len(MAGIC)+4+length+16:raise ValueError('Ungültige verschlüsselte Datei.')
    encoded=raw[len(MAGIC)+4:len(MAGIC)+4+length];record=json.loads(encoded)
    scope_id(record['scope'])
    if record.get('version')!=1 or len(unb64(record['nonce']))!=12:raise ValueError('Unbekanntes Verschlüsselungsformat.')
    return record,encoded,raw[len(MAGIC)+4+length:]


def seal(raw,scope,public,mime='application/octet-stream'):
    scope_id(scope);data_key=os.urandom(32);nonce=os.urandom(12)
    wrapped=public_key(public).encrypt(data_key,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=scope.encode()))
    record={'version':1,'scope':scope,'mime':mime,'nonce':b64(nonce),'wrapped':b64(wrapped)}
    encoded=json.dumps(record,separators=(',',':'),sort_keys=True).encode('utf-8')
    return MAGIC+struct.pack('>I',len(encoded))+encoded+AESGCM(data_key).encrypt(nonce,raw,encoded)


def open_envelope(raw,scope,key):
    record,encoded,ciphertext=header(raw)
    if record['scope']!=scope:raise ValueError('Medium gehört zu einem anderen Gespräch.')
    data_key=key.decrypt(unb64(record['wrapped']),padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=scope.encode()))
    try:return AESGCM(data_key).decrypt(unb64(record['nonce']),ciphertext,encoded)
    except InvalidTag as exc:raise ValueError('Die verschlüsselte Datei ist beschädigt oder wurde verändert.') from exc
