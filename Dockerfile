# Imagem da API. O frontend tem a sua (deploy/Dockerfile.web).
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Requisitos primeiro: a camada só é refeita quando o arquivo muda, e não
# a cada alteração de código.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY alembic/ alembic/
COPY src/ src/

# Usuário sem privilégios: se a aplicação for comprometida, o atacante não
# começa como root dentro do contêiner.
#
# `var/` (fotos, relatos, log de e-mail) é criado aqui, já do usuário gefi:
# em produção ele vira um volume, e o Docker só herda o dono da pasta da
# imagem se ela já existir quando o volume é montado pela primeira vez.
RUN useradd --create-home --uid 10001 gefi \
    && mkdir -p /app/var \
    && chown -R gefi:gefi /app
USER gefi

EXPOSE 8000

# --proxy-headers faz o uvicorn preencher request.client a partir do que o
# nginx envia. Sem isso o limite por IP contaria o IP do nginx e todo mundo
# dividiria o mesmo balde.
#
# --forwarded-allow-ips='*' diz "confie no X-Forwarded-For de quem falar
# comigo". Só é seguro porque este contêiner NÃO publica porta no host:
# na rede do compose, quem chega aqui é o nginx. Se um dia a porta for
# exposta, troque '*' pelo IP do proxy — senão qualquer um forja o
# cabeçalho e passa por baixo do limite.
CMD ["uvicorn", "src.main:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*"]
