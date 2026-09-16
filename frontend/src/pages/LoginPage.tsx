import { useState, type FormEvent } from "react";
import { Navigate } from "react-router";
import { useAuth } from "../auth";

export function LoginPage() {
  const { session, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  if (session) return <Navigate to="/" replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setLoading(true); setError("");
    try { await login(email, password); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "No fue posible iniciar sesión"); }
    finally { setLoading(false); }
  }

  return (
    <main className="login-page">
      <section className="login-aside">
        <div className="brand brand-large"><span className="brand-mark">SP</span><span><strong>SIG Positiva</strong><small>Control operativo OCA</small></span></div>
        <div><span className="eyebrow">Trazabilidad de punta a punta</span><h1>Cada actividad, soporte y decisión en un solo lugar.</h1><p>Asigne, programe, ejecute, haga seguimiento, apruebe, facture y cierre directamente en el SIG.</p></div>
        <div className="login-feature"><span>01</span><p><strong>Procedimiento integrado</strong>Doce etapas y 97 controles por actividad.</p></div>
        <div className="login-feature"><span>02</span><p><strong>Gestión verificable</strong>Asignación, evidencias, estados y cierre auditados.</p></div>
      </section>
      <section className="login-form-wrap">
        <form className="login-form" onSubmit={submit}>
          <span className="eyebrow">Acceso seguro</span><h2>Iniciar sesión</h2><p>Ingrese con el usuario creado para desarrollo.</p>
          <label>Correo electrónico<input type="email" autoComplete="username" required value={email} onChange={(event) => setEmail(event.target.value)} /></label>
          <label>Contraseña<input type="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} /></label>
          {error && <div className="alert alert-error" role="alert">{error}</div>}
          <button className="primary-button" disabled={loading}>{loading ? "Validando…" : "Ingresar"}</button>
          <small className="form-note">El administrador inicial se crea desde la línea de comandos. No hay credenciales predeterminadas.</small>
        </form>
      </section>
    </main>
  );
}
