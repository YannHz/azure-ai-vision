# Ejecutar la práctica en tu laptop

1. Descomprime `Aplicacion_autenticacion_facial.zip` en una carpeta de tu laptop.
2. Instala Python y, dentro de esa carpeta, ejecuta:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. Copia tu `.env` privado a esa carpeta. El ZIP **no lo incluye**. No lo subas
   a una nube pública ni lo compartas por chat.
4. En Azure Portal, abre el servidor SQL `aivision1622679senati` → **Redes**,
   agrega la IP pública actual de la laptop y guarda. La IP puede cambiar al
   conectarte a otra red, incluida la red del aula.
5. Comprueba ambas conexiones:

   ```powershell
   .\.venv\Scripts\python.exe setup_hybrid.py check
   ```

6. Si el usuario `1622679` todavía no fue registrado, hazlo con la webcam:

   ```powershell
   .\.venv\Scripts\python.exe setup_hybrid.py enroll-admin --id 1622679 --name "Juan Carlos Quispe Chura"
   ```

7. Abre la interfaz y prueba el acceso con el ID y la cámara:

   ```powershell
   .\.venv\Scripts\python.exe app.py
   ```

La app usa `FACE_BACKEND=hybrid`: Azure Face Detect localiza el rostro, OpenCV
SFace compara la identidad y Azure SQL guarda la referencia. La app necesita
internet para las dos llamadas a Azure. El panel BCP es solo visual.
