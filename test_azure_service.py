"""Comprueba que el acceso depende de la respuesta real de Verify."""

import unittest
from types import SimpleNamespace

from azure_service import AzureIdentityService


class FakeCursor:
    def __init__(self, row):
        self.row = row

    def execute(self, _query, _params):
        return self

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, row):
        self.row = row

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def cursor(self):
        return FakeCursor(self.row)


class VerifyTests(unittest.TestCase):
    def make_service(self, row, identical=True, faces=1):
        service = AzureIdentityService.__new__(AzureIdentityService)
        service.config = SimpleNamespace(group_id="grupo")
        service._connect = lambda: FakeConnection(row)
        face = SimpleNamespace()
        face.detect = lambda *_args, **_kwargs: [SimpleNamespace(face_id="captura")] * faces
        face.verify_from_large_person_group = lambda **_kwargs: SimpleNamespace(is_identical=identical)
        service.face = face
        return service

    def test_unknown_id_is_denied(self):
        self.assertFalse(self.make_service(None).verify("1622679", b"jpeg").permitted)

    def test_different_face_is_denied(self):
        self.assertFalse(self.make_service(("Ana", "persona", True), False).verify("1622679", b"jpeg").permitted)

    def test_multiple_faces_are_denied(self):
        self.assertFalse(self.make_service(("Ana", "persona", True), faces=2).verify("1622679", b"jpeg").permitted)

    def test_verified_face_gets_permissions(self):
        result = self.make_service(("Ana", "persona", True)).verify("1622679", b"jpeg")
        self.assertTrue(result.permitted)
        self.assertTrue(result.can_manage_users)
        self.assertEqual(result.name, "Ana")


if __name__ == "__main__":
    unittest.main()
