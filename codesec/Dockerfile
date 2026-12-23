FROM python:3.12-slim-trixie AS native
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential pkg-config default-libmysqlclient-dev libldap2-dev libsasl2-dev
RUN pip wheel --no-cache-dir --wheel-dir /wheels mysqlclient python-ldap

FROM python:3.12-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends libmariadb3 libldap2 \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir requests flask pyyaml bcrypt argon2-cffi cryptography pyjwt passlib pycryptodome pycryptodomex lxml defusedxml markupsafe django jinja2 werkzeug paramiko pillow pyopenssl
RUN --mount=type=bind,from=native,source=/wheels,target=/wheels \
    pip install --no-cache-dir --find-links=/wheels mysqlclient python-ldap \
    canvasapi openai mysql-connector-python ldap3 python-jwt boto3
COPY worker.py /worker.py
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["python", "-IB", "/worker.py"]
