FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --disable-pip-version-check .
COPY samples ./samples

# The demo database, the question journal and the document vectors are written under .aurora.
RUN useradd --create-home aurora && mkdir .aurora && chown aurora .aurora
USER aurora
VOLUME /app/.aurora

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/', timeout=3)"
CMD ["aurora", "serve", "--host", "0.0.0.0"]
