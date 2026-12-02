export type VoiceIntent = {
  type: "navigate";
  href: string;
  interpretation: string;
} | {
  type: "review" | "solubility" | "compare" | "explain" | "target_pocket";
  interpretation: string;
} | {
  type: "unsupported";
  interpretation: string;
};
export function interpretVoice(command: string): VoiceIntent {
  const text = command.trim().replace(/[.!?]+$/, "").toLowerCase();
  if (/approv.*experiment|approv.*laboratory|start.*laboratory/.test(text))
    return { type: "unsupported", interpretation: "Experiment approval requires an explicit decision in the experiment review dialog." };
  const molecule = text.match(/open molecule\s+(mlx[-\s]?[a-z0-9]+)/i);
  if (molecule)
    return {
      type: "navigate", href: `/molecules/${molecule[1].replace(/\s/, "-").toUpperCase()}`, interpretation: `Open molecule ${molecule[1].toUpperCase()}`
    };
  if (/egfr.*binding pocket|binding pocket.*egfr/.test(text))
    return { type: "target_pocket", interpretation: "Open the EGFR structure and binding-pocket workspace" };
  if (/candidates.*low uncertainty/.test(text))
    return {
      type: "navigate", href: "/candidates?view=low-uncertainty", interpretation: "Open the portfolio with a low-uncertainty evidence filter"
    };
  if (/explain.*model.*selected/.test(text))
    return { type: "explain", interpretation: "Open the persisted routing explanation" };
  if (/synthesis route/.test(text))
    return {
      type: "navigate", href: "/virtual-chemistry", interpretation: "Open the synthesis-route evidence workspace"
    };
  if (/add.*molecule.*review|add this to review/.test(text))
    return { type: "review", interpretation: "Add the current molecule version to human review" };
  if (/run.*solubility/.test(text))
    return { type: "solubility", interpretation: "Queue a solubility analysis for the current molecule version" };
  if (/compare.*(three|3|activity|toxicity|candidates)/.test(text))
    return { type: "compare", interpretation: "Open the selected-molecule comparison" };
  return { type: "unsupported", interpretation: "Command unrecognized. Use navigation, molecule review, comparison or solubility analysis commands." };
}
