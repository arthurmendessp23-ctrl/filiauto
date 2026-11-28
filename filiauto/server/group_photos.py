"""Provider URL stays private. Fetch a bounded thumbnail only for a matching group."""
from io import BytesIO
from functools import lru_cache
from urllib.parse import urlsplit
import re
import time
from .art import product_image
from .shopee import fetch_cdn_image


def photo_url(url):
    if not isinstance(url,str) or len(url)>1400 or re.search(r'[\s\x00-\x1f\x7f\\]',url):
        raise ValueError('Foto de grupo indisponível.')
    parsed=urlsplit(url)
    if parsed.scheme!='https' or not re.fullmatch(r'(?:[a-z0-9-]+\.)*whatsapp\.net',parsed.netloc) or not parsed.path.startswith('/'):
        raise ValueError('Foto de grupo indisponível.')
    return parsed


@lru_cache(maxsize=96)
def thumbnail(tenant, url, hour):
    try:
        image=product_image(fetch_cdn_image(url,photo_url,maximum=800_000,timeout=4))
        image.thumbnail((128,128))
        result=BytesIO()
        image.save(result,'PNG')
        return result.getvalue()
    except ValueError:
        return None


def group_thumbnail(tenant,url):
    return thumbnail(tenant,url,int(time.monotonic()//1800))
