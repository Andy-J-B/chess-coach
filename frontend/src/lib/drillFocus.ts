import type { ScenarioPublic } from "@/api/client";

export type DrillFocusCategory = "tactic" | "opening" | "endgame" | "time" | "conversion";

export type DrillFocus = {
  key: string;
  category: DrillFocusCategory;
  label: string;
  matches: (scenario: Pick<ScenarioPublic, "scenario_type" | "theme_tags">) => boolean;
};

const CATEGORIES = new Set<DrillFocusCategory>([
  "tactic",
  "opening",
  "endgame",
  "time",
  "conversion",
]);

function isCategory(value: string): value is DrillFocusCategory {
  return CATEGORIES.has(value as DrillFocusCategory);
}

/**
 * Translate a weakness key into a client-side drill filter.
 *
 * The backend stores drill themes, not weakness keys, so opening/endgame keys
 * must be matched through their scenario type plus ECO/endgame theme tag.
 */
export function parseDrillFocus(key: string | null | undefined): DrillFocus | null {
  if (!key) {
    return null;
  }

  const [prefix, ...rest] = key.split(":");
  const category = isCategory(prefix) ? prefix : "tactic";
  const value = category === "tactic" ? (key.includes(":") ? rest.join(":") : key) : rest.join(":");

  if (category === "opening") {
    const [ecoPart, colorPart] = value.split(":");
    const eco = ecoPart ? ecoPart.toUpperCase() : undefined;
    const color = colorPart === "white" || colorPart === "black" ? colorPart : undefined;
    const label = eco ? `opening ${eco}${color ? ` as ${color}` : ""}` : "openings";
    return {
      key,
      category,
      label,
      matches: (scenario) =>
        scenario.scenario_type === "opening_repair" &&
        (!eco || scenario.theme_tags.some((tag) => tag.toUpperCase() === eco)),
    };
  }

  if (category === "endgame") {
    const endgameType = value || undefined;
    return {
      key,
      category,
      label: endgameType ? `${endgameType.replaceAll("_", " ")} endings` : "endgame technique",
      matches: (scenario) =>
        scenario.scenario_type === "endgame_drill" &&
        (!endgameType || scenario.theme_tags.includes(endgameType)),
    };
  }

  if (category === "time") {
    return {
      key,
      category,
      label: "time trouble",
      matches: (scenario) => scenario.theme_tags.includes("time_trouble"),
    };
  }

  if (category === "conversion") {
    return {
      key,
      category,
      label: "converting won positions",
      matches: (scenario) =>
        scenario.theme_tags.includes("lost_won_position") ||
        scenario.theme_tags.includes("failed_conversion"),
    };
  }

  const motif = (value || key).replace(/^(missed_|allowed_)/, "").toLowerCase();
  return {
    key,
    category: "tactic",
    label: motif.replaceAll("_", " "),
    matches: (scenario) =>
      scenario.theme_tags.some((tag) => {
        const normalized = tag.toLowerCase();
        return normalized === motif || normalized === value.toLowerCase();
      }),
  };
}
