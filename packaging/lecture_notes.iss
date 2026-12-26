; 讲义生成器 · 朋友版安装器（Inno Setup 6）
; 编译：ISCC.exe packaging\lecture_notes.iss
; 文件来源：runtime\_release_build\LectureNotes-friend（第一版干净 release 目录，不含 runtime / 设置 / 日志 / pyc）
; 免管理员：PrivilegesRequired=lowest，默认装到 {localappdata}\LectureNotes

#ifndef ReleaseRoot
  #define ReleaseRoot "..\runtime\_release_build\LectureNotes-friend"
#endif

[Setup]
AppId={{7F3C9A21-4B6D-4E2A-9C55-0B1E8D4A6F30}
AppName=讲义生成器
AppVersion=1.0.0
AppVerName=讲义生成器 1.0.0
AppPublisher=大肥鱼
DefaultDirName={localappdata}\LectureNotes
DefaultGroupName=讲义生成器
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
OutputDir=..\dist
OutputBaseFilename=LectureNotes-1.0.0-setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
VersionInfoVersion=1.0.0.0
VersionInfoProductName=讲义生成器
VersionInfoDescription=把课件（PDF / PPT）变成中文详细讲义（Word / PDF）
VersionInfoCompany=大肥鱼
UninstallDisplayName=讲义生成器
SetupIconFile=..\skill\frontend\icon\app.ico
UninstallDisplayIcon={app}\skill\frontend\icon\app.ico
CloseApplications=yes
SetupLogging=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："
Name: "autostart"; Description: "安装完成后立即启动「讲义生成器」"; GroupDescription: "附加任务："; Flags: unchecked

[Files]
; release 目录整份进包（python\skill\tools\node\launch.vbs\README\使用说明）
Source: "{#ReleaseRoot}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "*.pyc;__pycache__\*;runtime\*"
; 给朋友一个一眼认得的卸载入口：双击 {app}\uninstall.exe 会启动 Inno 的卸载程序
Source: "uninstall.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userdesktop}\讲义生成器"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\launch.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\skill\frontend\icon\app.ico"; Tasks: desktopicon
Name: "{userprograms}\讲义生成器"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\launch.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\skill\frontend\icon\app.ico"

[Run]
Filename: "{sys}\wscript.exe"; Parameters: """{app}\launch.vbs"""; WorkingDir: "{app}"; Description: "立即启动「讲义生成器」"; Flags: nowait postinstall skipifsilent runhidden; Tasks: autostart

[UninstallDelete]
; Python 运行时与 skill 首次运行后会生成 __pycache__/*.pyc（不在安装清单里，Inno 不会自动删）；
; 这里按程序目录整树清掉，用户数据 runtime\ 仍保留。
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\skill"
Type: filesandordirs; Name: "{app}\tools"

[Code]
{ 检测常见 Edge / Chrome 安装位置：只用来在完成页提示，不让安装失败 }
function EdgeFound(): Boolean;
var
  P: String;
begin
  Result := False;
  P := ExpandConstant('{pf32}\Microsoft\Edge\Application\msedge.exe');
  if FileExists(P) then begin Result := True; exit; end;
  P := ExpandConstant('{pf}\Microsoft\Edge\Application\msedge.exe');
  if FileExists(P) then begin Result := True; exit; end;
  P := ExpandConstant('{pf32}\Google\Chrome\Application\chrome.exe');
  if FileExists(P) then begin Result := True; exit; end;
  P := ExpandConstant('{pf}\Google\Chrome\Application\chrome.exe');
  if FileExists(P) then Result := True;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpFinished then
  begin
    if EdgeFound() then
      WizardForm.FinishedLabel.Caption := '安装完成。双击桌面上的「讲义生成器」即可开始使用。'
    else
      WizardForm.FinishedLabel.Caption :=
        '安装完成。注意：没有检测到 Microsoft Edge —— 只出 Word 仍可用；要出 PDF，请先安装 Edge。';
  end;
end;
