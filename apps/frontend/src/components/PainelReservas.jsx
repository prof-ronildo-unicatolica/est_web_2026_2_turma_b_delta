import { useEffect, useState } from 'react'
import { consultarApi, formatarPreco } from '../reservasApi'

const cancelaveis = ['pendente', 'em_fila', 'confirmada']

function Avaliacao({ reserva }) {
  const [avaliacao, setAvaliacao] = useState(null)
  const [erro, setErro] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [carregando, setCarregando] = useState(true)

  useEffect(() => {
    const controller = new AbortController()
    consultarApi(`/reservas/${reserva.id}/avaliacao`, { signal: controller.signal })
      .then(setAvaliacao)
      .catch((error) => {
        if (!controller.signal.aborted && error.status !== 404) setErro(error.message)
      })
      .finally(() => {
        if (!controller.signal.aborted) setCarregando(false)
      })
    return () => controller.abort()
  }, [reserva.id])

  async function enviar(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setEnviando(true)
    setErro('')
    try {
      setAvaliacao(await consultarApi(`/reservas/${reserva.id}/avaliacao`, {
        method: 'POST',
        body: { nota: Number(form.get('nota')), comentario: form.get('comentario') || null },
      }))
    } catch (error) {
      setErro(error.message)
    } finally {
      setEnviando(false)
    }
  }

  if (carregando) return <p role="status">Consultando avaliação…</p>
  if (avaliacao) return <p role="status">Avaliação registrada · {avaliacao.nota}/5 {avaliacao.comentario}</p>

  return (
    <form className="mt-3" onSubmit={enviar}>
      <label className="form-label d-block">
        Nota
        <select className="form-select" name="nota" defaultValue="5">
          {[5, 4, 3, 2, 1].map((nota) => <option key={nota}>{nota}</option>)}
        </select>
      </label>
      <label className="form-label d-block">
        Comentário (opcional)
        <textarea className="form-control" name="comentario" maxLength={1000} />
      </label>
      <button className="btn btn-primary btn-sm" disabled={enviando}>Enviar avaliação</button>
      {erro && <p className="text-danger" role="alert">{erro}</p>}
    </form>
  )
}

function Historico({ reserva }) {
  const [historico, setHistorico] = useState(null)
  const [erro, setErro] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    consultarApi(`/reservas/${reserva.id}/status`, { signal: controller.signal })
      .then((status) => setHistorico(status.historico))
      .catch((error) => {
        if (!controller.signal.aborted) setErro(error.message)
      })
    return () => controller.abort()
  }, [reserva.id, reserva.status])

  if (erro) return <p className="text-danger small" role="alert">{erro}</p>
  if (!historico) return <p className="small" role="status">Carregando histórico…</p>
  return (
    <ol className="small mt-2 mb-2">
      {historico.map((item, indice) => (
        <li key={indice}>
          {new Date(item.criado_em).toLocaleString('pt-BR', { timeZone: 'America/Fortaleza' })}
          {' · '}{item.status_novo}{item.detalhe && ` · ${item.detalhe}`}
        </li>
      ))}
    </ol>
  )
}

export default function PainelReservas({ admin }) {
  const [reservas, setReservas] = useState(null)
  const [erro, setErro] = useState('')
  const [eventos, setEventos] = useState(null)
  const [erroAuditoria, setErroAuditoria] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [historicoAberto, setHistoricoAberto] = useState(null)
  const [previa, setPrevia] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    consultarApi('/reservas', { signal: controller.signal }).then(setReservas).catch((error) => {
      if (!controller.signal.aborted) setErro(error.message)
    })
    return () => controller.abort()
  }, [])

  async function atualizar() {
    setOcupado(true)
    setErro('')
    try {
      setReservas(await consultarApi('/reservas'))
    } catch (error) {
      setErro(error.message)
    } finally {
      setOcupado(false)
    }
  }

  // Antes de cancelar, mostra a multa e o reembolso calculados pelo servidor.
  async function prepararCancelamento(reserva) {
    setOcupado(true)
    setErro('')
    try {
      const dados = await consultarApi(`/reservas/${reserva.id}/cancelamento`)
      setPrevia({ reservaId: reserva.id, dados })
    } catch (error) {
      setErro(error.message)
    } finally {
      setOcupado(false)
    }
  }

  async function cancelar(reserva) {
    setOcupado(true)
    setErro('')
    try {
      const atualizada = await consultarApi(`/reservas/${reserva.id}/cancelar`, { method: 'PATCH' })
      setReservas((lista) => lista.map((item) => item.id === atualizada.id ? atualizada : item))
      setPrevia(null)
    } catch (error) {
      setErro(error.message)
    } finally {
      setOcupado(false)
    }
  }

  async function baixarComprovante(reserva) {
    setOcupado(true)
    setErro('')
    try {
      const pdf = await consultarApi(`/reservas/${reserva.id}/comprovante`, { formato: 'blob' })
      const url = URL.createObjectURL(pdf)
      const link = document.createElement('a')
      link.href = url
      link.download = `comprovante-${reserva.id}.pdf`
      document.body.append(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) {
      setErro(error.message)
    } finally {
      setOcupado(false)
    }
  }

  async function consultarAuditoria(event) {
    event.preventDefault()
    const id = new FormData(event.currentTarget).get('reserva_id').trim()
    const query = new URLSearchParams(id ? { reserva_id: id } : {})
    setOcupado(true)
    setEventos(null)
    setErroAuditoria('')
    try {
      setEventos(await consultarApi(`/reservas/auditoria?${query}`))
    } catch (error) {
      setErroAuditoria(error.message)
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section id="painel-reservas" className="bg-white rounded shadow-sm p-4 mb-5">
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h2 className="h4 mb-0">{admin ? 'Administração de reservas' : 'Minhas reservas'}</h2>
        <button type="button" className="btn btn-outline-primary btn-sm" onClick={atualizar} disabled={ocupado}>
          Atualizar reservas
        </button>
      </div>
      {erro && <p className="alert alert-danger" role="alert">{erro}</p>}
      {!reservas && !erro && <p role="status">Carregando reservas…</p>}
      {reservas?.length === 0 && <p>Nenhuma reserva encontrada.</p>}
      {reservas?.map((reserva) => (
        <article key={reserva.id} className="border rounded p-3 mb-2">
          <h3 className="h6">{reserva.quarto.hotel.nome} · Quarto {reserva.quarto.numero}</h3>
          <p className="mb-1">{reserva.check_in} a {reserva.check_out} · {reserva.status} · {formatarPreco(reserva.valor_total)}</p>
          <p className="small mb-2">{reserva.id}{admin && ` · ${reserva.hospede.nome}`}</p>
          {reserva.motivo_recusa && <p>{reserva.motivo_recusa}</p>}
          {reserva.valor_reembolso !== null && (
            <p>Multa {formatarPreco(reserva.valor_multa)} · Reembolso {formatarPreco(reserva.valor_reembolso)}</p>
          )}
          {reserva.status === 'confirmada' && reserva.data_limite_cancelamento && (
            <p>Cancelamento gratuito até {new Date(reserva.data_limite_cancelamento).toLocaleString('pt-BR', { timeZone: 'America/Fortaleza' })} (horário do hotel).</p>
          )}
          {reserva.status === 'confirmada' && !reserva.data_limite_cancelamento && (
            <p>Tarifa não reembolsável. O cancelamento retém o valor da reserva.</p>
          )}
          <div className="d-flex flex-wrap gap-2">
            <button type="button" className="btn btn-outline-secondary btn-sm"
              aria-expanded={historicoAberto === reserva.id}
              onClick={() => setHistoricoAberto((atual) => atual === reserva.id ? null : reserva.id)}>
              {historicoAberto === reserva.id ? 'Ocultar histórico' : 'Ver histórico'}
            </button>
            {reserva.status === 'confirmada' && (
              <button type="button" className="btn btn-outline-primary btn-sm" disabled={ocupado}
                onClick={() => baixarComprovante(reserva)}>Baixar comprovante (PDF)</button>
            )}
            {cancelaveis.includes(reserva.status) && previa?.reservaId !== reserva.id && (
              <button type="button" className="btn btn-outline-danger btn-sm" disabled={ocupado}
                onClick={() => prepararCancelamento(reserva)}>Cancelar reserva</button>
            )}
          </div>
          {historicoAberto === reserva.id && <Historico reserva={reserva} />}
          {previa?.reservaId === reserva.id && (
            <div className="border border-danger-subtle rounded p-3 mt-2">
              {previa.dados.pode_cancelar ? (
                <>
                  <p className="mb-2">
                    Se cancelar agora: multa {formatarPreco(previa.dados.valor_multa)} ·
                    reembolso {formatarPreco(previa.dados.valor_reembolso)}.
                  </p>
                  <div className="d-flex flex-wrap gap-2">
                    <button type="button" className="btn btn-danger btn-sm" disabled={ocupado}
                      onClick={() => cancelar(reserva)}>Confirmar cancelamento</button>
                    <button type="button" className="btn btn-outline-secondary btn-sm" disabled={ocupado}
                      onClick={() => setPrevia(null)}>Manter reserva</button>
                  </div>
                </>
              ) : (
                <>
                  <p className="mb-2">{previa.dados.motivo}</p>
                  <button type="button" className="btn btn-outline-secondary btn-sm"
                    onClick={() => setPrevia(null)}>Fechar</button>
                </>
              )}
            </div>
          )}
          {!admin && ['confirmada', 'concluida'].includes(reserva.status)
            && Date.now() >= Date.parse(`${reserva.check_out}T12:00:00-03:00`)
            && <Avaliacao reserva={reserva} />}
        </article>
      ))}
      {admin && (
        <div className="mt-4">
          <h3 className="h5">Auditoria de reservas</h3>
          <form onSubmit={consultarAuditoria} className="d-flex align-items-end flex-wrap gap-2 mb-3">
            <label className="form-label mb-0">
              Código da reserva (opcional)
              <input className="form-control" name="reserva_id"
                pattern="[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}" />
            </label>
            <button className="btn btn-outline-primary" disabled={ocupado}>Consultar eventos</button>
          </form>
          {erroAuditoria && <p className="alert alert-danger" role="alert">{erroAuditoria}</p>}
          {eventos?.length === 0 && <p>Nenhum evento encontrado.</p>}
          {eventos?.length > 0 && (
            <div className="table-responsive">
              <table className="table table-sm">
                <thead><tr><th>Registro</th><th>Evento</th><th>Reserva</th></tr></thead>
                <tbody>
                  {eventos.map((evento) => (
                    <tr key={evento.evento_id}>
                      <td>{new Date(evento.ocorrido_em || evento.registrado_em).toLocaleString('pt-BR')}</td>
                      <td>{evento.evento}</td><td>{evento.reserva_id}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
