# No need for multistage image since we don't remove anything from the earlier step
FROM python:3.11-alpine
RUN addgroup -S vampi-user && adduser -S -G vampi-user vampi-user

WORKDIR /vampi

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# dockerignore ignore unwanted files
COPY . . 
# database/ is a package (has __init__.py), so it exists at build time
RUN chown vampi-user:vampi-user /vampi/database

ENV vulnerable=1
ENV tokentimetolive=60

USER vampi-user
ENTRYPOINT ["python"]
CMD ["app.py"]