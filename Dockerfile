FROM python:3.12-slim
WORKDIR /app
COPY . .
CMD ["python", "-u", "run_all.py"]
