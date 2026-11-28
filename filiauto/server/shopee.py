"""Official affiliate API adapter; no browser automation or shared credentials."""
from decimal import Decimal, InvalidOperation
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
import ipaddress
import json
import re
import socket
import time
from urllib.parse import urlsplit, urljoin

import httpx

API = "https://open-api.affiliate.shopee.com.br/graphql"

class CatalogueError(ValueError):
    def __init__(self, kind, code=None, provider_category=None):
        self.kind, self.code, self.provider_category = kind, code, provider_category
        details = {
            'graphql': 'A Shopee devolveu um erro na consulta de catálogo.',
            'http': 'A consulta de catálogo recebeu uma resposta HTTP de erro.',
            'network': 'A conexão com o catálogo da Shopee falhou.',
            'contract': 'O catálogo retornou uma resposta fora do formato esperado.',
        }
        super().__init__(details[kind] + (f' Código {code}.' if code is not None else ''))


class RequestWait(ValueError):
    def __init__(self, code, retry_at, evidence=None):
        self.code, self.retry_at, self.evidence = code, retry_at, evidence
        if code == 'shopee_rate':
            source = 'HTTP 429' if evidence == 'http_429' else 'GraphQL 10030'
            detail = f'A Shopee limitou as consultas ({source}). Tente novamente após a espera.'
        elif code == 'plan_quota':
            detail = 'O limite diário de consultas do seu plano ou da sua operação foi atingido. Páginas em cache continuam disponíveis.'
        else:
            detail = 'Há consultas em andamento ou muito próximas nesta operação. Aguarde alguns segundos e tente novamente.'
        super().__init__(detail)


def check_response(response):
    if response.status_code == 429:
        raise_rate_limit(response, 'http_429')
    response.raise_for_status()
    if len(response.content)>500000:raise ValueError('A resposta do catálogo excedeu o limite seguro.')
    result = response.json()
    if not isinstance(result,dict):raise ValueError('Resposta Shopee fora do contrato esperado.')
    errors = result.get('errors')
    if isinstance(errors,list):
        for error in errors:
            extensions=error.get('extensions') if isinstance(error,dict) else None
            if isinstance(extensions,dict) and extensions.get('code') in (10030,'10030'):
                raise_rate_limit(response,'graphql_10030')
    return result


def raise_rate_limit(response, evidence):
    instant=datetime.now(timezone.utc)
    header=response.headers.get('Retry-After','')
    try:
        if header.isascii() and header.isdecimal():
            retry_at=instant+timedelta(seconds=int(header))
        else:
            retry_at=parsedate_to_datetime(header)
            if retry_at.tzinfo is None:retry_at=retry_at.replace(tzinfo=timezone.utc)
        retry_at=max(retry_at,instant+timedelta(seconds=1))
    except (TypeError,ValueError,OverflowError):
        retry_at=instant+timedelta(minutes=1)
    raise RequestWait('shopee_rate',retry_at,evidence)


def search(keyword, page, credentials):
    """Bounded affiliate feed. Contract requires validation with an authorized test account.

    Only the legacy's known sortType=2 is requested. Ranking is applied locally to
    this page; it is never described as a global sort of Shopee's catalogue.
    """
    query = '''query Search($keyword:String,$page:Int){productOfferV2(keyword:$keyword,
      sortType:2,page:$page,limit:20){nodes{productName productLink shopId itemId
      priceMin priceMax sales ratingStar priceDiscountRate offerLink commissionRate imageUrl}
      pageInfo{hasNextPage}}}'''
    body=json.dumps({'query':query,'variables':{'keyword':keyword or None,'page':page}},
                    ensure_ascii=False,separators=(',',':')).encode()
    stamp=str(int(time.time()))
    signature=hashlib.sha256(credentials['app_id'].encode()+stamp.encode()+body+credentials['secret'].encode()).hexdigest()
    try:
        with httpx.Client(timeout=15,trust_env=False,follow_redirects=False) as client:
            response=client.post(API,content=body,headers={'Content-Type':'application/json',
                'Authorization':f"SHA256 Credential={credentials['app_id']}, Timestamp={stamp}, Signature={signature}"})
        result=check_response(response)
        if result.get('errors'):
            errors=result['errors']
            codes=set()
            categories=set()
            if isinstance(errors,list):
                for error in errors:
                    extensions=error.get('extensions') if isinstance(error,dict) else None
                    code=str(extensions.get('code','')) if isinstance(extensions,dict) else ''
                    if code.isascii() and code.isdigit() and len(code)<=6:codes.add(int(code))
                    if isinstance(error,dict):
                        for message in (error.get('message'),(extensions or {}).get('message') if isinstance(extensions,dict) else None):
                            if isinstance(message,str) and message.strip().casefold() in {'system error','internal error','internal server error'}:
                                categories.add('system_error')
            raise CatalogueError('graphql',next(iter(codes)) if len(codes)==1 else None,
                                 next(iter(categories)) if len(categories)==1 else None)
        feed=result['data']['productOfferV2']
        if not isinstance(feed['nodes'],list) or len(feed['nodes'])>20:raise CatalogueError('contract')
        return {'nodes':feed['nodes'],'has_next':feed.get('pageInfo',{}).get('hasNextPage') is True}
    except (RequestWait,CatalogueError):raise
    except httpx.HTTPStatusError as error:raise CatalogueError('http',error.response.status_code) from None
    except httpx.HTTPError:raise CatalogueError('network') from None
    except (KeyError,TypeError,ValueError,AttributeError):raise CatalogueError('contract') from None


class ProductNotReturned(ValueError):
    pass


def product_ids(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in {"shopee.com.br", "www.shopee.com.br", "m.shopee.com.br"} or parsed.username or parsed.password or parsed.port:
        raise ValueError("Use o link completo do produto na Shopee. Links curtos precisam ser abertos no navegador.")
    match = re.fullmatch(r"/(?:(?:product|opaanlp)/(\d{1,20})/(\d{1,20})|[^/]+-i\.(\d{1,20})\.(\d{1,20}))/?", parsed.path)
    if not match:
        raise ValueError("Não foi possível identificar loja e produto nesse link.")
    return (match[1] or match[3], match[2] or match[4])


def lookup(url, credentials):
    shop, item = product_ids(url)
    query = (
        "query{productOfferV2(shopId:" + shop + ",itemId:" + item +
        ",limit:1){nodes{productName productLink shopId itemId priceMin priceMax imageUrl offerLink commissionRate ratingStar sales priceDiscountRate}}}"
    )
    body = json.dumps({"query": query}, ensure_ascii=False, separators=(",", ":")).encode()
    stamp = str(int(time.time()))
    app_id, secret = credentials["app_id"], credentials["secret"]
    signature = hashlib.sha256(app_id.encode() + stamp.encode() + body + secret.encode()).hexdigest()
    try:
        with httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as client:
            response = client.post(API, content=body, headers={
                "Content-Type": "application/json",
                "Authorization": f"SHA256 Credential={app_id}, Timestamp={stamp}, Signature={signature}",
            })
        result = check_response(response)
        if result.get("errors"):
            raise ValueError("A Shopee não autorizou ou não concluiu a consulta. Confira a integração e tente novamente.")
        nodes = result["data"]["productOfferV2"]["nodes"]
        if nodes == []:
            raise ProductNotReturned('A API não retornou esse produto. Isso não confirma estoque nem disponibilidade para esta conta.')
        node = nodes[0]
        if str(node.get('shopId'))!=shop or str(node.get('itemId'))!=item:
            raise ValueError('A Shopee não confirmou a identidade deste produto. Revise o link ou informe os dados manualmente.')
        price = Decimal(str(node["priceMin"]))
        if not price.is_finite() or price <= 0 or price>1000000 or price*100!=(price*100).to_integral_value():
            raise ValueError("A Shopee não confirmou um preço válido.")
        try:
            maximum = Decimal(str(node.get('priceMax')))
            maximum_cents = int(maximum * 100) if maximum.is_finite() and price < maximum <= 1000000 else None
        except (InvalidOperation, ValueError):
            maximum_cents = None
        from .scout import candidate
        metrics=candidate(node) or {}
        try:
            single = Decimal(str(node.get('priceMax'))) == price
        except InvalidOperation:
            single = False
        from .offer_media import urls_from
        return {**{k:metrics.get(k) for k in ('commission_cents','rate_percent','rating','rating_count','sales','discount_percent','nicheEvidence','product_key','equivalence_key','variant_key')},
                'price_scope':'range_min' if maximum_cents else 'single' if single else 'unknown',
                'image_urls':urls_from(node),
                "name": node["productName"], "price_cents": int(price * 100), "maximum_price_cents": maximum_cents,
                "url": node.get("offerLink") or node["productLink"], "image_url": node.get("imageUrl"),
                "source": "shopee"}
    except (httpx.HTTPError, KeyError, IndexError, TypeError, InvalidOperation, json.JSONDecodeError) as error:
        raise ValueError("A consulta Shopee falhou. Confira as credenciais e a disponibilidade da API.") from error


def image_url(url):
    if not isinstance(url,str) or len(url)>2000 or re.search(r'[\s\x00-\x1f\x7f\\]',url):raise ValueError('Imagem de produto inválida.')
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port:
        raise ValueError("Imagem de produto inválida.")
    if host != "cf.shopee.com.br" and not host.endswith(".img.susercontent.com"):
        raise ValueError("A foto precisa vir da CDN autorizada da Shopee.")
    return parsed

class ImageDownloadError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code=code


def fetch_image(url, *, redirects=2, timeout=12):
    return fetch_cdn_image(url,image_url,redirects=redirects,timeout=timeout)


def fetch_cdn_image(url,validate,*,redirects=0,maximum=5_000_000,timeout=12):
    parsed=validate(url);host=parsed.hostname
    try:addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    except OSError:raise ImageDownloadError('photo_temporary','Não foi possível localizar a CDN de imagem.') from None
    if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError("Endereço de imagem inválido.")
    import http.client,ssl
    address=addresses[0][4][0]
    class PinnedConnection(http.client.HTTPSConnection):
        def connect(self):
            raw=socket.create_connection((address,443),timeout=self.timeout)
            try:self.sock=ssl.create_default_context().wrap_socket(raw,server_hostname=self.host)
            except Exception:raw.close();raise
    connection=PinnedConnection(host,timeout=timeout)
    try:
        path=parsed.path or '/'
        if parsed.query:path+='?'+parsed.query
        connection.request('GET',path,headers={'Accept':'image/*','User-Agent':'Filiauto-ProductImage/2.0'})
        response=connection.getresponse()
        if response.status in {301,302,303,307,308} and redirects and response.getheader('Location'):
            target=urljoin(url,response.getheader('Location'))
            connection.close()
            return fetch_cdn_image(target,validate,redirects=redirects-1,maximum=maximum,timeout=timeout)
        if response.status!=200:
            code='photo_expired' if response.status in {401,403,404,410} else 'photo_rate' if response.status==429 else 'photo_temporary' if response.status in {408,425} or response.status>=500 else 'photo_url_invalid'
            raise ImageDownloadError(code,'A foto não foi disponibilizada pela CDN autorizada.')
        raw=response.read(maximum+1)
        if len(raw)>maximum:raise ImageDownloadError('photo_incompatible','Imagem excede o limite de tamanho.')
        return raw
    except (OSError,http.client.HTTPException):raise ImageDownloadError('photo_temporary','Não foi possível carregar a foto do produto.') from None
    finally:connection.close()
