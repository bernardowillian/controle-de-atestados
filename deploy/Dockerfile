# Imagem do backend. Contém apenas o código: banco, segredos e chaves ficam fora.
FROM python:3.14.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /opt/controle-de-atestados

COPY deploy/requirements-server.txt /tmp/requirements-server.txt
RUN pip install --no-cache-dir --root-user-action=ignore -r /tmp/requirements-server.txt \
    && pip check && rm /tmp/requirements-server.txt

COPY app/ ./app/
RUN python -m compileall -q app

# O compose substitui pelo UID/GID do usuário dedicado do servidor.
USER 10001:10001
ENTRYPOINT ["python", "-m", "app.backend.server"]
