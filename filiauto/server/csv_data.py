"""Bounded CSV decoding and explicit mappings. No network or source credentials."""
import csv
from datetime import datetime
from decimal import Decimal,InvalidOperation
from io import StringIO
import re
import unicodedata
from urllib.parse import urlsplit

PRODUCT_FIELDS={'item_id','shop_id','name','price','sales','rate','estimated_commission','product_url','affiliate_url','niche'}
CONVERSION_FIELDS={'order_id','item_id','line_id','name','purchased_at','sales_amount','commission','order_status','commission_status','sub_id','niche'}

def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',value.casefold()) if not unicodedata.combining(c)).strip()

ALIASES={'item id':'item_id','id do item':'item_id','nome':'name','nome do produto':'name','preco':'price',
    'quantidade de vendas':'sales','loja':'shop_id','shop id':'shop_id','comissao (%)':'rate','percentual de comissao':'rate',
    'comissao estimada':'estimated_commission','link do produto':'product_url','link de afiliado':'affiliate_url',
    'pedido':'order_id','order id':'order_id','data da compra':'purchased_at','vendas atribuidas':'sales_amount',
    'comissao':'commission','status do pedido':'order_status','status da comissao':'commission_status','subid':'sub_id','nicho':'niche'}

def decode(content,max_rows=5000):
    if not content or len(content)>5*1024*1024:raise ValueError('Envie um CSV não vazio de até 5 MiB.')
    encoding='utf-8-sig'
    try:
        if content.startswith((b'\xff\xfe',b'\xfe\xff')):encoding='utf-16'
        text=content.decode(encoding)
    except UnicodeDecodeError:
        encoding='cp1252'
        try:text=content.decode(encoding)
        except UnicodeDecodeError:raise ValueError('Codificação inválida. Exporte como CSV UTF-8.') from None
    if '\x00' in text:raise ValueError('O arquivo contém bytes incompatíveis com CSV.')
    try:delimiter=csv.Sniffer().sniff(text[:8192],delimiters=';,\t|').delimiter
    except csv.Error:delimiter=';'
    try:
        reader=csv.reader(StringIO(text,newline=''),delimiter=delimiter,strict=True)
        headers=next(reader)
        if not 1<=len(headers)<=64 or any(not x.strip() or len(x)>120 for x in headers) or len(set(headers))!=len(headers):raise ValueError('Cabeçalhos vazios, repetidos ou muito longos.')
        if any(re.search(r'(password|senha|secret|token|api.?key|credential)',normalized(x)) for x in headers):raise ValueError('Remova colunas de credenciais antes de importar.')
        rows=[]
        for values in reader:
            if not any(v.strip() for v in values):continue
            if len(rows)>=min(max_rows,50000):raise ValueError('Quantidade de linhas excede o limite configurado.')
            if len(values)!=len(headers) or any(len(v)>4000 for v in values):raise ValueError(f'CSV inválido próximo à linha {reader.line_num}: colunas ou tamanho incompatíveis.')
            rows.append({'line':reader.line_num,'values':values})
    except (csv.Error,StopIteration):raise ValueError('Estrutura CSV inválida.') from None
    if not rows:raise ValueError('O CSV não contém registros.')
    return {'headers':headers,'rows':rows,'encoding':encoding,'delimiter':delimiter}

def number(value,locale,*,money=False,integer=False):
    value=value.strip().replace('R$','').replace('%','').replace('\u00a0','').replace(' ','')
    if not value:return None
    pattern=r'-?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d+)?' if locale=='pt-BR' else r'-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?'
    if not re.fullmatch(pattern,value):raise ValueError('Número incompatível com o formato decimal escolhido.')
    try:
        result=Decimal(value.replace('.','').replace(',','.')) if locale=='pt-BR' else Decimal(value.replace(',',''))
        if not result.is_finite() or abs(result)>100000000:raise ValueError('Número fora do limite.')
        if integer and result!=result.to_integral():raise ValueError('Quantidade deve ser inteira.')
        if money:
            if result*100!=(result*100).to_integral():raise ValueError('Valor monetário deve ter no máximo duas casas decimais.')
            return int(result*100)
        return int(result) if integer else float(result)
    except InvalidOperation:raise ValueError('Número inválido.') from None

def mapping_for(headers,kind):
    fields=PRODUCT_FIELDS if kind=='products' else CONVERSION_FIELDS
    return {field:i for i,h in enumerate(headers) if (field:=ALIASES.get(normalized(h),h.strip())) in fields}

def validate_mapping(headers,mapping,kind):
    fields=PRODUCT_FIELDS if kind=='products' else CONVERSION_FIELDS
    required={'name','price'} if kind=='products' else {'order_id','item_id','purchased_at','order_status','commission_status'}
    if set(mapping)-fields or required-set(mapping) or len(set(mapping.values()))!=len(mapping) or any(not 0<=i<len(headers) for i in mapping.values()):raise ValueError('Mapeie os campos obrigatórios sem reutilizar colunas.')

ORDER_STATUSES={'pending','completed','cancelled','refunded','unpaid'}
COMMISSION_STATUSES={'estimated','pending','confirmed','cancelled','refunded','unknown'}

def canonical(values,mapping,kind,locale):
    row={k:values[i].strip() for k,i in mapping.items()}
    for field in ('item_id','shop_id','order_id','line_id','sub_id'):
        if len(row.get(field,''))>120:raise ValueError('Identificador muito longo.')
    if len(row.get('name',''))>120 or len(row.get('niche',''))>60:raise ValueError('Nome ou nicho muito longo.')
    if kind=='products':
        price=number(row['price'],locale,money=True)
        if price is None or price<=0 or price>100000000 or not row['name']:raise ValueError('Nome e preço positivo são obrigatórios.')
        link=row.get('affiliate_url') or row.get('product_url')
        if not link:raise ValueError('Mapeie um link de produto ou afiliado.')
        for field in ('affiliate_url','product_url'):
            if row.get(field):
                try:
                    url=urlsplit(row[field])
                    forbidden=len(row[field])>2000 or url.scheme!='https' or url.hostname not in {'shopee.com.br','www.shopee.com.br','m.shopee.com.br','s.shopee.com.br','shope.ee'} or url.username or url.password or url.port
                except ValueError:raise ValueError('Link incompatível com a Shopee.') from None
                if forbidden:raise ValueError('Link incompatível com a Shopee.')
        sales=number(row.get('sales',''),locale,integer=True);rate=number(row.get('rate',''),locale)
        estimated=number(row.get('estimated_commission',''),locale,money=True)
        if any(v is not None and v<0 for v in (sales,rate,estimated)) or (rate is not None and rate>100):raise ValueError('Vendas/comissão inválidas; percentual deve estar entre 0 e 100.')
        return {**row,'price_cents':price,'sales':sales,'rate_percent':rate,'estimated_commission_cents':estimated,'url':link}
    if not row['order_id'] or not row['item_id']:raise ValueError('Pedido e item são obrigatórios para reconciliar sem duplicar.')
    order=normalized(row['order_status']);commission=normalized(row['commission_status'])
    if order not in ORDER_STATUSES or commission not in COMMISSION_STATUSES:raise ValueError('Situação não reconhecida. Use os valores indicados no mapeamento; pedido concluído não confirma comissão.')
    try:
        purchased=datetime.fromisoformat(row['purchased_at'].replace('Z','+00:00'))
        if purchased.tzinfo is None:raise ValueError()
    except ValueError:raise ValueError('Data da compra exige ISO 8601 e fuso, por exemplo 2026-11-19T10:00:00-03:00.') from None
    sales=number(row.get('sales_amount',''),locale,money=True);fee=number(row.get('commission',''),locale,money=True)
    if any(v is not None and v<0 for v in (sales,fee)) and order!='refunded' and commission!='refunded':raise ValueError('Valor negativo exige situação de estorno.')
    return {**row,'purchased_at':purchased,'sales_cents':sales,'commission_cents':fee,'order_status':order,'commission_status':commission}

def safe_cell(value):
    text='' if value is None else str(value)
    return "'"+text if text.lstrip().startswith(('=','+','-','@','\t','\r','\n')) or text.startswith(('\t','\r','\n')) else text

def export_rows(headers,rows):
    output=StringIO(newline='');writer=csv.writer(output,delimiter=';',lineterminator='\r\n')
    writer.writerow(headers)
    for row in rows:writer.writerow([safe_cell(row.get(h)) for h in headers])
    return '\ufeff'+output.getvalue()
