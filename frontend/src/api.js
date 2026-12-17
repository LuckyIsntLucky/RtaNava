// Reads the read-only API when VITE_API_BASE is set (e.g. http://127.0.0.1:8000);
// otherwise reads the static JSON copied into public/data (fixtures or a real report).
const BASE = import.meta.env.VITE_API_BASE;

async function getJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url} -> ${res.status}`);
  return res.json();
}

export const loadScenarios = () => getJson(BASE ? `${BASE}/api/scenarios` : "data/scenarios.json");
export const loadScenario = (id) => getJson(BASE ? `${BASE}/api/scenarios/${id}` : `data/scenarios/${id}.json`);
export const loadSummary = () => getJson(BASE ? `${BASE}/api/experiments/summary` : "data/summary.json");
