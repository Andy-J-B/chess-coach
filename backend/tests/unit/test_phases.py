import chess
from app.analysis.phases import endgame_type, phase_for


def test_start_position_is_opening():
    assert phase_for(chess.Board(), 1) == "opening"
    assert phase_for(chess.Board(), 20) == "opening"


def test_same_position_late_is_middlegame():
    assert phase_for(chess.Board(), 21) == "middlegame"


def test_few_pieces_is_endgame():
    board = chess.Board("8/8/8/8/8/8/k7/2K1R3 w - - 0 1")
    assert phase_for(board, 40) == "endgame"
    assert endgame_type(board) == "rook"


def test_no_queen_and_eight_pieces_is_endgame():
    board = chess.Board("8/8/4k3/8/8/4K3/4R3/4R3 w - - 0 1")
    assert phase_for(board, 12) == "endgame"


def test_endgame_types():
    assert endgame_type(chess.Board("8/8/8/4k3/8/4K3/4P3/8 w - - 0 1")) == "pawn"
    assert endgame_type(chess.Board("8/8/8/4k3/8/4K3/4R3/8 w - - 0 1")) == "rook"
    assert endgame_type(chess.Board("8/8/8/4k3/8/4K3/4N3/8 w - - 0 1")) == "minor_piece"
    assert endgame_type(chess.Board("8/8/8/4k3/8/4K3/3QR3/8 w - - 0 1")) == "queen"
    assert endgame_type(chess.Board("8/8/8/4k3/8/4K3/3R1N2/8 w - - 0 1")) == "rook_minor"
