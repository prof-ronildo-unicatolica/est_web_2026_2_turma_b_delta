import { useEffect, useState } from 'react'
import AuthModal from './components/AuthModal'
import BuscaHoteis from './components/BuscaHoteis'
import PainelReservas from './components/PainelReservas'
import PainelCatalogo from './components/PainelCatalogo'

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1'
const TOKEN_KEY = 'reservas_access_token'

export default function App() {
  const [account, setAccount] = useState(null)
  const [checkingSession, setCheckingSession] = useState(true)
  const [authMode, setAuthMode] = useState(null)
  const [authError, setAuthError] = useState('')
  const [authMessage, setAuthMessage] = useState('')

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
          throw new Error('Não foi possível verificar a sessão')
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

  useEffect(() => {
    function pedirNovoLogin() {
      setAccount(null)
      setAuthError('')
      setAuthMessage('Sua sessão expirou. Entre novamente.')
      setAuthMode('login')
    }
    window.addEventListener('reservas-sessao-expirada', pedirNovoLogin)
    return () => window.removeEventListener('reservas-sessao-expirada', pedirNovoLogin)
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

  async function enviarAutenticacao(form) {
    setAuthError('')
    setAuthMessage('')
    const isRegister = authMode === 'register'
    try {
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
    <div className="bg-light min-vh-100 pb-5">

      <nav className="navbar navbar-expand-lg navbar-dark bg-dark shadow-sm mb-4 sticky-top">
        <div className="container">
          <a className="navbar-brand d-flex align-items-center" href="#">
            <span className="fs-4 fw-bold text-primary">Rede Hoteleira</span>

          </a>
          <button className="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#navbarNav" aria-controls="navbarNav" aria-expanded="false" aria-label="Toggle navigation">
            <span className="navbar-toggler-icon"></span>
          </button>
          <div className="collapse navbar-collapse" id="navbarNav">
            <ul className="navbar-nav me-auto">
              <li className="nav-item">
                <a className="nav-link" href="#busca-hoteis">Buscar hotéis</a>
              </li>
              {account?.is_admin && (
                <li className="nav-item">
                  <a className="nav-link" href="#painel-catalogo">Catálogo</a>
                </li>
              )}
            </ul>
            <div className="d-flex align-items-center gap-2">
              {account ? (
                <>
                  <a className="nav-link text-light" href="#painel-reservas">Reservas</a>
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
        </div>
      </nav>

      <main className="container">
        <h1 className="visually-hidden">Rede Hoteleira</h1>
        <BuscaHoteis key={account?.email ?? 'visitante'} account={account} />
        {account && <PainelReservas key={account.email} admin={account.is_admin} />}
        {account?.is_admin && <PainelCatalogo key={account.email} />}
      </main>
      {authMode && (
        <AuthModal
          mode={authMode}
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
