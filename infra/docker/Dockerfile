FROM python:3.12-slim
WORKDIR /app
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt
COPY . .
RUN useradd --create-home --uid 10001 aegis && mkdir -p /app/runs && chown -R aegis:aegis /app/runs
USER aegis
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 8000
CMD ["python","-m","uvicorn","apps.public-api.main:app","--host","0.0.0.0","--port","8000"]
