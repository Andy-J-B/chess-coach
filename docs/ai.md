We use OpenRouter for exactly one thing: turning deterministic coach facts into short natural-language explanations. We do not ask it to analyse games, choose moves, score skills, or create drills.
The two API uses

1. Move explanation
   Triggered when you open a user move classified as inaccuracy, mistake or blunder.
   We send facts like:

- the position (fen_before)
- side to move and move number
- played SAN and engine-best SAN
- classification
- evaluations and win% before/after
- best/refutation SAN lines
- phase, tags, clock/time-trouble data
- material balance
- allowed SAN tokens
  We ask it to return JSON like:
  {
  "headline": "...",
  "what_happened": "...",
  "what_was_better": "...",
  "lesson": "...",
  "drill_tag": "fork"
  }

2. Profile summary
   Triggered by the dashboard summary endpoint. We send:

- top weakness items
- skill scores
- window size
- a few example positions
  We ask it to return:
  {
  "summary": "...",
  "priorities": [
  {
  "title": "...",
  "why": "...",
  "practice": "..."
  }
  ]
  }
  Actual OpenRouter request
  It is a standard Chat Completions call:
  POST https://openrouter.ai/api/v1/chat/completions
  Authorization: Bearer <OPENROUTER_API_KEY>
  Content-Type: application/json
  X-OpenRouter-Title: chess-helper
  Body:
  {
  "model": "anthropic/claude-haiku-5.5",
  "messages": [
  {
  "role": "system",
  "content": "You are a chess coach. Use ONLY the facts JSON..."
  },
  {
  "role": "user",
  "content": "Facts JSON:\n{...}\n\nReturn the JSON object now."
  }
  ],
  "temperature": 0.1,
  "max_tokens": 400,
  "response_format": { "type": "json_object" }
  }
  The system prompt tells the model:
- use only the supplied facts
- never invent moves, evaluations or tactics
- refer to SAN exactly as given
- prefer win-probability wording over centipawns
- return JSON only
  What happens to the response
  The response is parsed with strict Pydantic models and then validated:
- unknown SAN is rejected
- win% mismatches over 1.5 points are rejected
- cp/pawn numbers that don’t match facts are rejected
- invented tactical motifs are rejected
- unknown drill_tag values are rejected
  If validation fails, we retry once. If it still fails, or OpenRouter errors, we return the deterministic template fallback.
  What we do not send
- no Chess.com password or account credentials
- no full PGN
- no usernames or email addresses
- no opponent personal data
- no request to “find the best move” or “rate this player”
  So OpenRouter is basically a prose rewriter for verified facts, with the deterministic engine remaining the source of truth.
