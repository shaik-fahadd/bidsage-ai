FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY static static
ENV BIDSAGE_DATA=/app/data PORT=10000 OMP_NUM_THREADS=1
# Warm the engine once at build time so a broken knowledge base fails the build, not the site.
RUN python -c "from app.engine import ENGINE; print(ENGINE.stats)"
EXPOSE 10000
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --timeout-keep-alive 30
