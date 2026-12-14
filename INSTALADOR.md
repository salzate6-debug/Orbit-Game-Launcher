# Orbit Game Launcher · Instalador para Windows x64

Para distribuir Orbit basta con compartir installer_output\OrbitLauncher_Setup.exe. El equipo de destino no necesita Python, PyInstaller ni Inno Setup.

## Generación

Usa Inno Setup 6.3 o posterior de la serie 6. Se probó con 6.7.4. Descarga oficial en https://jrsoftware.org/isdl.php. Para una copia portátil puedes definir ISCC con la ruta completa a ISCC.exe antes de ejecutar el script.

- build.bat prepara Python, genera el ejecutable mediante PyInstaller, lo verifica y compila installer.iss.
- build.bat --solo-instalador usa dist\OrbitLauncher.exe tal cual. Si descargaste solo las fuentes, copia allí el ejecutable ya compilado o ejecuta build.bat sin parámetros.
- build.bat --con-acceso añade un acceso de desarrollo al ejecutable de dist. Por defecto los accesos se crean al instalar, para evitar que apunten a una carpeta de compilación.
- Si falta Inno Setup se conserva dist\OrbitLauncher.exe. Un instalador de una ejecución anterior no se actualiza en ese caso.

Para cambiar la versión edita VERSION en la raíz del proyecto (por ejemplo, 1.1.0) y recompila con build.bat. PyInstaller incorpora el archivo y el preprocesador de Inno Setup lo lee al compilar. Mantén AppId entre versiones. Si usas --solo-instalador, el ejecutable existente debe corresponder a VERSION.

## Instalación

La opción por usuario instala en la carpeta de programas del perfil y no requiere elevación. La opción para todos los usuarios utiliza Program Files y requiere permisos de administrador. El archivo instalado se llama OrbitLauncher.exe. El acceso del Escritorio está preseleccionado y puede desmarcarse. Si ya existe un enlace con el mismo nombre a la versión portátil, la instalación puede reemplazarlo.

La opción de ejecutar Orbit se ofrece al finalizar la instalación interactiva. Al desinstalar desde Aplicaciones instaladas, Inno elimina los archivos y enlaces que registró. Los datos personales de %LOCALAPPDATA%\OrbitLauncher permanecen disponibles para una reinstalación.


## Cierre de Orbit al instalar o desinstalar (1.0.1)

La comprobación solo afecta a OrbitLauncher.exe en la carpeta de instalación. No cierra otras copias portátiles ubicadas en carpetas diferentes. Al iniciar se consulta /DIR, el registro de instalación o la ubicación predeterminada. Antes de cambiar los archivos se verifica la ruta definitiva.

El asistente solicita el cierre normal y espera unos cinco segundos. Si Orbit continúa activo, puedes cancelar, salir manualmente desde la bandeja o elegir Cerrar Orbit automáticamente y continuar. El instalador reintenta el cierre normal. Si sigue abierto, forzarlo requiere una segunda confirmación explícita. Puede perderse tiempo de juego pendiente. Se vuelve a comprobar el proceso y el bloqueo del archivo antes de continuar.

Para probarlo, instala Orbit y ábrelo desde el menú Inicio. Deja abierta la ventana de acceso y vuelve a ejecutar el instalador. Comprueba que Orbit se cierra antes de la copia. Repite la prueba desde Aplicaciones instaladas al desinstalar. Si Orbit está en la bandeja durante una partida, cancela el asistente si prefieres finalizarla primero.

Los modos /SILENT y /VERYSILENT nunca fuerzan el cierre. Si el proceso no sale o el archivo está bloqueado, la operación se interrumpe. Usa /LOG="ruta absoluta al archivo de registro" y busca las entradas Orbit: para el diagnóstico.
