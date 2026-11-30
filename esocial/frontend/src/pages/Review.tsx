import { useState } from "react";
import { api } from "../api";
import { fmtDT, KIND, Lang } from "../ctx";

/** Public page for the external reviewer: one post, a one-time code, no account. */
export function Review({ token, lang, setLang }: { token: string; lang: Lang; setLang: (l: Lang) => void }) {
  const L = (el: string, en: string) => lang === "en" ? en : el;
  const [step, setStep] = useState<"start" | "code" | "view" | "done">("start");
  const [sentTo, setSentTo] = useState(""); const [code, setCode] = useState("");
  const [session, setSession] = useState(""); const [post, setPost] = useState<any>(null);
  const [comment, setComment] = useState(""); const [msg, setMsg] = useState("");
  const fail = (e: any) => setMsg(e.status === 404 ? L("Ο σύνδεσμος δεν ισχύει ή έχει λήξει. Ζητήστε νέο από την ομάδα Επικοινωνίας του ΟΚΥπΥ.", "This link is not valid or has expired. Ask the SHSO Communications team for a new one.")
    : e.status === 429 ? L("Περιμένετε ένα λεπτό και δοκιμάστε ξανά.", "Wait a minute and try again.") : e.status === 401 ? L("Λάθος κωδικός ή έληξε. Ζητήστε νέο κωδικό.", "Wrong or expired code. Ask for a new code.")
      : e.status === 409 ? L("Η ανάρτηση άλλαξε ή έχετε ήδη απαντήσει.", "The post has changed, or you have already answered.") : L("Παρουσιάστηκε σφάλμα. Δοκιμάστε ξανά.", "Something went wrong. Try again."));
  const ask = () => { setMsg(""); api.post(`/public/review/${token}/code`).then((r: any) => { setSentTo(r.sent_to); setStep("code"); }).catch(fail); };
  const verify = () => { setMsg(""); api.post(`/public/review/${token}/verify`, { code }).then(async (r: any) => { setSession(r.session); setPost(await api.get(`/public/review/${token}`, { "X-Review-Session": r.session })); setStep("view"); }).catch(fail); };
  const decide = (decision: string) => { setMsg(""); api.post(`/public/review/${token}/decision`, { decision, comment }, { "X-Review-Session": session }).then(() => setStep("done")).catch(fail); };
  const B = (o: any, k = "name") => lang === "en" ? (o[k + "_en"] || o[k + "_el"]) : o[k + "_el"];

  return <main className="login" style={{ maxWidth: 640 }}><div className="card stack">
    <div className="row"><img src="/okypy_logo_full.png" alt="ΟΚΥπΥ / SHSO" style={{ height: 44 }} /><span className="sp" />
      <div className="seg" role="group" aria-label="Γλώσσα / Language"><button aria-pressed={lang === "el"} onClick={() => setLang("el")}>ΕΛ</button><button aria-pressed={lang === "en"} onClick={() => setLang("en")}>EN</button></div></div>
    <h1>{L("Ανάρτηση για έγκριση", "Post for your approval")}</h1>
    {msg && <div className="box err" role="alert">{msg}</div>}
    {step === "start" && <><p style={{ margin: 0 }}>{L("Ο ΟΚΥπΥ σάς ζητά να δείτε μια ανάρτηση πριν δημοσιευτεί. Θα λάβετε έναν κωδικό μίας χρήσης στο email σας.", "SHSO is asking you to look at a post before it is published. You will get a one-time code by email.")}</p>
      <button className="btn p" onClick={ask}>{L("Στείλτε μου κωδικό", "Send me a code")}</button></>}
    {step === "code" && <><p style={{ margin: 0 }}>{L("Στείλαμε κωδικό 6 ψηφίων στο ", "We sent a 6-digit code to ")}<b>{sentTo}</b>. {L("Ισχύει για 10 λεπτά.", "It is valid for 10 minutes.")}</p>
      <label className="f" htmlFor="otp">{L("Κωδικός", "Code")}</label>
      <input id="otp" type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={e => setCode(e.target.value.replace(/\D/g, ""))} style={{ fontSize: 22, letterSpacing: 6, width: 180 }} />
      <div className="row"><button className="btn p" disabled={code.length !== 6} onClick={verify}>{L("Συνέχεια", "Continue")}</button><button className="btn" onClick={ask}>{L("Νέος κωδικός", "New code")}</button></div></>}
    {step === "view" && post && <>
      <p className="muted" style={{ margin: 0 }}>{post.role}. {L("Προγραμματισμένη για ", "Planned for ")}{fmtDT(post.scheduled_at)}. {post.accounts.map((a: any) => B(a)).join(", ")}</p>
      <div className="prev"><div className="txt" lang="el">{post.text_el}</div>{post.text_en && <div className="txt muted" lang="en">{post.text_en}</div>}
        {post.assets.map((a: any) => a.kind === "image" ? <img key={a.id} src={`/api/public/review/${token}/asset/${a.id}?s=${encodeURIComponent(session)}`} alt={B(a, "alt")} style={{ marginTop: 8 }} />
          : <p key={a.id}><a href={`/api/public/review/${token}/asset/${a.id}?s=${encodeURIComponent(session)}`} target="_blank" rel="noreferrer">{KIND[a.kind][lang === "en" ? 1 : 0]}: {B(a)}</a></p>)}</div>
      {post.stale ? <div className="box warn">{L("Η ανάρτηση άλλαξε μετά την αποστολή του συνδέσμου. Θα λάβετε νέο σύνδεσμο.", "The post changed after this link was sent. You will get a new link.")}</div> : <>
        <label className="f" htmlFor="rc">{L("Σχόλιο", "Comment")} <span className="opt">({L("υποχρεωτικό αν ζητάτε αλλαγές", "required when asking for changes")})</span></label>
        <textarea id="rc" value={comment} onChange={e => setComment(e.target.value)} />
        <div className="row"><button className="btn g" onClick={() => decide("approve")}>{L("Εγκρίνω", "Approve")}</button>
          <button className="btn" disabled={!comment.trim()} onClick={() => decide("changes")}>{L("Ζητώ αλλαγές", "Ask for changes")}</button></div></>}
    </>}
    {step === "done" && <div className="box ok" role="status">{L("Ευχαριστούμε. Η απάντησή σας καταγράφηκε και η ομάδα ενημερώθηκε.", "Thank you. Your answer is recorded and the team has been told.")}</div>}
  </div></main>;
}
