import { CONCEPTS } from "../lib/concepts.js";

export default function ConceptCard({ concept, onClose }) {
  const c = CONCEPTS[concept];
  if (!c) return null;
  return (
    <aside className="concept-card" aria-label={`Concept: ${c.title}`}>
      <header>
        <h3>{c.title}</h3>
        {onClose && <button className="link-button" onClick={onClose} aria-label="Close">Close</button>}
      </header>
      <p>{c.idea}</p>
      <h4>Look for it in this run</h4>
      <p>{c.look}</p>
      <h4>Try it</h4>
      <p>{c.tryIt}</p>
    </aside>
  );
}
