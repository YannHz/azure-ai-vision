"""Prepara el modo híbrido y registra al primer usuario con la webcam."""

import argparse
from pathlib import Path

import cv2
import numpy as np
from dotenv import load_dotenv

from hybrid_service import HybridIdentityService
from setup_azure import capture_face


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Crear tabla de referencias faciales en Azure SQL")
    commands.add_parser("check", help="Comprobar SQL y Azure Face Detect")
    enroll = commands.add_parser("enroll-admin", help="Registrar primer administrador")
    enroll.add_argument("--id", default="1622679")
    enroll.add_argument("--name", required=True)
    enroll.add_argument("--image", type=Path, help="Foto propia JPG/PNG si no hay webcam")
    check = commands.add_parser("verify-image", help="Probar acceso con otra foto propia")
    check.add_argument("--id", default="1622679")
    check.add_argument("--image", type=Path, required=True)
    args = parser.parse_args()

    load_dotenv()
    service = HybridIdentityService.from_environment()
    if args.command == "init":
        service.initialize()
        print("Tabla de reconocimiento facial lista en Azure SQL.")
        return
    if args.command == "check":
        with service._connect() as connection:
            cursor = connection.cursor()
            cursor.execute("SELECT COUNT(*) FROM dbo.HybridFaceUsers")
            count = cursor.fetchone()[0]
        ok, blank = cv2.imencode(".jpg", np.full((512, 512, 3), 255, dtype=np.uint8))
        if not ok:
            raise RuntimeError("No se pudo preparar la comprobación de Face Detect.")
        faces = service.face.detect(
            blank.tobytes(), detection_model="detection_03",
            recognition_model="recognition_04", return_face_id=False,
        )
        print(f"Azure SQL conectado. Usuarios registrados: {count}.")
        print(f"Azure Face Detect conectado. Rostros en imagen vacía: {len(faces)}.")
        return
    if args.command == "verify-image":
        result = service.verify(args.id, args.image.read_bytes())
        print("ACCESO PERMITIDO" if result.permitted else "ACCESO NO PERMITIDO")
        if not result.permitted:
            raise SystemExit(2)
        return

    with service._connect() as connection:
        cursor = connection.cursor()
        cursor.execute("SELECT COUNT(*) FROM dbo.HybridFaceUsers")
        if cursor.fetchone()[0] != 0:
            raise RuntimeError("El administrador inicial solo puede crearse con la tabla vacía.")
    image = args.image.read_bytes() if args.image else capture_face()
    service.register(args.id, args.name, image, can_manage_users=True)
    print(f"Administrador {args.id} registrado.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Error: {type(exc).__name__}")
        if isinstance(exc, ValueError):
            print(str(exc))
        elif getattr(exc, "status_code", None) is not None:
            print(f"Estado HTTP: {exc.status_code}")
            response = getattr(exc, "response", None)
            if response is not None:
                try:
                    nested = response.json().get("error", {}).get("innererror", {})
                    if nested.get("code"):
                        print(f"Código Azure: {nested['code']}")
                except (ValueError, AttributeError, TypeError):
                    pass
        raise SystemExit(1)
