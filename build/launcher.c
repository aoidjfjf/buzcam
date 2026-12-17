#include <windows.h>
#include <stdio.h>
static void say(const wchar_t *t){ MessageBoxW(0,t,L"Buzcam",MB_ICONERROR); }
int WINAPI wWinMain(HINSTANCE a,HINSTANCE b,LPWSTR args,int show){
  static wchar_t dir[32768],py[32800],cmd[65536],err[1024],msg[4096];
  GetModuleFileNameW(0,dir,32768);
  wchar_t *s=wcsrchr(dir,L'\\'); if(s)*s=0;
  wcscpy(py,dir); wcscat(py,L"\\runtime\\BuzcamApp.exe");
  if(GetFileAttributesW(py)==INVALID_FILE_ATTRIBUTES){
    say(L"Program dosyalar\x0131 eksik. Zip'i \x00f6nce bir klas\x00f6re \x00e7\x0131kar, sonra oradaki Buzcam.exe'yi a\x00e7."); return 1; }
  wcscpy(cmd,L"\""); wcscat(cmd,py); wcscat(cmd,L"\" -m buzcam ");
  if(args && wcslen(args)<8000) wcscat(cmd,args);
  GetTempPathW(900,err); wcscat(err,L"buzcam-hata.txt");
  SECURITY_ATTRIBUTES sa={sizeof sa,0,TRUE};
  HANDLE f=CreateFileW(err,GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,CREATE_ALWAYS,0,0);
  STARTUPINFOW si={sizeof si}; PROCESS_INFORMATION pi;
  if(f!=INVALID_HANDLE_VALUE){ si.dwFlags=STARTF_USESTDHANDLES; si.hStdOutput=si.hStdError=f; }
  if(!CreateProcessW(py,cmd,0,0,TRUE,0,0,dir,&si,&pi)){ say(L"Buzcam ba\x015flat\x0131lamad\x0131."); return 1; }
  DWORD code=0;
  if(WaitForSingleObject(pi.hProcess,8000)==WAIT_OBJECT_0 && GetExitCodeProcess(pi.hProcess,&code) && code){
    swprintf(msg,4096,L"Buzcam a\x00e7\x0131lamad\x0131 (kod %lu). Ayr\x0131nt\x0131 \x015fu dosyada:\n%ls",code,err); say(msg); }
  return (int)code;
}
