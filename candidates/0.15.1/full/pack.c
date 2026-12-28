typedef unsigned int U;
typedef unsigned short W;
typedef void* H;
typedef const W* S;
#define L(x) L##x
extern U (*GetEnvironmentVariableW)(S,W*,U),(*GetSystemDirectoryW)(W*,U),(*GetFileAttributesW)(S),(*WaitForSingleObject)(H,U);
extern int (*CreateDirectoryW)(S,H),(*WriteFile)(H,H,U,U*,H),(*CloseHandle)(H),(*GetExitCodeProcess)(H,U*),(*DeleteFileW)(S),(*MessageBoxW)(H,S,S,U);
extern H (*CreateFileW)(S,U,U,H,U,U,H);
extern int (*CreateProcessW)(S,W*,H,H,int,U,H,S,H,H);
extern void (*ExitProcess)(U);
extern unsigned char payload[],endpayload[];
static W marker[512],root[512],zip[512],tar[512],dir[512],exe[512],line[2048];
static U si[26]={104};static H pi[3];
static W *add(W*d,S s){while(*s)*d++=*s++;*d=0;return d;}
static void fail(S s){MessageBoxW(0,s,L"Shafa AutoSeller 0.15.1",16);ExitProcess(1);}
static int launch(S app,S cwd,int wait){
 if(!CreateProcessW(app,line,0,0,0,0x08000000,0,cwd,si,pi))return 0;
 CloseHandle(pi[1]);U rc=0;
 if(wait){WaitForSingleObject(pi[0],~0u);if(!GetExitCodeProcess(pi[0],&rc))rc=1;}
 CloseHandle(pi[0]);return !rc;
}
void start(void){
 U n=GetEnvironmentVariableW(L"LOCALAPPDATA",root,300);
 if(!n||n>90)fail(L"Не удалось найти короткий путь к папке приложений Windows.");
 add(root+n,L"\\ShafaAutoSeller-0.15.1-full-5e3f5ce519641bbe");
 add(add(exe,root),L"\\AutoSeller\\runtime\\pythonw.exe");
 add(add(dir,root),L"\\AutoSeller");
 add(add(marker,root),L"\\ready-151.txt");
 if(!CreateDirectoryW(root,0)){
  if(GetFileAttributesW(marker)!=~0u && GetFileAttributesW(exe)!=~0u)goto run;
  fail(L"Папка установки занята или распаковка не завершена. Проверьте место на диске.");
 }
 add(add(zip,root),L"\\package.zip");
 H h=CreateFileW(zip,0x40000000,0,0,1,128,0);
 if(h==(H)-1)fail(L"Не удалось сохранить пакет.");
 U count=0,len=endpayload-payload;
 int ok=WriteFile(h,payload,len,&count,0);CloseHandle(h);
 if(!ok||count!=len)fail(L"Не хватает места для распаковки.");
 n=GetSystemDirectoryW(tar,400);if(!n||n>=400)fail(L"Не найдена системная папка.");
 add(tar+n,L"\\tar.exe");
 add(add(add(line,L"\""),tar),L"\" -xf package.zip");
 if(!launch(tar,root,1))fail(L"Не удалось распаковать архив через tar.exe Windows. Требуется Windows 10 1803 или новее.");
 DeleteFileW(zip);
 if(GetFileAttributesW(exe)==~0u)fail(L"Не найден встроенный Python после распаковки.");
 h=CreateFileW(marker,0x40000000,0,0,1,128,0);
 if(h!=(H)-1)CloseHandle(h);
run:
 add(add(add(add(add(line,L"\""),exe),L"\" -I -B -X utf8 \""),dir),L"\\boot.py\"");
 if(!launch(exe,dir,0))fail(L"Не удалось открыть ShafaAutoSeller.exe.");
 ExitProcess(0);
}
