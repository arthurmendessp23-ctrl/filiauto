"""Same-listing product photos and the local gateway's PNG contract."""
from io import BytesIO
import re

from PIL import Image

from . import art, shopee


MAX_BYTES = 5_000_000
MEDIA_WAIT = 'Imagem indisponível — publicação adiada'
MEDIA_STORAGE_WAIT = 'Limite de armazenamento atingido — publicação adiada'
class PhotoUnavailable(ValueError):
    def __init__(self, code='photo_missing'):
        super().__init__(MEDIA_STORAGE_WAIT if code=='photo_storage_full' else MEDIA_WAIT)
        self.code = code


def required(job):
    return job.get('workflow') == 'automated' and (job.get('photoRequired') is True or job.get('simulated') is False)


def automatic_message(offer, message):
    """Keep the configured template and complete missing commercial fields."""
    from .operations import PRICE_NOTICE, promotional_price
    parts=[message]
    name=offer.get('messageProductName') or offer['name']
    if name.casefold() not in message.casefold():parts.append(name)
    for line in promotional_price(offer).splitlines():
        amount=re.search(r'R\$ [\d.,]+',line).group()
        if amount not in message:parts.append(line)
    link=offer.get('url')
    if link and link not in message:parts.append(link)
    if PRICE_NOTICE.lstrip('⚠️ ') not in message:parts.append(PRICE_NOTICE)
    return '\n\n'.join(parts)


def verified_png(raw):
    if not 0 < len(raw) <= MAX_BYTES:
        raise PhotoUnavailable('photo_incompatible')
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.format != 'PNG' or image.width * image.height > 16_000_000 or image.n_frames != 1:
                raise PhotoUnavailable('photo_incompatible')
            image.load()
    except PhotoUnavailable:
        raise
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
        raise PhotoUnavailable('photo_invalid') from None
    return raw


def stored_photo(op, uid, tid, asset):
    from .repository import AccessDenied
    if not asset:raise PhotoUnavailable()
    try:
        with op.file(uid,tid,asset).open('rb') as handle:
            return verified_png(handle.read(MAX_BYTES+1))
    except PhotoUnavailable:
        raise
    except (AccessDenied, OSError, ValueError):
        raise PhotoUnavailable() from None


def normalize(raw):
    try:photo=art.product_image(raw)
    except (ValueError,OSError,SyntaxError):
        raise PhotoUnavailable('photo_invalid') from None
    for size in (1500,1100,850):
        photo.thumbnail((size,size),Image.Resampling.LANCZOS)
        stream=BytesIO()
        photo.save(stream,'PNG')
        if stream.tell()<=MAX_BYTES:return verified_png(stream.getvalue())
    raise PhotoUnavailable('photo_incompatible')


def download(urls, notify=lambda *_:None):
    """Try at most three distinct URLs from this listing and one transient retry."""
    error = PhotoUnavailable()
    retried = False
    for url in tuple(dict.fromkeys(url for url in urls if isinstance(url,str) and url))[:3]:
        notify('found',None)
        try:shopee.image_url(url)
        except ValueError:
            error=PhotoUnavailable('photo_url_invalid')
            notify('failure',error.code)
            continue
        notify('url_valid',None)
        while True:
            notify('download',None)
            try:
                raw=normalize(shopee.fetch_image(url,redirects=1,timeout=5))
                notify('ready',None)
                return raw
            except shopee.ImageDownloadError as failure:
                error=PhotoUnavailable(failure.code)
            except PhotoUnavailable as failure:
                error=failure
            except ValueError:
                error=PhotoUnavailable('photo_invalid')
            notify('failure',error.code)
            if error.code=='photo_rate':raise error
            if error.code!='photo_temporary' or retried:break
            retried=True
    raise error


def urls_from(node):
    urls=[node.get('imageUrl')]
    extras=node.get('imageUrls')
    if isinstance(extras,list):
        urls.extend(extras[:5])
    return list(dict.fromkeys(url for url in urls if isinstance(url,str) and url))[:3]
