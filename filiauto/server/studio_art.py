"""Deterministic Studio layouts shared by live preview and queued PNG export."""
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageOps

from .art import FORMATS, font, remove_edge_background


HEADINGS = {'impacto': 'Oferta imperdível', 'premium': '', 'relampago': 'Promo relâmpago', 'moderno': ''}
QR_MAX_BYTES = 420


def affiliate_url(url):
    if not url:
        return url
    try:
        parts = urlsplit(url)
        valid = parts.scheme == 'https' and parts.hostname and parts.username is None and parts.password is None
    except ValueError:
        valid = False
    if not valid or any(c.isspace() or ord(c) < 32 for c in url) or '\\' in url:
        raise ValueError('Informe um link HTTPS válido, sem espaços ou credenciais.')
    return url


def money(cents):
    return 'R$ '+format(Decimal(cents)/100, ',.2f').translate(str.maketrans(',.', '.,'))


@lru_cache(maxsize=250)
def face(size, bold=True, style='padrao'):
    if style in {'serif','condensada'}:
        filename='DejaVuSerif.ttf' if style=='serif' else 'DejaVuSansMono-Bold.ttf'
        linux=Path('/usr/share/fonts/truetype/dejavu')/filename
        windows=Path('C:/Windows/Fonts')/('times.ttf' if style=='serif' else 'courbd.ttf')
        for candidate in (linux,windows):
            if candidate.exists():
                return ImageFont.truetype(str(candidate),size,layout_engine=ImageFont.Layout.BASIC)
    # Chromium's system libraries in the worker can enable RAQM that is absent
    # in the API image. Use the same explicit layout engine on both services.
    return ImageFont.truetype(font(size,bold).path,size,layout_engine=ImageFont.Layout.BASIC)


def fitted(draw, text, width, size, minimum=24, lines=1, style='padrao', bold=True):
    """Fit long or unbroken names without entering neighboring regions."""
    words = text.split()
    for current in range(size, minimum-1, -2):
        text_font = face(current, bold, style)
        rows = ['']
        for word in words:
            joined = (rows[-1]+' '+word).strip()
            if draw.textlength(joined, font=text_font) <= width:
                rows[-1] = joined
            else:
                if not rows[-1]:
                    rows[-1] = word
                    break
                rows.append(word)
            if len(rows) > lines:
                break
        if len(rows) <= lines and ' '.join(rows) == ' '.join(words) and all(
                draw.textlength(row, font=text_font) <= width for row in rows):
            return rows, text_font
    text_font = face(minimum,bold,style)
    rows = []
    remaining = ' '.join(words)
    for _ in range(lines):
        if not remaining:
            break
        end = len(remaining)
        while end and draw.textlength(remaining[:end],font=text_font) > width:
            end -= 1
        if end < len(remaining) and ' ' in remaining[:end]:
            end = remaining[:end].rfind(' ')
        rows.append(remaining[:end])
        remaining = remaining[end:].lstrip()
    if remaining:
        while rows[-1] and draw.textlength(rows[-1]+'…',font=text_font) > width:
            rows[-1] = rows[-1][:-1]
        rows[-1] += '…'
    return rows,text_font


def label(draw,text,x,y,width,size,color,*,minimum=24,lines=1,style='padrao',align='center',bold=True):
    rows,text_font = fitted(draw,text,width,size,minimum,lines,style,bold)
    step = round(text_font.size*1.18)
    for index,row in enumerate(rows):
        draw.text((x,y+index*step),row,font=text_font,fill=color,anchor='mt' if align=='center' else 'lt')
    return len(rows)*step


def rgb(value):
    return ImageColor.getrgb(value)


def readable(color):
    r,g,b=rgb(color)
    return '#100916' if (r*299+g*587+b*114)/1000 > 148 else '#FFFFFF'


def qr_image(url,maximum):
    import qrcode
    from qrcode.constants import ERROR_CORRECT_M
    code=qrcode.QRCode(error_correction=ERROR_CORRECT_M,border=4,box_size=1)
    code.add_data(url)
    code.make(fit=True)
    image=code.make_image(fill_color='black',back_color='white').convert('RGBA')
    size=image.width*max(1,maximum//image.width)
    return image.resize((size,size),Image.Resampling.NEAREST)


def url_warning(url,mode):
    if not url:
        return ''
    if mode=='qr' and len(url.encode())>QR_MAX_BYTES:
        return 'O link é longo para um QR Code legível. Use o CTA e divulgue o endereço separadamente.'
    if mode=='visible' and face(23,False).getlength(url)>928:
        return 'O endereço não cabe na arte. Use QR Code ou copie o link para divulgar separadamente.'
    return ''


def scenery(height,colors,model,decoration,glow):
    size=(1080,height)
    bottom=Image.blend(Image.new('RGB',(1,1),colors['background']),Image.new('RGB',(1,1),colors['primary']),
                       .32 if model in {'impacto','relampago'} else .18).getpixel((0,0))
    scene=ImageOps.colorize(Image.linear_gradient('L').resize(size),colors['background'],bottom).convert('RGBA')
    effects=Image.new('RGBA',size)
    draw=ImageDraw.Draw(effects)
    if glow:
        draw.ellipse((150,height*.24,960,height*.76),fill=(*rgb(colors['secondary']),108))
        draw.ellipse((-360,-460,580,690),fill=(*rgb(colors['primary']),105))
        scene.alpha_composite(effects.filter(ImageFilter.GaussianBlur(114)))
    if decoration:
        effects=Image.new('RGBA',size)
        draw=ImageDraw.Draw(effects)
        if model in {'impacto','relampago'}:
            arcs=[((-360,-310,1030,height*.82),191,302),((65,height*.32,1490,height*1.18),35,160)]
            for box,start,end in arcs:
                draw.arc(box,start,end,fill=(*rgb(colors['secondary']),197),width=26)
            scene.alpha_composite(effects.filter(ImageFilter.GaussianBlur(24)))
            for box,start,end in arcs:
                draw.arc(box,start,end,fill=(*rgb(colors['border']),163),width=3)
            if model=='relampago':
                y=round(height*.36)
                draw.polygon([(989,y),(1025,y),(1006,y+44),(1037,y+44),(978,y+99),(992,y+60),(969,y+60)],fill=colors['accent'])
                for x in (62,90,118):
                    draw.line((x,height*.38,x+52,height*.36),fill=colors['accent'],width=4)
        elif model=='premium':
            draw.rounded_rectangle((30,32,1050,height-32),radius=29,outline=(*rgb(colors['border']),122),width=2)
            draw.ellipse((85,height*.31,995,height*.71),outline=(*rgb(colors['border']),90),width=2)
        else:
            draw.rounded_rectangle((47,height*.30,1033,height*.72),radius=99,outline=(*rgb(colors['border']),93),width=2)
            for i in range(3):
                draw.line((72+i*20,114,82+i*20,114),fill=colors['accent'],width=6)
        scene.alpha_composite(effects)
    return scene


def compose(product,photo,fmt,remove_background=False):
    _,height=FORMATS[fmt]
    config=product['art_config']
    style=config['studio']
    colors,model=style['colors'],style['model']
    canvas=scenery(height,colors,model,style['decoration'],style['glow'])
    draw=ImageDraw.Draw(canvas)
    title_style=style['font']
    title_size=76 if fmt=='story' else 65
    brand=product.get('brand','')
    if logo:=product.get('_logo'):
        logo=ImageOps.contain(logo,(135,62),Image.Resampling.LANCZOS)
        canvas.alpha_composite(logo,(540-logo.width//2,39))
    elif brand and style['show_brand']:
        label(draw,brand,540,54,650 if style['badge'] else 850,30,colors['title'],style=title_style)
    if style['badge']:
        draw.rounded_rectangle((864,37,1015,88),radius=23,outline=colors['border'],width=3,fill=colors['background'])
        label(draw,'OFERTA',939,49,128,21,colors['title'],minimum=16)
    hero=product.get('headline') or HEADINGS[model]
    if hero:
        label(draw,hero.upper() if model in {'impacto','relampago'} else hero,540,116,818,65 if fmt=='story' else 48,
              colors['accent'],style=title_style)
    name_y=(204 if fmt=='story' else 180) if hero else 126
    name_height=label(draw,product.get('name') or 'Nome do produto',540,name_y,930,title_size,colors['title'],
                      minimum=30,lines=2,style=title_style)
    caption=product.get('description','')
    caption_y=name_y+name_height+9
    if caption:
        caption_y+=label(draw,caption,540,caption_y,918,32 if fmt=='story' else 25,colors['title'],
                         minimum=22,lines=2 if fmt=='story' else 1,bold=False)

    url=product.get('url','')
    mode=style['link_mode']
    warning=url_warning(url,mode)
    qr=qr_image(url,254) if url and mode=='qr' and not warning else None
    footer_top=height-(160 if fmt=='story' else 137)
    price_top=footer_top-(260 if qr else 240 if fmt=='story' else 206)
    photo_top=min(caption_y+15,price_top-112)
    photo_height=price_top-photo_top-26
    if style['decoration'] and model in {'impacto','relampago'}:
        ring=Image.new('RGBA',canvas.size)
        ring_draw=ImageDraw.Draw(ring)
        center=photo_top+photo_height*.64
        box=(88,center-photo_height*.32,992,center+photo_height*.25)
        for thickness in (10,3):
            ring_draw.arc(box,16,168,fill=(*rgb(colors['border']),150),width=thickness)
            canvas.alpha_composite(ring.filter(ImageFilter.GaussianBlur(12)) if thickness==10 else ring)
            ring_draw.arc(box,16,168,fill=(0,0,0,0),width=thickness)
    if photo is not None:
        if remove_background:photo=remove_edge_background(photo)
        if alpha_box:=photo.getchannel('A').getbbox():
            photo=photo.crop(alpha_box)
        scale=config['product_scale']
        sized=ImageOps.contain(photo,(int(944*scale),int(photo_height*scale)),Image.Resampling.LANCZOS)
        offset=68+round((944-sized.width)*config['product_x'])
        top=photo_top+round((photo_height-sized.height)*config['product_y'])
        if style['shadow']:
            cast=Image.new('RGBA',canvas.size)
            ImageDraw.Draw(cast).ellipse((offset+size_fraction(sized.width,.12),top+sized.height-28,
                offset+size_fraction(sized.width,.91),top+sized.height+28),fill=(0,0,0,160))
            canvas.alpha_composite(cast.filter(ImageFilter.GaussianBlur(26)))
        if sized.getextrema()[3][0]==255:
            draw.rounded_rectangle((offset-12,top-12,offset+sized.width+12,top+sized.height+12),
                radius=15,fill=colors['background'],outline=colors['border'],width=2)
        canvas.alpha_composite(sized,(offset,top))
    else:
        label(draw,'Adicione a foto do produto',540,photo_top+photo_height//2,924,26,colors['title'],bold=False)

    price_width=650 if qr else 956
    price_x=540 if not qr else 63+price_width//2
    if style['price_style']=='cartao':
        draw.rounded_rectangle((62,price_top,62+price_width,footer_top-15),radius=30,
            fill=colors['background'],outline=colors['border'],width=3)
    price=product.get('price_cents') or 0
    conditions=product.get('conditions',{})
    prior=conditions.get('previous_price_cents') if conditions.get('confirmed') and style['show_previous'] else None
    price_y=price_top+44
    if prior and prior>price>0:
        previous='De '+money(prior)
        draw.text((price_x,price_y-23),previous,anchor='mt',font=face(32,False),fill=colors['title'])
        half=draw.textlength(previous,font=face(32,False))/2
        draw.line((price_x-half,price_y-7,price_x+half,price_y-7),fill=colors['accent'],width=4)
        discount=(Decimal(100)*(prior-price)/prior).quantize(Decimal('.1'),ROUND_HALF_UP)
        if discount:
            rate=format(discount.normalize(),'f').replace('.',',')
            label(draw,f'{rate}% de desconto',price_x,footer_top-50,price_width-28,25,colors['accent'])
        price_y+=17
    elif style['price_from']:
        label(draw,'A partir de',price_x,price_y-23,price_width-28,28,colors['title'])
        price_y+=11
    label(draw,money(price) if price else 'Preço atual',price_x,price_y,price_width-35,
          117 if fmt=='story' else 90,colors['price'],minimum=39,style=title_style)
    if qr:
        canvas.alpha_composite(qr,(1009-qr.width,footer_top-18-qr.height))
    visible=mode=='visible' and url and not warning
    cta_bottom=height-(69 if visible else 48)
    draw.rounded_rectangle((64,footer_top,1016,cta_bottom),radius=35,fill=colors['button'])
    cta_font=40 if fmt=='story' else 35
    label(draw,style['cta'],540,footer_top+(cta_bottom-footer_top-cta_font)//2,900,cta_font,readable(colors['button']),minimum=24)
    if visible:
        draw.text((540,height-51),url,anchor='mt',font=face(23,False),fill=colors['title'])
    output=BytesIO()
    canvas.convert('RGB').save(output,format='PNG',compress_level=4)
    return output.getvalue()


def size_fraction(value,fraction):
    return round(value*fraction)


def render(product,photo,fmt,remove_background=False):
    return compose(product,photo,fmt,remove_background)
