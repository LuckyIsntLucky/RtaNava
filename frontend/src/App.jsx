import { useEffect, useState } from "react";
import { loadScenario, loadScenarios, loadSummary } from "./api.js";

const APPROACH_LABEL = { git: "A · Git", composition: "B · Composition", changeguard: "C · ChangeGuard (R2)", "changeguard-r1": "C · ChangeGuard (R1)" };
const pct = (n, d) => (d ? `${n}/${d}` : "—");
const Badge = ({ d }) => <span className={`badge ${d}`}>{d}</span>;

function Timeline({ detail }) {
  return (
    <section>
      <h2>1 · Timeline and repository changes</h2>
      <ol className="timeline">
        {detail.timeline.map((e) => (
          <li key={e.seq} className={`ev ${e.kind}`}>
            <b>{e.kind}</b> {e.path && <code>{e.path}</code>} {e.symbols.length > 0 && <small>({e.symbols.join(", ")})</small>}
            <span className="muted"> {e.detail}</span> {e.actor && <span className={`actor ${e.actor}`}>{e.actor}</span>}
          </li>
        ))}
      </ol>
      <h3>Changes while the agent was away (ground truth)</h3>
      <table>
        <thead><tr><th>file</th><th>kind</th><th>actual actor</th><th>format only</th></tr></thead>
        <tbody>
          {detail.truth.interruption_changes.length === 0 && <tr><td colSpan="4" className="muted">no change</td></tr>}
          {detail.truth.interruption_changes.map((c) => (
            <tr key={c.file}><td><code>{c.file}</code></td><td>{c.kind}</td><td>{c.actor}</td><td>{c.format_only ? "yes" : "no"}</td></tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Decisions({ detail }) {
  const names = Object.keys(detail.decisions);
  return (
    <section>
      <h2>2 · Evidence freshness and recovery decisions</h2>
      <p>Oracle (expected): <Badge d={detail.truth.expected_decision} /> · stale tests in truth: {detail.truth.stale_tests.length} · stale observations in truth: {detail.truth.stale_observations.join(", ") || "none"}</p>
      <div className="cards">
        {names.map((n) => {
          const d = detail.decisions[n], o = detail.outcomes[n];
          return (
            <div className="card" key={n}>
              <h3>{APPROACH_LABEL[n] || n}</h3>
              <Badge d={d.decision} /> {o.correct ? <span className="ok">matches oracle</span> : <span className="bad">differs from oracle</span>}
              <p className="muted">{d.summary}</p>
              {d.reasons.length > 0 && <ul>{d.reasons.map((r, i) => <li key={i}><code>{r.code}</code> {r.message}</li>)}</ul>}
              {d.tests_to_rerun.length > 0 && <p><b>Re-run:</b> {d.tests_to_rerun.join(", ")}</p>}
              {d.rerun_all && <p><b>Re-run:</b> the full suite</p>}
              {d.reread_files.length > 0 && <p><b>Re-read:</b> {d.reread_files.join(", ")}</p>}
              {o.explanation_failures.length > 0 && <p className="bad">Explanation check: {o.explanation_failures.join("; ")}</p>}
            </div>
          );
        })}
      </div>
    </section>
  );
}

function Results({ summary }) {
  return (
    <section>
      <h2>3 · Experiment results</h2>
      <p className="muted">{summary.scenario_count} scenarios · {summary.repeats} repeats. Counts are shown as count/denominator.</p>
      <table>
        <thead><tr><th>approach</th><th>matches oracle</th><th>wrong CONTINUE</th><th>unnecessary caution</th><th>missed stale tests</th><th>tests rerun / full suite</th><th>overwrites</th><th>attribution</th><th>explanations ok</th></tr></thead>
        <tbody>
          {summary.approaches.map((a) => (
            <tr key={a.approach}>
              <td>{APPROACH_LABEL[a.approach] || a.approach}</td>
              <td>{pct(a.correct, a.scenarios)}</td>
              <td>{pct(a.wrong_continue, a.wrong_continue_denominator)}</td>
              <td>{pct(a.over_cautious, a.over_cautious_denominator)}</td>
              <td>{pct(a.missed_stale_tests, a.stale_tests_total)}</td>
              <td>{a.tests_rerun_total}/{a.tests_full_suite_total}</td>
              <td>{pct(a.overwrites, a.overwrite_denominator)}</td>
              <td>{pct(a.attribution_correct, a.attribution_total)}</td>
              <td>{a.explanation_total ? pct(a.explanation_ok, a.explanation_total) : "n/a"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3>By scenario family (matches oracle)</h3>
      <table>
        <thead><tr><th>family</th><th>n</th>{summary.approaches.map((a) => <th key={a.approach}>{APPROACH_LABEL[a.approach] || a.approach}</th>)}</tr></thead>
        <tbody>
          {summary.families.map((f) => (
            <tr key={f.family}><td>{f.family}</td><td>{f.scenarios}</td>
              {summary.approaches.map((a) => <td key={a.approach}>{f.per_approach[a.approach]?.correct ?? "—"}</td>)}</tr>
          ))}
        </tbody>
      </table>
      <ul className="notes">{summary.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
    </section>
  );
}

export default function App() {
  const [tab, setTab] = useState(0);
  const [list, setList] = useState([]);
  const [sid, setSid] = useState("");
  const [detail, setDetail] = useState(null);
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    loadScenarios().then((l) => { setList(l); setSid(l[0]?.scenario_id || ""); }).catch((e) => setError(String(e)));
    loadSummary().then(setSummary).catch((e) => setError(String(e)));
  }, []);
  useEffect(() => { if (sid) loadScenario(sid).then(setDetail).catch((e) => setError(String(e))); }, [sid]);

  return (
    <main>
      <h1>ChangeGuard <small>agent-aware recovery after interruptions</small></h1>
      {error && <p className="bad">Could not load data: {error}. Start the API or copy a report into <code>public/data</code>.</p>}
      <nav>
        {["Timeline", "Decisions", "Results"].map((t, i) => <button key={t} className={tab === i ? "on" : ""} onClick={() => setTab(i)}>{t}</button>)}
        {tab < 2 && (
          <select value={sid} onChange={(e) => setSid(e.target.value)}>
            {list.map((s) => <option key={s.scenario_id} value={s.scenario_id}>{s.scenario_id}</option>)}
          </select>
        )}
      </nav>
      {tab === 0 && detail && <Timeline detail={detail} />}
      {tab === 1 && detail && <Decisions detail={detail} />}
      {tab === 2 && summary && <Results summary={summary} />}
      <footer className="muted">Scripted, authored scenarios: results show consistency with the scenario rules, not real-world performance.</footer>
    </main>
  );
}
