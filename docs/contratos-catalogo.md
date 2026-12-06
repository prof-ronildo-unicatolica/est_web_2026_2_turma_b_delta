# Contratos do catálogo (Frente 2)

Referência para as Frentes 3 (busca e navegação) e 4 (reservas e checkout).
Todas as rotas ficam sob `/api/v1`. O Swagger completo está em `/docs`.

## Convenções

- **IDs**: UUID em texto (`"3f0c…"`).
- **Datas**: `AAAA-MM-DD`. Em temporadas, `data_fim` é a última noite (inclusive).
- **Dinheiro**: decimal com 2 casas, serializado como **texto** (`"250.00"`).
  Use `Number(valor)` só para exibir; não faça conta de preço no front: o
  valor final da reserva é sempre calculado no servidor.
- **Acesso**:
  - **Público**: sem token.
  - **Admin**: `Authorization: Bearer <token>` de uma conta com `is_admin`.
    Sem token: `401`. Token de cliente: `403`.
- **Erros**: corpo `{"detail": "..."}`.
  - `404`: o registro (ou um ID relacionado) não existe.
  - `409`: conflito, como nome repetido, período sobreposto ou registro em uso.
  - `422`: dados inválidos, como nome vazio, faixa de valor ou período invertido.
- **Edição (`PATCH`)**: só os campos enviados mudam. Campos obrigatórios podem
  ser omitidos, mas não enviados como `null`.

## Cidades

| Método | Rota | Acesso | Observação |
|---|---|---|---|
| GET | `/cidades` | Público | Lista todas |
| POST | `/cidades` | Admin | `409` se o nome já existir |
| PATCH | `/cidades/{id}` | Admin | |
| DELETE | `/cidades/{id}` | Admin | `409` se a cidade tiver hotéis |

Campos: `nome` (1–100, sem espaços nas pontas), `uf` (2 letras, salva em
maiúsculas), `limite_geojson` (só na entrada; `Polygon` ou `MultiPolygon`).
Resposta: `id`, `nome`, `uf`.

## Hotéis e comodidades

| Método | Rota | Acesso | Observação |
|---|---|---|---|
| GET | `/hoteis?cidade_id=` | Público | Filtro opcional por cidade |
| GET | `/hoteis/{id}` | Público | Detalhes do hotel |
| POST | `/hoteis` | Admin | `404` se a cidade não existir |
| PATCH | `/hoteis/{id}` | Admin | `{"ativo": false}` tira o hotel da busca sem apagar |
| DELETE | `/hoteis/{id}` | Admin | `409` se algum quarto já tiver reserva |
| PUT | `/hoteis/{id}/comodidades` | Admin | Corpo `{"comodidade_ids": [...]}`; substitui a lista |
| GET | `/comodidades` | Público | Ordem alfabética |
| POST | `/comodidades` | Admin | `409` se o nome já existir (sem diferenciar maiúsculas) |
| DELETE | `/comodidades/{id}` | Admin | Também sai dos hotéis |

Resposta de hotel:

```json
{
  "id": "uuid",
  "nome": "Hotel Serra do Estevao",
  "cidade": {"id": "uuid", "nome": "Quixada", "uf": "CE"},
  "estrelas": 4,
  "endereco": "Estrada da Serra do Estevao, km 8",
  "latitude": "-4.997300",
  "longitude": "-38.986100",
  "descricao": "Hotel de serra com piscina e trilhas.",
  "comodidades": [{"id": "uuid", "nome": "Piscina"}],
  "ativo": true
}
```

`estrelas` vai de 1 a 5, `latitude` de -90 a 90 e `longitude` de -180 a 180.
Todos esses campos podem vir `null` em hotéis antigos.

A busca (`GET /hoteis/busca`, Frente 3) lê uma cópia do catálogo no MongoDB.
Toda mudança em cidade, hotel, comodidade ou quarto grava um evento
`catalogo.hotel.atualizar` no outbox, e o `catalogo-worker` atualiza essa cópia
em poucos segundos.

## Quartos

| Método | Rota | Acesso | Observação |
|---|---|---|---|
| GET | `/quartos?hotel_id=` | Público | |
| GET | `/quartos/disponiveis?hotel_id=&check_in=&check_out=` | Público | Livres no período |
| GET | `/quartos/{id}` | Público | |
| POST | `/quartos` | Admin | `409` se o número já existir no hotel |
| PATCH | `/quartos/{id}` | Admin | `409` se reduzir a capacidade abaixo de uma reserva em andamento |
| DELETE | `/quartos/{id}` | Admin | `409` se o quarto já tiver reserva (preserva o histórico) |

Campos:
- `numero` (1–10) e `tipo` (3–20).
- `capacidade`: total de pessoas, de 1 a 10.
- `max_adultos` e `max_criancas`: limites opcionais por faixa, sem exceder a capacidade total. Um limite nulo usa a capacidade total.
- `preco_diaria`: maior que 0.
- `adultos_inclusos`: adultos cobertos pela diária, de 1 até a capacidade.
  Se não for informado, vale a capacidade.
- `valor_adulto_extra`: valor por noite de cada adulto além dos inclusos.
  Criança de 6 a 12 anos paga 50% desse valor.

## Fotos

Cada hotel e cada quarto tem um álbum de até 10 fotos. A primeira (`ordem` 0)
é a capa.

| Método | Rota | Acesso | Observação |
|---|---|---|---|
| GET | `/hoteis/{id}/fotos` | Público | Só as do hotel (sem as dos quartos) |
| POST | `/hoteis/{id}/fotos` | Admin | `multipart/form-data`, campo `arquivo` |
| GET | `/quartos/{id}/fotos` | Público | |
| POST | `/quartos/{id}/fotos` | Admin | `multipart/form-data`, campo `arquivo` |
| GET | `/fotos/{id}?tamanho=grande` | Público | Arquivo WebP; `tamanho=miniatura` para a menor |
| PATCH | `/fotos/{id}` | Admin | `{"posicao": 0}` vira capa; devolve o álbum reordenado |
| DELETE | `/fotos/{id}` | Admin | Os outros sobem uma posição |

Resposta de foto: `{"id": "uuid", "ordem": 0, "largura": 1280, "altura": 853}`.
`largura` e `altura` são da versão grande.

- **Arquivo aceito:** JPEG, PNG ou WebP de até 5 MB e 40 megapixels, conferido
  pelo conteúdo (não pela extensão). Fora disso: `422`. Acima de 5 MB: `413`.
- **Álbum cheio** (10 fotos): `409`.
- **Armazenamento** (MongoDB) fora do ar: `503`.
- **Busca:** cada hotel de `GET /hoteis/busca` traz `fotos` (lista de
  `{"id", "largura", "altura"}`, a capa primeiro), e cada quarto também. A URL
  da imagem é `/api/v1/fotos/{id}` (com `?tamanho=miniatura` para a menor).
- **Cache:** o arquivo de uma foto nunca muda (foto nova ganha id novo), então
  a resposta vai com `Cache-Control: public, max-age=31536000, immutable`.

## Temporadas (tarifas)

| Método | Rota | Acesso | Observação |
|---|---|---|---|
| GET | `/temporadas?hotel_id=` | Público | Do hotel e as da rede toda |
| POST | `/temporadas` | Admin | `hotel_id` nulo = vale para a rede toda |
| PATCH | `/temporadas/{id}` | Admin | |
| DELETE | `/temporadas/{id}` | Admin | |

O `multiplicador` vai de 0 (exclusive) a 5 e é aplicado sobre a diária. No
mesmo escopo (o mesmo hotel, ou a rede toda), duas temporadas não podem cobrir
a mesma noite: `409`. A temporada do próprio hotel tem prioridade sobre a da
rede.

## Serviços adicionais

| Método | Rota | Acesso | Observação |
|---|---|---|---|
| GET | `/servicos-adicionais` | Público | Só os ativos |
| GET | `/servicos-adicionais/admin` | Admin | Inclui serviços inativos para reativação |
| POST | `/servicos-adicionais` | Admin | `409` se o nome já existir |
| PATCH | `/servicos-adicionais/{id}` | Admin | `{"ativo": true}` reativa |
| DELETE | `/servicos-adicionais/{id}` | Admin | Desativa (não apaga) |

Campos: `nome` (3–60), `preco` (0 ou mais), `cobranca` (`por_estadia` ou
`por_noite`), `ativo`. Reservas já feitas guardam o nome e o preço da época,
então editar um serviço só afeta reservas novas.

## Dados de demonstração

```bash
docker compose exec core-service poetry run python -m app.core.seed_catalogo
```

O seed cria 3 cidades, 8 comodidades, 5 hotéis, 14 quartos, 4 temporadas,
4 serviços e 24 fotos, e avisa a busca dos hotéis novos. Pode ser repetido sem
duplicar registros; as fotos só entram em hotel ou quarto que ainda não tem
nenhuma.
