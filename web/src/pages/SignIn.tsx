import { useState } from "react";
import { login } from "../lib/auth";

export default function SignIn() {
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className="signin">
      <h1>Step Challenge</h1>
      <p className="muted">Weekly results, records and every stat we can think of.</p>
      <button className="primary" onClick={() => login("/").catch((e) => setErr(e.message))}>Sign in with Google</button>
      {err && <p className="error">{err}</p>}
    </div>
  );
}
