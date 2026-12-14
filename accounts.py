"""Cliente público de Supabase. La sesión dura hasta salir de Orbit."""
import base64
import hashlib
import json
import os
import re
import secrets
import time
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from PySide6.QtCore import QThread, Signal

URL = os.getenv("ORBIT_SUPABASE_URL","").rstrip("/")
KEY = os.getenv("ORBIT_PUBLISHABLE_KEY","")
ENABLED = bool(re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co",URL) and KEY.startswith("sb_publishable_"))
CALLBACK = "http://127.0.0.1:49528/orbit"

def api(route,data=None,token=None,method=None):
    if not ENABLED:
        raise ValueError("El servicio de cuentas está pendiente de configuración.")
    headers = {"apikey":KEY,"Content-Type":"application/json"}
    if token:
        headers["Authorization"] = "Bearer "+token
    req = Request(URL+route,None if data is None else json.dumps(data).encode(),headers,method=method)
    try:
        with urlopen(req,timeout=12) as resp:
            return json.loads(resp.read() or b"null")
    except HTTPError as exc:
        raise ValueError(f"Solicitud rechazada ({exc.code}). Revisa el código o inicia sesión de nuevo.") from None

def oauth(provider,stop):
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    query = urlencode(dict(provider=provider,redirect_to=CALLBACK,code_challenge=challenge,code_challenge_method="s256"))
    class Redirect(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def do_GET(self):
            url = urlsplit(self.path)
            if url.path!="/orbit":
                self.send_error(404)
                return
            self.server.code = parse_qs(url.query).get("code",[""])[0]
            self.send_response(200)
            self.send_header("Content-Type","text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("Vuelve a Orbit para comprobar el inicio de sesión.".encode())
    with HTTPServer(("127.0.0.1",49528),Redirect) as server:
        server.code = None
        server.timeout = .25
        server.socket.settimeout(.25)
        server.RequestHandlerClass.timeout = 3
        if not webbrowser.open(URL+"/auth/v1/authorize?"+query):
            raise ValueError("No se pudo abrir el navegador.")
        limit = time.monotonic()+150
        while server.code is None and not stop() and time.monotonic()<limit:
            server.handle_request()
        if not server.code:
            raise ValueError("Inicio de sesión cancelado o caducado.")
        return api("/auth/v1/token?grant_type=pkce",dict(auth_code=server.code,code_verifier=verifier))

class AccountTask(QThread):
    result = Signal(str,object)

    def run(self):
        action,arg,session = self.args
        try:
            if action=="send":
                api("/auth/v1/otp",dict(email=arg,create_user=True))
                value = "Introduce el código que recibiste por correo."
            elif action=="logout":
                api("/auth/v1/logout?scope=local",{},session["access_token"])
                value = None
            else:
                if action=="refresh":
                    session = api("/auth/v1/token?grant_type=refresh_token",dict(refresh_token=arg))
                elif action=="verify":
                    session = api("/auth/v1/verify",dict(email=arg[0],token=arg[1],type="email"))
                elif action in ("google","github"):
                    session = oauth(action,self.isInterruptionRequested)
                token = session["access_token"]
                route = "/rest/v1/orbit_news"
                if action=="news":
                    if arg:
                        api(route,{"user_id":session["user"]["id"]},token)
                    else:
                        api(route+"?user_id=eq."+session["user"]["id"],None,token,"DELETE")
                session = dict(session,news=bool(api(route+"?select=user_id",token=token)))
                value = session
            self.result.emit(action,value)
        except ValueError as exc:
            self.result.emit("error",str(exc))
        except Exception:
            self.result.emit("error","No se pudo conectar. Revisa la red y la configuración del servicio.")
