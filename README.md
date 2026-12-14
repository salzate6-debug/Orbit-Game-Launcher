# Orbit • Game Launcher

**Una biblioteca local para tus juegos de Windows.** Reúne títulos de distintas tiendas, personaliza sus portadas y consulta el tiempo de cada partida. Puedes empezar como invitado sin crear una cuenta.

[Descargar desde Releases](https://github.com/salzate6-debug/Orbit-Game-Launcher/releases) · [Guía de instalación](INSTALADOR.md) · [Cuentas opcionales](CUENTAS.md) · [Licencia MIT](LICENSE)

## Instalación rápida

1. En Windows 10 u 11 de 64 bits, abre [Releases](https://github.com/salzate6-debug/Orbit-Game-Launcher/releases) y elige la versión que quieras instalar.
2. Descarga **OrbitLauncher_Setup.exe** para instalar Orbit con accesos directos o **OrbitLauncher.exe** para ejecutarlo sin instalación. Ninguna opción requiere Python.
3. Abre Orbit y selecciona **Continuar como invitado** o inicia sesión. Con la biblioteca vacía, el escaneo comienza automáticamente.
4. Pulsa **Revisar resultados** y marca solo los juegos que reconozcas. También puedes elegir **Agregar juego** y seleccionar un ejecutable o un acceso directo.

Ambas opciones guardan los datos en `%LOCALAPPDATA%\OrbitLauncher\`. El ejecutable portátil utiliza el perfil de Windows del equipo donde lo abres. Para trasladar la biblioteca a otro PC, exporta una copia.

## Qué puedes hacer

| Función | Uso |
| --- | --- |
| Descubrimiento | Busca en el Registro de Windows, Steam, Epic, Xbox, GOG y las carpetas que agregues. Activa el escaneo automático en Configuración. |
| Biblioteca | Organiza por categorías, favoritos y juegos recientes. Busca por nombre u ordena por horas jugadas. |
| Portadas | Carga miniaturas visibles bajo demanda. Busca portadas en Steam y Microsoft o permite asignar imágenes locales PNG, JPG y WebP. |
| Lanzamiento | Abre archivos EXE, LNK y URL compatibles, además de enlaces de Steam y Epic. Respeta argumentos y directorio de trabajo. |
| Sesiones | Sigue procesos hijos, lanzadores intermedios y ejecutables del directorio del juego. Muestra el cronómetro en la ficha y la bandeja. Guarda el tiempo periódicamente y al finalizar. |
| Personalización | Elige tema, color de acento, tamaño de tarjeta y comportamiento de la ventana durante la partida. |

Si el juego usa un lanzador intermedio, abre **Editar juego → Proceso o carpeta a vigilar** y elige el ejecutable real. Puedes ajustar el margen de espera para detectar el relevo entre procesos. Orbit registra una partida a la vez. La detección depende de los permisos de Windows y de cómo arranque cada juego.

### Navegación

| Atajo | Acción |
| --- | --- |
| `Ctrl + F` | Enfocar la búsqueda |
| `Esc` | Limpiar la búsqueda o cerrar la vista activa |
| `Enter` | Abrir la ficha seleccionada o jugar desde la ficha |
| `F5` | Buscar juegos nuevos |
| Clic derecho | Jugar, cambiar favorito, categoría o portada, editar, abrir la carpeta o quitar el juego |

### Capturas

[Galería de capturas](docs/screenshots/) · Biblioteca, detalle de juego y respaldos.

<!-- Activa cada imagen al añadir su PNG al repositorio.
![Biblioteca de Orbit](docs/screenshots/biblioteca.png)
![Ficha del juego](docs/screenshots/detalle.png)
![Respaldo de datos](docs/screenshots/respaldo.png)
-->

## Datos, cuentas y respaldos

- Los perfiles locales y el modo invitado funcionan sin conexión. Los perfiles del mismo usuario de Windows comparten la biblioteca. Las búsquedas de portadas pueden enviar el nombre del juego a los servicios externos.
- La biblioteca se guarda en `library.sqlite`. Las portadas se guardan en `assets\covers\` y los registros rotativos en `logs\orbit.log`, dentro de la carpeta de datos del usuario. Desinstalar Orbit conserva esos datos.
- En **Configuración → Respaldo de datos** puedes crear o restaurar un ZIP de la biblioteca y sus portadas. La restauración reemplaza la biblioteca actual tras validarla y pedir confirmación. El ZIP contiene rutas y argumentos sin cifrar. Usa solo copias de confianza. Los juegos instalados, sus partidas guardadas y las credenciales se gestionan por separado.
- El registro por correo y el acceso con Google o GitHub requieren un proyecto Supabase configurado. Consulta [CUENTAS.md](CUENTAS.md). [La plantilla de entorno](.env.example) enumera los nombres de las variables. Orbit lee el entorno del proceso y no carga archivos `.env` automáticamente. Las claves privadas de servidor y SMTP pertenecen únicamente al servidor del boletín.

## Actualizaciones integradas

A partir de Orbit 1.1.0, al arrancar se consulta en segundo plano la [última versión estable de GitHub](https://github.com/salzate6-debug/Orbit-Game-Launcher/releases/latest). La petición no incluye tu biblioteca ni tus datos de cuenta. También puedes abrir **Configuración → Buscar actualizaciones**. Si usas 1.0.0 descarga el instalador de 1.1.0 manualmente la primera vez.

Cuando haya una versión superior, abre el aviso de la biblioteca para leer las notas. **Actualizar ahora** descarga el instalador oficial en una subcarpeta temporal. Puedes cancelar mientras se descarga. Orbit comprueba la ruta de publicación, el tamaño y el SHA-256 que comunica GitHub, abre el asistente y cierra el launcher. Completa la instalación en la misma ubicación y con el mismo tipo de instalación. Si utilizas un ejecutable portátil, el asistente instala una copia independiente. Para mantener el formato portátil descarga el nuevo ejecutable de Releases.

Termina la partida y espera a que termine el escaneo antes de actualizar. Si falla la conexión o GitHub limita las consultas, puedes seguir usando Orbit y reintentar desde Configuración.

## Desarrollo en Windows

Usa Python 3.11 o posterior de 64 bits. La compilación automatizada utiliza Python 3.14. Desde PowerShell, en la raíz del proyecto, ejecuta lo siguiente.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

Para probar y compilar, cierra la aplicación de desarrollo y ejecuta estos comandos.

```powershell
python -m unittest discover -v
.\build.bat
```

El script instala las dependencias en `.venv`, genera los iconos, compila con `OrbitLauncher.spec` y verifica el arranque y los recursos. Con [Inno Setup 6](https://jrsoftware.org/isdl.php) instalado también genera el asistente de instalación.

| Archivo | Resultado |
| --- | --- |
| `dist\OrbitLauncher.exe` | Ejecutable único de PyInstaller, sin consola |
| `installer_output\OrbitLauncher_Setup.exe` | Instalador de Windows |

Si solo necesitas regenerar el instalador, usa `.\build.bat --solo-instalador`. Consulta [INSTALADOR.md](INSTALADOR.md) para cambiar la ruta del compilador o la versión local.

## Publicar una versión

El [flujo de publicación](.github/workflows/release.yml) se activa al subir una etiqueta `vX.Y.Z`. Actualiza el archivo VERSION con la versión numérica sin prefijo y confirma los cambios en main antes de crear la etiqueta. La compilación se detiene si el tag y el contenido de VERSION no coinciden.

```powershell
git tag v1.1.0
git push origin v1.1.0
```

GitHub Actions ejecuta las pruebas en Windows, verifica el portable y compila el instalador con la versión de la etiqueta. Si todo termina correctamente, un segundo trabajo publica ambos ejecutables en Releases. Utiliza el token automático de GitHub y solo ese trabajo recibe permiso de escritura. Mantén protegidas las etiquetas de publicación y revisa los cambios del workflow antes de etiquetar.

## Licencias

El código de Orbit se distribuye bajo la [licencia MIT](LICENSE). La tipografía Inter mantiene su [licencia SIL Open Font License](assets/OFL.txt). Las marcas, imágenes de juegos y componentes de terceros conservan sus respectivas licencias.
