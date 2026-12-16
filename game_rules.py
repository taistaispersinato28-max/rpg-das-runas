"""Regras e utilitários determinísticos do RPG das Runas (sem JavaScript)."""
from __future__ import annotations

from itertools import product
import random
from functools import lru_cache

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


def calculate_stats(base_stats, distribution):
    total = [base_stats[i] + distribution[i] for i in range(5)]
    force, agility, vitality, intelligence, spirit = total
    hp_max = 12 + 2 * vitality
    weapon_power = 1 + base_stats[0] // 4
    attack = 2 + force // 4 + weapon_power
    shield_power = 2 + vitality // 3
    healing = 2 + spirit // 3
    mana_per_match = 34
    special_damage = attack + 1 + intelligence // 5
    return {
        "stats": total,
        "hp_max": hp_max,
        "weapon_power": weapon_power,
        "attack": attack,
        "shield_power": shield_power,
        "healing": healing,
        "mana_per_match": mana_per_match,
        "special_damage": special_damage,
    }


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
