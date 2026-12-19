"""Copy the configured Firebase snapshot and local signing assets into MySQL."""
import shutil

from database import BASE, Firebase, MySQL, Snapshot, Unavailable, config, location
from ledger import Chain


env=config()
if env.get('DATABASE_MODE')!='mysql':
    raise SystemExit('Set DATABASE_MODE=mysql before running this migration.')
source=Firebase(env)
source.check_privacy()
data,tag=source.read()
if data is None or data.get('schema')!=2:
    raise SystemExit('Firebase has no recognized Lendwell dataset to migrate.')
source_root=(BASE/'runtime'/'firebase').resolve()
target_root=location(env).resolve()
if source_root==target_root or source_root.parent!=target_root.parent:
    raise SystemExit('Source and destination runtime paths are not distinct siblings.')
if not Chain(source_root).verify(Snapshot(source,data,tag)).get('ok'):
    raise SystemExit('Firebase data failed its signed ledger check; migration stopped.')
target=MySQL(env)
existing,revision=target.read()
if existing is not None:
    raise SystemExit('The MySQL application_state table is already populated; refusing to overwrite it.')

target_root.mkdir(parents=True,exist_ok=True)
for name in ('issuer.key','vault.key','otp.key','head.json','admin.txt','accounts.txt'):
    src=source_root/name
    if src.is_file():
        shutil.copy2(src,target_root/name)
for name in ('peer-1','peer-2','peer-3','mailbox'):
    src=source_root/name
    if src.is_dir():
        shutil.copytree(src,target_root/name,dirs_exist_ok=True)

target.write(data,None)
copied,_=target.read()
if not Chain(target_root).verify(Snapshot(target,copied,1)).get('ok'):
    raise Unavailable('Migrated MySQL state did not pass signed ledger verification.')
print('Firebase snapshot and signing/document assets copied to MySQL. Firebase was left unchanged as a backup.')
