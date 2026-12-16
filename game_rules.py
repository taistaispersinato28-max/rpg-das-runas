"""Regras e utilitários determinísticos do RPG das Runas (sem JavaScript)."""
from __future__ import annotations

from itertools import product
import random
from functools import lru_cache
from dataclasses import dataclass, replace

SYMBOLS = ("A", "D", "V", "M")
SPECIAL_RUNE = "*"
STAGE_RUNES = ("A", "D", "V", "M", "M", "M")
MOVE_DELTAS = {
    "up": (-1, 0),
    "down": (1, 0),
    "left": (0, -1),
    "right": (0, 1),
}
EDGES = []
for row in range(4):
    for col in range(4):
        pos = row * 4 + col
        if col < 3:
            EDGES.append((pos, pos + 1))
        if row < 3:
            EDGES.append((pos, pos + 4))


def allocations(total_points: int):
    """Retorna todas as distribuições com 0..total_points em cinco atributos."""
    found = []

    def visit(prefix, left, slots):
        if slots == 1:
            found.append(tuple(prefix + [left]))
            return
        for value in range(left + 1):
            visit(prefix + [value], left - value, slots - 1)

    for used in range(total_points + 1):
        visit([], used, 5)
    return found


def exact_allocations(total_points: int):
    return [d for d in allocations(total_points) if sum(d) == total_points]


def stat_anchor(distribution):
    return "st-" + "-".join(str(x) for x in distribution)


def dist_filename(distribution):
    return "d-" + "-".join(str(x) for x in distribution) + ".html"


def match_groups(board):
    """Encontra sequências horizontais/verticais máximas com 3+ símbolos iguais."""
    groups = []
    for row in range(4):
        col = 0
        while col < 4:
            symbol = board[row * 4 + col]
            end = col + 1
            while end < 4 and board[row * 4 + end] == symbol:
                end += 1
            if end - col >= 3:
                groups.append((symbol, [row * 4 + c for c in range(col, end)]))
            col = end
    for col in range(4):
        row = 0
        while row < 4:
            symbol = board[row * 4 + col]
            end = row + 1
            while end < 4 and board[end * 4 + col] == symbol:
                end += 1
            if end - row >= 3:
                groups.append((symbol, [r * 4 + col for r in range(row, end)]))
            row = end
    return groups


def matching_moves(board):
    moves = []
    for left, right in EDGES:
        swapped = list(board)
        swapped[left], swapped[right] = swapped[right], swapped[left]
        groups = match_groups(swapped)
        if groups:
            moves.append((left, right, swapped, groups))
    return moves


def adjacent_position(position: int, direction: str):
    """Return the neighboring board index, or None when the move leaves the board."""
    if direction not in MOVE_DELTAS or not 0 <= position < 16:
        raise ValueError("Posição ou direção inválida.")
    row, col = divmod(position, 4)
    row_delta, col_delta = MOVE_DELTAS[direction]
    next_row, next_col = row + row_delta, col + col_delta
    if not (0 <= next_row < 4 and 0 <= next_col < 4):
        return None
    return next_row * 4 + next_col


def attempt_move(board, position: int, direction: str):
    """Return a swapped board only when the adjacent move creates a match."""
    neighbor = adjacent_position(position, direction)
    if neighbor is None:
        return tuple(board), ()
    swapped = list(board)
    swapped[position], swapped[neighbor] = swapped[neighbor], swapped[position]
    groups = tuple(match_groups(swapped))
    if not groups:
        return tuple(board), ()
    return tuple(swapped), groups


def make_playable_board(rng):
    """Create a fresh 4x4 board for the future stateful game."""
    for _ in range(100_000):
        board = tuple(rng.choice(SYMBOLS) for _ in range(16))
        if set(board) != set(SYMBOLS) or match_groups(board):
            continue
        moves = matching_moves(board)
        if len(moves) >= 3 and len({group[0] for move in moves for group in move[3]}) >= 2:
            return board
    raise RuntimeError("Não foi possível gerar um tabuleiro jogável.")


def resolve_board_move(board, position: int, direction: str, rng):
    """Resolve one swap and its cascades without mutating the input board."""
    if len(board) != 16 or any(symbol not in SYMBOLS for symbol in board):
        raise ValueError("O tabuleiro deve conter 16 runas básicas.")
    if match_groups(board):
        raise ValueError("O tabuleiro não pode ter combinações antes da troca.")
    swapped, groups = attempt_move(board, position, direction)
    if not groups:
        return tuple(board), ()
    current = list(swapped)
    cascades = []
    for _ in range(1000):
        if not groups:
            return tuple(current), tuple(cascades)
        removed = sorted({position for _, positions in groups for position in positions})
        cascades.append(tuple((symbol, tuple(positions)) for symbol, positions in groups))
        for col in range(4):
            remaining = [
                current[row * 4 + col] for row in range(4)
                if row * 4 + col not in removed
            ]
            refill = [rng.choice(SYMBOLS) for _ in range(4 - len(remaining))]
            for row, symbol in enumerate(refill + remaining):
                current[row * 4 + col] = symbol
        groups = match_groups(current)
    raise RuntimeError("Limite de cascatas excedido; a jogada não foi aplicada.")


@lru_cache(maxsize=2048)
def make_board(target_rune: str, seed: int):
    """Gera tabuleiro 4x4 sem trios prévios e com exatamente uma troca vencedora."""
    rng = random.Random(seed)
    for _ in range(300_000):
        board = [rng.choice(SYMBOLS) for _ in range(16)]
        if match_groups(board):
            continue
        moves = matching_moves(board)
        if len(moves) != 1:
            continue
        left, right, swapped, groups = moves[0]
        if len(groups) == 1 and groups[0][0] == target_rune and len(groups[0][1]) == 3:
            if set(board) == set(SYMBOLS):
                return tuple(board), left, right, tuple(groups[0][1]), tuple(swapped)
    raise RuntimeError(f"Não foi possível gerar tabuleiro único para a runa {target_rune}.")


def calculate_stats(base_stats, distribution, weapon_power_override=None, relic_effect=None):
    total = [base_stats[i] + distribution[i] for i in range(5)]
    force, agility, vitality, intelligence, spirit = total
    effects = relic_effect or {}
    hp_max = 12 + 2 * vitality + effects.get("hp", 0)
    weapon_power = (
        1 + base_stats[0] // 4
        if weapon_power_override is None else weapon_power_override
    )
    attack = 2 + force // 4 + weapon_power + effects.get("attack", 0)
    shield_power = 2 + vitality // 3 + effects.get("shield", 0)
    healing = 2 + spirit // 3 + effects.get("healing", 0)
    mana_per_match = 34 + effects.get("mana", 0)
    special_damage = attack + 1 + intelligence // 5 + effects.get("special", 0)
    return {
        "stats": total,
        "hp_max": hp_max,
        "weapon_power": weapon_power,
        "attack": attack,
        "shield_power": shield_power,
        "healing": healing,
        "mana_per_match": mana_per_match,
        "special_damage": special_damage,
        "damage_reduction": effects.get("defense", 0),
        "coin_bonus": effects.get("coins", 0),
    }


@dataclass(frozen=True)
class BattleState:
    board: tuple[str, ...]
    hp: int
    hp_max: int
    enemy_hp: int
    enemy_max: int
    shield: int
    mana: int
    turn: int = 0


def play_battle_move(state: BattleState, position: int, direction: str, values, enemy_attack: int, rng):
    """Apply one move and at most one enemy attack; invalid moves return the same state."""
    if state.hp <= 0 or state.enemy_hp <= 0:
        raise ValueError("A batalha já terminou.")
    board, cascades = resolve_board_move(state.board, position, direction, rng)
    if not cascades:
        return state, ()
    hp, enemy_hp, shield, mana = state.hp, state.enemy_hp, state.shield, state.mana
    for groups in cascades:
        cells = {rune: set() for rune in SYMBOLS}
        for rune, positions in groups:
            cells[rune].update(positions)
        # A T/L overlap counts once; four or five cells scale the base effect.
        for rune, positions in cells.items():
            count = len(positions)
            if count < 3:
                continue
            if rune == "A":
                enemy_hp = max(0, enemy_hp - values["attack"] * count // 3)
            elif rune == "D":
                shield += values["shield_power"] * count // 3
            elif rune == "V":
                hp = min(state.hp_max, hp + values["healing"] * count // 3)
            else:
                mana = min(100, mana + values["mana_per_match"] * count // 3)
    if enemy_hp > 0:
        incoming = max(1, enemy_attack - values["stats"][1] // 7)
        hp = max(0, hp - max(0, incoming - shield - values.get("damage_reduction", 0)))
    # Shield applies to this response only, including any unused portion.
    shield = 0
    if hp > 0 and enemy_hp > 0 and not matching_moves(board):
        board = make_playable_board(rng)
    return replace(
        state, board=board, hp=hp, enemy_hp=enemy_hp, shield=shield, mana=mana,
        turn=state.turn + 1,
    ), cascades


def use_mana_skill(state: BattleState, values):
    """Use the temporary generic skill without consuming a board turn."""
    if state.hp <= 0 or state.enemy_hp <= 0 or state.mana < 100:
        raise ValueError("Habilidade indisponível.")
    return replace(state, mana=0, enemy_hp=max(0, state.enemy_hp - values["special_damage"]))


def simulate_tutorial(base_stats, distribution, class_index):
    """Simula os seis trios obrigatórios e o golpe especial; retorna cada estado."""
    values = calculate_stats(base_stats, distribution)
    force, agility, vitality, intelligence, spirit = values["stats"]
    hp = values["hp_max"]
    hp_max = values["hp_max"]
    shield = 0
    mana = 0
    enemy_hp = values["attack"] + values["special_damage"]
    enemy_max = enemy_hp
    enemy_attack = 2 + (class_index % 3)
    states = []
    for index, rune in enumerate(STAGE_RUNES, 1):
        effect = ""
        if rune == "A":
            enemy_hp = max(0, enemy_hp - values["attack"])
            effect = f"A runa A causa {values['attack']} de dano."
        elif rune == "D":
            shield += values["shield_power"]
            effect = f"A runa D cria {values['shield_power']} pontos de escudo (total: {shield})."
        elif rune == "V":
            before = hp
            hp = min(hp_max, hp + values["healing"])
            effect = f"A runa V recupera {hp - before} HP (cura potencial: {values['healing']})."
        elif rune == "M":
            before = mana
            mana = min(100, mana + values["mana_per_match"])
            effect = f"A runa M carrega {mana - before}% de mana (total: {mana}%)."
        incoming_raw = max(1, enemy_attack - agility // 7)
        absorbed = min(shield, incoming_raw)
        shield -= absorbed
        incoming = incoming_raw - absorbed
        if enemy_hp > 0:
            hp = max(0, hp - incoming)
        states.append({
            "stage": index, "rune": rune, "hp": hp, "hp_max": hp_max,
            "enemy_hp": enemy_hp, "enemy_max": enemy_max, "shield": shield,
            "mana": mana, "effect": effect, "enemy_raw": incoming_raw,
            "absorbed": absorbed, "enemy_damage": incoming,
        })
    # Special ability is used only after the third M match (100% mana).
    final_damage = values["special_damage"]
    enemy_after_skill = max(0, enemy_hp - final_damage)
    return {
        "values": values,
        "states": states,
        "enemy_attack": enemy_attack,
        "hp_after_tutorial": hp,
        "mana_after_tutorial": mana,
        "shield_after_tutorial": shield,
        "enemy_after_skill": enemy_after_skill,
        "final_damage": final_damage,
        "enemy_initial": enemy_max,
    }
