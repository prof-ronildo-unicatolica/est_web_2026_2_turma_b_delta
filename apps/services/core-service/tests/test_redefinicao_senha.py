import logging
import re
from datetime import timedelta

import pytest

from app.api.v1 import auth
from app.core import correio
from app.core.config import settings
from app.models.redefinicao_senha import TokenRedefinicaoSenha
from app.models.reserva import agora_utc
from app.services.redefinicao_senha_service import hash_do_token

SENHA_ANTIGA = "senha-fixture-usuario"


@pytest.fixture
def emails(monkeypatch):
    enviados = []
    monkeypatch.setattr(
        auth,
        "enviar_email",
        lambda destinatario, assunto, texto: enviados.append(
            {"para": destinatario, "assunto": assunto, "texto": texto}
        ),
    )
    return enviados


def pedir_link(client, email):
    resposta = client.post("/api/v1/auth/esqueci-senha", json={"email": email})
    assert resposta.status_code == 202
    return resposta.json()["message"]


def token_do(email_enviado):
    return re.search(r"redefinir=([\w-]+)", email_enviado["texto"]).group(1)


def redefinir(client, token, nova_senha="nova-senha-segura"):
    return client.post(
        "/api/v1/auth/redefinir-senha", json={"token": token, "nova_senha": nova_senha}
    )


def login(client, email, senha):
    return client.post("/api/v1/auth/login", json={"email": email, "senha": senha})


def test_email_desconhecido_tem_a_mesma_resposta_e_nao_envia(
    client, criar_usuario, emails
):
    criar_usuario("maria@teste.com")

    desconhecido = pedir_link(client, "ninguem@teste.com")
    conhecido = pedir_link(client, " Maria@Teste.com ")

    assert desconhecido == conhecido
    assert [email["para"] for email in emails] == ["maria@teste.com"]


def test_fluxo_completo(client, criar_usuario, emails, db_session):
    criar_usuario("maria@teste.com")
    pedir_link(client, "maria@teste.com")
    token = token_do(emails[0])

    assert f"{settings.FRONTEND_URL}/?redefinir={token}" in emails[0]["texto"]
    # O banco guarda so o hash: o token do e-mail nao aparece em lugar nenhum.
    registro = db_session.query(TokenRedefinicaoSenha).one()
    assert registro.token_hash == hash_do_token(token) != token

    resposta = redefinir(client, token)

    assert resposta.status_code == 200
    assert login(client, "maria@teste.com", "nova-senha-segura").status_code == 200
    assert login(client, "maria@teste.com", SENHA_ANTIGA).status_code == 401
    # O link e de uso unico.
    segunda = redefinir(client, token, "outra-senha-qualquer")
    assert segunda.status_code == 400
    assert "Link invalido" in segunda.json()["detail"]


def test_pedir_de_novo_invalida_o_link_anterior(client, criar_usuario, emails):
    criar_usuario("maria@teste.com")
    pedir_link(client, "maria@teste.com")
    pedir_link(client, "maria@teste.com")
    antigo, novo = token_do(emails[0]), token_do(emails[1])

    assert redefinir(client, antigo).status_code == 400
    assert redefinir(client, novo).status_code == 200


def test_link_expirado(client, criar_usuario, emails, db_session):
    criar_usuario("maria@teste.com")
    pedir_link(client, "maria@teste.com")
    db_session.query(TokenRedefinicaoSenha).update(
        {"expira_em": agora_utc() - timedelta(minutes=1)}
    )
    db_session.commit()

    assert redefinir(client, token_do(emails[0])).status_code == 400
    assert login(client, "maria@teste.com", SENHA_ANTIGA).status_code == 200


def test_token_inventado_returns_400(client):
    assert redefinir(client, "x" * 43).status_code == 400


def test_senha_nova_curta_returns_422(client, criar_usuario, emails):
    criar_usuario("maria@teste.com")
    pedir_link(client, "maria@teste.com")

    assert redefinir(client, token_do(emails[0]), "curta").status_code == 422


def test_sem_smtp_o_email_vai_para_o_log(monkeypatch, caplog):
    monkeypatch.setattr(settings, "SMTP_HOST", "")

    with caplog.at_level(logging.WARNING, logger="app.correio"):
        enviado = correio.enviar_email(
            "maria@teste.com", "Assunto", "Link: http://x/?redefinir=abc"
        )

    assert enviado is True

    assert "maria@teste.com" in caplog.text
    assert "redefinir=abc" in caplog.text


class SmtpFalso:
    enviados = []

    def __init__(self, host, port, timeout):
        self.chamadas = [("conectar", host, port)]

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        return False

    def starttls(self):
        self.chamadas.append(("starttls",))

    def login(self, usuario, senha):
        self.chamadas.append(("login", usuario))

    def send_message(self, mensagem):
        SmtpFalso.enviados.append((self.chamadas, mensagem))


def test_com_smtp_envia_pelo_servidor(monkeypatch):
    for campo, valor in {
        "SMTP_HOST": "smtp.exemplo.com",
        "SMTP_PORT": 2525,
        "SMTP_USUARIO": "conta",
        "SMTP_SENHA": "segredo",
        "SMTP_TLS": True,
    }.items():
        monkeypatch.setattr(settings, campo, valor)
    monkeypatch.setattr(correio.smtplib, "SMTP", SmtpFalso)
    SmtpFalso.enviados.clear()

    assert correio.enviar_email("maria@teste.com", "Assunto", "Corpo do e-mail") is True

    chamadas, mensagem = SmtpFalso.enviados[0]
    assert chamadas == [
        ("conectar", "smtp.exemplo.com", 2525),
        ("starttls",),
        ("login", "conta"),
    ]
    assert mensagem["To"] == "maria@teste.com"
    assert mensagem.get_content().strip() == "Corpo do e-mail"


def test_falha_no_smtp_nao_derruba_a_api(monkeypatch, caplog):
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.exemplo.com")

    def recusar(*args, **kwargs):
        raise OSError("conexao recusada")

    monkeypatch.setattr(correio.smtplib, "SMTP", recusar)

    with caplog.at_level(logging.ERROR, logger="app.correio"):
        enviado = correio.enviar_email("maria@teste.com", "Assunto", "Corpo")

    assert enviado is False

    assert "Falha ao enviar e-mail" in caplog.text
