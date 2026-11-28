"""Real compositor evidence: five families × five public products × three formats."""
import os
import sys
from pathlib import Path
ROOT=Path(os.getenv('FILIAUTO_SAMPLE_ROOT','/app'));sys.path.insert(0,str(ROOT))
from PIL import Image,ImageDraw,ImageOps
from server import art,models
from server.art_families import FAMILIES


def main():
    target=Path(os.getenv('FILIAUTO_SAMPLE_OUTPUT','/tmp/filiauto-families'));target.mkdir(parents=True,exist_ok=True)
    fixtures=ROOT/'tests/fixtures'
    products=[('phone','Celular',99990),('appliance','Eletrodoméstico',34990),('sneaker','Calçado',19990),('beauty','Cosmético',6990),('headphones','Fone de ouvido',12990)]
    colors={'vitrine_moderna':('#164b3b','#d8ef9a'),'oferta_relampago':('#cf3e22','#ffdb77'),
        'premium_minimalista':('#363a34','#d9cfb3'),'eletronicos':('#153952','#89e3ec'),'moda_beleza':('#873e59','#edbed2')}
    logo=Image.new('RGBA',(210,100));ImageDraw.Draw(logo).rounded_rectangle((0,0,100,100),radius=26,fill='#164b3b')
    ImageDraw.Draw(logo).text((28,2),'f',font=art.font(78,True),fill='#d8ef9a')
    for family,title in FAMILIES.items():
        sheet=Image.new('RGB',(1800,2550),'#edf1ed');draw=ImageDraw.Draw(sheet)
        draw.text((30,20),title+' · compositor real',font=art.font(32,True),fill='#173d2a')
        for row,(filename,name,price) in enumerate(products):
            photo=art.product_image((fixtures/(filename+'.jpg')).read_bytes())
            for col,fmt in enumerate(art.FORMATS):
                value={'name':name,'headline':name+' em destaque','price_cents':price,'brand':'VITRINE · DEMONSTRAÇÃO',
                    'color':colors[family][0],'secondary_color':colors[family][1],
                    'art_config':models.ArtConfig(family=family).model_dump(),'demo':True,'_logo':logo}
                png=art.render(value,photo,fmt,filename in {'phone','headphones'})
                (target/f'{family}-{filename}-{fmt}.png').write_bytes(png)
                with Image.open(__import__('io').BytesIO(png)) as image:
                    thumb=ImageOps.contain(image,(550,420));sheet.paste(thumb,(col*600+(600-thumb.width)//2,90+row*490))
                draw.text((col*600+25,515+row*490),name+' · '+fmt,font=art.font(18),fill='#173d2a')
        sheet.save(target/f'contact-{family}.png')
    print('75 PNGs reais gerados: cinco famílias × cinco produtos × três formatos. Preços demonstrativos identificados.')


if __name__=='__main__':main()
