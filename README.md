# API Assíncrona & Worker com FastAPI e Redis

![CI](https://github.com/yagojardimm/Redis-API-e-Worker/actions/workflows/ci.yml/badge.svg)

Serviço backend em **FastAPI + Redis** que demonstra três padrões essenciais de sistemas distribuídos de alta performance em um único ambiente orquestrado via **Docker Compose**:

- **Cache-Aside com TTL:** acelera consultas custosas com cabeçalho observável `X-Cache: HIT/MISS`.
- **Fila Produtor/Consumidor:** desacopla processamento em background via `LPUSH` na API e `BRPOP` no Worker.
- **Rate Limiting & Métricas por IP:** proteção contra abuso com janelas deslizantes via `INCR` + `EXPIRE`, retornando `429 Too Many Requests` e cabeçalhos padrão (`X-RateLimit-*`, `Retry-After`).

---

## Arquitetura

```mermaid
flowchart LR
    Client["Cliente HTTP"] --> Middleware["Middleware Rate Limit & Métricas"]
    Middleware --> API["FastAPI (:8000)"]
    API <-->|"Cache-Aside (GET/SET + TTL)"| Redis[("Redis 7")]
    API -->|"LPUSH queue:orders"| Redis
    Redis -->|"BRPOP queue:orders"| Worker["Async Worker"]
    Worker -->|"HSET order:<id> status=processed"| Redis
```

---

## Endpoints

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/health` | Healthcheck da API |
| `GET` | `/products/{product_id}` | Consulta produto com cache-aside (TTL configurável) e header `X-Cache` |
| `POST` | `/orders` | Enfileira pedido no Redis (`LPUSH`) para processamento assíncrono pelo Worker |
| `GET` | `/orders/{order_id}` | Consulta o status e payload de um pedido (`queued` -> `processed`) |
| `GET` | `/stats` | Exibe total de requisições, contagem por rota, tamanho da fila e configuração de rate limit |

---

## Como Executar

### 1. Clonar o repositório
```bash
git clone https://github.com/yagojardimm/Redis-API-e-Worker.git
cd Redis-API-e-Worker
cp .env.example .env
```

### 2. Subir API, Redis e Worker
```bash
docker compose up --build
```

- **API:** `http://localhost:8000`
- **Documentação Swagger:** `http://localhost:8000/docs`

---

## Exemplos de Uso

### Testar Cache-Aside (MISS -> HIT)
```bash
# 1ª chamada (~1.5s) -> X-Cache: MISS
curl -i http://localhost:8000/products/1

# 2ª chamada (dentro do TTL) -> X-Cache: HIT
curl -i http://localhost:8000/products/1
```

### Enfileirar Pedido e Acompanhar o Worker
```bash
curl -X POST http://localhost:8000/orders \
  -H "Content-Type: application/json" \
  -d '{"cliente":"Ana","produto":"Livro","quantidade":2}'

# Acompanhar consumo em background
docker compose logs -f worker

# Consultar status atualizado
curl http://localhost:8000/orders/<ORDER_ID>
```

### Consultar Métricas e Rate Limit
```bash
curl http://localhost:8000/stats
```
Ao exceder `RATE_LIMIT_MAX_REQUESTS` dentro da janela configurada, a API responde com `HTTP 429` e os headers `X-RateLimit-Limit`, `X-RateLimit-Remaining` e `Retry-After`.

---

## Variáveis de Ambiente

| Variável | Descrição | Padrão |
| :--- | :--- | :--- |
| `REDIS_URL` | URL de conexão com o Redis | `redis://localhost:6379/0` |
| `CACHE_TTL_SECONDS` | Tempo de vida do cache (segundos) | `30` |
| `QUEUE_NAME` | Nome da lista Redis usada como fila | `queue:orders` |
| `RATE_LIMIT_MAX_REQUESTS` | Máximo de requisições por IP na janela | `10` |
| `RATE_LIMIT_WINDOW_SECONDS` | Duração da janela de rate limit (segundos) | `60` |

---

## Testes Automatizados

Com uma instância Redis rodando localmente (ou via `docker compose up -d redis`):

```bash
pip install -r requirements-dev.txt
pytest -v
```
