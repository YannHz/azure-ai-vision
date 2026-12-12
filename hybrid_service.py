"""Azure Face Detect + OpenCV SFace + Azure SQL."""

from __future__ import annotations

from pathlib import Path

import cv2
import mssql_python
import numpy as np
from azure.ai.vision.face import FaceClient
from azure.core.credentials import AzureKeyCredential

from azure_service import AzureConfig
from services import AuthResult


MODEL_DIR = Path(__file__).parent / "assets" / "models"
DETECTOR_MODEL = MODEL_DIR / "face_detection_yunet_2023mar.onnx"
RECOGNIZER_MODEL = MODEL_DIR / "face_recognition_sface_2021dec.onnx"
COSINE_THRESHOLD = 0.363  # Umbral de ejemplo publicado por OpenCV Zoo para SFace.
MODEL_VERSION = "sface-2021dec"

SCHEMA = """
IF OBJECT_ID(N'dbo.HybridFaceUsers', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.HybridFaceUsers (
        user_id CHAR(7) NOT NULL PRIMARY KEY,
        display_name NVARCHAR(120) NOT NULL,
        face_embedding VARBINARY(512) NOT NULL,
        model_version VARCHAR(32) NOT NULL,
        can_manage_users BIT NOT NULL DEFAULT 0,
        active BIT NOT NULL DEFAULT 1,
        created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
    );
END
"""


class HybridIdentityService:
    def __init__(self, config: AzureConfig) -> None:
        self.config = config
        self.face = FaceClient(config.face_endpoint, AzureKeyCredential(config.face_key))
        self.detector = cv2.FaceDetectorYN_create(str(DETECTOR_MODEL), "", (320, 320))
        self.recognizer = cv2.FaceRecognizerSF_create(str(RECOGNIZER_MODEL), "")

    @classmethod
    def from_environment(cls) -> "HybridIdentityService":
        return cls(AzureConfig.from_environment())

    def _connect(self):
        return mssql_python.connect(self.config.sql_connection, timeout=30)

    def initialize(self) -> None:
        with self._connect() as connection:
            cursor = connection.cursor()
            cursor.execute(SCHEMA)
            connection.commit()

    @staticmethod
    def _validate_id(user_id: str) -> bool:
        return len(user_id) == 7 and user_id.isascii() and user_id.isdigit()

    def user_exists(self, user_id: str) -> bool:
        if not self._validate_id(user_id):
            return False
        with self._connect() as connection:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT 1 FROM dbo.HybridFaceUsers WHERE user_id = ? AND active = 1",
                (user_id,),
            )
            return cursor.fetchone() is not None

    def _feature(self, image_jpeg: bytes) -> np.ndarray:
        # La llamada real a Azure confirma que hay exactamente un rostro.
        faces = self.face.detect(
            image_jpeg,
            detection_model="detection_03",
            recognition_model="recognition_04",
            return_face_id=False,
        )
        if len(faces) != 1:
            raise ValueError("La captura debe contener un solo rostro.")

        image = cv2.imdecode(np.frombuffer(image_jpeg, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("La imagen no es válida.")
        height, width = image.shape[:2]
        self.detector.setInputSize((width, height))
        _, local_faces = self.detector.detect(image)
        if local_faces is None or len(local_faces) != 1:
            raise ValueError("No se pudo alinear un solo rostro en la captura.")
        aligned = self.recognizer.alignCrop(image, local_faces[0])
        return self.recognizer.feature(aligned).astype(np.float32).reshape(1, 128)

    def verify(self, user_id: str, image_jpeg: bytes) -> AuthResult:
        if not self._validate_id(user_id):
            return AuthResult(False, message="ID inválido.")
        with self._connect() as connection:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT display_name, face_embedding, model_version, can_manage_users "
                "FROM dbo.HybridFaceUsers WHERE user_id = ? AND active = 1",
                (user_id,),
            )
            row = cursor.fetchone()
        if row is None:
            return AuthResult(False, message="No se pudo verificar la identidad.")
        if row[2] != MODEL_VERSION:
            raise ValueError("La referencia facial usa otro modelo; vuelve a registrarla.")
        current = self._feature(image_jpeg)
        reference = np.frombuffer(bytes(row[1]), dtype=np.float32).reshape(1, 128)
        score = self.recognizer.match(current, reference, cv2.FaceRecognizerSF_FR_COSINE)
        if score < COSINE_THRESHOLD:
            return AuthResult(False, message="El rostro no coincide con el ID.")
        return AuthResult(True, name=row[0], can_manage_users=bool(row[3]))

    def register(
        self, user_id: str, name: str, image_jpeg: bytes, *, can_manage_users: bool = False
    ) -> None:
        if not self._validate_id(user_id):
            raise ValueError("El ID debe tener 7 dígitos.")
        name = name.strip()
        if not name or len(name) > 120:
            raise ValueError("El nombre debe tener entre 1 y 120 caracteres.")
        with self._connect() as connection:
            cursor = connection.cursor()
            cursor.execute("SELECT 1 FROM dbo.HybridFaceUsers WHERE user_id = ?", (user_id,))
            if cursor.fetchone() is not None:
                raise ValueError("Ese ID ya está registrado.")
        feature = self._feature(image_jpeg)
        with self._connect() as connection:
            cursor = connection.cursor()
            cursor.execute(
                "INSERT INTO dbo.HybridFaceUsers "
                "(user_id, display_name, face_embedding, model_version, can_manage_users) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, name, feature.tobytes(), MODEL_VERSION, int(can_manage_users)),
            )
            connection.commit()
