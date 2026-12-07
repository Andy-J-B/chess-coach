import chess
from app.analysis.move_analyzer import run
from app.core.types import EngineLine, EvalScore
from app.db.models import GameStats, Move
from sqlalchemy import select


class ScriptedEngine:
    version = "Scripted 1.0"

    def __init__(self, overrides: dict[str, tuple[int, str | None]] | None = None) -> None:
        self.calls: list[str] = []
        self.overrides = overrides or {}

    def analyse(self, fen: str, depth: int, multipv: int) -> list[EngineLine]:
        self.calls.append(fen)
        board = chess.Board(fen)
        if fen in self.overrides:
            cp, best = self.overrides[fen]
            return [EngineLine(rank=1, score=EvalScore(cp=cp), pv_uci=[best] if best else [])]
        legal = [m.uci() for m in board.legal_moves]
        pv = legal[:1]
        return [
            EngineLine(rank=1, score=EvalScore(cp=0), pv_uci=pv),
            EngineLine(rank=2, score=EvalScore(cp=-10), pv_uci=legal[1:2]),
        ]


def test_move_analyzer_classifies_blunder_and_blunder_stats(db, user, simple_game):
    moves = list(db.scalars(select(Move).where(Move.game_id == simple_game.id).order_by(Move.ply)))
    ply3 = moves[2]
    # White to move after 1.e4 e5: engine prefers Bc4; playing Nf3 loses 500cp.
    fen_before = ply3.fen_before
    fen_after = ply3.fen_after
    engine = ScriptedEngine(
        {
            fen_before: (20, "f1c4"),
            fen_after: (-480, None),
        }
    )
    run(db, user.id, [simple_game.id], depth=8, engine=engine)

    db.refresh(ply3)
    assert ply3.best_uci == "f1c4"
    assert ply3.classification == "blunder"
    assert ply3.win_loss and ply3.win_loss >= 20
    assert ply3.phase == "opening"
    assert ply3.best_pv_uci == ["f1c4"]
    assert simple_game.ingest_status == "analyzed"
    assert simple_game.analysis_depth == 8

    stats = db.get(GameStats, simple_game.id)
    assert stats is not None
    assert stats.blunders_user == 1
    assert stats.acpl_white is not None and stats.acpl_white > 0


def test_second_run_makes_no_engine_calls(db, user, simple_game):
    engine = ScriptedEngine()
    run(db, user.id, [simple_game.id], depth=8, engine=engine)
    first_calls = len(engine.calls)
    assert first_calls > 0

    run(db, user.id, [simple_game.id], depth=8, engine=engine)
    assert len(engine.calls) == first_calls


def test_played_best_move_is_classified_best(db, user, simple_game):
    moves = list(db.scalars(select(Move).where(Move.game_id == simple_game.id).order_by(Move.ply)))
    first = moves[0]
    engine = ScriptedEngine({first.fen_before: (20, first.uci)})
    run(db, user.id, [simple_game.id], depth=8, engine=engine)
    db.refresh(first)
    assert first.classification == "best"
    assert first.eval_after_cp == first.eval_before_cp
