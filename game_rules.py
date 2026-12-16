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
def board_size(board):
    size = int(len(board) ** 0.5)
    if size not in (4, 5, 6) or size * size != len(board):
        raise ValueError("O tabuleiro deve ser quadrado, com tamanho 4, 5 ou 6.")
    return size


def edges_for(size=4):
    if size not in (4, 5, 6):
        raise ValueError("O tabuleiro deve ter tamanho 4, 5 ou 6.")
    edges = []
    for row in range(size):
        for col in range(size):
            pos = row * size + col
            if col < size - 1:
                edges.append((pos, pos + 1))
            if row < size - 1:
                edges.append((pos, pos + size))
    return edges


EDGES = edges_for()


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


def match_groups(board, wildcard_choice=None):
    """Find maximal horizontal/vertical runs; * adopts the selected basic rune."""
    size = board_size(board)
    if wildcard_choice is not None and wildcard_choice not in SYMBOLS:
        raise ValueError("Escolha uma runa básica para o coringa.")

    def effective(symbol):
        return wildcard_choice if symbol == SPECIAL_RUNE and wildcard_choice else symbol

    groups = []
    for row in range(size):
        col = 0
        while col < size:
            symbol = effective(board[row * size + col])
            end = col + 1
            while end < size and effective(board[row * size + end]) == symbol:
                end += 1
            if symbol in SYMBOLS and end - col >= 3:
                groups.append((symbol, [row * size + c for c in range(col, end)]))
            col = end
    for col in range(size):
        row = 0
        while row < size:
            symbol = effective(board[row * size + col])
            end = row + 1
            while end < size and effective(board[end * size + col]) == symbol:
                end += 1
            if symbol in SYMBOLS and end - row >= 3:
                groups.append((symbol, [r * size + col for r in range(row, end)]))
            row = end
    return groups


def matching_moves(board):
    size = board_size(board)
    moves = []
    for left, right in edges_for(size):
        swapped = list(board)
        swapped[left], swapped[right] = swapped[right], swapped[left]
        choices = SYMBOLS if SPECIAL_RUNE in (board[left], board[right]) else (None,)
        for choice in choices:
            groups = match_groups(swapped, choice)
            if groups:
                moves.append((left, right, tuple(swapped), groups))
                break
    return moves


def has_playable_moves(board):
    moves = matching_moves(board)
    return len(moves) >= 3 and len({group[0] for move in moves for group in move[3]}) >= 2


def cascade_groups(board, wildcard_choice=None):
    if wildcard_choice is not None or SPECIAL_RUNE not in board:
        return match_groups(board, wildcard_choice)
    for rune in SYMBOLS:
        groups = match_groups(board, rune)
        if any(
            SPECIAL_RUNE in (board[position] for position in positions)
            for _, positions in groups
        ):
            return groups
    return match_groups(board)


def adjacent_position(position: int, direction: str, size: int = 4):
    """Return the neighboring board index, or None when the move leaves the board."""
    if direction not in MOVE_DELTAS or size not in (4, 5, 6) or not 0 <= position < size * size:
        raise ValueError("Posição ou direção inválida.")
    row, col = divmod(position, size)
    row_delta, col_delta = MOVE_DELTAS[direction]
    next_row, next_col = row + row_delta, col + col_delta
    if not (0 <= next_row < size and 0 <= next_col < size):
        return None
    return next_row * size + next_col


def attempt_move(board, position: int, direction: str, wildcard_choice=None):
    """Return a swapped board only when the adjacent move creates a match."""
    size = board_size(board)
    neighbor = adjacent_position(position, direction, size)
    if neighbor is None:
        return tuple(board), ()
    swapped = list(board)
    swapped[position], swapped[neighbor] = swapped[neighbor], swapped[position]
    uses_wildcard = SPECIAL_RUNE in (board[position], board[neighbor])
    if uses_wildcard and wildcard_choice is None:
        return tuple(board), ()
    if not uses_wildcard and wildcard_choice is not None:
        raise ValueError("O coringa não faz parte desta troca.")
    groups = tuple(match_groups(swapped, wildcard_choice if uses_wildcard else None))
    if not groups:
        return tuple(board), ()
    return tuple(swapped), groups


def make_playable_board(rng, size=4, with_wildcard=False):
    """Create a clean 4x4, 5x5, or 6x6 board with at least three legal swaps."""
    if size not in (4, 5, 6):
        raise ValueError("O tabuleiro deve ter tamanho 4, 5 ou 6.")
    for _ in range(100_000):
        board = [rng.choice(SYMBOLS) for _ in range(size * size)]
        if with_wildcard:
            board[rng.choice(range(size * size))] = SPECIAL_RUNE
        board = tuple(board)
        if not set(SYMBOLS) <= set(board) or match_groups(board):
            continue
        if has_playable_moves(board):
            return board
    raise RuntimeError("Não foi possível gerar um tabuleiro jogável.")


def resolve_board_move(board, position: int, direction: str, rng, wildcard_choice=None):
    """Resolve one swap and its cascades without mutating the input board."""
    size = board_size(board)
    if any(symbol not in SYMBOLS + (SPECIAL_RUNE,) for symbol in board):
        raise ValueError("O tabuleiro contém uma runa desconhecida.")
    if match_groups(board):
        raise ValueError("O tabuleiro não pode ter combinações antes da troca.")
    swapped, groups = attempt_move(board, position, direction, wildcard_choice)
    if not groups:
        return tuple(board), ()
    current = list(swapped)
    cascades = []
    wildcard_enabled = SPECIAL_RUNE in board
    for _ in range(1000):
        if not groups:
            return tuple(current), tuple(cascades)
        removed = sorted({position for _, positions in groups for position in positions})
        cascades.append(tuple((symbol, tuple(positions)) for symbol, positions in groups))
        for col in range(size):
            remaining = [
                current[row * size + col] for row in range(size)
                if row * size + col not in removed
            ]
            refill = [rng.choice(SYMBOLS) for _ in range(size - len(remaining))]
            for row, symbol in enumerate(refill + remaining):
                current[row * size + col] = symbol
        if wildcard_enabled and SPECIAL_RUNE not in current:
            current[0] = SPECIAL_RUNE
        groups = cascade_groups(current, wildcard_choice)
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
    statuses: tuple[tuple[str, int, int], ...] = ()
    board_refreshed: bool = False


SKILL_KINDS = {
    "strike", "heavy", "heal", "shield", "focus", "weaken", "pierce",
    "drain", "stun", "burst", "barrier", "regenerate", "curse", "evade",
    "harvest",
}


def status_values(state):
    return {name: (amount, turns) for name, amount, turns in state.statuses}


def add_status(state, name, amount, turns):
    statuses = status_values(state)
    old_amount, old_turns = statuses.get(name, (0, 0))
    statuses[name] = (max(old_amount, amount), max(old_turns, turns))
    packed = tuple((key, value, duration) for key, (value, duration) in sorted(statuses.items()))
    return replace(state, statuses=packed)


def use_class_skill(state, values, skill, enemy_defense=0):
    """Use one unlocked class skill at full mana and apply its combat effect."""
    if state.hp <= 0 or state.enemy_hp <= 0 or state.mana < 100:
        raise ValueError("Habilidade indisponível.")
    if skill["kind"] not in SKILL_KINDS or skill["potency"] < 1:
        raise ValueError("Efeito de habilidade desconhecido.")

    potency = skill["potency"]
    hp, enemy_hp, shield = state.hp, state.enemy_hp, state.shield
    updated = state
    kind = skill["kind"]
    if kind == "strike":
        enemy_hp = max(0, enemy_hp - max(0, values["special_damage"] * potency - enemy_defense))
    elif kind == "heavy":
        enemy_hp = max(0, enemy_hp - max(0, values["attack"] * (2 + potency) - enemy_defense))
    elif kind == "heal":
        hp = min(state.hp_max, hp + values["healing"] * (2 + potency))
    elif kind == "shield":
        shield += values["shield_power"] * (2 + potency)
    elif kind == "focus":
        updated = add_status(updated, "attack", potency, 2 + potency)
    elif kind == "weaken":
        updated = add_status(updated, "enemy_attack", potency, 2 + potency)
    elif kind == "pierce":
        enemy_hp = max(0, enemy_hp - values["attack"] * (2 + potency))
    elif kind == "drain":
        damage = max(0, values["attack"] * (2 + potency) - enemy_defense)
        enemy_hp = max(0, enemy_hp - damage)
        hp = min(state.hp_max, hp + damage // 3)
    elif kind == "stun":
        updated = add_status(updated, "stun", 1, 1)
    elif kind == "burst":
        enemy_hp = max(0, enemy_hp - max(0, values["special_damage"] * (1 + potency) - enemy_defense))
    elif kind == "barrier":
        shield += values["shield_power"] * (2 + potency)
        updated = add_status(updated, "damage_reduction", potency, 1)
    elif kind == "regenerate":
        updated = add_status(updated, "regeneration", values["healing"] * potency, 2 + potency)
    elif kind == "curse":
        updated = add_status(updated, "enemy_defense", potency, 2 + potency)
    elif kind == "evade":
        updated = add_status(updated, "dodge", 1, 1)
    elif kind == "harvest":
        updated = add_status(updated, "coin_bonus", potency * 3, 99)
    return replace(updated, hp=hp, enemy_hp=enemy_hp, shield=shield, mana=0), kind


def play_battle_move(
    state: BattleState, position: int, direction: str, values, enemy_attack: int, rng,
    wildcard_choice=None, enemy_defense=0, enemy_ability="none",
):
    """Apply one move and at most one enemy attack; invalid moves return the same state."""
    if state.hp <= 0 or state.enemy_hp <= 0:
        raise ValueError("A batalha já terminou.")
    board, cascades = resolve_board_move(
        state.board, position, direction, rng, wildcard_choice
    )
    if not cascades:
        return state, ()
    active = status_values(state)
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
                attack = values["attack"] + active.get("attack", (0, 0))[0]
                defense = max(0, enemy_defense - active.get("enemy_defense", (0, 0))[0])
                damage = max(0, attack * count // 3 - defense)
                enemy_hp = max(0, enemy_hp - damage)
            elif rune == "D":
                shield += values["shield_power"] * count // 3
            elif rune == "V":
                hp = min(state.hp_max, hp + values["healing"] * count // 3)
            else:
                mana = min(100, mana + values["mana_per_match"] * count // 3)
    regeneration = active.get("regeneration", (0, 0))[0]
    if hp > 0 and regeneration:
        hp = min(state.hp_max, hp + regeneration)
    if enemy_hp > 0 and active.get("stun", (0, 0))[0] == 0:
        incoming = max(
            1, enemy_attack - active.get("enemy_attack", (0, 0))[0]
            - values["stats"][1] // 7
        )
        if enemy_ability == "ferocity":
            incoming += 2
        shield_absorption = shield // 2 if enemy_ability == "shatter" else shield
        damage_reduction = (
            values.get("damage_reduction", 0)
            + active.get("damage_reduction", (0, 0))[0]
        )
        incoming_damage = (
            0 if active.get("dodge", (0, 0))[0]
            else max(0, incoming - shield_absorption - damage_reduction)
        )
        hp = max(0, hp - incoming_damage)
        if enemy_ability == "venom":
            hp = max(0, hp - 2)
        if enemy_ability == "drain":
            mana = max(0, mana - 15)
        if enemy_ability == "ward":
            enemy_hp = min(state.enemy_max, enemy_hp + 2)
    # Shield applies to this response only, including any unused portion.
    shield = 0
    next_statuses = []
    for name, amount, turns in state.statuses:
        if name == "coin_bonus":
            next_statuses.append((name, amount, turns))
        elif turns > 1:
            next_statuses.append((name, amount, turns - 1))
    board_refreshed = hp > 0 and enemy_hp > 0 and not has_playable_moves(board)
    if board_refreshed:
        board = make_playable_board(
            rng, size=board_size(board), with_wildcard=SPECIAL_RUNE in board
        )
    return replace(
        state, board=board, hp=hp, enemy_hp=enemy_hp, shield=shield, mana=mana,
        turn=state.turn + 1, statuses=tuple(next_statuses), board_refreshed=board_refreshed,
    ), cascades


def use_mana_skill(state: BattleState, values, enemy_defense=0):
    """Use the temporary generic skill without consuming a board turn."""
    if state.hp <= 0 or state.enemy_hp <= 0 or state.mana < 100:
        raise ValueError("Habilidade indisponível.")
    damage = max(0, values["special_damage"] - enemy_defense)
    return replace(state, mana=0, enemy_hp=max(0, state.enemy_hp - damage))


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
