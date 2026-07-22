# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

FROM python:3.10-slim
WORKDIR /app
COPY platform/document_service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY platform/shared/log_setup.py ./log_setup.py
COPY platform/document_service/ .
EXPOSE 8001
CMD ["python", "main.py"]
