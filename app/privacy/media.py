"""Label saved attachment URLs with their current protection scope, without reading media."""
import re
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit


def tag_media_urls(value, vault):
    def url(value):
        if not isinstance(value, str):return value
        try:parts=urlsplit(value)
        except ValueError:return value
        if parts.scheme or parts.netloc:return value
        path=unquote(parts.path)
        if not re.fullmatch(r'/api/media/(?:[A-Za-z0-9_-]+|plugins/[a-z0-9-]+)/[A-Za-z0-9_.-]+',path):return value
        relative=path.removeprefix('/api/media/')
        scope=vault.scope_for(vault.root/'outputs'/relative)
        query=[(key,item) for key,item in parse_qsl(parts.query,keep_blank_values=True) if key!='private']
        if scope:query.append(('private',scope))
        return urlunsplit(('', '',parts.path,urlencode(query,quote_via=quote),parts.fragment))
    if isinstance(value,dict):
        return {key:url(item) if key in ('url','meta_url','preview_url') else tag_media_urls(item,vault) for key,item in value.items()}
    if isinstance(value,list):return [tag_media_urls(item,vault) for item in value]
    return value
