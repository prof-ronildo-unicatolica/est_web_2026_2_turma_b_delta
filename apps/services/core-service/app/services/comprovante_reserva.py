from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.models.reserva import Reserva


def gerar_comprovante(reserva: Reserva) -> bytes:
    arquivo = BytesIO()
    documento = SimpleDocTemplate(
        arquivo, pagesize=A4, title="Comprovante de reserva", author="Rede Hoteleira"
    )
    titulo = ParagraphStyle(
        "Titulo",
        fontName="Helvetica-Bold",
        fontSize=24,
        leading=29,
        textColor=HexColor("#16365A"),
        spaceAfter=8,
    )
    texto = ParagraphStyle(
        "Texto",
        fontName="Helvetica",
        fontSize=11,
        leading=16,
        spaceAfter=5,
    )

    quarto = reserva.quarto
    total = f"{reserva.valor_total:,.2f}".translate(str.maketrans(",.", ".,"))
    campos = [
        ("Código da reserva", str(reserva.id)),
        ("Hóspede", reserva.hospede.nome),
        ("Hotel", quarto.hotel.nome),
        ("Quarto", quarto.numero),
        ("Check-in", reserva.check_in.strftime("%d/%m/%Y")),
        ("Check-out", reserva.check_out.strftime("%d/%m/%Y")),
        ("Valor total", f"R$ {total}"),
    ]
    conteudo = [
        Paragraph("Comprovante de reserva", titulo),
        Paragraph("Reserva confirmada", texto),
        Spacer(1, 16),
    ]
    conteudo.extend(
        Paragraph(f"<b>{rotulo}:</b> {escape(valor)}", texto)
        for rotulo, valor in campos
    )
    if reserva.servicos:
        conteudo.append(Spacer(1, 12))
        conteudo.append(Paragraph("<b>Serviços adicionais</b>", texto))
        conteudo.extend(
            Paragraph(f"{servico.quantidade} × {escape(servico.nome)}", texto)
            for servico in reserva.servicos
        )
    documento.build(conteudo)
    return arquivo.getvalue()
