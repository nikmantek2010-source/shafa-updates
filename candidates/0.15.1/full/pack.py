import subprocess as sp
def run(s):sp.run(s.split(),check=True)
libs={'KERNEL32':'GetEnvironmentVariableW GetSystemDirectoryW GetFileAttributesW WaitForSingleObject CreateDirectoryW WriteFile CloseHandle GetExitCodeProcess DeleteFileW CreateFileW CreateProcessW ExitProcess'.split(),'USER32':['MessageBoxW']}
a=['.section .idata$2,"aw"']
for l in libs:a.append(f'.long il{l}-0x400000,0,0,lib{l}-0x400000,iat{l}-0x400000')
a+=['.zero 20','.balign 8']
for l,fs in libs.items():
 for k in ['il','iat']:
  a.append(k+l+':')
  for f in fs:
   if k=='iat':a.extend(['.globl '+f,f+':'])
   a.append(f'.long hn{f}-0x400000,0')
  a.append('.quad 0')
for l,fs in libs.items():
 a.append(f'lib{l}: .asciz "{l}.dll"')
 for f in fs:a.extend(['.balign 2',f'hn{f}: .short 0',f'.asciz "{f}"'])
a+=['.section .rdata,"a"','.globl payload,endpayload','payload: .incbin "ShafaAutoSeller-0.15.1-Windows.zip"','endpayload:']
open('imports.s','w').write('\n'.join(a)+'\n')
run('as imports.s -o imp.o')
run('gcc -c -fpie -fno-ident -fshort-wchar -mabi=ms -mno-red-zone -Os -ffreestanding -fno-stack-protector -fno-asynchronous-unwind-tables pack.c -o pack.o')
run('ld -mi386pep --image-base 0x400000 --subsystem windows --entry start -s pack.o imp.o -o Shafa-0.15.1.exe')
