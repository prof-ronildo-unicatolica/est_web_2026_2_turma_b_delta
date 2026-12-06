# Core Service - Backend (FastAPI + PostgreSQL + MongoDB)

Este diretório contém o **Core Service**, a API principal do Sistema de Reservas de Rede Hoteleira, desenvolvida em **FastAPI** (Python). 

Atualmente, o projeto inclui uma estrutura de tutorial acadêmico que demonstra o acesso e a manipulação de dados em bancos relacional (PostgreSQL via SQLAlchemy e Alembic) e NoSQL (MongoDB via Motor).

---

## Tecnologias e Dependências

* **Framework Web**: [FastAPI](https://fastapi.tiangolo.com/) (assíncrono e de alto desempenho).
* **Banco de Dados Relacional**: PostgreSQL (gerenciado via SQLAlchemy ORM).
* **Versionamento de Banco**: Alembic (gerencia migrações e seeds).
* **Banco de Dados NoSQL**: MongoDB (acessado assincronamente através da biblioteca Motor).
* **Validação de Dados**: Pydantic e Pydantic Settings (carrega variáveis do `.env`).
* **Segurança/Criptografia**: passlib com bcrypt (para criptografar senhas).

---

## Como Executar o Backend Localmente

### 1. Pré-requisitos
Tenha Docker Compose e Python instalados. Configure os arquivos de ambiente
antes de iniciar os serviços.

### 2. Configurar o Arquivo de Variáveis (.env)
Duplique o arquivo `.env.exemplo` da raiz com o nome `.env`. Preencha as
credenciais de PostgreSQL, MongoDB e RabbitMQ com valores próprios do ambiente.
O exemplo deixa os campos secretos vazios para impedir que um valor padrão seja
usado sem querer.

Para executar a API diretamente no host, copie também `env_example` deste
diretório para `.env` e configure os endereços locais dos bancos nesse arquivo.

Gere uma chave JWT forte em vez de reutilizar uma chave do exemplo:

```bash
openssl rand -hex 32
```

Configure o resultado em `SECRET_KEY`. `CORS_ALLOWED_ORIGINS` deve conter apenas
as origens reais do frontend, separadas por vírgula.

Na raiz do projeto, inicie os serviços depois de preencher `.env`:

```bash
docker compose up -d --build
```

### 3. Administrador e credenciais antigas

O seed de administrador do PostgreSQL foi removido por uma nova migração. As
credenciais antigas de MongoDB não são mais criadas no início da API; para
remover a conta de demonstração que já possa existir nesse banco, execute uma
vez após iniciar os serviços de dados:

```bash
docker compose exec core-service poetry run python -m app.core.cleanup_legacy_mongo_admin
```

Depois de aplicar as migrações (`alembic upgrade head`), crie um administrador
informando valores somente no ambiente do processo. O script não imprime nem
armazena a senha em texto:

```bash
# Informe cada valor quando solicitado; a senha não aparece na tela.
read -r ADMIN_NAME
read -r ADMIN_EMAIL
read -r -s ADMIN_PASSWORD
export ADMIN_NAME ADMIN_EMAIL ADMIN_PASSWORD
docker compose exec \
  -e ADMIN_NAME="$ADMIN_NAME" \
  -e ADMIN_EMAIL="$ADMIN_EMAIL" \
  -e ADMIN_PASSWORD="$ADMIN_PASSWORD" \
  core-service poetry run python -m app.core.create_admin
unset ADMIN_PASSWORD
```

### Dados de demonstração do catálogo

Para testar busca, preço e reserva sem cadastrar nada à mão, rode o seed do
catálogo depois das migrações. Ele cria 3 cidades do Ceará, 5 hotéis com
comodidades, 14 quartos, 4 temporadas, 4 serviços adicionais e 24 fotos (2 por
hotel e 1 por quarto; créditos em `app/core/fotos_demo/CREDITOS.md`):

```bash
docker compose exec core-service poetry run python -m app.core.seed_catalogo
```

O seed pode ser repetido: ele só cria o que ainda não existe e não altera
registros que o administrador já editou. As fotos só entram em hotel ou quarto
que ainda não tem nenhuma. Os dados ficam em `app/core/seed_catalogo.py`.

Credenciais que já foram usadas em um deploy precisam ser rotacionadas no
provedor que mantém esse ambiente e atualizadas nos segredos de execução; um PR
não consegue confirmar nem alterar segredos de infraestrutura. Trocar
`SECRET_KEY` invalida os JWTs existentes.

---

### 4. Instalação e Execução

#### Opção A: Com Virtualenv Padrão (`venv`)
1. **Criar e Ativar Ambiente Virtual**:
   * No Linux/macOS:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```
   * No Windows (PowerShell):
     ```powershell
     python -m venv .venv
     .venv\Scripts\Activate.ps1
     ```
2. **Instalar Dependências**:
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```
3. **Rodar Migrações (Alembic)**:
   ```bash
   alembic upgrade head
   ```
4. **Executar o Servidor**:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

---

#### Opção B: Com Poetry
1. **Instalar e Ativar Ambiente**:
   ```bash
   poetry config virtualenvs.in-project true
   poetry install
   poetry shell
   ```
2. **Rodar Migrações (Alembic)**:
   ```bash
   poetry run alembic upgrade head
   ```
3. **Executar o Servidor**:
   ```bash
   poetry run uvicorn app.main:app --reload --port 8000
   ```

---

## Rotas Disponíveis (Endpoints)

Após iniciar o servidor, acesse a documentação interativa oficial do Swagger em **`http://localhost:8000/docs`**.

* **`GET /`**: Rota raiz de boas-vindas.
* **`GET /api/v1/health`**: Verifica a saúde do sistema e testa ativamente a conexão com o Postgres e MongoDB.
* **`GET /api/v1/sobre`**: Retorna dados de equipes e relacionamentos complexos do banco (Professor, Disciplina, Stacks, Tecnologias e Linguagens).
* **`POST /api/v1/auth/register`** e **`POST /api/v1/auth/login`**: Cadastro e login com JWT.
* **`GET /api/v1/hospedes/me`**: Perfil de hóspede vinculado à conta autenticada.
* **`POST /api/v1/reservas`**: Solicita uma reserva (responde `202`; veja a seção de reservas abaixo).
* **`GET /api/v1/reservas/{id}/status`**: Estado atual e histórico da reserva.
* **`PATCH /api/v1/reservas/{id}/cancelar`**: Cancela aplicando a política de multa e reembolso.
* **`POST|GET /api/v1/reservas/{id}/avaliacao`**: Avaliação da estadia pelo próprio hóspede.
* **`GET /api/v1/reservas/{id}/cancelamento`**: Prévia da multa e do reembolso, sem cancelar.
* **`GET /api/v1/hoteis/{id}/avaliacoes`**: Avaliações públicas do hotel (nota média, total e as mais recentes).
* **`GET /api/v1/quartos/{id}/calendario?inicio=&dias=`**: Noites livres e diária de cada noite, com temporada (até 62 dias).
* **`GET /api/v1/favoritos`**, **`PUT|DELETE /api/v1/favoritos/{hotel_id}`**: Hotéis favoritos do usuário logado.
* **`POST /api/v1/auth/esqueci-senha`** e **`POST /api/v1/auth/redefinir-senha`**: Link de uso único para criar uma nova senha.
* **`/api/v1/temporadas`** e **`/api/v1/servicos-adicionais`**: Multiplicadores de temporada e serviços contratáveis (escrita só para administradores).
* **`GET|POST /api/v1/hoteis/{id}/fotos`** e **`GET|POST /api/v1/quartos/{id}/fotos`**: Fotos do hotel e do quarto, a capa primeiro (enviar só para administradores).
* **`GET /api/v1/fotos/{id}?tamanho=grande|miniatura`** e **`PATCH|DELETE /api/v1/fotos/{id}`**: Arquivo da foto em WebP; mudar a posição no álbum e apagar (administradores).

As portas de PostgreSQL, MongoDB e RabbitMQ no Compose ficam vinculadas a
`127.0.0.1`; não as publique diretamente na internet.

---

## Fotos dos hotéis e quartos

O administrador envia as fotos pelo painel **Catálogo** (editar um hotel ou um
quarto). Cada hotel e cada quarto tem um álbum de até 10 fotos, e a primeira é
a capa. A busca (`GET /hoteis/busca`) traz `fotos` em cada hotel e em cada
quarto, já na ordem do álbum.

* **Conferência:** a API olha o conteúdo do arquivo, não a extensão. Aceita
  JPEG, PNG e WebP de até 5 MB e 40 megapixels. A foto é girada como o celular
  mostrou e salva em WebP em dois tamanhos (até 1280 px e miniatura de até
  400 px). Salvar de novo apaga os dados escondidos (EXIF), como a localização
  GPS de quem tirou.
* **Onde fica:** o PostgreSQL guarda de quem é cada foto, a ordem e o tamanho
  (tabela `fotos`, migração `010`). Os arquivos ficam no MongoDB, no GridFS
  (bucket `fotos`). Apagar a foto, o quarto ou o hotel também apaga os
  arquivos.
* **Erros:** arquivo grande demais `413`; arquivo que não é foto `422`; álbum
  cheio `409`; MongoDB fora do ar `503`.
* **No Docker:** o nginx do frontend aceita até 6 MB em `/api` (o padrão dele é
  1 MB).

---

## Reservas: preço, fila e worker

### Fluxo

1. `POST /api/v1/reservas` valida os dados, calcula o preço **no servidor** e
   grava a reserva como `pendente`. Responde `202` com o cabeçalho `Location`
   apontando para `/api/v1/reservas/{id}/status`.
2. Na mesma transação fica gravada, na tabela `mensagens_outbox`, a mensagem
   para a fila `solicitacoes-reserva`. Ela é publicada logo depois da resposta;
   se o RabbitMQ estiver fora do ar, a reserva é aceita do mesmo jeito e o
   `reserva-worker` reenvia a mensagem quando o broker voltar.
3. O `reserva-worker` consome uma mensagem por vez: trava o quarto no banco,
   confere a vaga, segura o quarto (`processando`), simula o pagamento e
   confirma — ou recusa com o motivo visível no status.

| Estado | Significado |
| :--- | :--- |
| `pendente` | Gravada; mensagem ainda não publicada. |
| `em_fila` | Publicada em `solicitacoes-reserva`. |
| `processando` | Quarto seguro; pagamento em andamento. |
| `confirmada` | Pagamento aprovado. |
| `recusada` | `motivo_recusa`: `sem_vaga`, `pagamento_recusado`, `pagamento_indisponivel` ou `erro_processamento`. |
| `cancelada` / `concluida` | Cancelada pelo hóspede ou estadia encerrada. |

### Regras de preço

* A diária cobre `adultos_inclusos` adultos (padrão: a capacidade do quarto);
  cada adulto além deles paga `valor_adulto_extra` por noite.
* Crianças de 6 a 12 anos pagam 50% do `valor_adulto_extra`; bebês de até 5
  anos não pagam. Todos contam na capacidade do quarto. Berço só com bebê.
* O multiplicador de temporada vale noite a noite (diária e extras). A
  temporada do próprio hotel tem prioridade sobre a da rede toda.
* Early check-in e late check-out custam 30% da diária do quarto (já com
  temporada) da primeira e da última noite.
* A tarifa não reembolsável tem 10% de desconto sobre a hospedagem; serviços
  adicionais ficam fora do desconto.
* Estadia de até 30 diárias, com até 365 dias de antecedência (fuso de Fortaleza).

Exemplo: diária de R$ 150, 2 adultos inclusos, adulto extra a R$ 60; 3 adultos,
1 criança e 1 bebê; 2 noites em alta temporada (x1,5); early check-in; tarifa
não reembolsável → (225 + 90 + 45) x 2 + 67,50 − 78,75 = **R$ 708,75**.

### Cancelamento e avaliação

* Reembolsável: grátis até 48h antes do check-in (14h); depois, multa de uma
  diária (a primeira noite como foi cobrada). Não reembolsável: retém 100%.
* Pedido ainda na fila cancela sem custo. Não é possível cancelar durante o
  processamento do pagamento nem depois do horário de check-in.
* Só o hóspede da reserva avalia, com a reserva confirmada e depois do
  check-out (12h). Uma avaliação por estadia.

### Funções do hóspede

* **Avaliações públicas:** mostram só o primeiro nome e a inicial do sobrenome
  de quem avaliou ("Maria S.").
* **Calendário de preços:** uma noite fica ocupada pelas mesmas reservas que
  bloqueiam o quarto na busca (processando ou confirmada). O preço é a diária
  base com a temporada do dia; o valor final continua vindo do orçamento.
* **Favoritos:** adicionar e remover são idempotentes (repetir não dá erro).
* **Esqueci minha senha:** a resposta é a mesma para e-mail cadastrado ou não.
  O link vale `REDEFINICAO_SENHA_MINUTOS` (30 min), serve uma vez só, e pedir de
  novo invalida o anterior. O banco guarda só o hash SHA-256 do token. O link
  aponta para `FRONTEND_URL`. No docker-compose o e-mail vai para o Mailpit
  (veja abaixo).

### Avisos por e-mail

O hóspede recebe e-mail quando a reserva é **confirmada**, **recusada** (com o
motivo) ou **cancelada** (com multa e reembolso). Quem está na **fila de espera**
recebe e-mail quando o quarto fica livre nas datas pedidas.

* O aviso entra no outbox na mesma transação da mudança de status, já com os
  dados do momento. O despachante do outbox publica na fila
  `notificacoes-email`, e o `notificacao-worker` monta o texto e envia.
* **Sem repetição:** cada aviso tem um `evento_id`. Os já enviados ficam em
  `notificacoes_enviadas` (migração `009`), e mensagem entregue de novo não vira
  um segundo e-mail.
* **Sem perda:** se o servidor de e-mail falhar, o worker tenta 3 vezes. Se
  continuar falhando, a mensagem fica guardada em `notificacoes-email.dlq`
  (aparece no painel do RabbitMQ) em vez de sumir. Aviso impossível de montar
  vai direto para essa fila de descarte.
* **Mailpit:** no docker-compose, todo e-mail (avisos e "esqueci minha senha")
  vai para o Mailpit, uma caixa de e-mail de teste. Veja em
  **http://localhost:8025**; nada sai para a internet.
* **Servidor de verdade:** preencha `SMTP_HOST`, `SMTP_PORT`, `SMTP_TLS=true`,
  `SMTP_USUARIO`, `SMTP_SENHA` e `SMTP_REMETENTE` no `.env`. Sem `SMTP_HOST`
  (fora do docker-compose), o e-mail só aparece no log.

### Concorrência, duplicidade e falhas

* O worker trava a linha do quarto (`SELECT ... FOR UPDATE`) durante a
  verificação de vaga, e a migração `005` cria no PostgreSQL a restrição
  `ex_reservas_quarto_sem_sobreposicao` (`EXCLUDE`): duas reservas em
  `processando`/`confirmada` nunca ocupam o mesmo quarto em períodos sobrepostos.
* O cabeçalho `Idempotency-Key` faz o reenvio do mesmo pedido devolver a
  reserva original. Mensagens reentregues são ignoradas se a reserva já foi
  processada; uma entrega interrompida retoma de onde parou sem cobrar duas vezes.
* Mensagem impossível de processar vai para `solicitacoes-reserva.dlq`. Banco
  fora do ar devolve a mensagem para a fila. Gateway de pagamento instável é
  tentado 3 vezes com espera crescente.
* O pagamento é simulado: aprova até `PAGAMENTO_LIMITE_APROVACAO`
  (padrão R$ 20.000,00) e recusa acima disso.

### Auditoria

Os eventos oficiais `RESERVA_SOLICITADA`, `RESERVA_EM_FILA`,
`PAGAMENTO_APROVADO` e `RESERVA_CANCELADA` passam pela fila
`auditoria-reservas` e o `audit-worker` os grava na coleção
`historico_auditoria` do MongoDB, somente por inserção. O `_id` de cada
documento é o id do evento, então uma reentrega não duplica o registro. O
histórico completo de estados também fica na tabela `historico_reservas`.

### Testes

```bash
poetry run pytest
# Cobertura dos services
poetry run pytest --cov=app/services --cov-report=term-missing
```

O cenário concorrente precisa de um PostgreSQL de verdade (o SQLite dos testes
não tem travas de linha nem `EXCLUDE`). Use um banco descartável — o teste apaga
e recria o schema, e por isso exige `teste` no nome do banco:

```bash
docker run --rm -d --name pg-teste -e POSTGRES_USER=teste -e POSTGRES_PASSWORD=teste -e POSTGRES_DB=reservas_teste -p 127.0.0.1:55432:5432 postgres:16-alpine
TEST_POSTGRES_URL=postgresql://teste:teste@127.0.0.1:55432/reservas_teste poetry run pytest tests/test_concorrencia_postgres.py -v
docker stop pg-teste
```

---

## Estrutura de Diretórios Interna

```text
├── alembic/                  # Configurações e scripts de migração do banco relacional
│   └── versions/             # Histórico de alterações e dados seeds estruturados
├── app/
│   ├── api/
│   │   └── v1/               # Controladores e Rotas da API (health e sobre)
│   ├── core/
│   │   ├── config.py         # Variáveis e configurações obtidas do .env
│   │   ├── database.py       # Gerenciamento de conexões com Postgres e MongoDB
│   │   ├── create_admin.py   # Criação explícita de administrador via ambiente
│   │   └── cleanup_legacy_mongo_admin.py # Remoção pontual da conta antiga de demonstração
│   ├── models/               # Modelos ORM SQLAlchemy (relacionamento 1:1, 1:N, N:M)
│   ├── schemas/              # Schemas Pydantic (validação de dados e Swagger)
│   ├── repositories/         # Camada de abstracao de dados (queries SQL)
│   ├── services/             # Logica de negocio intermediaria
│   ├── workers/              # Consumidores do RabbitMQ (reservas e auditoria)
│   └── main.py               # Inicializador do app FastAPI e eventos de startup
├── env_example               # Template visível de variáveis de ambiente para os alunos
├── pyproject.toml            # Arquivo de dependências do Poetry
└── requirements.txt          # Dependências legíveis para instalação via pip tradicional
```
