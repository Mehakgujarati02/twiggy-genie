"use client";
import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport, getToolName, isToolUIPart } from "ai";
import { useEffect, useMemo, useState } from "react";

export default function Page() {
  const [token, setToken] = useState("");
  useEffect(() => setToken(sessionStorage.getItem("token") ?? ""), []);
  const save = (t: string) => { sessionStorage.setItem("token", t); setToken(t); };
  return (
    <main>
      <h1>Twiggy Genie</h1>
      {token ? <Chat token={token} logout={() => save("")} /> : <Login done={save} />}
    </main>
  );
}

function Login({ done }: { done: (token: string) => void }) {
  const [signup, setSignup] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const body: Record<string, unknown> = Object.fromEntries(form);
    if (signup) Object.assign(body, { allergens: form.getAll("allergens"), budget: Number(body.budget) });
    const res = await fetch(`/backend/api/auth/${signup ? "signup" : "login"}`, {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
    });
    if (res.ok) done((await res.json()).token);
    else setError(signup ? "Sign up failed. Check the fields, or try logging in." : "Wrong email or password.");
  }

  return (
    <div className="card">
      <form onSubmit={submit}>
        <input name="email" type="email" placeholder="Email" required />
        <input name="password" type="password" placeholder="Password (8+ characters)" minLength={8} required />
        {signup && (<>
          <select name="city">{["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map((c) => <option key={c}>{c}</option>)}</select>
          <select name="diet">{["veg", "jain", "eggetarian", "nonveg"].map((d) => <option key={d}>{d}</option>)}</select>
          <input name="address" placeholder="Address" />
          <input name="budget" type="number" defaultValue={500} min={1} />
          <fieldset><legend>Allergies</legend>
            {["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"].map((a) => (
              <label key={a}><input type="checkbox" name="allergens" value={a} /> {a} </label>))}
          </fieldset>
        </>)}
        <button>{signup ? "Sign up" : "Log in"}</button>
      </form>
      <p><a href="#" onClick={() => setSignup(!signup)}>{signup ? "I have an account" : "Create an account"}</a></p>
      <p className="error">{error}</p>
    </div>
  );
}

function Chat({ token, logout }: { token: string; logout: () => void }) {
  const transport = useMemo(() => new DefaultChatTransport({ headers: { Authorization: `Bearer ${token}` } }), [token]);
  const { messages, sendMessage, status, error } = useChat({ transport });
  const [text, setText] = useState("");
  const [cart, setCart] = useState<any>(null);
  const busy = status === "submitted" || status === "streaming";
  const toolsDone = messages.flatMap((m) => m.parts).filter((p) => isToolUIPart(p) && p.state === "output-available").length;

  useEffect(() => {
    fetch("/backend/api/cart", { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : null)).then(setCart);
  }, [token, toolsDone, status]);

  return (<>
    <section className="card">
      {messages.map((m) => (
        <div key={m.id} className={`msg ${m.role}`}>
          {m.parts.map((p, i) => p.type === "text" ? <span key={i}>{p.text}</span>
            : isToolUIPart(p) ? (
              <details key={i}>
                <summary>{getToolName(p)} · {p.state === "output-available" ? "done" : "running"}</summary>
                <pre>{JSON.stringify({ input: p.input, output: p.state === "output-available" ? p.output : undefined }, null, 1)}</pre>
              </details>) : null)}
        </div>))}
      {error && <p className="error">Something went wrong. {error && <p className="error">Something went wrong: {error.message.slice(0, 300)}</p>}</p>}
      <form onSubmit={(e) => { e.preventDefault(); if (text.trim() && !busy) { sendMessage({ text }); setText(""); } }}>
        <input className="grow" value={text} onChange={(e) => setText(e.target.value)} placeholder="Spicy veg food under ₹300" />
        <button disabled={busy}>Send</button>
      </form>
    </section>
    <aside className="card">
      <h3>Your cart</h3>
      {cart?.items?.length ? (<>
        <p>{cart.restaurant}</p>
        {cart.items.map((i: any) => <p key={i.dish_id}>{i.quantity} × {i.name} · ₹{i.line_total}</p>)}
        <strong>Total ₹{cart.total} · {cart.eta_minutes} min</strong>
      </>) : <p>Empty</p>}
      <p><a href="#" onClick={logout}>Log out</a></p>
    </aside>
  </>);
}
