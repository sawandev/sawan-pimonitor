FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv/painel
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY VERSION ./
COPY app ./app
RUN useradd -u 10001 -M -s /usr/sbin/nologin painel && python -c "import app.servidor"
USER 10001
EXPOSE 8000
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "--worker-tmp-dir", "/tmp", "--error-logfile", "-", "app.servidor:app"]
