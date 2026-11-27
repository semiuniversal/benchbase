/** Max length for scatter point labels (operator family names should stay short). */
const CHART_FAMILY_MAX = 20;

/**
 * Short family label for Compare charts.
 * Prefers the operator-configured `base_model` on the Models page (e.g. GLM, Inkling, Qwen).
 * Falls back to heuristics only when that field is empty.
 */
export function modelFamilyShortLabel(
  modelName: string,
  baseModel?: string | null,
): string {
  const configured = baseModel?.trim();
  if (configured) {
    return truncateFamily(configured);
  }
  return inferFamilyFromRouterName(modelName);
}

/** Suggested family when the model record has no `base_model` yet (Models UI placeholder). */
export function suggestFamilyFromRouterName(modelName: string): string {
  return inferFamilyFromRouterName(modelName);
}

function truncateFamily(label: string): string {
  if (label.length <= CHART_FAMILY_MAX) return label;
  return `${label.slice(0, CHART_FAMILY_MAX - 1)}…`;
}

function inferFamilyFromRouterName(modelName: string): string {
  const hay = modelName.toLowerCase();
  if (hay.includes("glm")) return "GLM";
  if (hay.includes("inkling")) return "Inkling";
  if (hay.includes("qwen")) return "Qwen";
  if (hay.includes("deepseek")) return "DeepSeek";
  if (hay.includes("llama")) return "Llama";
  if (hay.includes("mistral")) return "Mistral";
  if (hay.includes("gemma")) return "Gemma";

  const stem = modelName.split("/").pop() ?? modelName;
  const token = stem.split(/[-_]/)[0];
  if (!token) return truncateFamily(modelName);
  if (token.length <= 4 && token === token.toUpperCase()) return token;
  return truncateFamily(token.charAt(0).toUpperCase() + token.slice(1));
}