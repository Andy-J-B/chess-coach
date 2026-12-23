import { Chess } from "chess.js";
import type { components } from "@/api/schema";
import rawBook from "./openings.json";

type OpeningSummary = components["schemas"]["OpeningSummary"];
type OpeningList = components["schemas"]["OpeningList"];
type OpeningState = components["schemas"]["OpeningState"];
type OpeningMove = components["schemas"]["OpeningMove"];
type OpeningStartRequest = components["schemas"]["OpeningStartRequest"];
type OpeningMoveRequest = components["schemas"]["OpeningMoveRequest"];
type OpeningMoveResponse = components["schemas"]["OpeningMoveResponse"];
type OpeningHintRequest = components["schemas"]["OpeningHintRequest"];
type OpeningHintResponse = components["schemas"]["OpeningHintResponse"];
type PlayerColor = "white" | "black";

type RawOpening = {
  id: string;
  eco: string;
  name: string;
  summary: string;
  lines: Array<{ name: string; moves: string[] }>;
};

type Edge = { move: OpeningMove; child: string };
type Node = { key: string; edges: Edge[]; lineNames: Set<string> };
type OpeningGraph = {
  id: string;
  eco: string;
  name: string;
  summary: string;
  lines: Array<{ name: string; moves: string[] }>;
  nodes: Map<string, Node>;
  root: string;
};

const rawOpenings = rawBook as RawOpening[];
const graphs = new Map<string, OpeningGraph>();

export class MockOpeningError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "MockOpeningError";
    this.status = status;
    this.code = code;
  }
}

function moveUci(move: { from: string; to: string; promotion?: string }): string {
  return `${move.from}${move.to}${move.promotion ?? ""}`;
}

function nodeFor(opening: OpeningGraph, fen: string): Node {
  let node = opening.nodes.get(fen);
  if (!node) {
    node = { key: fen, edges: [], lineNames: new Set() };
    opening.nodes.set(fen, node);
  }
  return node;
}

function buildGraph(raw: RawOpening): OpeningGraph {
  const opening: OpeningGraph = {
    id: raw.id,
    eco: raw.eco,
    name: raw.name,
    summary: raw.summary,
    lines: raw.lines,
    nodes: new Map(),
    root: new Chess().fen(),
  };
  nodeFor(opening, opening.root);

  for (const line of raw.lines) {
    const board = new Chess();
    let parent = nodeFor(opening, opening.root);
    parent.lineNames.add(line.name);
    for (const san of line.moves) {
      const moved = board.move(san);
      const uci = moveUci(moved);
      const key = board.fen();
      const child = nodeFor(opening, key);
      child.lineNames.add(line.name);
      if (!parent.edges.some((edge) => edge.move.uci === uci)) {
        parent.edges.push({ move: { uci, san: moved.san }, child: key });
      }
      parent = child;
    }
  }

  for (const node of opening.nodes.values()) {
    node.edges.sort((a, b) => a.move.uci.localeCompare(b.move.uci));
  }
  return opening;
}

function graphFor(openingId: string): OpeningGraph {
  const existing = graphs.get(openingId);
  if (existing) {
    return existing;
  }
  const raw = rawOpenings.find((item) => item.id === openingId);
  if (!raw) {
    throw new MockOpeningError(404, "not_found", `opening '${openingId}' not found`);
  }
  const opening = buildGraph(raw);
  graphs.set(openingId, opening);
  return opening;
}

function sideToMove(board: Chess): PlayerColor {
  return board.turn() === "w" ? "white" : "black";
}

function findEdge(node: Node, uci: string): Edge | null {
  return node.edges.find((edge) => edge.move.uci === uci) ?? null;
}

function applyEdge(opening: OpeningGraph, board: Chess, edge: Edge): Node {
  board.move({
    from: edge.move.uci.slice(0, 2),
    to: edge.move.uci.slice(2, 4),
    promotion: edge.move.uci.slice(4, 5) || "q",
  });
  return opening.nodes.get(edge.child) as Node;
}

function selectEdge(opening: OpeningGraph, node: Node, avoidUci: string | null): Edge | null {
  if (!node.edges.length) {
    return null;
  }
  const continuable = node.edges.filter(
    (edge) => (opening.nodes.get(edge.child)?.edges.length ?? 0) > 0,
  );
  let pool = continuable.length ? continuable : node.edges;
  if (avoidUci && pool.length > 1) {
    const alternative = pool.filter((edge) => edge.move.uci !== avoidUci);
    if (alternative.length) {
      pool = alternative;
    }
  }
  return pool[0] ?? null;
}

function replay(opening: OpeningGraph, historyUci: string[]) {
  const board = new Chess();
  let node = opening.nodes.get(opening.root) as Node;
  const played: OpeningMove[] = [];
  for (const token of historyUci) {
    const edge = findEdge(node, token);
    if (!edge) {
      throw new MockOpeningError(
        422,
        "validation_failed",
        `'${token}' is not a book move in this position`,
      );
    }
    try {
      const moved = board.move({
        from: token.slice(0, 2),
        to: token.slice(2, 4),
        promotion: token.slice(4, 5) || "q",
      });
      played.push({ uci: token, san: moved.san });
    } catch {
      throw new MockOpeningError(422, "validation_failed", `illegal history move '${token}'`);
    }
    node = opening.nodes.get(edge.child) as Node;
  }
  return { board, node, played };
}

function stateFor(
  opening: OpeningGraph,
  playerColor: PlayerColor,
  board: Chess,
  node: Node,
  played: OpeningMove[],
  isRoot: boolean,
): OpeningState {
  const side = sideToMove(board);
  const complete = node.edges.length === 0;
  const lineNames = [...node.lineNames];
  return {
    opening_id: opening.id,
    opening_name: opening.name,
    line_name: isRoot || lineNames.length !== 1 ? opening.name : `${opening.name}: ${lineNames[0]}`,
    player_color: playerColor,
    fen: board.fen(),
    side_to_move: side,
    history_uci: played.map((move) => move.uci),
    history_san: played.map((move) => move.san),
    last_move: played.length ? played[played.length - 1] : null,
    status: !complete && side === playerColor ? "your_move" : "complete",
  };
}

export function mockListOpenings(): OpeningList {
  return {
    items: rawOpenings.map(
      (opening): OpeningSummary => ({
        id: opening.id,
        eco: opening.eco,
        name: opening.name,
        summary: opening.summary,
        line_count: opening.lines.length,
        variations: opening.lines.map((line) => line.name),
      }),
    ),
  };
}

export function mockStartOpening(openingId: string, body: OpeningStartRequest): OpeningState {
  const opening = graphFor(openingId);
  const board = new Chess();
  let node = opening.nodes.get(opening.root) as Node;
  const played: OpeningMove[] = [];
  let avoid = body.avoid_uci ?? null;
  while (node.edges.length && sideToMove(board) !== body.player_color) {
    const edge = selectEdge(opening, node, avoid);
    if (!edge) {
      break;
    }
    played.push(edge.move);
    node = applyEdge(opening, board, edge);
    avoid = null;
  }
  return stateFor(opening, body.player_color, board, node, played, played.length === 0);
}

export function mockPlayOpeningMove(
  openingId: string,
  body: OpeningMoveRequest,
): OpeningMoveResponse {
  const opening = graphFor(openingId);
  const replayed = replay(opening, body.history_uci ?? []);
  const { board, played } = replayed;
  let node = replayed.node;
  if (sideToMove(board) !== body.player_color) {
    throw new MockOpeningError(422, "validation_failed", "history is not at the player's turn");
  }
  if (!node.edges.length) {
    throw new MockOpeningError(422, "validation_failed", "this opening line is already complete");
  }

  const probe = new Chess(board.fen());
  let moved: ReturnType<Chess["move"]>;
  try {
    moved = probe.move({
      from: body.move_uci.slice(0, 2),
      to: body.move_uci.slice(2, 4),
      promotion: body.move_uci.slice(4, 5) || "q",
    });
  } catch {
    throw new MockOpeningError(422, "validation_failed", "illegal move");
  }
  const san = moved.san;
  const edge = findEdge(node, body.move_uci);
  if (!edge) {
    return {
      accepted: false,
      feedback: `${san} is not in the ${opening.name} book. Try again.`,
      attempted_move: { uci: body.move_uci, san },
      state: stateFor(opening, body.player_color, board, node, played, played.length === 0),
    };
  }

  played.push({ uci: edge.move.uci, san });
  node = applyEdge(opening, board, edge);
  if (node.edges.length && sideToMove(board) !== body.player_color) {
    const coachEdge = selectEdge(opening, node, body.avoid_uci ?? null);
    if (coachEdge) {
      played.push(coachEdge.move);
      node = applyEdge(opening, board, coachEdge);
    }
  }
  return {
    accepted: true,
    feedback: `${san} is in the ${opening.name} book.`,
    attempted_move: null,
    state: stateFor(opening, body.player_color, board, node, played, false),
  };
}

export function mockOpeningHint(openingId: string, body: OpeningHintRequest): OpeningHintResponse {
  const opening = graphFor(openingId);
  const { board, node } = replay(opening, body.history_uci ?? []);
  if (sideToMove(board) !== body.player_color) {
    throw new MockOpeningError(422, "validation_failed", "history is not at the player's turn");
  }
  return { moves: node.edges.map((edge) => edge.move) };
}
