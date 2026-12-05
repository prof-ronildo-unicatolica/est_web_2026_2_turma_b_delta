import { useEffect, useState } from 'react'
import { consultarApi } from '../reservasApi'

function exibirData(data) {
  return data.split('-').reverse().join('/')
}

export function BotaoFilaEspera({ quarto, criterios, onInscrever }) {
  const [enviando, setEnviando] = useState(false)
  const [mensagem, setMensagem] = useState('')
  const [inscrito, setInscrito] = useState(false)

  async function inscrever() {
    setEnviando(true)
    setMensagem('')
    try {
      await consultarApi('/fila-espera', {
        method: 'POST',
        body: {
          quarto_id: quarto.id,
          check_in: criterios.check_in,
          check_out: criterios.check_out,
        },
      })
      setInscrito(true)
      onInscrever()
    } catch (error) {
      setMensagem(error.message)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <>
      <button className="btn btn-outline-primary btn-sm" type="button"
        disabled={enviando || inscrito} onClick={inscrever}>
        {inscrito ? 'Inscrição registrada' : enviando ? 'Inscrevendo…' : 'Avise-me se liberar'}
      </button>
      {inscrito && <a className="small ms-2" href="#painel-fila-espera">Ver fila de espera</a>}
      {mensagem && <p className="text-danger small mt-2" role="alert">{mensagem}</p>}
    </>
  )
}

export default function PainelFilaEspera({ versao, onConsultar, onAlterar }) {
  const [inscricoes, setInscricoes] = useState(null)
  const [erro, setErro] = useState('')
  const [erroRemocao, setErroRemocao] = useState('')
  const [removendo, setRemovendo] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    let timer

    async function atualizar() {
      try {
        const lista = await consultarApi('/fila-espera', { signal: controller.signal })
        if (!controller.signal.aborted) {
          setInscricoes(lista)
          setErro('')
        }
      } catch (error) {
        if (!controller.signal.aborted) setErro(error.message)
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(atualizar, 15000)
      }
    }

    atualizar()
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [versao])

  async function remover(id) {
    setRemovendo(id)
    setErroRemocao('')
    try {
      await consultarApi(`/fila-espera/${id}`, { method: 'DELETE' })
      setInscricoes((lista) => lista.filter((item) => item.id !== id))
      onAlterar()
    } catch (error) {
      setErroRemocao(error.message)
    } finally {
      setRemovendo(null)
    }
  }

  return (
    <section id="painel-fila-espera" className="mb-5">
      <h2>Fila de espera</h2>
      {erro && <p className="text-danger" role="alert">{erro}</p>}
      {erroRemocao && <p className="text-danger" role="alert">{erroRemocao}</p>}
      <div aria-live="polite">
        {!inscricoes && !erro && <p>Carregando inscrições…</p>}
        {inscricoes?.length === 0 && <p className="text-secondary">Você ainda não tem inscrições ativas.</p>}
        {inscricoes?.length > 0 && (
          <ul className="list-group">
            {inscricoes.map((item) => (
              <li key={item.id} className="list-group-item">
                <strong>{item.hotel} · Quarto {item.quarto}</strong>
                <p className="mb-2">
                  {exibirData(item.check_in)} a {exibirData(item.check_out)} ·{' '}
                  {item.notificado_em ? 'O período ficou disponível' : 'Aguardando disponibilidade'}
                </p>
                <a className="btn btn-outline-primary btn-sm me-2" href="#busca-hoteis"
                  onClick={() => onConsultar(item)}>Usar estas datas</a>
                <button className="btn btn-outline-secondary btn-sm" type="button"
                  disabled={removendo !== null} onClick={() => remover(item.id)}>
                  {removendo === item.id ? 'Removendo…' : 'Remover inscrição'}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}
