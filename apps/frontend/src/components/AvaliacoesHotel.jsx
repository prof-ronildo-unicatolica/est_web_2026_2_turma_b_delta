import { useState } from 'react'
import { consultarApi } from '../reservasApi'

function estrelas(nota) {
  return '★'.repeat(nota) + '☆'.repeat(5 - nota)
}

export default function AvaliacoesHotel({ hotelId }) {
  const [aberto, setAberto] = useState(false)
  const [dados, setDados] = useState(null)
  const [erro, setErro] = useState('')

  async function alternar() {
    const abrir = !aberto
    setAberto(abrir)
    if (!abrir || dados) return
    setErro('')
    try {
      setDados(await consultarApi(`/hoteis/${hotelId}/avaliacoes?limite=10`))
    } catch (error) {
      setErro(error.message)
    }
  }

  return (
    <div className="mb-3">
      <button type="button" className="btn btn-link btn-sm p-0" aria-expanded={aberto} onClick={alternar}>
        {aberto ? 'Ocultar avaliações' : 'Ver avaliações dos hóspedes'}
      </button>
      {aberto && (
        <div className="border rounded p-3 mt-2">
          {erro && <p className="text-danger mb-0" role="alert">{erro}</p>}
          {!erro && !dados && <p className="mb-0" role="status">Carregando avaliações…</p>}
          {dados?.total === 0 && <p className="mb-0">Este hotel ainda não tem avaliações.</p>}
          {dados?.total > 0 && (
            <>
              <p className="fw-bold mb-2">
                {dados.media.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}/5 ·{' '}
                {dados.total} {dados.total === 1 ? 'avaliação' : 'avaliações'}
              </p>
              <ul className="list-unstyled mb-0">
                {dados.avaliacoes.map((avaliacao, indice) => (
                  <li key={indice} className="border-top pt-2 mt-2">
                    <span className="text-warning" aria-label={`Nota ${avaliacao.nota} de 5`}>
                      {estrelas(avaliacao.nota)}
                    </span>
                    <strong className="ms-2">{avaliacao.autor}</strong>
                    <small className="text-secondary ms-2">
                      {new Date(avaliacao.criada_em).toLocaleDateString('pt-BR')}
                    </small>
                    {avaliacao.comentario && <p className="mb-0">{avaliacao.comentario}</p>}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </div>
  )
}
