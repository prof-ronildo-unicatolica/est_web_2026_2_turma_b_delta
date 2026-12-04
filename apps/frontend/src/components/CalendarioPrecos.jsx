import { useEffect, useState } from 'react'
import { consultarApi, formatarPreco } from '../reservasApi'

const DIAS_DA_SEMANA = ['D', 'S', 'T', 'Q', 'Q', 'S', 'S']
const MAXIMO_DIARIAS = 30

// Datas sempre como texto AAAA-MM-DD (em UTC) para o fuso do navegador nao
// trocar o dia.
function dataUtc(ano, mes, dia) {
  return new Date(Date.UTC(ano, mes, dia))
}

function texto(data) {
  return data.toISOString().slice(0, 10)
}

function diasNoMes(ano, mes) {
  return dataUtc(ano, mes + 1, 0).getUTCDate()
}

function mesInicial(dataInicial) {
  const base = dataInicial ? new Date(`${dataInicial}T00:00:00Z`) : new Date()
  return { ano: base.getUTCFullYear(), mes: base.getUTCMonth() }
}

function mesSeguinte({ ano, mes }) {
  return mes === 11 ? { ano: ano + 1, mes: 0 } : { ano, mes: mes + 1 }
}

function nomeDoMes({ ano, mes }) {
  const nome = dataUtc(ano, mes, 1).toLocaleDateString('pt-BR', {
    month: 'long', year: 'numeric', timeZone: 'UTC',
  })
  return nome.charAt(0).toUpperCase() + nome.slice(1)
}

function descricaoDoDia(dia) {
  const data = new Date(`${dia.data}T00:00:00Z`).toLocaleDateString('pt-BR', {
    day: 'numeric', month: 'long', timeZone: 'UTC',
  })
  if (dia.disponivel) return `${data}: ${formatarPreco(dia.preco)}`
  return `${data}: ${dia.motivo === 'ocupado' ? 'ocupado' : 'indisponível'}`
}

export default function CalendarioPrecos({ quarto, dataInicial, onEscolher }) {
  const [inicio, setInicio] = useState(() => mesInicial(dataInicial))
  const [calendario, setCalendario] = useState(null)
  const [erro, setErro] = useState('')
  const [entrada, setEntrada] = useState(null)
  const [saida, setSaida] = useState(null)
  const [aviso, setAviso] = useState('')

  // Dois meses seguidos: da para escolher uma estadia que vira o mes.
  const meses = [inicio, mesSeguinte(inicio)]

  useEffect(() => {
    const controller = new AbortController()
    const proximo = mesSeguinte(inicio)
    const dias = diasNoMes(inicio.ano, inicio.mes) + diasNoMes(proximo.ano, proximo.mes)
    const params = new URLSearchParams({ inicio: texto(dataUtc(inicio.ano, inicio.mes, 1)), dias })
    setCalendario(null)
    setErro('')
    consultarApi(`/quartos/${quarto.id}/calendario?${params}`, { signal: controller.signal })
      .then(setCalendario)
      .catch((error) => {
        if (!controller.signal.aborted) setErro(error.message)
      })
    return () => controller.abort()
  }, [quarto.id, inicio])

  const porData = Object.fromEntries((calendario?.dias ?? []).map((dia) => [dia.data, dia]))

  function noitesEntre(primeira, ultimaExclusiva) {
    const noites = []
    for (let data = new Date(`${primeira}T00:00:00Z`); texto(data) < ultimaExclusiva;
      data = dataUtc(data.getUTCFullYear(), data.getUTCMonth(), data.getUTCDate() + 1)) {
      noites.push(porData[texto(data)])
    }
    return noites
  }

  function escolher(dia) {
    setAviso('')
    if (!entrada || saida || dia.data <= entrada) {
      if (!dia.disponivel) return
      setEntrada(dia.data)
      setSaida(null)
      return
    }
    const noites = noitesEntre(entrada, dia.data)
    if (noites.some((noite) => !noite?.disponivel)) {
      setAviso('Há noites ocupadas nesse intervalo. Escolha outras datas.')
      return
    }
    if (noites.length > MAXIMO_DIARIAS) {
      setAviso(`A estadia pode ter no máximo ${MAXIMO_DIARIAS} diárias.`)
      return
    }
    setSaida(dia.data)
  }

  function mudarMes(passo) {
    setInicio(({ ano, mes }) => {
      const data = dataUtc(ano, mes + passo, 1)
      return { ano: data.getUTCFullYear(), mes: data.getUTCMonth() }
    })
  }

  const noitesEscolhidas = entrada && saida ? noitesEntre(entrada, saida) : []
  const soma = noitesEscolhidas.reduce((total, noite) => total + Number(noite.preco), 0)

  return (
    <div className="calendario-precos mt-3">
      <div className="d-flex justify-content-between align-items-center mb-2">
        <button type="button" className="btn btn-outline-secondary btn-sm" onClick={() => mudarMes(-1)}
          aria-label="Mês anterior">‹</button>
        <strong>Calendário do quarto {quarto.numero}</strong>
        <button type="button" className="btn btn-outline-secondary btn-sm" onClick={() => mudarMes(1)}
          aria-label="Próximo mês">›</button>
      </div>
      <p className="small text-secondary mb-2">
        Diária de cada noite em R$ (para até {calendario?.adultos_inclusos ?? quarto.capacidade} adultos).
        Toque na entrada e depois na saída.
      </p>
      {erro && <p className="text-danger" role="alert">{erro}</p>}
      {!erro && !calendario && <p role="status">Carregando calendário…</p>}
      {calendario && meses.map(({ ano, mes }) => {
        const vazios = dataUtc(ano, mes, 1).getUTCDay()
        return (
          <div key={`${ano}-${mes}`} className="mb-3">
            <p className="fw-semibold mb-1">{nomeDoMes({ ano, mes })}</p>
            <div className="calendario-grade">
              {DIAS_DA_SEMANA.map((letra, indice) => (
                <span key={indice} className="calendario-semana" aria-hidden="true">{letra}</span>
              ))}
              {Array.from({ length: vazios }, (_, indice) => <span key={`vazio-${indice}`} />)}
              {Array.from({ length: diasNoMes(ano, mes) }, (_, indice) => {
                const dia = porData[texto(dataUtc(ano, mes, indice + 1))]
                if (!dia) return <span key={indice} />
                const ehPonta = dia.data === entrada || dia.data === saida
                const noMeio = entrada && saida && dia.data > entrada && dia.data < saida
                // A saida pode cair num dia ocupado: so as noites precisam estar livres.
                const podeSerSaida = entrada && !saida && dia.data > entrada && dia.motivo === 'ocupado'
                return (
                  <button
                    key={dia.data}
                    type="button"
                    className={`calendario-dia${ehPonta ? ' selecionado' : ''}${noMeio ? ' no-intervalo' : ''}`}
                    disabled={!dia.disponivel && !podeSerSaida}
                    aria-pressed={ehPonta}
                    aria-label={descricaoDoDia(dia)}
                    onClick={() => escolher(dia)}
                  >
                    <span>{indice + 1}</span>
                    <small>{dia.disponivel ? Math.round(Number(dia.preco)) : '—'}</small>
                  </button>
                )
              })}
            </div>
          </div>
        )
      })}
      {aviso && <p className="text-danger small" role="alert">{aviso}</p>}
      {entrada && saida && (
        <div className="border rounded p-2 d-flex flex-wrap justify-content-between align-items-center gap-2">
          <span className="small">
            {noitesEscolhidas.length} {noitesEscolhidas.length === 1 ? 'diária' : 'diárias'} · soma das
            diárias {formatarPreco(soma)}
          </span>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => onEscolher(entrada, saida)}>
            Usar estas datas
          </button>
        </div>
      )}
    </div>
  )
}
