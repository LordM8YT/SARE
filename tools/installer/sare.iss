; SARE Client installer for Windows (Inno Setup 6).
; Built by tools/build-installer.py from the tested client ZIP; do not run
; ISCC on this file by hand without the /D values that script passes.
;
; Per-user install (no administrator prompt) into %LOCALAPPDATA%\SARE or a
; folder the player picks. It must be one the player can write to without
; administrator rights, because the launcher's own updater replaces files there
; afterwards. Picking another folder than last time moves SARE. Settings, logs
; and caches stay in %LOCALAPPDATA%\SAFreeroam and survive an uninstall.

#ifndef SourceDir
  #error SourceDir is required
#endif
#ifndef OutputDir
  #error OutputDir is required
#endif
#ifndef AppVersion
  #error AppVersion is required
#endif
#ifndef NumericVersion
  #error NumericVersion is required
#endif

[Setup]
; Never change AppId: it is how Windows knows a new installer upgrades SARE.
; UninstallKey in [Code] holds it too.
AppId={{A8742781-5671-4669-AFDE-323B4BCC8EAF}
AppName=SARE
AppVersion={#AppVersion}
AppVerName=SARE {#AppVersion}
AppPublisher=SARE community
AppPublisherURL=https://github.com/LordM8YT/SARE
AppSupportURL=https://discord.gg/F8KwXJqw6D
AppUpdatesURL=https://github.com/LordM8YT/SARE/releases/latest
VersionInfoVersion={#NumericVersion}
DefaultDirName={localappdata}\SARE
; Also shown when SARE is installed already: that is how it is moved.
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=SARE-Setup
SetupIconFile=..\..\native\assets\sare.ico
UninstallDisplayIcon={app}\sa-launcher.exe
UninstallDisplayName=SARE
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
; Close a running SARE before files are replaced or removed.
CloseApplications=yes
RestartApplications=no

[Messages]
SelectDirBrowseLabel=To continue, click Next. To install somewhere else, for example on another drive, click Browse.%n%nIf SARE is installed already, picking another folder moves it there together with your worlds and mods.

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\SARE"; Filename: "{app}\sa-launcher.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\SARE"; Filename: "{app}\sa-launcher.exe"; WorkingDir: "{app}"

[Run]
Filename: "{app}\sa-launcher.exe"; WorkingDir: "{app}"; Description: "Start SARE"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Files the launcher's updater or the game added after installation.
Type: filesandordirs; Name: "{app}\.sare-update"
Type: filesandordirs; Name: "{app}\licenses"
Type: files; Name: "{app}\sa-mcp.exe"
Type: files; Name: "{app}\*.log"
Type: files; Name: "{app}\sare-build.json"
; mods\ and content\ hold the player's own mods and worlds (Create saves new
; worlds in content\): they are removed only when empty.
Type: dirifempty; Name: "{app}\mods"
Type: dirifempty; Name: "{app}\content"
Type: dirifempty; Name: "{app}"

[Code]
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{A8742781-5671-4669-AFDE-323B4BCC8EAF}_is1';
  ReparsePoint = $400;

var
  { Where SARE is installed before this Setup; empty when it is not. }
  OldDir: String;
  { sare-build.json of that install: the hash of every file it came with. }
  OldBuild: AnsiString;

function InitializeSetup: Boolean;
begin
  Result := True;
  if RegQueryStringValue(HKCU, UninstallKey, 'Inno Setup: App Path', OldDir) then
    OldDir := RemoveBackslashUnlessRoot(OldDir);
  if (OldDir <> '') and not FileExists(OldDir + '\sare-build.json') then
    OldDir := '';
end;

{ Whether Path is Folder or lies inside it. }
function Within(Path, Folder: String): Boolean;
begin
  Result := Pos(Lowercase(AddBackslash(Folder)), Lowercase(AddBackslash(Path))) = 1;
end;

function Moving: Boolean;
begin
  Result := (OldDir <> '') and (CompareText(OldDir, RemoveBackslashUnlessRoot(WizardDirValue)) <> 0);
end;

{ Tries it in the nearest folder that exists, and leaves nothing behind. }
function CanWrite(Dir: String): Boolean;
var
  Test: String;
begin
  while not DirExists(Dir) and (ExtractFileDir(Dir) <> Dir) do
    Dir := ExtractFileDir(Dir);
  Test := AddBackslash(Dir) + 'sare-setup-test';
  Result := CreateDir(Test);
  if Result then begin
    Result := SaveStringToFile(Test + '\test', 'test', False);
    DeleteFile(Test + '\test');
    RemoveDir(Test);
  end;
end;

{ Why SARE cannot be installed in Dir, or empty when it can. The launcher's
  updater refuses the same game and source folders (updater.rs). }
function FolderProblem(Dir: String): String;
begin
  Result := '';
  Dir := RemoveBackslashUnlessRoot(Dir);
  if Within(Dir, ExpandConstant('{commonpf32}')) or Within(Dir, ExpandConstant('{commonpf64}')) or
     Within(Dir, ExpandConstant('{win}')) then
    Result := 'Windows protects this folder, so SARE could not update itself there.'
  else if FileExists(Dir + '\gta_sa.exe') or FileExists(Dir + '\models\gta3.img') then
    Result := 'This is a game folder. SARE needs a folder of its own.'
  else if DirExists(Dir + '\.git') or FileExists(Dir + '\.git') then
    Result := 'This folder holds source code. SARE needs a folder of its own.'
  else if Moving and (Within(Dir, OldDir) or Within(OldDir, Dir)) then
    Result := 'SARE is installed in ' + OldDir + ' now. The new folder cannot be inside it or around it.'
  else if not CanWrite(Dir) then
    Result := 'SARE cannot save files in this folder.';
  if Result <> '' then
    Result := Result + #13#10#13#10 + 'Please pick another folder, for example D:\Games\SARE.';
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Problem: String;
begin
  Result := True;
  if CurPageID = wpSelectDir then begin
    Problem := FolderProblem(WizardDirValue);
    if Problem <> '' then begin
      SuppressibleMsgBox(Problem, mbError, MB_OK, IDOK);
      Result := False;
    end;
  end;
end;

{ Asks to close a SARE that runs from the folder it is about to leave. }
procedure RegisterExtraCloseApplicationsResources;
begin
  if Moving then begin
    RegisterExtraCloseApplicationsResource(False, OldDir + '\sa-launcher.exe');
    RegisterExtraCloseApplicationsResource(False, OldDir + '\sa-runtime.exe');
    RegisterExtraCloseApplicationsResource(False, OldDir + '\sa-server.exe');
  end;
end;

{ Whether Source needs no copy: Target is the same, or Source is a bundled file
  the player never changed. }
function Spare(Source, Target: String): Boolean;
var
  Hash: String;
begin
  Hash := GetSHA256OfFile(Source);
  Result := (Pos(Hash, String(OldBuild)) > 0) or (Hash = GetSHA256OfFile(Target));
end;

{ Moves everything in Source to Target, also to another drive. Never replaces a
  file in Target: what cannot be moved stays in Source. }
procedure MoveTree(Source, Target: String);
var
  Found: TFindRec;
  From, Dest: String;
begin
  ForceDirectories(Target);
  if FindFirst(Source + '\*', Found) then
    try
      repeat
        From := Source + '\' + Found.Name;
        Dest := Target + '\' + Found.Name;
        if (Found.Name = '.') or (Found.Name = '..') or (Found.Attributes and ReparsePoint <> 0) then
          Continue;
        if Found.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0 then
          MoveTree(From, Dest)
        else if FileExists(Dest) then begin
          if Spare(From, Dest) then
            DeleteFile(From);
        end else if FileCopy(From, Dest, True) then
          DeleteFile(From);
      until not FindNext(Found);
    finally
      FindClose(Found);
    end;
  RemoveDir(Source);
end;

procedure MoveOwn(Name: String);
var
  Found: TFindRec;
begin
  { A link the player made is left alone, like links further in. }
  if FindFirst(OldDir + '\' + Name, Found) then
    try
      if Found.Attributes and ReparsePoint = 0 then
        MoveTree(OldDir + '\' + Name, ExpandConstant('{app}\') + Name);
    finally
      FindClose(Found);
    end;
end;

{ The new install is complete: bring the player's worlds and mods, then remove
  the old programs. The old uninstaller must not run, since it would remove the
  new shortcuts and the new entry in Settings > Apps. }
procedure LeaveOldFolder;
var
  Marker: String;
  SameFolder: Boolean;
begin
  { Two names for one folder (a link or a mapped drive): nothing to move. }
  Marker := '\sare-setup-test';
  SameFolder := not SaveStringToFile(ExpandConstant('{app}') + Marker, 'test', False) or FileExists(OldDir + Marker);
  DeleteFile(ExpandConstant('{app}') + Marker);
  if SameFolder or not LoadStringFromFile(OldDir + '\sare-build.json', OldBuild) then
    Exit;

  MoveOwn('content');
  MoveOwn('mods');

  DelTree(OldDir + '\.sare-update', True, True, True);
  DelTree(OldDir + '\licenses', True, True, True);
  DelTree(OldDir + '\sa-*.exe', False, True, False);
  DelTree(OldDir + '\unins000.*', False, True, False);
  DelTree(OldDir + '\*.log', False, True, False);
  DeleteFile(OldDir + '\LICENSE');
  DeleteFile(OldDir + '\START-HERE.md');
  DeleteFile(OldDir + '\Cargo.lock');
  DeleteFile(OldDir + '\THIRD-PARTY-NOTICES.txt');
  DeleteFile(OldDir + '\sare-build.json');
  if not RemoveDir(OldDir) then
    SuppressibleMsgBox('SARE is now in ' + ExpandConstant('{app}') + '.' + #13#10#13#10 +
      'Some files could not be moved and are still in ' + OldDir + '. Look through them before you delete that folder.',
      mbInformation, MB_OK, IDOK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and Moving then
    LeaveOldFolder;
end;
