# Configuración y cuentas de Orbit

## Acceso en el equipo

Elige Registrarse para crear un usuario local con nombre y contraseña de ocho caracteres o más. Se guarda un resumen scrypt con sal aleatoria. Al activar Recordar sesión, Orbit protege el dato de sesión mediante DPAPI en el usuario de Windows. Al reabrir aparece Continuar como… junto al formulario de acceso y la opción para invitados. Cerrar sesión o elegir invitado elimina el recuerdo. Sin sesión guardada se muestra el acceso en cada inicio.

La cuenta local es distinta del registro por correo. No envía correos ni requiere Internet. Al compartir el mismo usuario de Windows también se comparten los juegos, la personalización y el historial. Este perfil no limita el acceso a los archivos del equipo.

La pestaña Apariencia guarda el tema y el color en SQLite. Cuenta Orbit permite elegir un nombre de perfil local. Este nombre no protege ni separa bibliotecas. Los juegos y sus rutas permanecen en el PC. No se sincronizan con Supabase.

## Activar el registro en línea

1. Crea un proyecto Supabase para Orbit y ejecuta supabase.sql una vez en SQL Editor. Aplica las políticas de acceso antes de habilitar el cliente.
2. Habilita el proveedor de correo y el registro de usuarios. Configura SMTP en Supabase. Incluye {{ .Token }} en las plantillas de confirmación de registro y enlace mágico para enviar un código. El primer acceso verificado crea la cuenta.
3. Habilita Google y GitHub en Auth. Registra las aplicaciones OAuth con cada proveedor usando la URL de retorno de Supabase que muestra su panel. Guarda las credenciales privadas de los proveedores solo allí.
4. En la lista de redirecciones de Supabase agrega exactamente http://127.0.0.1:49528/orbit para el retorno al cliente mediante PKCE.
5. Define ORBIT_SUPABASE_URL con la URL HTTPS del proyecto y ORBIT_PUBLISHABLE_KEY con su clave pública sb_publishable_ en el entorno del proceso de Orbit y reinicia el launcher. Esta versión requiere esas dos variables en cada instalación. Al recordar la sesión, el cliente conserva el token de renovación protegido por Windows y trata de renovarlo al arrancar. Si caduca durante el uso, vuelve a entrar.
6. Prueba el código de correo y el retorno desde el navegador con cuentas de prueba. Comprueba que dos usuarios distintos solo vean su propia suscripción. El inicio social espera hasta 150 segundos.

## Boletines

La suscripción está desmarcada por defecto. Un usuario conectado puede activarla o cancelarla desde Cuenta Orbit. Estos cambios son inmediatos. El correo de autenticación y los boletines son independientes.

newsletter.py es una utilidad administrativa separada. No está dentro del ejecutable. En un servidor privado define ORBIT_SUPABASE_URL, ORBIT_SERVER_KEY (clave secreta sb_secret_ de Supabase), SMTP_HOST, SMTP_USER, SMTP_PASSWORD y SMTP_FROM. Utiliza SMTP sobre TLS en el puerto 465. Nunca distribuyas esas variables privadas con el cliente.

Para ver el mensaje sin acceder a la red ejecuta python newsletter.py "Novedades de Orbit" novedades.txt con un archivo UTF-8. Para publicar explícitamente añade --send. El envío se hace por separado a cada cuenta verificada suscrita. No hay programación automática ni deduplicación entre ejecuciones. Si un envío se interrumpe, revisa los mensajes entregados antes de repetirlo.

Documentación de referencia de Supabase
- [Códigos por correo](https://supabase.com/docs/guides/auth/auth-email-passwordless)
- [PKCE](https://supabase.com/docs/guides/auth/sessions/pkce-flow)
- [Google](https://supabase.com/docs/guides/auth/social-login/auth-google)
- [GitHub](https://supabase.com/docs/guides/auth/social-login/auth-github)

La fuente Inter se incluye bajo la licencia de assets/OFL.txt.
