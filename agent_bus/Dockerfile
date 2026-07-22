# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

FROM python:3.10-slim
WORKDIR /app
COPY agent_bus/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY agent_bus/ .
EXPOSE 8000
CMD ["python", "main.py"]
