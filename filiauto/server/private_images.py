"""Disposable tenant-keyed image previews: max 16 MiB / 32 entries, no media files."""
import threading,time
from io import BytesIO
from collections import OrderedDict
from . import shopee,art
_cache=OrderedDict();_lock=threading.Lock();_slots=threading.BoundedSemaphore(2)
def preview(tid,url):
    key=(tid,url)
    with _lock:
        old=_cache.get(key)
        if old and old[0]>time.monotonic():return old[1]
    if not _slots.acquire(timeout=12):raise ValueError('Aguarde um instante para carregar a foto.')
    try:
        with _lock:
            old=_cache.get(key)
            if old and old[0]>time.monotonic():return old[1]
        image=art.product_image(shopee.fetch_image(url));image.thumbnail((640,640))
        output=BytesIO();image.save(output,'PNG');data=output.getvalue()
    finally:_slots.release()
    with _lock:
        _cache[key]=(time.monotonic()+600,data);_cache.move_to_end(key)
        while len(_cache)>32 or sum(len(v[1]) for v in _cache.values())>16*1024*1024:_cache.popitem(last=False)
    return data
