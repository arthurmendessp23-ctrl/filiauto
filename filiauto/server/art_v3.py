"""Proportion-specific Vitrine Moderna, preserving the complete source product."""
from io import BytesIO
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageColor
from .art import FORMATS, font, wrapped, extended_scene, scene_envelope, remove_edge_background


def render(product, photo, format_name, remove_background=False):
    width, height = FORMATS[format_name]
    primary = ImageColor.getrgb(product["color"])
    secondary = ImageColor.getrgb(product.get("secondary_color") or "#d8ef9a")
    if remove_background:
        photo = remove_edge_background(photo)
    transparent = photo.getextrema()[3][0] < 255
    if transparent and photo.getbbox():
        photo = photo.crop(photo.getbbox())
    if format_name == "square":
        region = (500, 225, 530, 675)
        title_xy, title_width, title_size, title_lines = (60, 170), 420, 66, 4
        price_box = (56, 730, 476, 977)
        if photo.width / photo.height > 1.25:
            region = (60, 315, 960, 470)
            title_xy, title_width, title_size, title_lines = (60, 158), 940, 66, 2
            price_box = (402, 810, 1020, 1010)
    elif format_name == "portrait":
        region = (90, 355, 900, 640)
        title_xy, title_width, title_size, title_lines = (60, 158), 940, 68, 2
        price_box = (402, 1040, 1020, 1280)
    else:
        region = (80, 820, 920, 870)
        title_xy, title_width, title_size, title_lines = (72, 210), 930, 82, 3
        price_box = (72, 550, 1008, 780)
    rx, ry, rw, rh = region
    fitted = ImageOps.contain(photo, (rw, rh), Image.Resampling.LANCZOS)
    x, y = rx + (rw-fitted.width)//2, ry + (rh-fitted.height)//2
    gradient = Image.linear_gradient("L").resize((width, height))
    light = tuple(round(240 + c/255*15) for c in secondary)
    header_tone = light
    bg = ImageOps.colorize(gradient, light, (224, 236, 228)).convert("RGBA")
    halo = Image.new("RGBA", (width, height))
    ImageDraw.Draw(halo).ellipse((rx-100,ry-160,rx+rw+130,ry+rh+60),fill=(255,255,255,215))
    bg.alpha_composite(halo.filter(ImageFilter.GaussianBlur(110)))
    if not transparent:
        corners = [photo.getpixel(v)[:3] for v in ((0,0),(photo.width-1,0),(0,photo.height-1),(photo.width-1,photo.height-1))]
        if all(min(c)>230 for c in corners):
            bg = Image.new("RGBA", (width,height), (255,255,255,255))
            header_tone = (255,255,255)
        else:
            header_tone = tuple(round(sum(c[i] for c in corners)/4) for i in range(3))
            bg = extended_scene(fitted, (width,height), (x,y))
            mask = scene_envelope(bg.size,(x,y,x+fitted.width,y+fitted.height),130)
            bg = Image.composite(bg,Image.new('RGBA',bg.size,(*header_tone,255)),mask)
    else:
        shadow = Image.new("RGBA", bg.size)
        ImageDraw.Draw(shadow).ellipse((x+fitted.width*.08,y+fitted.height-20,x+fitted.width*.92,y+fitted.height+35),fill=(14,48,29,55))
        bg.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(24)))
    bg.alpha_composite(fitted,(x,y))
    draw = ImageDraw.Draw(bg)
    ink = (18,53,37) if sum(c*w for c,w in zip(header_tone,(.2126,.7152,.0722)))>150 else (255,255,255)
    logo = product.get("_logo")
    bx = 60 if format_name != "story" else 72
    if logo is not None:
        logo = ImageOps.contain(logo,(150,70),Image.Resampling.LANCZOS)
        draw.rounded_rectangle((bx-10,45,bx+logo.width+10,65+logo.height),radius=12,fill=(255,255,255,245))
        bg.alpha_composite(logo,(bx,55))
        bx += logo.width + 20
    brand_size=25
    while draw.textlength(product["brand"],font=font(brand_size,True))>width-bx-60 and brand_size>15:
        brand_size-=1
    draw.text((bx,73),product["brand"],font=font(brand_size,True),fill=ink)
    draw.line((60,135,140,135),fill=secondary,width=5)
    title=product.get("headline") or " ".join(product["name"].split()[:7])
    tx,ty=title_xy
    while title_size>32 and any(draw.textlength(word,font=font(title_size,True))>title_width for word in title.split()):
        title_size-=2
    face=font(title_size,True)
    for i,line in enumerate(wrapped(draw,title,face,title_width,title_lines)):
        while draw.textlength(line,font=face)>title_width and len(line)>1:
            line=line[:-2]+"…"
        draw.text((tx,ty+i*(title_size+8)),line,font=face,fill=ink)
    px,py,pr,pb=price_box
    draw.rounded_rectangle(price_box,radius=36,fill=primary)
    lum=sum(c*w for c,w in zip(primary,(.2126,.7152,.0722)))
    price_ink=(14,42,28) if lum>150 else (255,255,255)
    draw.text((px+30,py+24),"PREÇO DO PRODUTO",font=font(17,True),fill=price_ink)
    amount=f"{product['price_cents']/100:,.2f}".replace(",","_").replace(".",",").replace("_",".")
    draw.text((px+28,py+64),"R$",font=font(30,True),fill=price_ink)
    fs=112 if format_name!="story" else 128
    while draw.textlength(amount,font=font(fs,True))>pr-px-110:
        fs-=2
    draw.text((px+85,py+65),amount,font=font(fs,True),fill=price_ink)
    if format_name=="portrait":
        draw.text((60,1080),"SUA PRÓXIMA",font=font(19,True),fill=ink)
        draw.text((60,1110),"BOA ESCOLHA.",font=font(27,True),fill=ink)
    footer="Demonstração · preço ilustrativo" if product.get("demo") else "Confira as condições no anúncio."
    draw.text((60,height-59 if format_name!="story" else height-120),footer,font=font(20),fill=ink)
    output=BytesIO()
    bg.convert("RGB").save(output,format="PNG",optimize=True)
    return output.getvalue()
