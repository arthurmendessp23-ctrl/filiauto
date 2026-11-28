"""A bounded record of prices actually returned by the Shopee detail endpoint."""
from datetime import timedelta

from google.cloud import firestore

from .offer_selection import board_listing, observation
from .repository import key


def record(collection, item, at, tx):
    sample = observation(item,at)
    if not sample:return
    ref = collection.document(key(sample['listing']))
    old = ref.get(transaction=tx).to_dict() or {}
    samples = old.get('samples',[])
    matching = [row for row in samples if row['variant']==sample['variant'] and row['scope']==sample['scope']]
    previous = matching[-1] if matching else None
    if (previous and previous['signature']==sample['signature'] and previous['price']==sample['price']
            and previous['advertised_discount']==sample['advertised_discount']
            and sample['at']-previous['at']<timedelta(hours=6)):
        return
    samples = sorted([*samples,sample],key=lambda row:row['at'])[-48:]
    tx.set(ref,{'samples':samples,'latest':samples[-1]})


def histories(db, collection, rows, instant):
    listings = {identifier:item.get('product_key') or board_listing(item) for identifier,item in rows}
    refs = {listing:collection.document(key(listing)) for listing in set(listings.values()) if listing}
    cache = {snap.id:snap.to_dict()['samples'] for snap in db.get_all(list(refs.values())) if snap.exists} if refs else {}
    peers = {}
    for _,item in rows:
        eq = item.get('equivalence_key')
        if eq and eq not in peers:
            rows_for_gtin = collection.where(filter=firestore.FieldFilter('latest.equivalence','==',eq)).limit(12).stream()
            peers[eq] = [row.get('latest') for row in rows_for_gtin if instant-row.get('latest')['at']<=timedelta(hours=24)]
    return {identifier:[*(cache.get(refs[listing].id,[]) if listing else ()),*peers.get(item.get('equivalence_key'),())]
            for identifier,item in rows for listing in (listings[identifier],)}
