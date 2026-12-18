FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2 REMBG_HOME=/models
COPY requirements.txt requirements.lock ./
RUN pip install --no-cache-dir -r requirements.txt
COPY process_photos.py .
COPY photo_review.py .
COPY masks /app/masks
COPY photo-policy.json /app/photo-policy.json
ENTRYPOINT ["python", "process_photos.py"]
CMD ["--input", "/data/originals", "--output", "/data/cutouts", "--model-cache", "/models", "--masks", "/app/masks", "--policy", "/app/photo-policy.json", "--watch"]
