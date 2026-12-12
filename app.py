"""Interfaz de escritorio para la práctica de verificación facial."""

from __future__ import annotations

import tkinter as tk
import sys
from threading import Thread
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image, ImageDraw

from services import AuthResult, IdentityService, ServiceNotConfigured, create_identity_service


ctk.set_appearance_mode("light")

WHITE = "#FFFFFF"
BACKGROUND = "#F6FAFF"
BLUE = "#0056A8"
BLUE_DARK = "#062D58"
BLUE_MID = "#2B6198"
BLUE_PALE = "#E9F3FF"
BLUE_LINE = "#D6E8FA"
ORANGE = "#F58220"
BLACK = "#121820"

ID_LENGTH = 7
STABLE_FRAMES = 8
LOGO_PATH = Path(__file__).parent / "assets" / "bcp-logo.png"


class BankingApp:
    def __init__(self, root: ctk.CTk, service: IdentityService | None = None) -> None:
        self.root = root
        self.service = service or create_identity_service()
        self.user_id = ""
        self.session: AuthResult | None = None
        self.camera = None
        self.camera_job: str | None = None
        self.id_job: str | None = None
        self.id_checking = False
        self.view_token = 0
        self.face_detector = None
        self.face_frames = 0
        self.camera_context = ""
        self.auto_busy = False
        self.captured_jpeg: bytes | None = None
        self.preview_image = None
        self.preview: ctk.CTkLabel | None = None
        self.camera_loader: ctk.CTkProgressBar | None = None
        self.camera_button: ctk.CTkButton | None = None
        self.camera_status: ctk.CTkLabel | None = None
        self.result_status: ctk.CTkLabel | None = None

        self.logo_image = ctk.CTkImage(
            light_image=Image.open(LOGO_PATH),
            dark_image=Image.open(LOGO_PATH),
            size=(157, 64),
        )
        root.title("BCP | Verificación facial")
        root.geometry("1080x760")
        root.minsize(920, 700)
        root.configure(fg_color=BACKGROUND)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.show_id()

    def font(self, size: int, weight: str = "normal") -> ctk.CTkFont:
        return ctk.CTkFont(family="Segoe UI", size=size, weight=weight)

    def label(
        self, parent, text: str, *, size: int = 14,
        weight: str = "normal", color: str = BLACK, **kwargs
    ) -> ctk.CTkLabel:
        return ctk.CTkLabel(
            parent, text=text, font=self.font(size, weight),
            text_color=color, **kwargs
        )

    def button(
        self, parent, text: str, command, *,
        fg: str = BLUE, color: str = WHITE,
        hover: str | None = None, width: int = 150,
        height: int = 48, radius: int = 16,
    ) -> ctk.CTkButton:
        return ctk.CTkButton(
            parent, text=text, command=command,
            width=width, height=height, corner_radius=radius,
            fg_color=fg, hover_color=hover or (BLUE_DARK if fg == BLUE else BLUE_PALE),
            text_color=color, font=self.font(14, "bold"),
            border_width=0,
        )

    def card(self, parent, *, radius: int = 28, fg: str = WHITE) -> ctk.CTkFrame:
        return ctk.CTkFrame(
            parent, fg_color=fg, corner_radius=radius,
            border_width=1, border_color=BLUE_LINE,
        )

    def brand(self, parent) -> ctk.CTkLabel:
        return ctk.CTkLabel(parent, text="", image=self.logo_image)

    def clear(self) -> None:
        self.view_token += 1
        if self.id_job is not None:
            self.root.after_cancel(self.id_job)
            self.id_job = None
        self.stop_camera()
        self.stop_processing_animation()
        self.camera_context = ""
        self.face_detector = None
        self.face_frames = 0
        self.auto_busy = False
        self.captured_jpeg = None
        self.preview_image = None
        self.preview = None
        self.camera_loader = None
        self.camera_button = None
        self.camera_status = None
        self.result_status = None
        for child in self.root.winfo_children():
            child.destroy()

    def page(self) -> ctk.CTkFrame:
        self.clear()
        page = ctk.CTkFrame(self.root, fg_color=BACKGROUND, corner_radius=0)
        page.pack(fill="both", expand=True)

        header = ctk.CTkFrame(page, fg_color="transparent", height=78)
        header.pack(fill="x", padx=48, pady=(14, 0))
        logo_holder = ctk.CTkFrame(
            header, fg_color=WHITE, corner_radius=18,
            border_width=1, border_color=BLUE_LINE,
        )
        logo_holder.pack(side="left")
        self.brand(logo_holder).pack(padx=7, pady=3)
        return page

    def show_id(self) -> None:
        self.session = None
        self.user_id = ""
        self.id_checking = False
        page = self.page()
        card = self.card(page, radius=30)
        card.pack(expand=True, pady=(0, 18))

        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(padx=42, pady=32)
        self.label(
            form, "Acceso a tu cuenta", size=29, weight="bold",
        ).pack(anchor="w")
        self.label(
            form, "Ingresa tu ID de 7 dígitos.", size=14, color=BLUE_MID,
        ).pack(anchor="w", pady=(7, 24))

        self.id_entry = ctk.CTkEntry(
            form, width=356, height=58, corner_radius=16,
            border_color=BLUE_LINE, border_width=1,
            fg_color=WHITE, text_color=BLACK,
            font=self.font(23, "bold"), justify="center",
        )
        self.id_entry.pack(fill="x")
        self.id_entry.bind("<KeyRelease>", self._id_typed)
        self.id_error = self.label(
            form, "", size=12, color=ORANGE, height=24,
        )
        self.id_error.pack(anchor="w", pady=(5, 5))

        keypad = ctk.CTkFrame(form, fg_color="transparent")
        keypad.pack(fill="x")
        keys = (
            ("1", "2", "3"),
            ("4", "5", "6"),
            ("7", "8", "9"),
            ("Borrar", "0", "←"),
        )
        for row, group in enumerate(keys):
            for col, key in enumerate(group):
                pad = ctk.CTkButton(
                    keypad, text=key,
                    command=lambda value=key: self.press_key(value),
                    width=110, height=58, corner_radius=18,
                    fg_color=BLUE_PALE, hover_color=BLUE_LINE,
                    text_color=BLUE_DARK,
                    font=self.font(20 if key.isdigit() else 13, "bold"),
                    border_width=0,
                )
                pad.grid(row=row, column=col, padx=5, pady=5, sticky="nsew")
        self.id_entry.focus_set()

    def _id_typed(self, _event=None) -> None:
        raw = self.id_entry.get()
        filtered = "".join(c for c in raw if "0" <= c <= "9")[:ID_LENGTH]
        if raw != filtered:
            self.id_entry.delete(0, "end")
            self.id_entry.insert(0, filtered)
        self.id_error.configure(text="")
        self._schedule_id()

    def press_key(self, key: str) -> None:
        current = self.id_entry.get()
        if key == "Borrar":
            updated = ""
        elif key == "←":
            updated = current[:-1]
        elif len(current) < ID_LENGTH:
            updated = current + key
        else:
            updated = current
        self.id_entry.delete(0, "end")
        self.id_entry.insert(0, updated)
        self.id_entry.focus_set()
        self._id_typed()

    def _schedule_id(self) -> None:
        if self.id_job is not None:
            self.root.after_cancel(self.id_job)
            self.id_job = None
        if len(self.id_entry.get()) == ID_LENGTH:
            self.id_job = self.root.after(350, self.continue_to_face)

    def continue_to_face(self) -> None:
        value = self.id_entry.get()
        if len(value) != ID_LENGTH or not value.isascii() or not value.isdigit():
            return
        if self.id_checking:
            return
        self.id_checking = True
        self.id_error.configure(text="Validando ID...", text_color=BLUE_MID)
        token = self.view_token

        def work() -> None:
            try:
                exists = self.service.user_exists(value)
                self.root.after(0, lambda: self._id_checked(value, exists, None, token))
            except Exception as exc:
                self.root.after(0, lambda error=exc: self._id_checked(value, False, error, token))

        Thread(target=work, daemon=True).start()

    def _id_checked(self, value: str, exists: bool, error: Exception | None, token: int) -> None:
        if token != self.view_token:
            return
        self.id_checking = False
        if value != self.id_entry.get():
            self._schedule_id()
            return
        if error is not None:
            detail = str(error) if isinstance(error, ServiceNotConfigured) else "No se pudo consultar el ID. Intenta otra vez."
            self.id_error.configure(text=detail, text_color=ORANGE)
            return
        if not exists:
            self.id_error.configure(text="ID no registrado.", text_color=ORANGE)
            return
        self.user_id = value
        self.show_face()

    def _photo_placeholder(self, parent) -> None:
        canvas = tk.Canvas(
            parent, width=320, height=224,
            bg=BLUE_PALE, highlightthickness=0,
        )
        canvas.pack(fill="both", expand=True, padx=8, pady=8)
        canvas.create_oval(
            122, 42, 198, 118, fill=BLUE_LINE, outline="",
        )
        canvas.create_arc(
            75, 90, 245, 285, start=0, extent=180,
            fill=BLUE_LINE, outline="",
        )

    def show_face(self) -> None:
        page = self.page()
        self.camera_context = "verify"
        card = self.card(page, radius=30)
        card.pack(expand=True, padx=28, pady=(0, 18))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(padx=30, pady=20)

        top = ctk.CTkFrame(inner, fg_color="transparent")
        top.pack(fill="x", pady=(0, 16))
        self.button(
            top, "←  Volver", self.show_id,
            fg=BLUE_PALE, color=BLUE, width=108,
            height=40, radius=14,
        ).pack(side="left", padx=(0, 20))
        title = ctk.CTkFrame(top, fg_color="transparent")
        title.pack(side="left")
        self.label(
            title, "Verifica tu identidad", size=25, weight="bold",
        ).pack(anchor="w")
        self.label(
            title, f"ID {self.user_id}", size=13, color=BLUE_MID,
        ).pack(anchor="w", pady=(3, 0))

        panels = ctk.CTkFrame(inner, fg_color="transparent")
        panels.pack(fill="x")
        left = ctk.CTkFrame(panels, fg_color="transparent")
        right = ctk.CTkFrame(panels, fg_color="transparent")
        left.pack(side="left", anchor="n", padx=(0, 14))
        right.pack(side="left", anchor="n")

        self.label(
            left, "Identidad registrada", size=13, weight="bold",
        ).pack(anchor="w", pady=(0, 9))
        reference = ctk.CTkFrame(
            left, width=350, height=240, corner_radius=21,
            fg_color=BLUE_PALE,
        )
        reference.pack()
        reference.pack_propagate(False)
        self._photo_placeholder(reference)

        self.label(
            right, "Cámara en vivo", size=13, weight="bold",
        ).pack(anchor="w", pady=(0, 9))
        camera_frame = ctk.CTkFrame(
            right, width=350, height=240, corner_radius=21,
            fg_color=BLUE_DARK,
        )
        camera_frame.pack()
        camera_frame.pack_propagate(False)
        self.preview = ctk.CTkLabel(
            camera_frame, text="Cámara apagada",
            font=self.font(14), text_color=WHITE,
            fg_color=BLUE_DARK, corner_radius=18,
        )
        self.preview.pack(fill="both", expand=True, padx=6, pady=6)

        self.camera_button = self.button(
            right, "Activar cámara", self.toggle_camera,
            width=350, height=49,
        )
        self.camera_button.pack(fill="x", pady=(12, 0))

        result = ctk.CTkFrame(
            inner, fg_color=BLUE_PALE, corner_radius=19,
        )
        result.pack(fill="x", pady=(14, 0))
        row = ctk.CTkFrame(result, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(15, 3))
        self.label(
            row, "Resultado", size=13, weight="bold",
        ).pack(side="left")
        self.result_status = self.label(
            result, "Esperando cámara", size=17, weight="bold",
            color=BLUE_DARK,
        )
        self.result_status.pack(anchor="w", padx=20, pady=(0, 2))
        self.camera_status = self.label(
            result, "La captura comenzará automáticamente.",
            size=12, color=BLUE_MID,
        )
        self.camera_status.pack(anchor="w", padx=20, pady=(0, 15))

    def toggle_camera(self) -> None:
        if self.camera is not None:
            self.stop_camera()
            self.camera_retry()
            self.set_status("Cámara detenida", "Puedes volver a activarla.")
            return
        self.start_camera()

    def set_status(self, title: str, detail: str, *, warning: bool = False) -> None:
        if self.result_status is not None:
            self.result_status.configure(
                text=title, text_color=ORANGE if warning else BLUE_DARK,
            )
        if self.camera_status is not None:
            self.camera_status.configure(text=detail)

    def start_camera(self) -> None:
        if self.camera is not None:
            return
        if self.camera_context == "register":
            user_id = self.new_id.get().strip()
            name = self.new_name.get().strip()
            if len(user_id) != ID_LENGTH or not user_id.isascii() or not user_id.isdigit() or not name:
                self.set_status(
                    "Datos incompletos", "Ingresa un ID de 7 dígitos y un nombre.",
                    warning=True,
                )
                return
        try:
            import cv2
        except ImportError:
            messagebox.showerror(
                "Cámara", "Instala las dependencias con pip install -r requirements.txt",
            )
            return
        detector = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml",
        )
        if detector.empty():
            messagebox.showerror("Cámara", "No se pudo iniciar la detección de rostros.")
            return
        camera = cv2.VideoCapture(0, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(0)
        if not camera.isOpened():
            camera.release()
            camera = cv2.VideoCapture(0)
        if not camera.isOpened():
            camera.release()
            messagebox.showerror(
                "Cámara", "No se pudo abrir la cámara. Revisa los permisos del sistema.",
            )
            return
        self.face_detector = detector
        self.face_frames = 0
        self.auto_busy = False
        self.camera = camera
        self.camera_button.configure(text="Detener cámara")
        self.set_status("Buscando rostro", "Coloca un solo rostro dentro del encuadre.")
        self._camera_tick()

    def _camera_tick(self) -> None:
        if self.camera is None:
            return
        ok, frame = self.camera.read()
        if not ok:
            self.stop_camera()
            self.camera_retry()
            self.set_status("Sin señal", "Revisa la cámara e intenta otra vez.", warning=True)
            return
        faces = self._auto_capture(frame)
        if not self.auto_busy:
            self._show_frame(frame, faces)
        if self.camera is not None:
            self.camera_job = self.root.after(45, self._camera_tick)

    def _auto_capture(self, frame):
        if self.auto_busy or self.face_detector is None:
            return []
        import cv2

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self.face_detector.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(120, 120),
        )
        if len(faces) != 1:
            self.face_frames = 0
            self.set_status("Buscando rostro", "Coloca un solo rostro dentro del encuadre.")
            return faces
        self.face_frames += 1
        self.set_status("Rostro detectado", "Mantente quieto un momento.")
        if self.face_frames < STABLE_FRAMES:
            return faces
        ok, image = cv2.imencode(".jpg", frame)
        if not ok:
            self.face_frames = 0
            self.set_status("Captura fallida", "Inténtalo otra vez.", warning=True)
            return faces
        self.auto_busy = True
        self.captured_jpeg = image.tobytes()
        self.stop_camera()
        self.start_processing_animation()
        self.camera_button.configure(
            state="disabled",
            text="Autenticando..." if self.camera_context == "verify" else "Registrando...",
        )
        self.set_status(
            "Autenticando" if self.camera_context == "verify" else "Registrando usuario",
            "Espera un momento.",
        )
        self.root.after(80, self.verify_face if self.camera_context == "verify" else self.register_user)
        return faces

    def _show_frame(self, frame, faces) -> None:
        if self.preview is None:
            return
        import cv2

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        picture = Image.fromarray(rgb)
        source_width, source_height = picture.size
        picture.thumbnail((338, 228))
        scale_x = picture.width / source_width
        scale_y = picture.height / source_height
        painter = ImageDraw.Draw(picture)
        for x, y, w, h in faces:
            painter.rounded_rectangle(
                (
                    int(x * scale_x), int(y * scale_y),
                    int((x + w) * scale_x), int((y + h) * scale_y),
                ),
                radius=12, outline=ORANGE, width=3,
            )
        self.preview_image = ctk.CTkImage(
            light_image=picture, dark_image=picture, size=picture.size,
        )
        self.preview.configure(image=self.preview_image, text="")

    def stop_camera(self) -> None:
        if self.camera_job is not None:
            self.root.after_cancel(self.camera_job)
            self.camera_job = None
        if self.camera is not None:
            self.camera.release()
            self.camera = None

    def camera_retry(self) -> None:
        self.stop_processing_animation()
        self.auto_busy = False
        self.face_frames = 0
        if self.preview is not None:
            self.preview_image = None
            self.preview.configure(image=None, text="Cámara apagada")
        if self.camera_button is not None:
            self.camera_button.configure(state="normal", text="Activar cámara")

    def start_processing_animation(self) -> None:
        if self.preview is None:
            return
        self.preview_image = None
        self.preview.configure(
            image=None,
            text="Autenticando..." if self.camera_context == "verify" else "Registrando...",
            font=self.font(18, "bold"),
        )
        self.camera_loader = ctk.CTkProgressBar(
            self.preview.master,
            width=160, height=6, mode="indeterminate",
            fg_color=BLUE_MID, progress_color=ORANGE,
        )
        self.camera_loader.place(relx=0.5, rely=0.62, anchor="center")
        self.camera_loader.start()

    def stop_processing_animation(self) -> None:
        if self.camera_loader is not None:
            self.camera_loader.stop()
            self.camera_loader.destroy()
            self.camera_loader = None

    def verify_face(self) -> None:
        if self.captured_jpeg is None:
            return
        image_jpeg = self.captured_jpeg
        self.captured_jpeg = None
        user_id = self.user_id
        def work() -> None:
            try:
                result = self.service.verify(user_id, image_jpeg)
                self.root.after(0, lambda: self._verify_complete(result))
            except Exception as exc:
                self.root.after(0, lambda error=exc: self._service_error(error, "verify"))
        Thread(target=work, daemon=True).start()

    def _verify_complete(self, result: AuthResult) -> None:
        if self.camera_context != "verify":
            return
        if not result.permitted:
            self.set_status(
                "Acceso no permitido", result.message or "Vuelve a intentarlo.",
                warning=True,
            )
            self.camera_retry()
            return
        self.session = result
        self.show_dashboard()

    def _service_error(self, exc: Exception, context: str) -> None:
        if self.camera_context != context:
            return
        detail = str(exc) if isinstance(exc, (ServiceNotConfigured, ValueError)) else "Revisa la conexión con Azure e intenta otra vez."
        self.set_status("No se pudo completar", detail, warning=True)
        self.camera_retry()

    def show_dashboard(self, section: str = "accounts") -> None:
        if self.session is None or not self.session.permitted:
            self.show_id()
            return
        page = self.page()
        top = ctk.CTkFrame(page, fg_color="transparent")
        top.pack(fill="x", padx=48, pady=(18, 28))
        self.label(
            top, self.session.name or f"ID {self.user_id}",
            size=15, weight="bold",
        ).pack(side="right", padx=(16, 0))
        self.button(
            top, "Cerrar sesión", self.show_id,
            fg=BLUE_PALE, color=BLUE, width=130,
            height=40,
        ).pack(side="right")

        body = ctk.CTkFrame(page, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=48)
        self.label(
            body, "Mis cuentas" if section == "accounts" else "Movimientos",
            size=28, weight="bold",
        ).pack(anchor="w", pady=(0, 18))
        tabs = ctk.CTkFrame(body, fg_color="transparent")
        tabs.pack(anchor="w", pady=(0, 26))
        self.button(
            tabs, "Cuentas", lambda: self.show_dashboard("accounts"),
            fg=BLUE if section == "accounts" else BLUE_PALE,
            color=WHITE if section == "accounts" else BLUE,
            width=110, height=42,
        ).pack(side="left", padx=(0, 9))
        self.button(
            tabs, "Movimientos", lambda: self.show_dashboard("activity"),
            fg=BLUE if section == "activity" else BLUE_PALE,
            color=WHITE if section == "activity" else BLUE,
            width=142, height=42,
        ).pack(side="left", padx=(0, 9))
        if self.session.can_manage_users:
            self.button(
                tabs, "Usuarios", self.show_users,
                fg=BLUE_PALE, color=BLUE, width=110, height=42,
            ).pack(side="left")
        empty = self.card(body)
        empty.pack(fill="x")
        self.label(
            empty, "No hay cuentas vinculadas", size=20, weight="bold",
        ).pack(anchor="w", padx=28, pady=(35, 7))
        self.label(
            empty, "Tus cuentas aparecerán aquí.",
            size=14, color=BLUE_MID,
        ).pack(anchor="w", padx=28, pady=(0, 35))

    def show_users(self) -> None:
        if self.session is None or not self.session.permitted or not self.session.can_manage_users:
            self.show_id()
            return
        page = self.page()
        self.camera_context = "register"
        card = self.card(page)
        card.pack(expand=True, padx=24, pady=(0, 20))
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(padx=32, pady=28)
        self.button(
            body, "←  Cuentas", self.show_dashboard,
            fg=BLUE_PALE, color=BLUE,
            width=120, height=40,
        ).pack(anchor="w")
        self.label(
            body, "Registrar usuario", size=25, weight="bold",
        ).pack(anchor="w", pady=(22, 5))
        self.label(
            body, "Asocia un ID con un rostro.", size=14, color=BLUE_MID,
        ).pack(anchor="w", pady=(0, 25))
        columns = ctk.CTkFrame(body, fg_color="transparent")
        columns.pack(fill="x")
        form = ctk.CTkFrame(columns, fg_color="transparent")
        form.pack(side="left", padx=(0, 20))
        self.label(
            form, "ID numérico", size=13, weight="bold",
        ).pack(anchor="w", pady=(0, 7))
        self.new_id = ctk.CTkEntry(
            form, width=320, height=52, corner_radius=15,
            fg_color=WHITE, border_color=BLUE_LINE,
            text_color=BLACK, font=self.font(16),
        )
        self.new_id.pack(pady=(0, 20))
        self.label(
            form, "Nombre", size=13, weight="bold",
        ).pack(anchor="w", pady=(0, 7))
        self.new_name = ctk.CTkEntry(
            form, width=320, height=52, corner_radius=15,
            fg_color=WHITE, border_color=BLUE_LINE,
            text_color=BLACK, font=self.font(16),
        )
        self.new_name.pack(pady=(0, 22))
        self.camera_button = self.button(
            form, "Activar cámara", self.toggle_camera,
            width=320,
        )
        self.camera_button.pack(fill="x")
        self.camera_status = self.label(
            form, "La captura comenzará automáticamente.",
            size=12, color=BLUE_MID, wraplength=320,
        )
        self.camera_status.pack(anchor="w", pady=(13, 0))

        camera_frame = ctk.CTkFrame(
            columns, width=350, height=300,
            corner_radius=21, fg_color=BLUE_DARK,
        )
        camera_frame.pack(side="left")
        camera_frame.pack_propagate(False)
        self.preview = ctk.CTkLabel(
            camera_frame, text="Cámara apagada",
            font=self.font(14), text_color=WHITE,
            fg_color=BLUE_DARK, corner_radius=18,
        )
        self.preview.pack(fill="both", expand=True, padx=6, pady=6)

    def register_user(self) -> None:
        if self.captured_jpeg is None:
            return
        user_id = self.new_id.get().strip()
        name = self.new_name.get().strip()
        if len(user_id) != ID_LENGTH or not user_id.isascii() or not user_id.isdigit() or not name:
            self.set_status(
                "Datos incompletos", "Ingresa un ID de 7 dígitos y un nombre.",
                warning=True,
            )
            self.captured_jpeg = None
            self.camera_retry()
            return
        image_jpeg = self.captured_jpeg
        self.captured_jpeg = None
        def work() -> None:
            try:
                self.service.register(user_id, name, image_jpeg)
                self.root.after(0, self._register_complete)
            except Exception as exc:
                self.root.after(0, lambda error=exc: self._service_error(error, "register"))
        Thread(target=work, daemon=True).start()

    def _register_complete(self) -> None:
        if self.camera_context != "register":
            return
        self.set_status("Usuario registrado", "El rostro quedó asociado al ID.")
        self.new_id.delete(0, "end")
        self.new_name.delete(0, "end")
        self.camera_retry()

    def close(self) -> None:
        self.stop_camera()
        self.captured_jpeg = None
        self.root.destroy()


def main() -> None:
    root = ctk.CTk()
    BankingApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
