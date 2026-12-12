"""Azure SQL + Azure AI Face. No almacena imágenes ni credenciales biométricas locales."""

from __future__ import annotations

import os
from dataclasses import dataclass

import mssql_python
from azure.ai.vision.face import FaceAdministrationClient, FaceClient
from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import ResourceNotFoundError

from services import AuthResult, ServiceNotConfigured


SCHEMA = """
IF OBJECT_ID(N'dbo.FaceUsers', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.FaceUsers (
        user_id CHAR(7) NOT NULL PRIMARY KEY,
        display_name NVARCHAR(120) NOT NULL,
        face_person_id UNIQUEIDENTIFIER NOT NULL UNIQUE,
        can_manage_users BIT NOT NULL DEFAULT 0,
        active BIT NOT NULL DEFAULT 1,
        created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
    );
END
"""


@dataclass(frozen=True)
class AzureConfig:
    face_endpoint: str
    face_key: str
    sql_connection: str
    group_id: str = "bcp-acceso-academico"

    @classmethod
    def from_environment(cls) -> "AzureConfig":
        names = ("AZURE_FACE_ENDPOINT", "AZURE_FACE_KEY", "AZURE_SQL_CONNECTION_STRING")
        missing = [name for name in names if not os.getenv(name)]
        if missing:
            raise ServiceNotConfigured("Falta configurar: " + ", ".join(missing))
        return cls(
            os.environ["AZURE_FACE_ENDPOINT"].rstrip("/"),
            os.environ["AZURE_FACE_KEY"],
            os.environ["AZURE_SQL_CONNECTION_STRING"],
            os.getenv("AZURE_FACE_GROUP_ID", "bcp-acceso-academico"),
        )


class AzureIdentityService:
    def __init__(self, config: AzureConfig) -> None:
        self.config = config
        credential = AzureKeyCredential(config.face_key)
        self.face = FaceClient(config.face_endpoint, credential)
        self.admin = FaceAdministrationClient(config.face_endpoint, credential)

    @classmethod
    def from_environment(cls) -> "AzureIdentityService":
        return cls(AzureConfig.from_environment())

    def _connect(self):
        return mssql_python.connect(self.config.sql_connection, timeout=30)

    def initialize(self) -> None:
        """Crea la tabla y el grupo remoto una sola vez."""
        self.initialize_sql()
        self.initialize_face()

    def initialize_sql(self) -> None:
        with self._connect() as connection:
            cursor = connection.cursor()
            cursor.execute(SCHEMA)
            connection.commit()

    def initialize_face(self) -> None:
        try:
            self.admin.large_person_group.get(self.config.group_id)
        except ResourceNotFoundError:
            self.admin.large_person_group.create(
                self.config.group_id,
                name="Acceso facial",
                recognition_model="recognition_04",
            )

    @staticmethod
    def _validate_id(user_id: str) -> bool:
        return len(user_id) == 7 and user_id.isascii() and user_id.isdigit()

    def user_exists(self, user_id: str) -> bool:
        if not self._validate_id(user_id):
            return False
        with self._connect() as connection:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT 1 FROM dbo.FaceUsers WHERE user_id = ? AND active = 1",
                (user_id,),
            )
            return cursor.fetchone() is not None

    def verify(self, user_id: str, image_jpeg: bytes) -> AuthResult:
        if not self._validate_id(user_id):
            return AuthResult(False, message="ID inválido.")
        with self._connect() as connection:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT display_name, face_person_id, can_manage_users "
                "FROM dbo.FaceUsers WHERE user_id = ? AND active = 1",
                (user_id,),
            )
            row = cursor.fetchone()
        if row is None:
            return AuthResult(False, message="No se pudo verificar la identidad.")

        faces = self.face.detect(
            image_jpeg,
            detection_model="detection_03",
            recognition_model="recognition_04",
            return_face_id=True,
        )
        if len(faces) != 1 or not faces[0].face_id:
            return AuthResult(False, message="Se necesita un solo rostro visible.")
        check = self.face.verify_from_large_person_group(
            face_id=faces[0].face_id,
            large_person_group_id=self.config.group_id,
            person_id=str(row[1]),
        )
        if not check.is_identical:
            return AuthResult(False, message="No se pudo verificar la identidad.")
        return AuthResult(True, name=row[0], can_manage_users=bool(row[2]))

    def register(
        self, user_id: str, name: str, image_jpeg: bytes, *, can_manage_users: bool = False
    ) -> None:
        if not self._validate_id(user_id):
            raise ValueError("El ID debe tener 7 dígitos.")
        name = name.strip()
        if not name or len(name) > 120:
            raise ValueError("El nombre debe tener entre 1 y 120 caracteres.")

        faces = self.face.detect(
            image_jpeg,
            detection_model="detection_03",
            recognition_model="recognition_04",
            return_face_id=True,
        )
        if len(faces) != 1:
            raise ValueError("La imagen de registro debe contener un solo rostro.")

        with self._connect() as connection:
            cursor = connection.cursor()
            cursor.execute("SELECT 1 FROM dbo.FaceUsers WHERE user_id = ?", (user_id,))
            if cursor.fetchone() is not None:
                raise ValueError("Ese ID ya está registrado.")

        person = self.admin.large_person_group.create_person(self.config.group_id, name=name)
        try:
            self.admin.large_person_group.add_face(
                self.config.group_id,
                person.person_id,
                image_jpeg,
                detection_model="detection_03",
            )
            with self._connect() as connection:
                cursor = connection.cursor()
                cursor.execute(
                    "INSERT INTO dbo.FaceUsers "
                    "(user_id, display_name, face_person_id, can_manage_users) "
                    "VALUES (?, ?, ?, ?)",
                    (user_id, name, str(person.person_id), int(can_manage_users)),
                )
                connection.commit()
        except Exception:
            self.admin.large_person_group.delete_person(self.config.group_id, person.person_id)
            raise
