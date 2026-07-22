# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

FROM python:3.10-slim
RUN apt-get update && apt-get install -y docker.io && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY platform/agent_box/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY platform/shared/log_setup.py ./log_setup.py
COPY platform/agent_box/ .
COPY agent_lib/ ./agent_lib/
EXPOSE 8007
CMD ["python", "main.py"]
