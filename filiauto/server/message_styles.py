"""Native message styles shared by the live preview and offer preparation."""
import hashlib
import re
from typing import Literal

from .operations import PRICE_NOTICE, promotional_price

Style = Literal['natural', 'direct', 'interest', 'minimal', 'spontaneous']
RECOMMENDED = 'interest'
STYLES = {
    'natural': ('Natural e chamativo', 'Descontraído, sem exageros.'),
    'direct': ('Promoção direta', 'Produto e preço em destaque.'),
    'interest': ('Desperta interesse', 'Uma chamada que convida a conhecer o produto.'),
    'minimal': ('Minimalista', 'Só as informações essenciais.'),
    'spontaneous': ('Espontâneo', 'Tom de indicação pessoal.'),
}
SAMPLE = {'name': 'Fone de ouvido Bluetooth sem fio', 'price_cents': 7990,
          'url': 'https://exemplo.invalid/fone-bluetooth'}


def clean_title(value):
    # Only collapse identical adjacent words. Numbers, variants and model codes stay intact.
    title = ' '.join(value.split())
    return re.sub(r'\b([^\W\d_]{3,})(?: +\1\b)+', r'\1', title, flags=re.IGNORECASE)


def render(style, offer, copy=None):
    title = (copy or {}).get('headline') or clean_title(offer['name'])
    detail = (copy or {}).get('detail', '')
    if detail.casefold() in title.casefold():
        detail = ''
    variant = hashlib.sha256(offer['name'].encode()).digest()[0] % 2
    hooks, cta = {
        'natural': (('🔥 Olha só esse achado!', '✨ Vale dar uma olhada!'), 'Confira a oferta'),
        'direct': (('⚡ ACHADO SHOPEE', '🏷️ OFERTA SHOPEE'), 'Aproveite'),
        'interest': (('👀 Já viu essa opção?', '🔎 Procurando uma opção assim?'), 'Veja os detalhes'),
        'minimal': (('', ''), 'Ver oferta'),
        'spontaneous': (('👀 Olha o que encontrei!', '💜 Vou compartilhar esse achado!'), 'Dá uma olhada'),
    }[style]
    hook = hooks[variant]
    if offer['name'] == SAMPLE['name'] and offer.get('url') == SAMPLE['url']:
        hook = {
            'natural': '🎧 Um fone Bluetooth desses é sempre útil!',
            'direct': '⚡ ACHADINHO TECH!',
            'interest': '🎶 Quer ouvir suas playlists sem fios?',
            'minimal': '',
            'spontaneous': '👀 Olha esse fone que encontrei!',
        }[style]
    elif detail and style in {'natural','interest','spontaneous'}:
        prefix = {'natural':'✨ Um detalhe da oferta', 'interest':'👀 O que chama a atenção',
                  'spontaneous':'👀 O que eu reparei'}[style]
        hook = f'{prefix} · {detail}'
        detail = ''
    price = promotional_price(offer)
    if style == 'natural':
        price = '💰 ' + price
    if style == 'spontaneous':
        price = 'E o preço?\n' + price
    name = f'*{title}*'
    if style == 'direct':
        name = '🛍️ ' + name
    if style in {'direct', 'minimal'}:
        detail = ''
    discount = offer.get('discount_percent') if offer.get('source') == 'shopee' else None
    if type(discount) in (int,float) and 0 < discount <= 100:
        price += f'\n{discount:g}% de desconto'
    link = offer.get('url')
    parts = [f'*{hook}*' if hook else '', name, detail, price,
             f'🛒 *{cta}*\n{link}' if link else '', PRICE_NOTICE + '\nPublicidade.']
    return '\n\n'.join(filter(None, parts)), title


def catalogue():
    return [{'id': style, 'name': name, 'description': description, 'example': render(style, SAMPLE)[0]}
            for style, (name, description) in STYLES.items()]
