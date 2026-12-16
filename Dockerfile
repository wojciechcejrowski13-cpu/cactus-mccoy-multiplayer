FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir gunicorn==23.0.0
COPY room32.py server.py schema.py types.json ./
USER 65534:65534
ENV PORT=8080
EXPOSE 8080
CMD ["sh","-c","exec gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 16 --keep-alive 10 --limit-request-line 2048 server:app"]
