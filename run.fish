#!/usr/bin/env fish

set -l project_dir (dirname (status --current-filename))
cd $project_dir; or exit 1

if not test -f .env
    echo "Falta .env. Copia .env.example y completa tus credenciales locales." >&2
    exit 1
end

if not test -x .venv/bin/python
    python3 -m venv .venv; or exit 1
end

if not .venv/bin/python -c 'import cv2, customtkinter, azure.ai.vision.face, mssql_python, dotenv' 2>/dev/null
    .venv/bin/python -m pip install -r requirements.txt; or exit 1
end

.venv/bin/python app.py
