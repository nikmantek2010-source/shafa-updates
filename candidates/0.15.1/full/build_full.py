"""Run in project root with original runtime, launcher template and verified candidate manifest."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import hashlib,subprocess,shutil
root=Path.cwd()
dir=root/'development/full'
src=root/'development'
payload=dir/'ShafaAutoSeller-0.15.1-Windows.zip'
with ZipFile('out/Shafa-0.15.1-RC.exe') as old:
    names=old.namelist()
    assert len(names)==46
    assert all((src/n).read_bytes()==old.read(n) for n in names if '/source/' in n or n.endswith('settings.json'))
runtime=Path('transfer/AutoSeller/runtime')
files={n:src/n for n in names}
for f in runtime.rglob('*'):
    assert not f.is_symlink()
    if f.is_file() and '__pycache__' not in f.parts:
        files[f.relative_to('transfer').as_posix()]=f
for name in ('pythonw.exe','python314.dll','python314.zip','python314._pth','Lib/site-packages/playwright/driver/node.exe','Lib/site-packages/playwright/driver/package/cli.js'):
    assert 'AutoSeller/runtime/'+name in files
assert all(Path(n).suffix.lower() not in {'.db','.sqlite','.log','.pyc'} for n in files)
with ZipFile(payload,'w',ZIP_DEFLATED,compresslevel=6) as z:
    for name,f in sorted(files.items()):
        if name in names and name.endswith('.py'):compile(f.read_bytes(),name,'exec')
        z.write(f,name)
digest=hashlib.sha256(payload.read_bytes()).hexdigest()
c=Path('build/pack.c').read_text()
a=c.index(' add(add(exe,root)')
b=c.index(' add(add(dir,root)',a)
c=c[:a]+r''' add(root+n,L"\\ShafaAutoSeller-0.15.1-full-'''+digest[:16]+r'''");
 add(add(exe,root),L"\\AutoSeller\\runtime\\pythonw.exe");
'''+c[b:]
c=c.replace('if(GetFileAttributesW(root)==~0u)fail(L"Не удалось создать папку приложения.");','fail(L"Папка установки занята или распаковка не завершена. Проверьте место на диске.");')
c=c.replace(' DeleteFileW(zip);',''' DeleteFileW(zip);
 if(GetFileAttributesW(exe)==~0u)fail(L"Не найден встроенный Python после распаковки.");''')
assert '0.13.4' not in c
(dir/'pack.c').write_text(c)
shutil.copyfile('build/pack.py',dir/'pack.py')
subprocess.run(['python','pack.py'],cwd=dir,check=True)
exe=dir/'Shafa-0.15.1-Full-RC.exe'
(dir/'Shafa-0.15.1.exe').replace(exe)
with ZipFile(exe) as z:
    assert set(z.namelist())==set(files)
    for n,f in files.items():assert z.read(n)==f.read_bytes(),n
outer=exe.with_suffix('.zip')
with ZipFile(outer,'w',ZIP_DEFLATED,compresslevel=1) as z:z.write(exe,exe.name)
with ZipFile(outer) as z:assert z.read(exe.name)==exe.read_bytes()
for f in (exe,outer):print(f.name,len(files),f.stat().st_size,hashlib.sha256(f.read_bytes()).hexdigest())
