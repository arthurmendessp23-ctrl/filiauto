"""Offline production preparation. No environment flag activates the real runtime."""
from dataclasses import dataclass
import os,re
from urllib.parse import urlsplit
from .identity import Identity,AuthenticationError,AuthUnavailable

class ProductionBlocked(RuntimeError):pass

def require_homologation():
    # Deliberately not controllable by an environment variable / uploaded manifest.
    raise ProductionBlocked('Produção bloqueada: homologar identidade, IAM, índices, backups, PSP, domínio/HTTPS e infraestrutura; ativação exige autorização posterior.')

@dataclass(frozen=True)
class ProductionSpec:
    domain:str
    project:str
    region:str='southamerica-east1'
    @property
    def name(self):return 'production'
    def validate(self):
        if not re.fullmatch(r'(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}',self.domain) or self.domain.endswith('.localhost'):
            raise ValueError('Configure somente o hostname público, sem protocolo, porta, caminho ou metacaracteres.')
        if not re.fullmatch(r'[a-z][a-z0-9-]{4,28}[a-z0-9]',self.project) or self.project.startswith('demo-'):
            raise ValueError('Projeto real deve ser explícito e distinto dos projetos demo; ainda não será acessado.')
        if any(os.getenv(k) for k in ('FIRESTORE_EMULATOR_HOST','FIREBASE_AUTH_EMULATOR_HOST')):raise ValueError('Variáveis de emulador não podem contaminar o perfil production.')
        return self
    @property
    def origin(self):return 'https://'+self.domain
    @classmethod
    def environment(cls):return cls(os.getenv('FILIAUTO_DOMAIN','filiauto.invalid'),os.getenv('FILIAUTO_FIREBASE_PROJECT','filiauto-production-pending')).validate()

def firestore_client(spec):
    spec.validate();require_homologation()
    # Reachable only after a separately approved activation change. No ADC is read now.
    import google.auth
    from google.cloud import firestore
    credentials,project=google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
    if project and project!=spec.project:raise ProductionBlocked('A credencial não corresponde ao projeto homologado.')
    return firestore.Client(project=spec.project,credentials=credentials)

class FirebaseIdentity(Identity):
    """Prepared real adapter; OAuth admin lookup replaces emulator Bearer owner."""
    def __init__(self,spec,web_api_key):
        spec.validate();require_homologation()
        import google.auth
        from google.auth.transport.requests import AuthorizedSession,Request
        import httpx
        credentials,project=google.auth.default(scopes=['https://www.googleapis.com/auth/identitytoolkit'])
        if project and project!=spec.project:raise ProductionBlocked('Credencial de identidade de outro projeto.')
        self.spec=spec;self.api_key=web_api_key;self.admin=AuthorizedSession(credentials);self.verifier_request=Request()
        self.client=httpx.Client(base_url='https://identitytoolkit.googleapis.com/v1',timeout=5,trust_env=False,follow_redirects=False)
    def call(self,action,payload):
        import httpx
        try:
            response=self.client.post('/accounts:'+action,params={'key':self.api_key},json=payload)
            if response.status_code>=500:raise AuthUnavailable
            if response.is_error:raise AuthenticationError
            return response.json()
        except httpx.HTTPError:raise AuthUnavailable from None
    def account(self,uid):
        try:
            result=self.admin.post('https://identitytoolkit.googleapis.com/v1/projects/'+self.spec.project+'/accounts:lookup',json={'localId':[uid]},timeout=5)
            result.raise_for_status();users=result.json().get('users',[])
            if len(users)!=1 or users[0]['localId']!=uid:raise AuthenticationError
            return users[0]
        except AuthenticationError:raise
        except Exception:raise AuthUnavailable from None
    def lookup(self,token):
        from google.oauth2.id_token import verify_firebase_token
        try:claims=verify_firebase_token(token,self.verifier_request,audience=self.spec.project)
        except Exception:raise AuthenticationError from None
        if claims.get('iss')!='https://securetoken.google.com/'+self.spec.project or claims.get('aud')!=self.spec.project or not claims.get('sub'):raise AuthenticationError
        account=self.call('lookup',{'idToken':token}).get('users',[])
        if len(account)!=1 or account[0]['localId']!=claims['sub']:raise AuthenticationError
        return account[0]
    def close(self):self.client.close();self.admin.close()

def main():
    import argparse,json
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['check','backend','worker']);args=parser.parse_args()
    spec=ProductionSpec.environment()
    if args.command=='check':
        print(json.dumps({'origin':spec.origin,'project':spec.project,'production_locked':True,'credentials_read':False,'network_calls':False}));return
    # Blocks before app imports, ADC, OAuth, Firestore or any provider call.
    require_homologation()
    if args.command=='backend':
        import uvicorn
        uvicorn.run('server.app:create_app',factory=True,host='0.0.0.0',port=8000,reload=False,access_log=False,proxy_headers=False,limit_concurrency=8)
    else:
        from .worker import main as worker
        worker()

if __name__=='__main__':main()
