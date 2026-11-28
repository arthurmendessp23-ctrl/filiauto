"""Bounded navigation redirects only, with fixed hosts, public DNS and pinned TLS."""
import http.client
import ipaddress
import re
import socket
import ssl
import time
from urllib.parse import urlsplit,urljoin,parse_qs

SHORT_HOSTS = {'s.shopee.com.br','shope.ee','br.shp.ee'}
SHOP_HOSTS = {'shopee.com.br','www.shopee.com.br','m.shopee.com.br'}


def validate(url):
    if re.search(r'[\s\x00-\x1f\x7f\\]',url): raise ValueError('Link Shopee inválido.')
    parsed=urlsplit(url)
    if parsed.scheme!='https' or parsed.netloc.lower() not in SHORT_HOSTS|SHOP_HOSTS or len(url)>2000:
        raise ValueError('Use somente links HTTPS oficiais da Shopee Brasil.')
    return parsed


def redirect(url,timeout):
    parsed=validate(url)
    addresses=socket.getaddrinfo(parsed.hostname,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError('O endereço do link não é público.')
    address=addresses[0][4][0]
    class PinnedConnection(http.client.HTTPSConnection):
        def connect(self):
            raw=socket.create_connection((address,443),timeout=self.timeout)
            self.sock=ssl.create_default_context().wrap_socket(raw,server_hostname=self.host)
    connection=PinnedConnection(parsed.hostname,timeout=timeout)
    try:
        path=parsed.path or '/'
        if parsed.query:path+='?'+parsed.query
        # Some official shorteners redirect GET but return 200/405 to HEAD.
        # Read headers only: never scrape HTML or execute a challenge.
        connection.request('GET',path,headers={'User-Agent':'Filiauto-LinkResolver/1.0','Accept':'*/*'})
        response=connection.getresponse()
        location=response.getheader('Location','')
        if response.status not in {301,302,303,307,308} or not location:
            raise ValueError('O link curto não retornou um destino de produto. Use o link completo.')
        return urljoin(url,location)
    finally:
        connection.close()


def resolve(url):
    from .shopee import product_ids
    current=url
    seen=set()
    deadline=time.monotonic()+12
    try:
        for _ in range(5):
            parsed=validate(current)
            if parsed.hostname in SHOP_HOSTS:
                try:product_ids(current)
                except ValueError:pass  # Official universal/affiliate redirect URL.
                else:return current
                if parsed.path.rstrip('/') == '/universal-link/redirect':
                    params = parse_qs(parsed.query, max_num_fields=64)
                    for field in ('redir', 'redirect_url', 'deep_and_web'):
                        target = params.get(field, [''])[0]
                        if target:
                            try:
                                validate(target)
                                product_ids(target)
                            except ValueError:
                                continue
                            return target
            if current in seen or time.monotonic()>=deadline:
                raise ValueError('O link curto entrou em ciclo ou excedeu o tempo limite.')
            seen.add(current)
            current=redirect(current,min(3,deadline-time.monotonic()))
        raise ValueError('O link possui redirecionamentos demais. Use o link completo.')
    except (OSError,http.client.HTTPException) as error:
        raise ValueError('Não foi possível resolver o link. Tente novamente ou use o link completo.') from error
