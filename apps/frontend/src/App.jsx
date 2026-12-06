
import { useEffect, useState } from 'react'
import AuthModal from './components/AuthModal'
import BuscaHoteis from './components/BuscaHoteis'
import PainelReservas from './components/PainelReservas'
import PainelFilaEspera from './components/FilaEspera'
import PainelCatalogo from './components/PainelCatalogo'
import PainelFavoritos from './components/PainelFavoritos'
import { consultarApi } from './reservasApi'

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1'
const TOKEN_KEY = 'reservas_access_token'

export default function App() {
  const [account, setAccount] = useState(null)
  const [checkingSession, setCheckingSession] = useState(true)
  const [authMode, setAuthMode] = useState(null)
  const [authError, setAuthError] = useState('')
  const [authMessage, setAuthMessage] = useState('')
  const [tokenRedefinicao, setTokenRedefinicao] = useState(null)
  const [favoritos, setFavoritos] = useState(null)
  const [erroFavoritos, setErroFavoritos] = useState('')
  const [salvandoFavorito, setSalvandoFavorito] = useState(false)
  const [versaoFila, setVersaoFila] = useState(0)
  const [versaoRemocao, setVersaoRemocao] = useState(0)
  const [consultaFila, setConsultaFila] = useState(null)
  const [menuMobileAberto, setMenuMobileAberto] = useState(false)
  useEffect(() => {
    if (!menuMobileAberto) return

    const fecharMenu = (evento) => {
      if (evento.key === 'Escape') {
        setMenuMobileAberto(false)
      }
    }

    window.addEventListener('keydown', fecharMenu)

    return () => {
      window.removeEventListener('keydown', fecharMenu)
    }
  }, [menuMobileAberto])
  const consultaAtiva = consultaFila?.email === account?.email ? consultaFila : null
  const hospede = account && !account.is_admin
  const contaComFavoritos = hospede ? account.email : null

  // Link do e-mail "esqueci minha senha": /?redefinir=<token>.
  useEffect(() => {
    const url = new URL(window.location.href)
    const token = url.searchParams.get('redefinir')
    if (!token) return

    setTokenRedefinicao(token)
    setAuthMode('reset')
    url.searchParams.delete('redefinir')
    window.history.replaceState(null, '', url.pathname + url.search + url.hash)
  }, [])

  // Recarrega os favoritos sempre que muda a conta de hospede logada.
  useEffect(() => {
    if (!contaComFavoritos) {
      setFavoritos(null)
      return
    }

    const controller = new AbortController()
    setErroFavoritos('')

    consultarApi('/favoritos', { signal: controller.signal })
      .then(setFavoritos)
      .catch((error) => {
        if (!controller.signal.aborted) setErroFavoritos(error.message)
      })

    return () => controller.abort()
  }, [contaComFavoritos])

  async function alternarFavorito(hotel) {
    if (!account) {
      setAuthError('')
      setAuthMessage('Entre na sua conta para guardar hotéis favoritos.')
      setAuthMode('login')
      return
    }

    const jaFavorito = favoritos?.some((favorito) => favorito.id === hotel.id)
    setSalvandoFavorito(true)
    setErroFavoritos('')

    try {
      await consultarApi(`/favoritos/${hotel.id}`, {
        method: jaFavorito ? 'DELETE' : 'PUT',
      })
      setFavoritos(await consultarApi('/favoritos'))
    } catch (error) {
      setErroFavoritos(error.message)
    } finally {
      setSalvandoFavorito(false)
    }
  }

  useEffect(() => {
    const token = sessionStorage.getItem(TOKEN_KEY)

    if (!token) {
      setCheckingSession(false)
      return
    }

    fetch(`${API_BASE}/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((response) => {
        if (response.status === 401) {
          sessionStorage.removeItem(TOKEN_KEY)
          return null
        }

        if (!response.ok) {
          throw new Error('Não foi possível verificar a sessão.')
        }

        return response.json()
      })
      .then((profile) => {
        if (profile) setAccount(profile)
      })
      .catch(() => {
        setAccount(null)
      })
      .finally(() => setCheckingSession(false))
  }, [])


  function abrirAutenticacao(mode) {
    setAuthError('')
    setAuthMessage('')
    setAuthMode(mode)
  }

  function sair() {
    sessionStorage.removeItem(TOKEN_KEY)
    setAccount(null)
    setAuthMode(null)
    setAuthError('')
    setAuthMessage('')
  }

  async function enviarAutenticacao(form, token) {
    setAuthError('')
    setAuthMessage('')

    const isRegister = authMode === 'register'

    try {
      if (authMode === 'forgot') {
        const response = await fetch(`${API_BASE}/auth/esqueci-senha`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: form.email }),
        })

        const result = await response.json()

        if (!response.ok) {
          setAuthError(result.detail || 'Não foi possível solicitar a redefinição.')
          return false
        }

        setAuthMessage(result.message)
        return true
      }

      if (authMode === 'reset') {
        if (form.senha !== form.confirmacao) {
          setAuthError('As senhas não conferem.')
          return false
        }

        const response = await fetch(`${API_BASE}/auth/redefinir-senha`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            token,
            nova_senha: form.senha,
          }),
        })

        const result = await response.json()

        if (!response.ok) {
          setAuthError(result.detail || 'Não foi possível redefinir a senha.')
          return false
        }

        setAuthMessage(result.message)
        setTokenRedefinicao(null)
        setAuthMode('login')
        return true
      }

      const response = await fetch(
        `${API_BASE}/auth/${isRegister ? 'register' : 'login'}`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(
            isRegister
              ? { nome: form.nome, email: form.email, senha: form.senha }
              : { email: form.email, senha: form.senha },
          ),
        },
      )

      if (isRegister) {
        if (!response.ok) {
          setAuthError(
            'Confira o nome, o e-mail e a senha (mínimo 8 caracteres e até 72 bytes).',
          )
          return false
        }

        const result = await response.json()
        setAuthMessage(result.message)
        setAuthMode('login')
        return true
      }

      if (!response.ok) {
        setAuthError('E-mail ou senha inválidos.')
        return false
      }

      const result = await response.json()
      const profileResponse = await fetch(`${API_BASE}/auth/me`, {
        headers: { Authorization: `Bearer ${result.access_token}` },
      })

      if (!profileResponse.ok) {
        setAuthError('Não foi possível iniciar a sessão. Tente novamente.')
        return false
      }

      const profile = await profileResponse.json()
      sessionStorage.setItem(TOKEN_KEY, result.access_token)
      setAccount(profile)
      setAuthMode(null)
      return true
    } catch {
      setAuthError('Não foi possível conectar ao serviço de autenticação.')
      return false
    }
  }



  return (
    <div className="hotel-app">
      <nav className="hotel-navbar">
        <div className="hotel-container navbar-content">
          <a className="hotel-logo" href="#">
            <span className="logo-icon">H</span>
            hospeda<span>+</span>
          </a>

          <button
            className={`menu-mobile-toggle ${menuMobileAberto ? 'menu-aberto' : ''}`}
            type="button"
            aria-label={menuMobileAberto ? 'Fechar menu' : 'Abrir menu'}
            aria-expanded={menuMobileAberto}
            aria-controls="menu-navegacao"
            onClick={() => setMenuMobileAberto((aberto) => !aberto)}
          >
            <span></span>
            <span></span>
            <span></span>
          </button>

          <div
            className={`navbar-links ${menuMobileAberto ? 'menu-aberto' : ''}`}
            id="menu-navegacao"
            onClick={() => setMenuMobileAberto(false)}
          >
            <a href="#inicio">Início</a>
            <a href="#busca-hoteis">Hospedagens</a>

            {hospede && (
              <>
                <a href="#painel-favoritos">Favoritos</a>
                <a href="#painel-fila-espera">Fila de espera</a>
              </>
            )}

            {account && (
              <a href="#painel-reservas">Reservas</a>
            )}

            {account?.is_admin && (
              <a href="#painel-catalogo">Catálogo</a>
            )}

            <a href="#sobre">Sobre</a>
          </div>


          <div className="navbar-conta d-flex align-items-center gap-2">
            {account ? (
              <>
                <span className="badge text-bg-secondary">
                  {account.is_admin ? 'Administrador' : 'Hóspede'}
                </span>
                <button
                  className="btn btn-outline-primary btn-sm px-3"
                  type="button"
                  onClick={() => abrirAutenticacao('profile')}
                >
                  Perfil
                </button>
                <button
                  className="btn btn-primary btn-sm px-3"
                  type="button"
                  onClick={sair}
                >
                  Sair
                </button>
              </>
            ) : (
              <>
                <button
                  className="btn btn-outline-primary btn-sm px-3"
                  type="button"
                  onClick={() => abrirAutenticacao('login')}
                  disabled={checkingSession}
                >
                  Entrar
                </button>
                <button
                  className="btn btn-primary btn-sm px-3"
                  type="button"
                  onClick={() => abrirAutenticacao('register')}
                  disabled={checkingSession}
                >
                  Criar conta
                </button>
              </>
            )}
          </div>
        </div>
      </nav>

      <main>
        <section className="hero-section" id="inicio">
          <div className="hero-overlay"></div>

          <div className="hotel-container hero-content">
            <span className="hero-tag">SUA PRÓXIMA VIAGEM COMEÇA AQUI</span>

            <h1>
              Encontre o lugar
              <br />
              perfeito para <span>ficar.</span>
            </h1>

            <p>
              Compare hospedagens, descubra destinos e encontre
              a melhor opção para sua viagem.
            </p>

          </div>
        </section>

        <div className="hotel-container py-4">
          <BuscaHoteis
            key={`busca-${account?.email ?? 'visitante'}-${consultaAtiva?.vez ?? 0}`}
            account={account}
            datasIniciais={consultaAtiva?.datas}
            onInscrever={() => setVersaoFila((versao) => versao + 1)}
            versaoRemocao={versaoRemocao}
            favoritos={new Set(favoritos?.map((hotel) => hotel.id) ?? [])}
            onAlternarFavorito={hospede ? alternarFavorito : undefined}
          />

          {hospede && (
            <PainelFavoritos
              favoritos={favoritos}
              erro={erroFavoritos}
              ocupado={salvandoFavorito}
              onRemover={alternarFavorito}
            />
          )}

          {hospede && (
            <PainelFilaEspera
              key={`fila-${account.email}`}
              versao={versaoFila}
              onAlterar={() => {
                setVersaoFila((versao) => versao + 1)
                setVersaoRemocao((versao) => versao + 1)
              }}
              onConsultar={({ cidade, check_in, check_out }) => setConsultaFila((atual) => ({
                email: account.email,
                vez: (atual?.vez ?? 0) + 1,
                datas: { cidade, check_in, check_out },
              }))}
            />
          )}

          {/* Os keys recriam os paineis quando a conta muda; o prefixo evita key repetido. */}
          {account && (
            <PainelReservas key={`reservas-${account.email}`} admin={account.is_admin} />
          )}

          {account?.is_admin && <PainelCatalogo key={`catalogo-${account.email}`} />}
        </div>
      </main>

      <footer className="hotel-footer" id="sobre">
        <div className="hotel-container">
          <a className="hotel-logo" href="#">
            <span className="logo-icon">H</span>
            hospeda<span>+</span>
          </a>
          <p>Encontre sua próxima hospedagem com mais facilidade.</p>
          <small>Projeto acadêmico · Estágio II · 2026</small>
        </div>
      </footer>

      {authMode && (
        <AuthModal
          mode={authMode}
          tokenRedefinicao={tokenRedefinicao}
          account={account}
          error={authError}
          message={authMessage}
          onClose={() => setAuthMode(null)}
          onLogout={sair}
          onModeChange={abrirAutenticacao}
          onSubmit={enviarAutenticacao}
        />
      )}
    </div>
  )
}
