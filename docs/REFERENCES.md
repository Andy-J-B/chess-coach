# Reference repositories (pinned)

These are read-only references. We do **not** copy code from them; we only use
them to validate endpoint coverage and UI approach. Pinned to the commit that
was reviewed when this repo was bootstrapped (2026-12-06).

| Repo | Pinned commit | License | Used for |
|---|---|---|---|
| [JeffreyWardman/chesscom](https://github.com/JeffreyWardman/chesscom) | `75d4b4fe2d27e36a8d18b06716cfc32040ea9703` | MIT | PubAPI endpoint coverage reference |
| [Stupidoodle/chess-com-api](https://github.com/Stupidoodle/chess-com-api) | `8f0615b3d3c16a5cb6ff7a1ac8f2a72732d41182` | MIT | Archive / PGN response shapes |
| [goodvibs/eval.bar](https://github.com/goodvibs/eval.bar) | `9b39c3ed8fad850c4a92722ab918b797dc5aae04` | No license file | Game-review UX ideas only (no code) |
| [NiravRVaghasiya/chess-analysis-engine](https://github.com/NiravRVaghasiya/chess-analysis-engine) | `893dd3e9cd77bd8c2baae82acdf822dec3bb4e88` | MIT | Pipeline shape reference |
| [jhlywa/chess.js](https://github.com/jhlywa/chess.js) | `d43e6683efeefbd07f8c53e8e7a47c62cf612439` | BSD-2-Clause | Frontend legal-move validation |
| [Clariity/react-chessboard](https://github.com/Clariity/react-chessboard) | `aeba55e99f1d92cb3081fe779dc692ac8ef50181` | MIT | Frontend board component |
| [lichess-org/chessground](https://github.com/lichess-org/chessground) | `b4f605018e1043640c917e82a74b214cb58e4a05` | GPL-3.0 | Alternative board, **not vendored** |

We consume the frontend libraries through npm (their published packages) and
write our own ingestion/analysis code. AGPL/GPL code is never copied into this
repository.
