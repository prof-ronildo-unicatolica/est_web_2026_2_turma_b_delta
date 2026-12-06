# Estágio II em Desenvolvimento Web — Turma B · Equipe Delta

Repositório oficial da equipe **Delta** (Turma B) na disciplina de **Estágio II em
Desenvolvimento Web** — 2026.2.

## Integrantes

- Mateus Peixoto de Sousa
- Ester Luiza de Souza Lima
- Thiago de Sousa Silva
- João Victor Crispim Pinheiro
- Maria Sharon Silva Oliveira

## Começando

Este repositório **já vem com o projeto-base pronto**: backend em FastAPI, frontend em
React e toda a infraestrutura (PostgreSQL, MongoDB, RabbitMQ) em Docker. Você não
precisa criar a estrutura do zero — seu trabalho é evoluí-la a cada sprint.

Para colocar tudo no ar:

```bash
# 1. Clone o repositório (o clone já cai na branch develop)
git clone <url-ssh-deste-repositorio>
cd <pasta-do-repositorio>

# 2. Suba a stack completa (a primeira vez demora alguns minutos)
cp .env.exemplo .env
# Preencha o .env antes de continuar.
docker compose up -d --build

# 3. Confirme que a API respondeu
curl http://localhost:8000/api/v1/health
```

| Serviço | Endereço |
| :--- | :--- |
| Frontend | http://localhost:5173 |
| API + Swagger | http://localhost:8000/docs |
| Painel do RabbitMQ | http://localhost:15672 |
| E-mails enviados (Mailpit) | http://localhost:8025 |

📖 **Passo a passo completo** — pré-requisitos de instalação, como rodar o backend fora
do Docker, o que já vem pronto e solução de problemas comuns:
[**Guia de Primeiros Passos**](https://github.com/prof-ronildo-unicatolica/estagio-desenvolvimento-web/blob/main/docs/04_guias_tutoriais/guia_primeiros_passos.md)

## Fluxo de trabalho

A branch padrão do repositório é a **`develop`** — é nela que o trabalho da equipe
acontece. A `main` é reservada para versões estáveis e **não** recebe commits diretos.

**Regras:**

1. Trabalhe sempre a partir da `develop`, e nunca faça commit direto nela.
2. Crie sua branch **a partir da `develop`**, com nome descritivo
   (ex: `feature/cadastro-hospede`, `fix/validacao-cpf`).
3. Abra o **Pull Request sempre com destino à `develop`** — nunca para a `main`.
4. O PR precisa da revisão de pelo menos um colega antes do merge.

Revisar os Pull Requests dos colegas também conta como contribuição avaliada.

```bash
# 1. Garanta que sua develop local está atualizada
git checkout develop
git pull origin develop

# 2. Crie sua branch a partir da develop
git checkout -b feature/minha-tarefa

# 3. Trabalhe, comite e envie
git add .
git commit -m "feat: descreve o que foi feito"
git push -u origin feature/minha-tarefa

# 4. Abra o Pull Request no GitHub com destino à branch develop
```

## Documentação da disciplina

Plano de ensino, arquitetura, roadmap das sprints e guias de instalação:
https://github.com/prof-ronildo-unicatolica/estagio-desenvolvimento-web


## Demonstração do sistema

1. Prepare o administrador conforme o [guia do backend](apps/services/core-service/README.md#3-administrador-e-credenciais-antigas) e execute `docker compose exec core-service poetry run python -m app.core.seed_catalogo`.
2. No frontend, crie uma conta de hóspede e busque um hotel em Quixadá com datas futuras. Consulte o preço com opcionais, complete o perfil, confirme a reserva e acompanhe o status em **Reservas**.
3. Entre como administrador. Em **Catálogo**, gerencie os cadastros da rede. Em **Reservas**, consulte o histórico de auditoria pelo código da reserva.
4. Confira a API no [Swagger local](http://localhost:8000/docs). Importe [a coleção Postman](docs/hotelaria.postman_collection.json) para repetir o fluxo pela API.

Na defesa, demonstre como o PostgreSQL controla reservas concorrentes, como o
RabbitMQ separa a solicitação do pagamento e como o MongoDB mantém a projeção
do catálogo e a auditoria.

### Fila de espera para quartos ocupados

Na busca, um hóspede autenticado pode selecionar **Avise-me se liberar** para um
quarto ocupado. A seção **Fila de espera** mostra as inscrições para períodos
futuros, os avisos recebidos e a opção de remover cada inscrição.

Para demonstrar, confirme uma reserva em uma conta e inscreva outra conta na fila
do mesmo quarto para as mesmas datas. Cancele a primeira reserva e acompanhe a seção
**Fila de espera** na outra conta. A página atualiza a lista a cada 15 segundos.
O aviso permite retomar a busca com as datas preenchidas. A reserva continua
sujeita à disponibilidade no momento da confirmação.

O backend grava o evento `quarto-liberado` no outbox junto com a mudança de status.
O worker de reservas consome a fila no RabbitMQ e grava o aviso no PostgreSQL
somente quando todas as noites inscritas estiverem livres. Junto com esse aviso,
entra na fila um e-mail de **Vaga liberada** para a pessoa inscrita.

### Avisos por e-mail

O hóspede recebe e-mail quando a reserva é confirmada, recusada (com o motivo) ou
cancelada (com multa e reembolso), e quando vaga o quarto da sua fila de espera.
No docker-compose nenhum e-mail sai para a internet: todos chegam no Mailpit, em
http://localhost:8025, inclusive o de **Esqueci minha senha**.

Para demonstrar, faça e cancele uma reserva no frontend e abra o Mailpit. O
`notificacao-worker` envia cada aviso uma vez só, mesmo que o RabbitMQ entregue a
mensagem de novo. Detalhes no [guia do backend](apps/services/core-service/README.md#avisos-por-e-mail).

### Fotos dos hotéis e quartos

Depois do seed do catálogo, a busca já mostra fotos de cada hotel e de cada
quarto, num carrossel. Para trocar as fotos, entre como administrador e abra
**Catálogo** → **Hotéis** (ou **Quartos**) → **Editar**: dá para enviar várias
de uma vez, escolher a capa, mudar a ordem e apagar. Os arquivos ficam no
MongoDB (GridFS) e os dados de cada foto no PostgreSQL. Detalhes no
[guia do backend](apps/services/core-service/README.md#fotos-dos-hotéis-e-quartos).
