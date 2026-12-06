import { useState } from 'react'
import { enderecoDaFoto } from '../reservasApi'

export default function CarrosselFotos({ fotos, descricao, tamanho = 'grande', className = '' }) {
  const [atual, setAtual] = useState(0)
  if (!fotos?.length) return null
  const total = fotos.length
  // Uma busca nova pode trazer menos fotos que a anterior.
  const indice = Math.min(atual, total - 1)
  const foto = fotos[indice]

  return (
    <div className={`carrossel-fotos ${className}`.trim()} role="group"
      aria-roledescription="carrossel" aria-label={`Fotos: ${descricao}`}>
      <img src={enderecoDaFoto(foto.id, tamanho)} alt={`Foto ${indice + 1} de ${total} – ${descricao}`}
        loading="lazy" decoding="async" />
      {total > 1 && (
        <>
          <button type="button" className="carrossel-botao anterior" aria-label="Foto anterior"
            onClick={() => setAtual((indice - 1 + total) % total)}>‹</button>
          <button type="button" className="carrossel-botao proxima" aria-label="Próxima foto"
            onClick={() => setAtual((indice + 1) % total)}>›</button>
          <span className="carrossel-contador" aria-live="polite">{indice + 1} / {total}</span>
        </>
      )}
    </div>
  )
}
