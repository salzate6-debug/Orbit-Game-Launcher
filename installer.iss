; Orbit Game Launcher — instalador x64 para Inno Setup 6.3 o posterior.
; La aplicación y el asistente comparten el mismo archivo de versión.
#define VersionHandle FileOpen(SourcePath + "VERSION")
#define OrbitVersion FileRead(VersionHandle)
#expr FileClose(VersionHandle)
#define Product "Orbit Game Launcher"
#define Binary "OrbitLauncher.exe"
#define AppIdentity "Orbit.GameLauncher.Desktop"
#define Payload "dist\OrbitLauncher.exe"
#if !FileExists(SourcePath + Payload)
  #error "No se encuentra dist\OrbitLauncher.exe. Ejecuta build.bat primero."
#endif
#if FileExists(AddBackslash(CompilerPath) + "Languages\Spanish.isl")
  #define SpanishAvailable
#endif

[Setup]
; Mantener el mismo AppId en versiones posteriores para permitir actualizaciones.
AppId={{45C30811-F76D-4DC2-A754-AE823550E886}
AppName={#Product}
AppVersion={#OrbitVersion}
AppPublisher=Orbit
VersionInfoVersion={#OrbitVersion}
VersionInfoProductName={#Product}
VersionInfoCompany=Orbit
VersionInfoDescription=Instalador de {#Product}
DefaultDirName={autopf}\{#Product}
DefaultGroupName={#Product}
DisableProgramGroupPage=yes
DisableDirPage=no
AllowNoIcons=yes
; Por defecto, instalación privada. Solo la opción para todos requiere elevación.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
SetupIconFile=assets\orbit.ico
UninstallDisplayIcon={app}\{#Binary}
UninstallDisplayName={#Product}
Uninstallable=yes
CloseApplications=no
RestartApplications=no
Compression=lzma2/ultra64
SolidCompression=yes
OutputDir=installer_output
OutputBaseFilename=OrbitLauncher_Setup

[Languages]
; Se selecciona el español al compilar. Si falta su traducción se usa Default.isl.
#ifdef SpanishAvailable
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
#else
Name: "english"; MessagesFile: "compiler:Default.isl"
#endif

[CustomMessages]
#ifdef SpanishAvailable
OrbitDesktop=Crear un acceso directo en el Escritorio
OrbitLaunch=Ejecutar Orbit Game Launcher
#else
OrbitDesktop=Create a desktop shortcut
OrbitLaunch=Run Orbit Game Launcher
#endif

[Tasks]
; Activa en la primera instalación. En actualizaciones se conserva la elección previa.
Name: "desktopicon"; Description: "{cm:OrbitDesktop}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; El paquete PyInstaller ya contiene Qt, la fuente, el logotipo y el icono.
; El nombre de destino cambia sin alterar los bytes del ejecutable.
Source: "{#Payload}"; DestDir: "{app}"; DestName: "{#Binary}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#Product}"; Filename: "{app}\{#Binary}"; WorkingDir: "{app}"; IconFilename: "{app}\{#Binary}"; IconIndex: 0; AppUserModelID: "{#AppIdentity}"
Name: "{autodesktop}\{#Product}"; Filename: "{app}\{#Binary}"; WorkingDir: "{app}"; IconFilename: "{app}\{#Binary}"; IconIndex: 0; AppUserModelID: "{#AppIdentity}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#Binary}"; WorkingDir: "{app}"; Description: "{cm:OrbitLaunch}"; Flags: postinstall nowait skipifsilent

; Inno registra los archivos y accesos que instala para retirarlos al desinstalar.
; No usar UninstallDelete sobre {app} ni {localappdata}\OrbitLauncher.
; El historial, la configuración, las cuentas y las portadas pertenecen al usuario.


[Code]
// Inno Setup 6 usa un proceso de 32 bits, incluso en modo de instalación x64.
// PROCESSENTRY32W tiene 9 campos de 32 bits seguidos de 260 caracteres UTF-16.
type
  TOrbitEntry = record
    Size, Usage, PID, Heap, ModuleID, Threads, ParentPID, Priority, Flags: Cardinal;
    FileName: array[0..259] of Char;
  end;
  TOrbitPID = record
    PID, ParentPID: Cardinal;
  end;
  TOrbitList = array of TOrbitPID;

const
  OrbitRegKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{45C30811-F76D-4DC2-A754-AE823550E886}_is1';
  QueryOnly = $1000;
  TerminateRight = $0001;
  SnapProcesses = 2;
  NextWindow = 2;
  MsgClose = $0010;

function Snapshot(Flags, PID: Cardinal): THandle;
  external 'CreateToolhelp32Snapshot@kernel32.dll stdcall';
function FirstProcess(Snap: THandle; var Entry: TOrbitEntry): Boolean;
  external 'Process32FirstW@kernel32.dll stdcall';
function NextProcess(Snap: THandle; var Entry: TOrbitEntry): Boolean;
  external 'Process32NextW@kernel32.dll stdcall';
function OpenOrbit(Access: Cardinal; Inherit: Boolean; PID: Cardinal): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function ImagePath(Proc: THandle; Flags: Cardinal; Buffer: String; var Count: Cardinal): Boolean;
  external 'QueryFullProcessImageNameW@kernel32.dll stdcall';
function CloseNative(H: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';
function EndOrbit(Proc: THandle; ExitCode: Cardinal): Boolean;
  external 'TerminateProcess@kernel32.dll stdcall';
function TopWindow(Parent: HWND): HWND;
  external 'GetTopWindow@user32.dll stdcall';
function OtherWindow(W: HWND; Direction: Cardinal): HWND;
  external 'GetWindow@user32.dll stdcall';
function WindowPID(W: HWND; var PID: Cardinal): Cardinal;
  external 'GetWindowThreadProcessId@user32.dll stdcall';
function WindowTitle(W: HWND; Text: String; Count: Integer): Integer;
  external 'GetWindowTextW@user32.dll stdcall';
function ProbeFile(Name: String; Access, Share, Security, Creation, Flags, Template: Cardinal): THandle;
  external 'CreateFileW@kernel32.dll stdcall';

function SameBinary(H: THandle; const Target: String): Boolean;
var
  Path: String;
  Count: Cardinal;
begin
  Count := 32768;
  SetLength(Path, Count);
  Result := ImagePath(H, 0, Path, Count);
  if Result then
    Result := CompareText(Copy(Path, 1, Count), Target) = 0;
end;

function OrbitProcesses(const Target: String; var Items: TOrbitList): Boolean;
var
  Snap, Proc: THandle;
  Entry: TOrbitEntry;
  I, N: Integer;
  Name: String;
  More: Boolean;
begin
  Result := False;
  SetArrayLength(Items, 0);
  Snap := Snapshot(SnapProcesses, 0);
  if Snap = THandle(-1) then Exit;
  try
    Entry.Size := SizeOf(Entry);
    More := FirstProcess(Snap, Entry);
    while More do begin
      Name := '';
      for I := 0 to 259 do begin
        if Entry.FileName[I] = #0 then Break;
        Name := Name + Entry.FileName[I];
      end;
      if CompareText(Name, '{#Binary}') = 0 then begin
        Proc := OpenOrbit(QueryOnly, False, Entry.PID);
        if Proc <> 0 then begin
          try
            if SameBinary(Proc, Target) then begin
              N := GetArrayLength(Items);
              SetArrayLength(Items, N+1);
              Items[N].PID := Entry.PID;
              Items[N].ParentPID := Entry.ParentPID;
            end;
          finally
            CloseNative(Proc);
          end;
        end;
      end;
      More := NextProcess(Snap, Entry);
    end;
    Result := DLLGetLastError = 18;  // ERROR_NO_MORE_FILES
  finally
    CloseNative(Snap);
  end;
end;

function IncludesPID(const Items: TOrbitList; PID: Cardinal): Boolean;
var I: Integer;
begin
  Result := False;
  for I := 0 to GetArrayLength(Items)-1 do
    if Items[I].PID = PID then begin
      Result := True;
      Exit;
    end;
end;

procedure AskOrbitToClose(const Items: TOrbitList);
var
  W, Following: HWND;
  PID: Cardinal;
  Text: String;
  I, N: Integer;
begin
  // Solo las ventanas de acceso y biblioteca. No cerrar procesos de los juegos.
  // PostMessage permite que Qt procese WM_CLOSE sin bloquear al instalador.
  W := TopWindow(0);
  for I := 1 to 8192 do begin
    if W = 0 then Break;
    Following := OtherWindow(W, NextWindow);
    PID := 0;
    WindowPID(W, PID);
    if IncludesPID(Items, PID) then begin
      SetLength(Text, 256);
      N := WindowTitle(W, Text, 256);
      Text := Copy(Text, 1, N);
      if (Text = 'Orbit  •  Game Launcher') or (Text = 'Orbit • Acceso') then begin
        Log(Format('Orbit: solicitud WM_CLOSE al PID %d.', [PID]));
        PostMessage(W, MsgClose, 0, 0);
      end;
    end;
    W := Following;
  end;
end;

function Available(const Target: String): Boolean;
var H: THandle;
begin
  Result := not FileExists(Target);
  if Result then Exit;
  // Ni un PID inaccesible ni un bloqueo ajeno deben pasar por archivo libre.
  H := ProbeFile(Target, $80000000, 0, 0, 3, 0, 0);
  Result := H <> THandle(-1);
  if Result then CloseNative(H);
end;

function WaitForOrbit(const Target: String; var Items: TOrbitList): Boolean;
var I: Integer;
begin
  Result := False;
  for I := 0 to 24 do begin
    if I > 0 then Sleep(200);
    if not OrbitProcesses(Target, Items) then Exit;
    if GetArrayLength(Items) = 0 then begin
      if Available(Target) then begin
        Result := True;
        Exit;
      end;
    end else if (I = 0) or (I = 10) then
      AskOrbitToClose(Items);
  end;
end;

procedure ForceConfirmed(const Target: String; const Items: TOrbitList);
var
  I, J: Integer;
  H: THandle;
  Parent: Boolean;
begin
  // PyInstaller onefile crea un proceso supervisor. Dejarlo retirar _MEI al
  // salir el hijo. Nunca usar terminación recursiva ni por nombre global.
  for I := 0 to GetArrayLength(Items)-1 do begin
    Parent := False;
    for J := 0 to GetArrayLength(Items)-1 do
      if Items[J].ParentPID = Items[I].PID then Parent := True;
    if not Parent then begin
      H := OpenOrbit(QueryOnly or TerminateRight, False, Items[I].PID);
      if H <> 0 then begin
        try
          if SameBinary(H, Target) then begin
            Log(Format('Orbit: cierre autorizado del PID %d.', [Items[I].PID]));
            EndOrbit(H, 1);
          end;
        finally
          CloseNative(H);
        end;
      end;
    end;
  end;
end;

function EnsureClosed(const Folder: String; Silent: Boolean): Boolean;
var
  Target: String;
  Items: TOrbitList;
  Choice: Integer;
begin
  Target := ExpandFileName(AddBackslash(Folder) + '{#Binary}');
  Log('Orbit: comprobando ' + Target);
  Result := WaitForOrbit(Target, Items);
  if Result then Exit;
  Log('Orbit: archivo ocupado o proceso sin cerrar. No se modificarán archivos.');
  if Silent then Exit;
  Choice := TaskDialogMsgBox('OrbitLauncher.exe está en uso',
    'Si estás jugando, guarda la partida. También puedes salir desde el icono de Orbit en la bandeja y reintentar.' + #13#10#13#10 + Target, mbConfirmation, MB_OKCANCEL, ['Cerrar Orbit automáticamente y continuar', 'Cancelar'], 0);
  if Choice <> IDOK then Exit;
  Result := WaitForOrbit(Target, Items);
  if Result then Exit;
  if GetArrayLength(Items) > 0 then begin
    if MsgBox('Orbit no responde al cierre normal. ¿Quieres forzar su cierre?' + #13#10 + 'Podrías perder cambios o tiempo de juego pendientes. El juego no se cerrará.',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2) <> IDYES then Exit;
    ForceConfirmed(Target, Items);
    Result := WaitForOrbit(Target, Items);
  end;
  if not Result then
    MsgBox('No se pudo liberar OrbitLauncher.exe. Cierra Orbit manualmente y vuelve a intentarlo.',
      mbError, MB_OK);
end;

function InitializeSetup(): Boolean;
var Folder: String;
begin
  // {app} aún no se ha fijado. Dar prioridad a /DIR y a la instalación previa.
  Folder := ExpandConstant('{param:DIR|}');
  if Folder = '' then
    RegQueryStringValue(HKA, OrbitRegKey, 'Inno Setup: App Path', Folder);
  if Folder = '' then Folder := ExpandConstant('{autopf}\{#Product}');
  Result := EnsureClosed(Folder, WizardSilent);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  // Repetir justo antes de la copia con la carpeta definitiva del asistente.
  if CurStep = ssInstall then
    if not EnsureClosed(ExpandConstant('{app}'), WizardSilent) then Abort;
end;

function InitializeUninstall(): Boolean;
begin
  Result := EnsureClosed(ExpandConstant('{app}'), UninstallSilent);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    if not EnsureClosed(ExpandConstant('{app}'), UninstallSilent) then Abort;
end;
