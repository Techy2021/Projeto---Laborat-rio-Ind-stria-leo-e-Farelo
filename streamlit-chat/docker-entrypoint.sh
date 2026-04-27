#!/bin/sh
set -eu

# Keep the runtime environment aligned with the mounted source tree.
python -m pip install --upgrade pip
python -m pip install -r /app/requirements.txt

exec streamlit run app.py --server.address=0.0.0.0 --server.port=8501
