import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth";

export default function Login() {
  const { login, user } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("demo@erisarecovery.com");
  const [password, setPassword] = useState("erisa1234");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) {
    navigate("/", { replace: true });
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email, password);
      navigate("/", { replace: true });
    } catch {
      setError("Incorrect email or password.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={submit}>
        <h1>ERISA Recovery</h1>
        <p className="sub">Claims analyst sign-in</p>
        <div className="field">
          <label>Email</label>
          <input value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
        </div>
        <div className="field">
          <label>Password</label>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        {error && <div className="error">{error}</div>}
        <button className="primary" style={{ width: "100%", marginTop: 6 }} disabled={busy}>
          {busy ? "Signing in..." : "Sign in"}
        </button>
        <div className="login-hint">
          Demo login is pre-filled. Each sample analyst (e.g. knguyen@erisarecovery.com)
          uses the password <b>erisa1234</b>.
        </div>
      </form>
    </div>
  );
}
