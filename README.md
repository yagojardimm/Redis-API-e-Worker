# Atividade Redis + FastAPI

Projeto com as quatro fases da atividade:

- **Fase 01:** `docker-compose.yml` com Redis, API e Worker na rede `atividade-net`.
- **Fase 02:** endpoint com cache em Redis, TTL de 30 segundos e header `X-Cache: HIT/MISS`.
- **Fase 03:** fila produtor/consumidor com `LPUSH` na API e `BRPOP` no worker.
- **Fase 04:** contador de requisições com `INCR` e rate limiting por IP.

## Subir o ambiente

```bash
docker compose up --build
```

A API fica em:

```text
http://localhost:8000
```

Documentacao interativa:

```text
http://localhost:8000/docs
```

## Fase 02: cache com TTL

Primeira chamada demora cerca de 1,5s e retorna `X-Cache: MISS`:

```bash
curl -i http://localhost:8000/products/1
```

Chamando de novo antes de 30 segundos, a resposta vem do Redis e retorna `X-Cache: HIT`:

```bash
curl -i http://localhost:8000/products/1
```

Depois de 30 segundos, o cache expira e volta a ser `MISS`.

## Fase 03: fila com LPUSH e BRPOP

Criar um pedido:

```bash
curl -X POST http://localhost:8000/orders \
  -H "Content-Type: application/json" \
  -d '{"cliente":"Ana","produto":"Livro","quantidade":2}'
```

A API grava o pedido na lista Redis com `LPUSH`. O container `worker` consome bloqueando com `BRPOP`.

Ver logs do worker:

```bash
docker compose logs -f worker
```

Consultar um pedido pelo ID retornado:

```bash
curl http://localhost:8000/orders/COLE-O-ID-AQUI
```

## Fase 04: contador e rate limit

Ver contadores:

```bash
curl http://localhost:8000/stats
```

O limite padrao e de 10 requisicoes por IP a cada 60 segundos. Ao exceder, a API retorna `429` com headers:

- `X-RateLimit-Limit`
- `X-RateLimit-Remaining`
- `Retry-After`

Os valores podem ser ajustados no `docker-compose.yml`:

```yaml
CACHE_TTL_SECONDS: 30
RATE_LIMIT_MAX_REQUESTS: 10
RATE_LIMIT_WINDOW_SECONDS: 60
```
