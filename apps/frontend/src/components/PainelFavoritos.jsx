export default function PainelFavoritos({ favoritos, erro, ocupado, onRemover }) {
  return (
    <section id="painel-favoritos" className="bg-white rounded shadow-sm p-4 mb-5">
      <h2 className="h4 mb-3">Meus favoritos</h2>
      {erro && <p className="alert alert-danger" role="alert">{erro}</p>}
      {!favoritos && !erro && <p role="status">Carregando favoritos…</p>}
      {favoritos?.length === 0 && (
        <p className="mb-0">
          Você ainda não tem hotéis favoritos. Use o botão “Favoritar” nos resultados da busca.
        </p>
      )}
      {favoritos?.length > 0 && (
        <div className="row g-3">
          {favoritos.map((hotel) => (
            <div className="col-md-6" key={hotel.id}>
              <article className="border rounded p-3 h-100 d-flex flex-column">
                <h3 className="h6 mb-1">{hotel.nome}</h3>
                <p className="text-secondary small mb-2">
                  {hotel.cidade?.nome}{hotel.cidade?.uf ? ` - ${hotel.cidade.uf}` : ''}
                  {hotel.estrelas ? ` · ${'★'.repeat(hotel.estrelas)}` : ''}
                </p>
                {hotel.ativo === false && (
                  <p className="badge text-bg-secondary align-self-start">Fora da busca no momento</p>
                )}
                {hotel.descricao && <p className="small flex-grow-1">{hotel.descricao}</p>}
                <button
                  type="button"
                  className="btn btn-outline-danger btn-sm align-self-start mt-auto"
                  disabled={ocupado}
                  onClick={() => onRemover(hotel)}
                >
                  Remover dos favoritos
                </button>
              </article>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
