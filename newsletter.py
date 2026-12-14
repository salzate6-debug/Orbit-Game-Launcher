"""Solo para el administrador en un servidor de confianza. No importar en Orbit."""
import argparse
import json
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from urllib.request import Request, urlopen

def recipients():
    url = os.environ["ORBIT_SUPABASE_URL"].rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co",url):
        raise ValueError("URL de Supabase inválida")
    offset = 0
    while True:
        request = Request(f"{url}/rest/v1/rpc/orbit_recipients?order=email.asc&limit=500&offset={offset}",
                          headers={"apikey":os.environ["ORBIT_SERVER_KEY"]})
        with urlopen(request,timeout=20) as response:
            rows = json.load(response)
        if not rows:
            break
        yield from (r["email"] for r in rows)
        offset += len(rows)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("subject")
    parser.add_argument("file",type=Path)
    parser.add_argument("--send",action="store_true")
    args = parser.parse_args()
    body = args.file.read_text(encoding="utf-8-sig").strip()
    if not body:
        parser.error("Falta el contenido")
    body += "\n\nRecibes este correo por tu suscripción a Orbit. Para cancelarla, abre Configuración > Cuenta Orbit y desmarca las novedades."
    if not args.send:
        print("Vista previa local",args.subject,body,sep="\n")
        return
    addresses = sorted(set(recipients()))
    with smtplib.SMTP_SSL(os.environ["SMTP_HOST"],465,context=ssl.create_default_context(),timeout=20) as smtp:
        smtp.login(os.environ["SMTP_USER"],os.environ["SMTP_PASSWORD"])
        for address in addresses:
            msg = EmailMessage()
            msg["From"] = os.environ["SMTP_FROM"]
            msg["To"] = address
            msg["Subject"] = args.subject
            msg.set_content(body)
            smtp.send_message(msg)
    print("Mensajes enviados",len(addresses))

if __name__=="__main__":
    main()
