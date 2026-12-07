FROM python:3.13-slim
RUN pip install --no-cache-dir gunicorn==23.0.0
WORKDIR /app
COPY portal.py .
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["gunicorn", "--workers", "2", "--bind", "0.0.0.0:8000", "portal:app"]
