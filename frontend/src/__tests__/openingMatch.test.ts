import { describe, expect, it } from "vitest";
import type { OpeningSummary } from "@/api/client";
import { matchOpening } from "@/lib/openingMatch";

const opening = (id: string, name: string): OpeningSummary => ({
  id,
  eco: "X00",
  name,
  summary: "",
  line_count: 1,
  variations: [],
});

const openings = [
  opening("queens-gambit", "Queen's Gambit"),
  opening("queens-gambit-declined", "Queen's Gambit Declined"),
  opening("italian-game", "Italian Game"),
  opening("ruy-lopez", "Ruy Lopez"),
];

describe("matchOpening", () => {
  it("matches by base name before a colon", () => {
    expect(matchOpening("Italian Game: Giuoco Piano", openings)?.id).toBe("italian-game");
    expect(matchOpening("Ruy Lopez: Morphy Defense", openings)?.id).toBe("ruy-lopez");
  });

  it("prefers an exact base match over a contained shorter name", () => {
    expect(matchOpening("Queen's Gambit Declined", openings)?.id).toBe("queens-gambit-declined");
    expect(matchOpening("Queen's Gambit Accepted", openings)?.id).toBe("queens-gambit");
  });

  it("falls back to the longest contained book name anywhere in the game's opening", () => {
    expect(matchOpening("Giuoco Pianissimo: Italian Game", openings)?.id).toBe("italian-game");
  });

  it("returns null when no curated opening matches", () => {
    expect(matchOpening("Unknown Opening", openings)).toBeNull();
    expect(matchOpening(null, openings)).toBeNull();
    expect(matchOpening("Italian Game", [])).toBeNull();
  });
});
