"""Automatable local-state backup linked to an externally completed Firestore export.

Production commands fail before credentials, cloud calls or filesystem mutation.
The archive helper is exercised only with temporary non-secret test fixtures.
"""
import argparse,json,re,tarfile,hashlib,shutil
from datetime import datetime,timezone
from tempfile import TemporaryDirectory
from io import BytesIO
from pathlib import Path
from .production import ProductionSpec,require_homologation

def archive_local(source,destination,project,firestore_export,*,writers_stopped):
    source=Path(source);destination=Path(destination)
    if not writers_stopped:raise ValueError('Pare backend e worker antes de copiar SQLite/WAL, arquivos e chave.')
    if not re.fullmatch(r'gs://[a-z0-9][a-z0-9._-]{2,61}/[A-Za-z0-9_./-]+',firestore_export) or '..' in firestore_export.split('/'):raise ValueError('Informe o identificador de export Firestore concluído, do projeto correspondente.')
    if destination.exists():raise ValueError('O backup existente não será sobrescrito.')
    if not (source/'encryption.key').is_file():raise ValueError('A chave de recuperação está ausente.')
    # No links or arbitrary path traversal are archived.
    files=[p for p in source.rglob('*') if p.is_file()]
    if any(p.is_symlink() for p in source.rglob('*')):raise ValueError('Links não são aceitos no estado de aplicação.')
    manifest={'version':1,'environment':'production','project':project,'firestore_export':firestore_export,
        'files':{str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    temporary=destination.with_suffix('.partial')
    with tarfile.open(temporary,'w:gz') as archive:
        raw=json.dumps(manifest).encode();item=tarfile.TarInfo('manifest.json');item.size=len(raw);item.mode=0o600;archive.addfile(item,BytesIO(raw))
        for path in files:archive.add(path,arcname='app/'+str(path.relative_to(source)),recursive=False)
    temporary.chmod(0o600);temporary.replace(destination)
    return {'files':len(files),'firestore_export':firestore_export,'contains_recovery_key':True}

def inspect_archive(path,project):
    with tarfile.open(path,'r:gz') as archive:
        members=archive.getmembers();names=[m.name for m in members]
        if len(names)!=len(set(names)) or sum(m.size for m in members)>8*1024**3:raise ValueError('Arquivo repetido ou tamanho de recuperação excessivo.')
        for member in members:
            if not member.isfile() or member.name.startswith('/') or '..' in Path(member.name).parts or member.name.split('/')[0] not in {'app','manifest.json'}:raise ValueError('Arquivo de recuperação inválido.')
        manifest=json.load(archive.extractfile('manifest.json'))
        if manifest.get('environment')!='production' or manifest.get('project')!=project:raise ValueError('Backup de outro ambiente/projeto.')
        if 'encryption.key' not in manifest['files'] or set(names)!={'manifest.json',*('app/'+name for name in manifest['files'])}:raise ValueError('Manifesto não cobre todos os arquivos e a chave.')
        for name,expected in manifest['files'].items():
            stream=archive.extractfile('app/'+name)
            if not stream or hashlib.sha256(stream.read()).hexdigest()!=expected:raise ValueError('Checksum de recuperação inválido.')
    return {'verified':True,'firestore_export':manifest['firestore_export'],'files':len(manifest['files'])}

def restore_local(path,target,project,*,writers_stopped):
    if not writers_stopped:raise ValueError('Pare os gravadores antes de restaurar.')
    result=inspect_archive(path,project);target=Path(target)
    with TemporaryDirectory(dir=target.parent,prefix='filiauto-restore-') as temp:
        with tarfile.open(path,'r:gz') as archive:archive.extractall(temp,filter='data')
        if target.exists():target.rename(target.with_name(target.name+'.before-restore-'+datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')))
        shutil.copytree(Path(temp)/'app',target)
    return result

def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['check','authorize','backup','verify','restore']);parser.add_argument('--export-id');parser.add_argument('--name');parser.add_argument('--writers-stopped',action='store_true');parser.add_argument('--firestore-import-confirmed',action='store_true');args=parser.parse_args()
    spec=ProductionSpec.environment()
    if args.command=='check':
        print(json.dumps({'production_locked':True,'project':spec.project,'firestore_backup':'external_completed_export_required','local_backup':'quiescent_app_state_and_key','actions_executed':False}));return
    require_homologation()
    if args.command in {'backup','verify','restore'} and (not args.name or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',args.name)):raise ValueError('Nome de backup inválido.')
    # This path is deliberately gated until F6 homologation/approval, including restoration of the cloud export.
    if args.command=='backup':
        if not args.name or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',args.name):raise ValueError('Nome de backup inválido.')
        archive_local('/data/app','/backups/'+args.name+'.tar.gz',spec.project,args.export_id,writers_stopped=args.writers_stopped)
    elif args.command=='verify':inspect_archive('/backups/'+args.name+'.tar.gz',spec.project)
    elif args.command=='restore':
        if not args.firestore_import_confirmed:raise ValueError('Homologue primeiro o import do export Firestore correspondente ao manifesto; não há restore cloud automático.')
        restore_local('/backups/'+args.name+'.tar.gz','/data/app',spec.project,writers_stopped=args.writers_stopped)

if __name__=='__main__':main()
