# Acceso facial

## Presentación

Aplicación de escritorio para iniciar sesión con un **ID numérico** y una
**verificación facial**. La cámara captura el rostro automáticamente, Azure AI
Face comprueba que haya una sola cara en la imagen y OpenCV SFace la compara con
la referencia del usuario. Azure SQL guarda el ID, el nombre, los permisos y el
vector facial. Antes de abrir la cámara se comprueba que el ID esté registrado;
durante la comparación se muestra un estado de autenticación animado. Después
de autenticar, se muestra un panel de cuentas visual.

## Tecnologías

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white">
  <img alt="CustomTkinter" src="https://img.shields.io/badge/CustomTkinter-1F6AA5?logo=python&logoColor=white">
  <img alt="OpenCV" src="https://img.shields.io/badge/OpenCV-5C3EE8?logo=opencv&logoColor=white">
  <img alt="Azure AI Face" src="https://img.shields.io/badge/Azure_AI_Face-0078D4?logo=microsoftazure&logoColor=white">
  <img alt="Azure SQL" src="https://img.shields.io/badge/Azure_SQL-CC2927?logo=microsoftsqlserver&logoColor=white">
  <img alt="Fish Shell" src="https://img.shields.io/badge/Fish_Shell-34C534?logo=fishshell&logoColor=white">
</p>

| Componente | Función |
| --- | --- |
| Python y CustomTkinter | Interfaz, navegación y flujo de autenticación. |
| OpenCV, YuNet y SFace | Captura, alineación y comparación facial. |
| Azure AI Face Detect | Detección de un único rostro, sin solicitar `face_id`. |
| Azure SQL Database | Usuarios y referencias faciales. |
| Fish Shell | Inicio rápido en Linux. |

## Arquitectura

```mermaid
flowchart LR
    U[Usuario] --> UI[Interfaz y cámara<br/>app.py]
    UI --> S[Contrato y selección del servicio<br/>services.py]
    S --> H[Autenticación<br/>hybrid_service.py]
    H --> AZ[Azure AI Face Detect]
    H --> CV[OpenCV YuNet y SFace]
    H --> DB[(Azure SQL)]
    H --> UI
```

El ID selecciona una referencia en Azure SQL. La imagen de la cámara pasa por
Azure Face Detect; YuNet alinea el rostro y SFace calcula su vector. La
comparación 1 a 1 decide si la interfaz permite el acceso. El modo alternativo
de Azure Face Verify está separado en `azure_service.py` y requiere que esa
función esté habilitada en la suscripción.

## Estructura del proyecto

```text
azure-ai-vision/
├── app.py                  # Interfaz y cámara
├── services.py             # Contrato y selección del servicio
├── hybrid_service.py       # Face Detect + SFace + Azure SQL
├── azure_service.py        # Modo alternativo: Azure Face Verify
├── setup_hybrid.py         # Preparación y registro inicial
├── setup_azure.py          # Preparación del modo Azure Verify
├── run.fish                # Inicio en Linux con Fish
├── assets/
│   ├── bcp-logo.png
│   └── models/             # Modelos YuNet y SFace
├── test_azure_service.py
├── INSTRUCCIONES_LAPTOP.md
├── requirements.txt
├── .gitignore
├── README.md
└── .env.example
```

## Ejecutar en Linux con Fish

Necesitas Python 3.10 o superior, Fish y acceso a la cámara. En Debian o Ubuntu,
instala también `python3-venv` y `python3-tk` si no están disponibles.

```fish
git clone https://github.com/YannHz/azure-ai-vision.git
cd azure-ai-vision
cp .env.example .env
# Completa en .env la clave de Azure Face y la conexión a Azure SQL.
fish run.fish
```

`run.fish` crea `.venv`, instala las dependencias si faltan y abre la app. En
Azure SQL, permite la IP pública de la laptop antes de iniciar sesión.

## Ejecutar en Windows

Necesitas Python 3.10 o superior y acceso a la cámara.

```powershell
git clone https://github.com/YannHz/azure-ai-vision.git
cd azure-ai-vision
Copy-Item .env.example .env
# Completa en .env la clave de Azure Face y la conexión a Azure SQL.
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

En Azure SQL, permite la IP pública del equipo. El archivo `.env` es privado y
está excluido del repositorio.
