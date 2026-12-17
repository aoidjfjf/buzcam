Unicode true
!include "MUI2.nsh"
!define AD "Buzcam"
!define KAYIT "Software\Microsoft\Windows\CurrentVersion\Uninstall\Buzcam"
Name "${AD}"
OutFile "..\dist\Buzcam-Kurulum.exe"
InstallDir "$PROGRAMFILES64\Buzcam"
InstallDirRegKey HKLM "${KAYIT}" "InstallLocation"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
ManifestDPIAware true
BrandingText "Buzcam ${SURUM}"
VIProductVersion "${SURUM}.0.0"
VIAddVersionKey "ProductName" "${AD}"
VIAddVersionKey "FileDescription" "Buzcam kurulumu"
VIAddVersionKey "FileVersion" "${SURUM}"
VIAddVersionKey "LegalCopyright" "GPL-3.0"
!define MUI_ICON "..\app.ico"
!define MUI_UNICON "..\app.ico"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Buzcam'i aç"
!define MUI_FINISHPAGE_RUN_FUNCTION Baslat
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Turkish"

Function Baslat
  Exec '"$INSTDIR\Buzcam.exe"'
FunctionEnd

Section
  SetRegView 64
  SetShellVarContext all
  nsExec::Exec 'taskkill /F /IM BuzcamApp.exe'
  Pop $0
  Sleep 800
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\runtime"
  SetOutPath "$INSTDIR"
  File /r "..\dist\Buzcam\*.*"
  WriteUninstaller "$INSTDIR\Kaldir.exe"
  CreateShortcut "$SMPROGRAMS\Buzcam.lnk" "$INSTDIR\Buzcam.exe" "" "$INSTDIR\app.ico"
  CreateShortcut "$DESKTOP\Buzcam.lnk" "$INSTDIR\Buzcam.exe" "" "$INSTDIR\app.ico"
  WriteRegStr HKLM "${KAYIT}" "DisplayName" "${AD}"
  WriteRegStr HKLM "${KAYIT}" "DisplayVersion" "${SURUM}"
  WriteRegStr HKLM "${KAYIT}" "Publisher" "Buzcam (açık kaynak)"
  WriteRegStr HKLM "${KAYIT}" "URLInfoAbout" "https://github.com/aoidjfjf/buzcam"
  WriteRegStr HKLM "${KAYIT}" "DisplayIcon" "$INSTDIR\app.ico"
  WriteRegStr HKLM "${KAYIT}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${KAYIT}" "UninstallString" '"$INSTDIR\Kaldir.exe"'
  WriteRegDWORD HKLM "${KAYIT}" "EstimatedSize" 190000
  WriteRegDWORD HKLM "${KAYIT}" "NoModify" 1
  WriteRegDWORD HKLM "${KAYIT}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetRegView 64
  SetShellVarContext all
  nsExec::Exec 'taskkill /F /IM BuzcamApp.exe'
  Pop $0
  nsExec::Exec 'schtasks /delete /tn Buzcam /f'
  Pop $0
  Sleep 800
  ; Yalnızca kurduğumuz şeyler; klasörde başka dosya varsa ona dokunulmaz
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\runtime"
  Delete "$INSTDIR\Buzcam.exe"
  Delete "$INSTDIR\app.ico"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\UCUNCU_TARAF.md"
  Delete "$INSTDIR\OKU BENI.txt"
  Delete "$INSTDIR\Kaldir.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\Buzcam.lnk"
  Delete "$DESKTOP\Buzcam.lnk"
  DeleteRegKey HKLM "${KAYIT}"
SectionEnd
