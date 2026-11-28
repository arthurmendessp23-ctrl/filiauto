"""Five deterministic advertising families. No generated or recolored product pixels."""
from decimal import Decimal
from io import BytesIO
import math
from PIL import Image,ImageDraw,ImageFilter,ImageOps,ImageColor
from .art import FORMATS,font,wrapped,extended_scene,scene_envelope,remove_edge_background


FAMILIES={'vitrine_moderna':'Vitrine Moderna','oferta_relampago':'Oferta Relâmpago',
    'premium_minimalista':'Premium Minimalista','eletronicos':'Eletrônicos','moda_beleza':'Moda e Beleza'}


def rgb(value):return ImageColor.getrgb(value)
def mix(a,b,weight):return tuple(round(x*(1-weight)+y*weight) for x,y in zip(a,b))
def ink(color):return (19,35,28) if sum(c*w for c,w in zip(color,(.2126,.7152,.0722)))>155 else (255,255,255)
def amount(cents):return f'{Decimal(cents)/100:,.2f}'.replace(',','_').replace('.',',').replace('_','.')


def photographic_light(size,box):
    """An elliptical ambient field containing every corner of the intact photo."""
    x,y,right,bottom=box;cx=(x+right)/2;cy=(y+bottom)/2
    a=((right-x)/2+60)*math.sqrt(2);b=((bottom-y)/2+60)*math.sqrt(2)
    mask=Image.new('L',size);draw=ImageDraw.Draw(mask)
    for step in range(128, -1,-1):
        radius=1+step/128*.7;alpha=round(255*(1-step/128)**2)
        draw.ellipse((cx-a*radius,cy-b*radius,cx+a*radius,cy+b*radius),fill=alpha)
    mask=mask.filter(ImageFilter.GaussianBlur(18));draw=ImageDraw.Draw(mask)
    draw.rectangle((x,y,right-1,bottom-1),fill=255)
    return mask


def slots(family,fmt,wide,position):
    """Non-overlapping safe regions, with proportion-specific art direction."""
    w,h=FORMATS[fmt]
    if fmt=='story':
        title=(70,190,940,76,3);photo=(80,840,920,890);price=(70,470,1010,730)
        if family=='premium_minimalista':photo=(130,490,820,890);price=(70,1450,1010,1710)
        elif family=='moda_beleza':title=(60,170,940,72,2);photo=(70,720,940,900);price=(60,400,1020,650)
        elif family=='eletronicos':title=(70,175,940,72,2);price=(70,420,1010,700)
    elif fmt=='portrait':
        title=(60,155,940,62,2);photo=(70,350,940,640);price=(370,1040,1020,1280)
        if family=='oferta_relampago':price=(60,320,1020,560);photo=(80,610,920,600)
        elif family=='premium_minimalista':photo=(100,340,880,620);price=(60,1000,900,1260)
        elif family=='moda_beleza':photo=(80,390,920,610);price=(60,1050,900,1280)
        elif family=='eletronicos':title=(60,155,940,60,2);price=(60,320,970,550);photo=(90,610,900,620)
    else:
        title=(60,185,370,62,4);photo=(490,270,540,660);price=(60,740,450,990)
        if wide:title=(60,165,940,60,2);photo=(60,340,960,440);price=(360,815,1020,1010)
        if family=='oferta_relampago':title=(60,520,330,58,3);photo=(440,480,590,490);price=(60,180,750,440)
        elif family=='premium_minimalista':title=(660,220,350,54,3);photo=(50,300,570,650);price=(640,680,1020,950)
        elif family=='eletronicos':title=(60,510,310,56,3);photo=(410,480,620,490);price=(60,185,850,440)
        elif family=='moda_beleza' and wide:title=(60,155,940,60,2);photo=(60,340,960,450);price=(60,835,820,1010)
    if position in {'left','right'}:
        side=position=='left'
        title=(60,170,940,60 if fmt!='story' else 76,2)
        px=60 if side else 580
        py=650 if fmt=='square' else 700 if fmt=='portrait' else 500
        price=(px,py,px+440,py+260)
        photo=(550 if side else 50,350 if fmt=='square' else 380,480,h-(350 if fmt=='square' else 380)-150)
    elif position=='top':
        title=(60,155 if fmt!='story' else 190,940,54 if fmt!='story' else 76,2)
        py=310 if fmt!='story' else 450
        price=(60,py,1020,py+230)
        photo=(70,py+300,940,h-(py+300)-140)
    elif position=='bottom':
        title=(60,155 if fmt!='story' else 190,940,60 if fmt!='story' else 76,2)
        py=h-360 if fmt=='story' else h-300
        price=(60,py,1020,py+230)
        photo=(70,340 if fmt!='story' else 480,940,py-(340 if fmt!='story' else 480)-55)
    return title,photo,price


def render(product,photo,fmt,remove_background=False):
    config=product.get('art_config') or {}
    family=config.get('family','vitrine_moderna')
    width,height=FORMATS[fmt];primary=rgb(product['color']);secondary=rgb(product.get('secondary_color') or '#d8ef9a')
    if remove_background:photo=remove_edge_background(photo)
    transparent=photo.getextrema()[3][0]<255
    if transparent and photo.getbbox():photo=photo.crop(photo.getbbox())
    title_region,region,price_box=slots(family,fmt,photo.width/photo.height>1.25,config.get('price_position','auto'))
    conditions=product.get('conditions') or {}
    prior=conditions.get('previous_price_cents') if conditions.get('confirmed') else None
    coupon=conditions.get('coupon_code') if conditions.get('confirmed') else ''
    if prior or coupon:
        px,py,pr,pb=price_box
        if coupon:pb=min(pb,height-(210 if fmt=='story' else 140))
        py=min(py,pb-260)
        price_box=(px,py,pr,pb)
        rx,ry,rw,rh=region
        if rx<pr and rx+rw>px and ry<py<ry+rh:rh=max(100,py-40-ry)
        elif rx<pr and rx+rw>px and py<=ry<pb:
            ry=pb+50;rh=max(100,height-180-ry)
        region=(rx,ry,rw,rh)
    rx,ry,rw,rh=region
    scale=config.get('product_scale',1)
    fitted=ImageOps.contain(photo,(max(1,int(rw*scale)),max(1,int(rh*scale))),Image.Resampling.LANCZOS)
    x=rx+round((rw-fitted.width)*config.get('product_x',.5));y=ry+round((rh-fitted.height)*config.get('product_y',.5))
    dark=family=='eletronicos' or config.get('background')=='contrast'
    if config.get('background')=='soft':dark=False
    if dark:top=mix(primary,(5,13,28),.82);bottom=mix(primary,(16,35,51),.6)
    elif family=='premium_minimalista':top=(250,248,240);bottom=mix(secondary,(239,237,226),.8)
    elif family=='moda_beleza':top=mix(secondary,(255,244,236),.88);bottom=mix(primary,(248,230,230),.91)
    elif family=='oferta_relampago':top=mix(secondary,(255,247,225),.78);bottom=mix(primary,(252,236,204),.85)
    else:top=mix(secondary,(249,253,249),.9);bottom=mix(primary,(224,239,226),.87)
    bg=ImageOps.colorize(Image.linear_gradient('L').resize((width,height)),top,bottom).convert('RGBA')
    glow=Image.new('RGBA',bg.size);gd=ImageDraw.Draw(glow)
    gd.ellipse((rx-140,ry-100,rx+rw+140,ry+rh+130),fill=(*secondary,90 if dark else 105))
    bg.alpha_composite(glow.filter(ImageFilter.GaussianBlur(100)))
    shapes=Image.new('RGBA',bg.size);sd=ImageDraw.Draw(shapes)
    if family=='oferta_relampago':
        sd.polygon([(width*.6,0),(width,0),(width,height*.6),(width*.22,height)],fill=(*primary,28 if not dark else 60))
        for i in range(5):sd.line((800+i*35,80,650+i*35,220),fill=(*primary,95),width=9)
    elif family=='premium_minimalista':
        sd.line((60,130,width-60,130),fill=(*primary,75),width=1)
        sd.rounded_rectangle((rx-10,ry-15,rx+rw+10,ry+rh+30),radius=min(rw//2,240),outline=(*primary,30),width=2)
    elif family=='eletronicos':
        for radius in (260,370,480):sd.ellipse((rx+rw//2-radius,ry+rh//2-radius,rx+rw//2+radius,ry+rh//2+radius),outline=(*secondary,70),width=2)
        for i in range(9):sd.line((0,height-260+i*32,width,height-400+i*32),fill=(*secondary,18),width=1)
    elif family=='moda_beleza':
        sd.ellipse((width*.35,height*.25,width*1.15,height*.9),fill=(*secondary,95))
        sd.arc((-340,height*.55,500,height*1.08),240,60,fill=(*primary,85),width=6)
        for row in range(7):
            for col in range(10):sd.ellipse((60+col*15,150+row*15,63+col*15,153+row*15),fill=(*primary,40))
    bg.alpha_composite(shapes)
    # Harmonize only the environment. The complete fitted photograph is restored
    # on top, so no edge feathering, tint, blur or generative alteration touches it.
    if not transparent:
        scene=extended_scene(fitted,bg.size,(x,y))
        # Ambient light, not a rectangular bevel or a geometric cut around the
        # source. The inner ellipse contains the complete photograph at alpha 255.
        bg=Image.composite(scene,bg,photographic_light(bg.size,(x,y,x+fitted.width,y+fitted.height)))
        top=bg.getpixel((70,100))[:3];bottom=bg.getpixel((70,height-60))[:3]
    else:
        shadow=Image.new('RGBA',bg.size)
        ImageDraw.Draw(shadow).ellipse((x+fitted.width*.1,y+fitted.height-16,x+fitted.width*.92,y+fitted.height+32),fill=(5,15,20,70 if not dark else 100))
        bg.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(24)))
    bg.alpha_composite(fitted,(x,y))
    draw=ImageDraw.Draw(bg);text_ink=ink(top)
    logo=product.get('_logo');bx=60
    if logo is not None:
        logo=ImageOps.contain(logo,(145,65),Image.Resampling.LANCZOS)
        draw.rounded_rectangle((50,44,70+logo.width,120),radius=12,fill=(255,255,255,245))
        bg.alpha_composite(logo,(60,50));bx+=logo.width+25
    brand=product['brand'];bs=26
    while bs>16 and draw.textlength(brand,font=font(bs,True))>width-bx-60:bs-=1
    draw.text((bx,70),brand,font=font(bs,True),fill=text_ink)
    tx,ty,tw,ts,lines=title_region
    title=product.get('headline') or ' '.join(product['name'].split()[:7])
    while ts>30 and any(draw.textlength(word,font=font(ts,True))>tw for word in title.split()):ts-=2
    for i,line in enumerate(wrapped(draw,title,font(ts,True),tw,lines)):
        while len(line)>1 and draw.textlength(line,font=font(ts,True))>tw:line=line[:-2]+'…'
        draw.text((tx,ty+i*(ts+8)),line,font=font(ts,True),fill=text_ink)
    px,py,pr,pb=price_box
    if family=='premium_minimalista':
        price_ink=text_ink;draw.line((px,py+4,pr,py+4),fill=primary,width=2);padding=0
    else:
        fill=secondary if family=='eletronicos' else primary
        price_ink=ink(fill);padding=28
        if family=='oferta_relampago':
            draw.polygon(((px+22,py),(pr,py),(pr-22,pb),(px,pb)),fill=fill)
        else:draw.rounded_rectangle(price_box,radius=32 if family!='moda_beleza' else 10,fill=fill)
    draw.text((px+padding,py+20),'PREÇO DO PRODUTO',font=font(17,True),fill=price_ink)
    value=amount(product['price_cents']);fs=min(138,int((pb-py)*.5))
    while fs>38 and draw.textlength(value,font=font(fs,True))>pr-px-padding*2-66:fs-=2
    draw.text((px+padding,py+65),'R$',font=font(29,True),fill=price_ink)
    draw.text((px+padding+63,py+55),value,font=font(fs,True),fill=price_ink)
    if conditions.get('confirmed'):
        previous=conditions.get('previous_price_cents')
        if previous and previous>product['price_cents']:
            text='De R$ '+amount(previous);face=font(22);ly=pb-42
            draw.text((px+padding,ly),text,font=face,fill=price_ink)
            draw.line((px+padding,ly+14,px+padding+draw.textlength(text,font=face),ly+14),fill=price_ink,width=2)
    footer='Demonstração · preço ilustrativo' if product.get('demo') else 'Confira as condições no anúncio.'
    fy=height-55 if fmt!='story' else height-130
    if conditions.get('confirmed') and conditions.get('coupon_code'):
        coupon='Cupom informado: '+conditions['coupon_code']
        draw.text((60,fy-36),coupon,font=font(22,True),fill=ink(bottom))
    draw.text((60,fy),footer,font=font(20),fill=ink(bottom))
    output=BytesIO();bg.convert('RGB').save(output,'PNG',optimize=True)
    return output.getvalue()
