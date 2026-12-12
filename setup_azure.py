"""Inicializa Azure y registra al primer administrador con la webcam."""

import argparse
import os
import sys

import cv2
from dotenv import load_dotenv

from azure_service import AzureIdentityService


def capture_face() -> bytes:
    detector = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    camera = cv2.VideoCapture(0, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(0)
    if not camera.isOpened():
        camera.release()
        camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        camera.release()
        raise RuntimeError("No se pudo abrir la webcam.")
    stable = 0
    print("Mira a la webcam. La foto se tomará automáticamente. Pulsa Q para cancelar.")
    try:
        while True:
            ok, frame = camera.read()
            if not ok:
                raise RuntimeError("La webcam dejó de enviar imágenes.")
            faces = detector.detectMultiScale(
                cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY),
                scaleFactor=1.1, minNeighbors=5, minSize=(120, 120),
            )
            stable = stable + 1 if len(faces) == 1 else 0
            for x, y, w, h in faces:
                cv2.rectangle(frame, (x, y), (x + w, y + h), (245, 130, 32), 2)
            cv2.putText(
                frame, "Captura automatica" if len(faces) == 1 else "Muestra un solo rostro",
                (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2,
            )
            cv2.imshow("Registro inicial", frame)
            if stable >= 12:
                ok, encoded = cv2.imencode(".jpg", frame)
                if not ok:
                    raise RuntimeError("No se pudo guardar la captura.")
                return encoded.tobytes()
            if cv2.waitKey(40) & 0xFF in (ord("q"), ord("Q")):
                raise KeyboardInterrupt("Registro cancelado.")
    finally:
        camera.release()
        cv2.destroyAllWindows()


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Crear tabla SQL y grupo Face")
    commands.add_parser("init-sql", help="Crear la tabla SQL sin depender de Face")
    commands.add_parser("init-face", help="Crear el grupo Face sin depender de SQL")
    enroll = commands.add_parser("enroll-admin", help="Registrar el primer administrador")
    enroll.add_argument("--id", default="1622679")
    enroll.add_argument("--name", required=True)
    args = parser.parse_args()

    load_dotenv()
    service = AzureIdentityService.from_environment()
    if args.command == "init":
        service.initialize()
        print("Tabla SQL y grupo Face listos.")
        return
    if args.command == "init-face":
        service.initialize_face()
        print("Grupo Face listo.")
        return
    if args.command == "init-sql":
        service.initialize_sql()
        print("Tabla SQL lista.")
        return

    with service._connect() as connection:
        cursor = connection.cursor()
        cursor.execute("SELECT COUNT(*) FROM dbo.FaceUsers")
        if cursor.fetchone()[0] != 0:
            raise RuntimeError("Ya hay usuarios. El administrador inicial solo se crea con la tabla vacía.")
    image = capture_face()
    service.register(args.id, args.name, image, can_manage_users=True)
    print(f"Administrador {args.id} registrado.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        import re

        code = getattr(exc, "status_code", None)
        azure_error = getattr(exc, "error", None)
        azure_code = getattr(azure_error, "code", None)
        print(f"Error: {type(exc).__name__}")
        sqlstate = re.search(r"\b(?:0[0-9A-Z]{4}|2[0-9A-Z]{4}|4[0-9A-Z]{4}|HY[0-9A-Z]{3})\b", str(exc))
        if sqlstate:
            print(f"SQLSTATE: {sqlstate.group(0)}")
        detail = str(exc).lower()
        if "login failed" in detail or "inicio de sesión" in detail:
            print("Diagnóstico: credenciales SQL rechazadas.")
        elif "firewall" in detail or "ip address" in detail:
            print("Diagnóstico: la IP del equipo no tiene acceso al servidor SQL.")
        elif "timeout" in detail or "timed out" in detail:
            print("Diagnóstico: tiempo de conexión SQL agotado.")
        elif "certificate" in detail or "certificado" in detail:
            print("Diagnóstico: error de certificado TLS.")
        if code is not None:
            print(f"Estado HTTP: {code}")
        if azure_code is not None:
            print(f"Código Azure: {azure_code}")
        inner = getattr(azure_error, "innererror", None)
        inner_code = getattr(inner, "code", None)
        if inner_code is not None:
            print(f"Código interno Azure: {inner_code}")
        response = getattr(exc, "response", None)
        if response is not None:
            try:
                payload = response.json()
                nested = payload.get("error", {}).get("innererror", {})
                if nested.get("code"):
                    print(f"Código interno Azure: {nested['code']}")
            except (ValueError, AttributeError, TypeError):
                pass
        if azure_error is not None:
            message = str(getattr(azure_error, "message", ""))
            for secret in (os.getenv("AZURE_FACE_KEY"), os.getenv("AZURE_SQL_CONNECTION_STRING")):
                if secret:
                    message = message.replace(secret, "[oculto]")
            if message:
                print("Detalle Azure: " + message[:300])
        raise SystemExit(1)
