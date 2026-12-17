FROM python:3.12-slim
WORKDIR /srv/minicase
COPY app/requirements.txt app/requirements.txt
RUN pip install --no-cache-dir -r app/requirements.txt
COPY catalog.json ./
COPY web ./web
COPY app ./app
WORKDIR /srv/minicase/app
ENV MINICASE_DB=/srv/minicase/data/minicase.db
EXPOSE 8000
CMD ["uvicorn", "minicase.main:app", "--host", "0.0.0.0", "--port", "8000"]
