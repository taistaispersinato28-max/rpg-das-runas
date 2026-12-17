#!/usr/bin/env python3
"""Protótipo local de combate com sessão temporária, sem JavaScript."""
from dataclasses import dataclass, replace
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
import logging
import os
from pathlib import Path
import random
import re
import secrets
import threading
import time
from urllib.parse import parse_qsl, urlencode, urlsplit

import game_data
import game_rules
import gerar

SESSION_SECONDS = 1800
MAX_SESSIONS = 100
MAX_BODY = 4096
SESSIONS = {}
STATE_LOCK = threading.RLock()
RNG = random.SystemRandom()
ROOT = Path(__file__).resolve().parent
MEDIA_TYPES = {
    "/assets/tema-rpg.mp3": ("assets/tema-rpg.mp3", "audio/mpeg"),
    "/assets/tema-rpg.wav": ("assets/tema-rpg.wav", "audio/wav"),
    "/assets/acampamento.gif": ("assets/acampamento.gif", "image/gif"),
    "/assets/acampamento.png": ("assets/acampamento.png", "image/png"),
}
LOGGER = logging.getLogger(__name__)
STATS = ("FOR", "AGI", "VIG", "INT", "ESP")
LEGACY_FIELDS = {
    "choose": ({"class"}, set()),
    "adjust_initial": ({"class", *STATS, "change"}, set()),
    "select": ({"token", "revision", "position"}, set()),
    "move": ({"token", "revision", "direction"}, {"wildcard_choice"}),
    "skill": ({"token", "revision"}, set()),
    "inventory": ({"token", "revision"}, set()),
    "return": ({"token", "revision"}, set()),
    "skills": ({"token", "revision"}, set()),
    "equip_skill": ({"token", "revision", "skill"}, set()),
    "buy": ({"token", "revision", "item"}, set()),
    "equip_weapon": ({"token", "revision", "item"}, set()),
    "equip_relic": ({"token", "revision", "item"}, set()),
    "allocate": ({"token", "revision", "stat"}, set()),
    "next": ({"token", "revision"}, set()),
    "continue": ({"token", "revision"}, set()),
}
LEGACY_VALUE_PATTERNS = {
    "class": r"[0-9]{1,3}",
    **{stat: r"[ \t]*-?[0-9]{0,3}[ \t]*" for stat in STATS},
    "change": r"(?:FOR|AGI|VIG|INT|ESP):(?:-1|1)",
    "token": r"[A-Za-z0-9_-]{43}",
    "revision": r"[0-9]{1,20}",
    "position": r"[0-9]{1,2}",
    "direction": r"(?:up|down|left|right)",
    "wildcard_choice": r"[ADVM]",
    "item": r"(?:weapon:[0-9]{1,3}:[0-9]{1,3}|relic:[0-9]{1,3})",
    "skill": r"skill:[0-9]{1,3}:[0-9]{1,3}",
    "stat": r"[0-4]",
}


@dataclass
class Session:
    class_index: int
    distribution: tuple[int, ...]
    battle: game_rules.BattleState
    selected: int | None
    revision: int
    touched: float
    b40_mode: bool = False
    message: str = ""
    enemy_index: int = 0
    victories: int = 0
    xp: int = 0
    level: int = 1
    coins: int = 0
    attribute_points: int = 0
    inventory_weapons: list[str] | None = None
    inventory_relics: list[str] | None = None
    weapon_id: str = ""
    relic_id: str = ""
    skill_id: str = ""
    screen: str = "battle"
    return_screen: str = "battle"
    shop_offers: tuple[str, ...] = ()
    last_was_merchant: bool = False


WEAPON_DESIGNS = (
    ("", 0, 0, "", 0, "Equipamento inicial da classe."),
    ("Reforçada", 1, 45, "special", 1, "Fortalece a habilidade equipada."),
    ("Rúnica", 2, 90, "special", 2, "Fortalece a habilidade equipada."),
    ("da Colheita", 2, 110, "hp", 2, "Aumenta o HP máximo."),
    ("do Desfiladeiro", 2, 125, "shield", 1, "Fortalece o escudo D."),
    ("das Raízes", 2, 140, "healing", 1, "Fortalece a cura V."),
    ("da Vigília", 3, 160, "defense", 1, "Reduz o próximo dano recebido."),
    ("do Eco", 3, 175, "mana", 2, "Acelera a carga M."),
    ("da Aurora", 3, 190, "coins", 2, "Aumenta moedas por vitória."),
    ("da Tempestade", 3, 210, "attack", 2, "Aumenta o dano das combinações A."),
    ("do Guardião", 4, 230, "hp", 4, "Aumenta o HP máximo."),
    ("do Vento", 4, 250, "shield", 2, "Fortalece o escudo D."),
    ("da Lua", 4, 270, "healing", 2, "Fortalece a cura V."),
    ("da Forja", 4, 290, "special", 3, "Fortalece a habilidade equipada."),
    ("do Bosque", 5, 315, "defense", 2, "Reduz o próximo dano recebido."),
    ("da Maré", 5, 340, "mana", 4, "Acelera a carga M."),
    ("das Ruínas", 5, 365, "coins", 4, "Aumenta moedas por vitória."),
    ("da Chama", 5, 390, "attack", 3, "Aumenta o dano das combinações A."),
    ("do Eclipse", 6, 420, "special", 4, "Fortalece a habilidade equipada."),
    ("do Primeiro Sol", 6, 450, "hp", 6, "Aumenta o HP máximo."),
)
WEAPONS = {
    f"weapon:{class_index}:{tier}": {
        "id": f"weapon:{class_index}:{tier}",
        "name": " ".join(part for part in (item[2], design[0]) if part)
        + (f' — {item[0]}' if tier else ""),
        "description": f'{item[0]}: {design[0] or "base"} — {design[5]}',
        "effect": {design[3]: design[4]} if design[3] else {},
        "tier": tier,
        "class_index": class_index,
        "power": 1 + item[3][0] // 4 + design[1],
        "price": 20 + (1 + item[3][0] // 4 + design[1]) * 8 + design[2],
    }
    for class_index, item in enumerate(game_data.CLASSES)
    for tier, design in enumerate(WEAPON_DESIGNS)
}
RELICS = {
    f"relic:{index}": {
        "id": f"relic:{index}",
        "name": name,
        "effect": game_data.RELIC_EFFECTS[index],
        "price": 30 + index * 2,
    }
    for index, name in enumerate(game_data.RELICS)
}
SKILLS = {skill["id"]: skill for skill in game_data.SKILLS}
SKILL_EFFECT_TEXT = dict(game_data.SKILL_EFFECTS)
STATUS_LABELS = {
    "attack": "ataque fortalecido",
    "enemy_attack": "ataque inimigo reduzido",
    "stun": "inimigo atordoado",
    "damage_reduction": "barreira",
    "regeneration": "regeneração",
    "enemy_defense": "defesa inimiga reduzida",
    "dodge": "esquiva pronta",
    "coin_bonus": "bônus de moedas",
}
REGION_SCENES = {
    "Bosque Antigo": ("Árvores antigas cercam uma trilha estreita.", "  /\\   /\\\n /  \\_/  \\\n   ||  ||"),
    "Pedreira Cinzenta": ("Paredões de pedra cercam o caminho.", "   ____\n _/    \\_\n/  _  _  \\"),
    "Brejo das Lanternas": ("Água rasa e juncos cobrem o brejo.", " ~  |  ~\n~~~ | ~~~\n  _/ \\_"),
    "Ruínas do Norte": ("Muros antigos escondem passagens quebradas.", "  _[]_[]_\n /_  _  _\\\n   /_/"),
    "Costa Nebulosa": ("A névoa cobre a costa e as ondas.", " ~~~~~~~~\n  ~  /\\ ~\n~~~~/  \\~"),
    "Cavernas de Sal": ("Cristais de sal brilham nas paredes.", "   /\\\n _/  \\_\n/      \\"),
    "Campos do Crepúsculo": ("O vento atravessa os campos abertos.", "  \\\\ | //\n   \\ |/\n----\\|/----"),
    "Vale das Raízes": ("Raízes largas cruzam o fundo do vale.", "  \\ | /\n---\\|/---\n  / | \\"),
    "Desfiladeiro Rubro": ("Uma passagem estreita corta as encostas.", " \\      /\n  \\    /\n   \\__/"),
    "Planície das Estrelas": ("A planície se abre sob o céu noturno.", " .  *  .\n---  O  ---\n .  *  ."),
}


def current_values(session):
    base = game_data.CLASSES[session.class_index][3]
    weapon = WEAPONS.get(session.weapon_id)
    effects = {}
    for item in (weapon, RELICS.get(session.relic_id)):
        if item:
            for key, amount in item.get("effect", {}).items():
                effects[key] = effects.get(key, 0) + amount
    return game_rules.calculate_stats(
        base, session.distribution,
        weapon_power_override=weapon["power"] if weapon else None,
        relic_effect=effects,
    )


def available_skills(session):
    return [
        skill for skill in game_data.SKILLS
        if skill["class_index"] == session.class_index and skill["level"] <= session.level
    ]


def current_skill(session):
    return SKILLS.get(session.skill_id) or available_skills(session)[0]


def xp_for_next_level(level):
    return 5 * level * (level + 3)


def board_size_for_victories(victories):
    return 6 if victories >= 35 else 5 if victories >= 15 else 4


def encounter_stats(session):
    enemy = game_data.DYNAMIC_ENCOUNTERS[session.enemy_index]
    tier = session.victories // 3
    return {
        "name": enemy["name"],
        "is_boss": enemy["is_boss"],
        "level": enemy["level"] + tier,
        "hp": enemy["hp"] + tier * 3,
        "attack": enemy["attack"] + tier // 3,
        "defense": enemy["defense"],
        "ability": enemy["ability"],
        "ability_name": enemy["ability_name"],
        "ability_description": enemy["ability_description"],
        "xp": enemy["xp"] + tier * 2,
        "coins": enemy["coins"] + tier,
        "region": game_data.REGIONS[(session.victories // 5) % len(game_data.REGIONS)],
    }


def reward_victory(session):
    enemy = encounter_stats(session)
    session.xp += enemy["xp"]
    skill_bonus = game_rules.status_values(session.battle).get("coin_bonus", (0, 0))[0]
    coin_reward = enemy["coins"] + current_values(session)["coin_bonus"] + skill_bonus
    session.coins += coin_reward
    session.victories += 1
    while session.xp >= xp_for_next_level(session.level):
        session.level += 1
        session.attribute_points += 2
    return f'Recompensa: {enemy["xp"]} XP e {coin_reward} moedas.'


def new_session(class_index, distribution, attribute_points=0):
    if not 0 <= class_index < len(game_data.CLASSES):
        raise ValueError("Classe inválida.")
    name, _, _, base, _, _ = game_data.CLASSES[class_index]
    if (
        len(distribution) != len(STATS)
        or any(not isinstance(value, int) or value < 0 for value in distribution)
        or not isinstance(attribute_points, int)
        or attribute_points < 0
        or sum(distribution) + attribute_points != gerar.class_points(name)
    ):
        raise ValueError("Distribua exatamente os pontos disponíveis.")
    values = game_rules.calculate_stats(base, distribution)
    enemy_hp = game_data.DYNAMIC_ENCOUNTERS[0]["hp"]
    battle = game_rules.BattleState(
        board=game_rules.make_playable_board(RNG, with_wildcard=True), hp=values["hp_max"],
        hp_max=values["hp_max"], enemy_hp=enemy_hp, enemy_max=enemy_hp,
        shield=0, mana=0,
    )
    session = Session(class_index, tuple(distribution), battle, None, 0, time.monotonic())
    session.weapon_id = f"weapon:{class_index}:0"
    session.skill_id = f"skill:{class_index}:0"
    session.inventory_weapons = [session.weapon_id]
    session.inventory_relics = []
    session.attribute_points = attribute_points
    return session


def parse_initial_distribution(form):
    distribution = []
    for stat in STATS:
        raw = str(form.get(stat, "")).strip()
        if not raw:
            distribution.append(0)
        elif re.fullmatch(r"[0-9]{1,3}", raw):
            distribution.append(int(raw))
        else:
            raise ValueError("Um dos atributos contém um valor inválido.")
    return tuple(distribution)


def display_initial_distribution(form):
    values = []
    invalid = False
    for stat in STATS:
        raw = str(form.get(stat, "")).strip()
        if not raw:
            values.append(0)
        elif re.fullmatch(r"[0-9]{1,3}", raw):
            values.append(int(raw))
        else:
            values.append(0)
            invalid = True
    return tuple(values), invalid


def page(body):
    return ('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>RPG das Runas - experimento local</title>'
            '<link rel="icon" href="data:,">'
            '<style>body{font:16px sans-serif;max-width:480px;margin:auto;padding:8px;'
            'background:#0d1420;color:#efe7c8}a{color:#84d8cb}button,input,select{font:inherit}'
            'button{min-width:40px;min-height:36px}'
            '.attribute-control{display:inline-block;box-sizing:border-box;width:40px;'
            'height:36px;line-height:34px;text-align:center;border:1px solid #697386;'
            'color:inherit;text-decoration:none}.attribute-disabled{opacity:.5}'
            'table{width:100%;table-layout:fixed;'
            'border-collapse:collapse;text-align:center}td{border:1px solid #697386}'
            'table.tabuleiro{width:100%;table-layout:fixed;border-collapse:collapse;'
            'text-align:center}table.tabuleiro td{padding:1px;height:30px}'
            'table.tabuleiro td a{display:block;min-height:28px;line-height:28px;'
            'color:inherit;text-decoration:none}'
            '.directions-pad{width:auto;margin:2px auto;table-layout:auto}'
            '.directions-pad td{border:0;min-width:24px;height:28px;padding:1px}'
            '.direction-control a{display:inline-block;padding:2px;color:inherit}'
            '.direction-disabled{color:#7b8490}'
            'pre{font:12px monospace;white-space:pre-wrap;overflow-wrap:anywhere}'
            '.battle-actor{border:1px solid #697386;padding:3px;margin:3px 0}'
            '.battle-actor h2{margin:1px 0}.battle-actor pre{margin:2px 0}'
            '.selected{outline:2px solid #fff3a6}'
            '.notice{border:1px solid;padding:5px}</style></head>'
            f'<body>{body}</body></html>')


def start_page(message="", selected_class=None):
    options = "".join(
        f'<option value="{i}"{" selected" if i == selected_class else ""}>'
        f'{escape(item[0])} ({gerar.class_points(item[0])} pontos)</option>'
        for i, item in enumerate(game_data.CLASSES)
    )
    notice = f'<p class="notice">{escape(message)}</p>' if message else ""
    return page(
        '<h1>Nova jornada</h1><p>Experimento de campanha em desenvolvimento.</p>'
        f'{notice}<form method="get" action="/choose">'
        f'<label>Classe: <select name="class">{options}</select></label>'
        '<p><button type="submit">CONTINUAR</button></p></form>'
        '<p><a href="/">Menu principal</a></p>'
        '<p>Ao abandonar a sessão ela expira após 30 minutos. Não há salvamento permanente.</p>'
    )


def _selected_class_from_raw(raw):
    matches = re.findall(rb"(?:^|[&\r\n])class=([0-9]{1,3})(?=[&\r\n]|$)", raw)
    if len(matches) != 1:
        return None
    class_index = int(matches[0])
    return class_index if 0 <= class_index < len(game_data.CLASSES) else None


def menu_page():
    return page(
        '<h1>RPG DAS RUNAS</h1>'
        '<pre>       O\n'
        '      /|\\\n'
        '      / \\  JORNADA</pre>'
        '<p><a class="menu" href="/new-game">JOGAR</a></p>'
        '<p><a class="menu" href="/settings">CONFIGURAÇÕES</a></p>'
        '<p><a class="menu" href="/music">MÚSICA</a></p>'
        '<p><a class="menu" href="/b40-status">VERSÃO B40 / NAVEGADOR ANTIGO</a></p>'
        '<p>Match-3 de fantasia. O combate usa links HTML e páginas completas; '
        'o navegador não executa JavaScript.</p>'
    )


def settings_page():
    return page(
        '<h1>Configurações</h1>'
        '<h2>Música</h2>'
        '<p>Inicie ou pause a trilha pelos controles do player.</p>'
        '<audio controls loop preload="none" style="width:100%">'
        '<source src="/assets/tema-rpg.mp3" type="audio/mpeg">'
        '<source src="/assets/tema-rpg.wav" type="audio/wav">'
        'Player indisponível. <a href="/assets/tema-rpg.mp3">Abrir MP3</a>.</audio>'
        '<p>Sem JavaScript, o áudio pode parar ao abrir outra página.</p>'
        '<p><a href="/">Voltar ao jogo</a> | <a href="/music">Página de música</a></p>'
    )


def music_page():
    return page(
        '<h1>Música</h1><p>Inicie a trilha pelos controles nativos. Não há reprodução automática.</p>'
        '<audio controls loop preload="none" style="width:100%">'
        '<source src="/assets/tema-rpg.mp3" type="audio/mpeg">'
        '<source src="/assets/tema-rpg.wav" type="audio/wav">'
        'Player indisponível. <a href="/assets/tema-rpg.mp3">Abrir MP3</a>.</audio>'
        '<p><a href="/">Menu principal</a></p>'
        '<p>A reprodução pode parar ao navegar para outra página.</p>'
    )


def class_page(class_index, distribution=None, message=""):
    if not 0 <= class_index < len(game_data.CLASSES):
        raise ValueError("Classe inválida.")
    name, description, weapon, base, _, _ = game_data.CLASSES[class_index]
    points = gerar.class_points(name)
    stats = ("FOR", "AGI", "VIG", "INT", "ESP")
    distribution = distribution or (0, 0, 0, 0, 0)
    if (
        len(distribution) != len(stats)
        or any(not isinstance(value, int) or not 0 <= value <= 999 for value in distribution)
    ):
        raise ValueError("Distribuição inicial inválida.")
    used = sum(distribution)
    remaining = points - used
    values = game_rules.calculate_stats(base, distribution)
    fields = '<table><tr><th>Atributo</th><th>Base</th><th>Total</th><th>Livres</th></tr>'
    for index, stat in enumerate(stats):
        def adjustment_link(delta, label):
            query = urlencode({
                "class": class_index,
                **dict(zip(stats, distribution)),
                "stat": stat,
                "delta": delta,
            })
            return (
                f'<a class="attribute-control" href="/adjust-initial?{escape(query, quote=True)}">'
                f'{label}</a>'
            )

        minus = (
            '<span class="attribute-control attribute-disabled" aria-disabled="true">-</span>'
            if distribution[index] == 0 else adjustment_link(-1, "-")
        )
        plus = (
            '<span class="attribute-control attribute-disabled" aria-disabled="true">+</span>'
            if remaining <= 0 else adjustment_link(1, "+")
        )
        fields += (
            f'<tr><td>{stat}</td><td>{base[index]}</td>'
            f'<td>{base[index] + distribution[index]}</td>'
            f'<td>{minus}{plus}</td></tr>'
        )
    fields += "</table>"
    starter = SKILLS[f"skill:{class_index}:0"]
    notice = f'<p class="notice">{escape(message)}</p>' if message else ""
    points_label = f'<p><b>Pontos livres:</b> {remaining} de {points}</p>'
    start_link = ""
    if remaining == 0:
        start_query = urlencode({
            "class": class_index,
            **dict(zip(stats, distribution)),
        })
        start_link = (
            '<p><b><a class="menu" href="/start?'
            f'{escape(start_query, quote=True)}">COMEÇAR A AVENTURA</a></b></p>'
        )
    return page(
        f'<h1>Classe selecionada: {escape(name)}</h1>'
        f'{notice}'
        f'<p>{escape(description)}</p>'
        f'<p>Arma inicial: {escape(weapon)}. Habilidade: {escape(starter["name"])}.</p>'
        f'{points_label}'
        '<p>Distribua todos os pontos com os controles de mais e menos.</p>'
        f'{fields}'
        f"<p>HP máximo: {values['hp_max']} | Ataque: {values['attack']} | "
        f"Escudo: {values['shield_power']} | Cura: {values['healing']} | "
        f"Golpe de Mana: {values['special_damage']}</p>"
        f'{start_link}'
        '<p><a href="/">Escolher outra classe</a></p>'
    )


def hidden(token, session, action):
    return (f'<input type="hidden" name="token" value="{token}">'
            f'<input type="hidden" name="revision" value="{session.revision}">'
            f'<input type="hidden" name="action" value="{action}">')


def campaign_action_href(path, token, session, **values):
    query = urlencode({
        "token": token,
        "revision": session.revision,
        **values,
    })
    return f'{path}?{escape(query, quote=True)}'


def b40_action_href(token, session, action, **values):
    return campaign_action_href(
        "/b40", token, session, action=action, **values,
    )


def campaign_direction_control(token, session, position, direction, mark, wildcard_in_move):
    if wildcard_in_move:
        choices = "".join(
            f'<a rel="nofollow" href="{campaign_action_href("/move", token, session, position=position, direction=direction, wildcard_choice=rune)}">[{rune}]</a>'
            for rune in game_rules.SYMBOLS
        )
        return f'<span>{escape(mark)}</span>{choices}'
    href = campaign_action_href(
        "/move", token, session, position=position, direction=direction,
    )
    return f'<a rel="nofollow" href="{href}">{escape(mark)}</a>'


def skill_page(token, session, notice=""):
    equipped = current_skill(session)
    body = (
        f'<h1>Habilidades — {escape(game_data.CLASSES[session.class_index][0])}</h1>'
        f'<p>Nível {session.level}; mana {session.battle.mana}%.</p>'
    )
    text = notice or session.message
    if text:
        body += f'<p class="notice">{escape(text)}</p>'
    for skill in (
        skill for skill in game_data.SKILLS if skill["class_index"] == session.class_index
    ):
        body += (
            f'<h2>{escape(skill["name"])}</h2>'
            f'<p>Desbloqueio: nível {skill["level"]}. {escape(skill["description"])}</p>'
        )
        if skill["level"] > session.level:
            body += '<p>Ainda bloqueada.</p>'
        elif skill["id"] == equipped["id"]:
            body += '<p>Equipada.</p>'
        else:
            if session.b40_mode:
                body += (
                    f'<p><a href="{b40_action_href(token, session, "equip_skill", skill=skill["id"])}">'
                    'EQUIPAR</a></p>'
                )
            else:
                body += (
                    '<form method="post" action="/">'
                    + hidden(token, session, "equip_skill")
                    + f'<input type="hidden" name="skill" value="{escape(skill["id"])}">'
                    + '<button type="submit">EQUIPAR</button></form>'
                )
    if session.b40_mode:
        body += f'<p><a href="{b40_action_href(token, session, "return")}">VOLTAR</a></p>'
    else:
        body += (
            '<form method="post" action="/">'
            + hidden(token, session, "return")
            + '<button type="submit">VOLTAR</button></form>'
        )
    return page(body)


def battle_page(token, session, notice="", selected=None):
    name, _, weapon, base, _, _ = game_data.CLASSES[session.class_index]
    values = current_values(session)
    equipped = WEAPONS.get(session.weapon_id)
    weapon_name = equipped["name"] if equipped else weapon
    state = session.battle
    enemy = encounter_stats(session)
    skill = current_skill(session)
    active_statuses = game_rules.status_values(state)
    status_text = ", ".join(
        f'{STATUS_LABELS.get(name, name)}: {amount} ({turns} turno(s))'
        for name, (amount, turns) in active_statuses.items()
    ) or "nenhum"
    text = notice or session.message
    message = f'<p class="notice">{escape(text)}</p>' if text else ""
    size = game_rules.board_size(state.board)
    if selected is None:
        selected = session.selected
    stats = values["stats"]
    region_description, region_art = REGION_SCENES.get(
        enemy["region"], ("A região muda a cada etapa da jornada.", "  .  .  .\n---  O  ---")
    )
    boss_label = "CHEFE: " if enemy["is_boss"] else ""
    enemy_art = escape(gerar.battle_enemy_art(session.enemy_index, enemy["name"]))
    player_art = gerar.ascii_player(session.class_index, name)
    body = (
        f'<h1>Combate - {escape(name)}</h1>'
        '<section class="notice">'
        '<div class="battle-actor">'
        f'<h2>INIMIGO: {boss_label}{escape(enemy["name"])} Nv. {enemy["level"]}</h2>'
        f'<pre>{enemy_art}</pre>'
        f'<p>HP: {state.enemy_hp}/{state.enemy_max} | Defesa {enemy["defense"]}</p>'
        f'<p>Habilidade: {escape(enemy["ability_name"])} '
        f'({escape(enemy["ability_description"])})</p></div>'
        '<div class="battle-actor">'
        f'<h2>PERSONAGEM: {escape(name)} Nv. {session.level}</h2>'
        f'{player_art}'
        f'<p>HP: {state.hp}/{state.hp_max} | Escudo {state.shield} | Mana {state.mana}% | '
        f'XP {session.xp}/{xp_for_next_level(session.level)} | {session.coins} moedas</p>'
        f'<p>FOR {stats[0]} AGI {stats[1]} VIG {stats[2]} INT {stats[3]} ESP {stats[4]}</p>'
        f'<p>Arma: {escape(weapon_name)} | Dano A: {values["attack"]} | '
        f'Habilidade: {escape(skill["name"])} | Efeitos: {escape(status_text)}</p></div>'
        f'<p>Região: {escape(enemy["region"])} — {escape(region_description)}</p>'
        f'<pre>{escape(region_art)}</pre>'
        f'<p>Vitórias: {session.victories} | Turno {state.turn} | Tabuleiro {size}x{size}</p>'
        '</section>'
        '<p><a href="/music">MÚSICA</a></p>'
    )
    if session.b40_mode:
        body += (
            f'<p><a href="{b40_action_href(token, session, "inventory")}">INVENTÁRIO</a> | '
            f'<a href="{b40_action_href(token, session, "skills")}">HABILIDADES</a> | '
            f'<a href="{b40_action_href(token, session, "disable")}">DESATIVAR MODO B40</a></p>'
        )
    else:
        body += (
            '<form method="post" action="/">'
            + hidden(token, session, "inventory")
            + '<button type="submit">INVENTÁRIO</button></form>'
            '<form method="post" action="/">'
            + hidden(token, session, "skills")
            + '<button type="submit">HABILIDADES</button></form>'
            f'<p><a href="{b40_action_href(token, session, "enable")}">VERSÃO B40 / NAVEGADOR ANTIGO</a></p>'
        )
    body += message
    if state.hp <= 0 or state.enemy_hp <= 0:
        result = "DERROTA" if state.hp <= 0 else "VITÓRIA"
        body += f'<h2>{result}</h2>'
        if state.hp > 0:
            if session.b40_mode:
                body += (
                    f'<p><a href="{b40_action_href(token, session, "inventory")}">INVENTÁRIO</a> | '
                    f'<a href="{b40_action_href(token, session, "skills")}">HABILIDADES</a></p>'
                )
            else:
                body += ('<p><form method="post" action="/">'
                         + hidden(token, session, "inventory")
                         + '<button type="submit">INVENTÁRIO</button></form></p>')
                body += ('<form method="post" action="/">'
                         + hidden(token, session, "skills")
                         + '<button type="submit">HABILIDADES</button></form>')
            body += f'<p>Pontos de atributo disponíveis: {session.attribute_points}</p>'
            if session.attribute_points:
                if session.b40_mode:
                    body += '<p>Gastar ponto:</p>'
                    body += "".join(
                        f'<a href="{b40_action_href(token, session, "allocate", stat=i)}">'
                        f'{stat}</a> '
                        for i, stat in enumerate(("FOR", "AGI", "VIG", "INT", "ESP"))
                    )
                else:
                    body += ('<form method="post" action="/">' + hidden(token, session, "allocate")
                             + '<label>Atributo: <select name="stat">'
                             + ''.join(f'<option value="{i}">{stat}</option>' for i, stat in enumerate(
                                 ("FOR", "AGI", "VIG", "INT", "ESP")
                             ))
                             + '</select></label><button type="submit">GASTAR 1 PONTO</button></form>')
            if session.b40_mode:
                body += f'<p><a href="{b40_action_href(token, session, "next")}">PRÓXIMA BATALHA</a></p>'
            else:
                body += ('<form method="post" action="/">' + hidden(token, session, "next")
                         + '<button type="submit">PRÓXIMA BATALHA</button></form>')
        body += '<p><a href="/">Nova partida</a></p>'
        return page(body)
    body += '<p>Selecione uma peça:</p>'
    body += (
        '<table class="tabuleiro" border="1" cellpadding="2" '
        'cellspacing="1" width="100%"><tbody>'
    )
    for row in range(size):
        body += '<tr>'
        for col in range(size):
            pos = row * size + col
            width = f'{100 / size:.2f}%'
            href = campaign_action_href(
                "/board", token, session, position=pos,
            )
            symbol = f"<b>[{state.board[pos]}]</b>" if pos == selected else state.board[pos]
            selected_color = ' bgcolor="#586044"' if pos == selected else ""
            body += (
                f'<td width="{width}" align="center" valign="middle"{selected_color}>'
                f'<a rel="nofollow" href="{href}">'
                f'{symbol}</a></td>'
            )
        body += '</tr>'
    body += '</tbody></table>'
    if selected is not None:
        pos = selected
        body += (f'<p>Runa {state.board[pos]} - linha {pos // size + 1}, coluna {pos % size + 1}</p>'
                 '<table class="directions-pad" border="0" cellpadding="0" '
                 'cellspacing="0" width="100%"><tbody>')
        controls = {}
        for direction, mark in (("up", "^"), ("left", "<"), ("right", ">"), ("down", "v")):
            neighbor = game_rules.adjacent_position(pos, direction, size)
            if neighbor is None:
                controls[direction] = '<span class="direction-disabled">-</span>'
            else:
                wildcard_in_move = game_rules.SPECIAL_RUNE in (
                    state.board[pos], state.board[neighbor],
                )
                controls[direction] = campaign_direction_control(
                    token, session, pos, direction, mark,
                    wildcard_in_move,
                )
        body += (
            '<tr><td class="direction-empty" width="33%" align="center">&nbsp;</td>'
            f'<td class="direction-control" width="33%" align="center">{controls["up"]}</td>'
            '<td class="direction-empty" width="33%" align="center">&nbsp;</td></tr>'
            '<tr>'
            f'<td class="direction-control" width="33%" align="center">{controls["left"]}</td>'
            '<td class="direction-empty" width="33%" align="center">&nbsp;</td>'
            f'<td class="direction-control" width="33%" align="center">{controls["right"]}</td></tr>'
            '<tr><td class="direction-empty" width="33%" align="center">&nbsp;</td>'
            f'<td class="direction-control" width="33%" align="center">{controls["down"]}</td>'
            '<td class="direction-empty" width="33%" align="center">&nbsp;</td></tr>'
            '</tbody></table>'
        )
    if state.mana == 100:
        if session.b40_mode:
            body += f'<p><a href="{b40_action_href(token, session, "skill")}">USAR {escape(skill["name"])}</a></p>'
        else:
            body += ('<form method="post" action="/">' + hidden(token, session, "skill")
                     + f'<button type="submit">USAR {escape(skill["name"])}</button></form>')
    body += '<p>A, D, V e M: ataque, defesa, cura e mana. Ao trocar *, escolha a runa que ele representa.</p>'
    return page(body)


def describe_effect(effect):
    labels = {
        "hp": "HP máximo",
        "attack": "dano A",
        "shield": "escudo D",
        "healing": "cura V",
        "mana": "carga M",
        "defense": "redução do próximo dano",
        "coins": "moedas por vitória",
        "special": "dano do Golpe de Mana",
    }
    return ", ".join(f"+{amount} {labels[key]}" for key, amount in effect.items())


def inventory_page(token, session, notice=""):
    equipped_weapon = WEAPONS.get(session.weapon_id)
    equipped_relic = RELICS.get(session.relic_id)
    body = (
        f'<h1>Inventário - {escape(game_data.CLASSES[session.class_index][0])}</h1>'
        f'<p>Moedas: {session.coins}</p>'
    )
    text = notice or session.message
    if text:
        body += f'<p class="notice">{escape(text)}</p>'
    body += '<h2>Arma equipada</h2>'
    body += (
        f'<p>{escape(equipped_weapon["name"]) if equipped_weapon else "Arma inicial"} '
        f'| Poder {equipped_weapon["power"] if equipped_weapon else "base"}</p>'
    )
    body += '<h2>Armas guardadas</h2>'
    for item_id in session.inventory_weapons or []:
        item = WEAPONS[item_id]
        compatible = item["class_index"] == session.class_index
        body += (
            f'<p>{escape(item["name"])} — classe '
            f'{escape(game_data.CLASSES[item["class_index"]][0])}; poder {item["power"]}. '
            f'{escape(item["description"])} '
            f'{escape(describe_effect(item["effect"]))}. '
        )
        if not compatible:
            body += 'Incompatível com sua classe para equipar.</p>'
        elif item_id == session.weapon_id:
            body += 'Equipado.</p>'
        else:
            if session.b40_mode:
                body += (
                    f'<a href="{b40_action_href(token, session, "equip_weapon", item=item_id)}">'
                    'EQUIPAR</a>.</p>'
                )
            else:
                body += (
                    '<form method="post" action="/">'
                    + hidden(token, session, "equip_weapon")
                    + f'<input type="hidden" name="item" value="{item_id}">'
                    + '<button type="submit">EQUIPAR</button></form></p>'
                )
    body += '<h2>Relíquia equipada</h2>'
    body += (
        f'<p>{escape(equipped_relic["name"]) if equipped_relic else "Nenhuma"}'
        f'{(" — " + escape(describe_effect(equipped_relic["effect"]))) if equipped_relic else ""}</p>'
    )
    body += '<h2>Relíquias guardadas</h2>'
    for item_id in session.inventory_relics or []:
        item = RELICS[item_id]
        body += f'<p>{escape(item["name"])} — {escape(describe_effect(item["effect"]))}. '
        if item_id == session.relic_id:
            body += 'Equipado.</p>'
        else:
            if session.b40_mode:
                body += (
                    f'<a href="{b40_action_href(token, session, "equip_relic", item=item_id)}">'
                    'EQUIPAR</a>.</p>'
                )
            else:
                body += (
                    '<form method="post" action="/">'
                    + hidden(token, session, "equip_relic")
                    + f'<input type="hidden" name="item" value="{item_id}">'
                    + '<button type="submit">EQUIPAR</button></form></p>'
                )
    if session.b40_mode:
        body += f'<p><a href="{b40_action_href(token, session, "return")}">VOLTAR</a></p>'
    else:
        body += (
            '<form method="post" action="/">'
            + hidden(token, session, "return")
            + '<button type="submit">VOLTAR</button></form>'
        )
    return page(body)


def merchant_page(token, session, notice=""):
    body = (
        '<h1>Mercador itinerante</h1>'
        f'<p>Moedas disponíveis: {session.coins}</p>'
    )
    text = notice or session.message
    if text:
        body += f'<p class="notice">{escape(text)}</p>'
    body += '<pre>     O\n    /|\\\n    / \\   [ MERCADOR ]</pre>'
    for item_id in session.shop_offers:
        item = WEAPONS[item_id] if item_id in WEAPONS else RELICS[item_id]
        if item_id in WEAPONS:
            details = (
                f'Classe: {game_data.CLASSES[item["class_index"]][0]}; poder: {item["power"]}. '
                f'{item["description"]} {describe_effect(item["effect"])}'
            )
        else:
            details = f'{describe_effect(item["effect"])}'
        owned = item_id in (session.inventory_weapons or []) + (session.inventory_relics or [])
        body += (
            f'<h2>{escape(item["name"])}</h2><p>{escape(details)} | '
            f'Preço: {item["price"]} moedas.</p>'
        )
        if owned:
            body += '<p>Você já possui este item.</p>'
        elif session.coins < item["price"]:
            body += '<p>Saldo insuficiente.</p>'
        else:
            if session.b40_mode:
                body += f'<p><a href="{b40_action_href(token, session, "buy", item=item_id)}">COMPRAR</a></p>'
            else:
                body += (
                    '<form method="post" action="/">'
                    + hidden(token, session, "buy")
                    + f'<input type="hidden" name="item" value="{item_id}">'
                    + '<button type="submit">COMPRAR</button></form>'
                )
    if session.b40_mode:
        body += (
            f'<p><a href="{b40_action_href(token, session, "inventory")}">INVENTÁRIO</a> | '
            f'<a href="{b40_action_href(token, session, "continue")}">CONTINUAR A AVENTURA</a></p>'
        )
    else:
        body += (
            '<form method="post" action="/">'
            + hidden(token, session, "inventory")
            + '<button type="submit">INVENTÁRIO</button></form>'
            '<form method="post" action="/">'
            + hidden(token, session, "continue")
            + '<button type="submit">CONTINUAR A AVENTURA</button></form>'
        )
    return page(body)


def session_page(token, session, notice="", selected=None):
    if session.screen == "inventory":
        return inventory_page(token, session, notice)
    if session.screen == "merchant":
        return merchant_page(token, session, notice)
    if session.screen == "skills":
        return skill_page(token, session, notice)
    return battle_page(token, session, notice, selected)


def apply_action(session, form):
    action = form.get("action", "")
    if action == "select":
        position = int(form.get("position", "-1"))
        if not 0 <= position < len(session.battle.board) or session.battle.hp <= 0 or session.battle.enemy_hp <= 0:
            raise ValueError("Seleção inválida.")
        session.selected = position
        session.message = ""
    elif action == "move":
        selected = (
            int(form["position"])
            if "position" in form else session.selected
        )
        if selected is None:
            raise ValueError("Selecione uma peça primeiro.")
        if (
            not 0 <= selected < len(session.battle.board)
            or session.battle.hp <= 0 or session.battle.enemy_hp <= 0
        ):
            raise ValueError("Seleção inválida.")
        values = current_values(session)
        before = session.battle
        enemy = encounter_stats(session)
        direction = form.get("direction", "")
        neighbor = game_rules.adjacent_position(
            selected, direction, game_rules.board_size(before.board)
        )
        wildcard_choice = form.get("wildcard_choice") or None
        if wildcard_choice is not None and wildcard_choice not in game_rules.SYMBOLS:
            raise ValueError("Escolha uma runa básica para o coringa.")
        if neighbor is None or game_rules.SPECIAL_RUNE not in (
            before.board[selected], before.board[neighbor]
        ):
            wildcard_choice = None
        state, cascades = game_rules.play_battle_move(
            before, selected, direction,
            values, enemy["attack"], RNG,
            wildcard_choice,
            enemy_defense=enemy["defense"], enemy_ability=enemy["ability"],
        )
        session.battle = state
        if cascades:
            session.selected = None
            runes = ", ".join(sorted({rune for groups in cascades for rune, _ in groups}))
            session.message = (
                f"Combinação válida: {len(cascades)} rodada(s), runas {runes}. "
                f"HP do inimigo: {before.enemy_hp} para {state.enemy_hp}; "
                f"HP do jogador: {before.hp} para {state.hp}; "
                f"mana: {before.mana}% para {state.mana}%."
            )
            if state.board_refreshed:
                session.message += " Tabuleiro renovado para manter jogadas disponíveis."
            if state.enemy_hp == 0 and state.hp > 0:
                session.message += " " + reward_victory(session)
        else:
            session.message = "Combinação inválida. Nenhuma peça foi movida. Tente outra peça ou direção."
    elif action == "skill":
        values = current_values(session)
        skill = current_skill(session)
        session.battle, effect = game_rules.use_class_skill(
            session.battle, values, skill, encounter_stats(session)["defense"]
        )
        session.message = f'{skill["name"]} usada: {SKILL_EFFECT_TEXT[effect]}.'
        if session.battle.enemy_hp == 0:
            session.message += " " + reward_victory(session)
    elif action == "inventory":
        if session.screen != "inventory":
            session.return_screen = session.screen
        session.screen = "inventory"
        session.message = ""
    elif action == "return":
        session.screen = session.return_screen
        session.message = ""
    elif action == "skills":
        if session.screen != "skills":
            session.return_screen = session.screen
        session.screen = "skills"
        session.message = ""
    elif action == "equip_skill":
        skill = SKILLS.get(form.get("skill", ""))
        if (
            skill is None or skill["class_index"] != session.class_index
            or skill["level"] > session.level
        ):
            raise ValueError("Habilidade indisponível para esta classe ou nível.")
        session.skill_id = skill["id"]
        session.message = f'{skill["name"]} equipada.'
    elif action == "buy":
        if session.screen != "merchant":
            raise ValueError("O mercador não está disponível agora.")
        item_id = form.get("item", "")
        if item_id not in session.shop_offers:
            raise ValueError("Esta oferta não pertence à visita atual.")
        item = WEAPONS.get(item_id) or RELICS.get(item_id)
        if item_id in (session.inventory_weapons or []) + (session.inventory_relics or []):
            raise ValueError("Você já possui este item.")
        if session.coins < item["price"]:
            raise ValueError("Moedas insuficientes.")
        session.coins -= item["price"]
        if item_id in WEAPONS:
            session.inventory_weapons.append(item_id)
        else:
            session.inventory_relics.append(item_id)
        session.message = f'{item["name"]} foi adicionado ao inventário.'
    elif action == "equip_weapon":
        item_id = form.get("item", "")
        item = WEAPONS.get(item_id)
        if item is None or item_id not in (session.inventory_weapons or []):
            raise ValueError("Arma não encontrada no inventário.")
        if item["class_index"] != session.class_index:
            raise ValueError("Esta arma não é compatível com sua classe.")
        old_hp_max = session.battle.hp_max
        session.weapon_id = item_id
        values = current_values(session)
        hp_delta = values["hp_max"] - old_hp_max
        session.battle = replace(
            session.battle, hp_max=values["hp_max"],
            hp=min(values["hp_max"], max(0, session.battle.hp + hp_delta)),
        )
        session.message = f'{item["name"]} equipada. O dano foi recalculado.'
    elif action == "equip_relic":
        item_id = form.get("item", "")
        item = RELICS.get(item_id)
        if item is None or item_id not in (session.inventory_relics or []):
            raise ValueError("Relíquia não encontrada no inventário.")
        old_hp_max = session.battle.hp_max
        session.relic_id = item_id
        values = current_values(session)
        hp_delta = values["hp_max"] - old_hp_max
        session.battle = replace(
            session.battle, hp_max=values["hp_max"],
            hp=min(values["hp_max"], max(0, session.battle.hp + hp_delta)),
        )
        session.message = f'{item["name"]} equipada: {describe_effect(item["effect"])}.'
    elif action == "allocate":
        if session.battle.hp <= 0 or session.battle.enemy_hp > 0 or session.attribute_points <= 0:
            raise ValueError("Não há ponto de atributo disponível nesta tela.")
        stat = int(form.get("stat", "-1"))
        if not 0 <= stat < 5:
            raise ValueError("Atributo inválido.")
        distribution = list(session.distribution)
        distribution[stat] += 1
        session.distribution = tuple(distribution)
        session.attribute_points -= 1
        values = current_values(session)
        hp_gain = values["hp_max"] - session.battle.hp_max
        session.battle = replace(
            session.battle, hp_max=values["hp_max"], hp=session.battle.hp + hp_gain
        )
        session.message = "Um ponto foi distribuído."
    elif action == "next":
        if session.battle.hp <= 0 or session.battle.enemy_hp > 0:
            raise ValueError("Vença a batalha antes de continuar.")
        if not session.last_was_merchant and RNG.random() < 0.3:
            offers = RNG.sample(list(WEAPONS), 2) + [RNG.choice(list(RELICS))]
            session.shop_offers = tuple(RNG.sample(offers, len(offers)))
            session.screen = "merchant"
            session.last_was_merchant = True
            session.message = "Um comerciante apareceu entre as batalhas."
        else:
            session.last_was_merchant = False
            start_next_battle(session)
    elif action == "continue":
        if session.screen != "merchant" or not session.shop_offers:
            raise ValueError("Não há visita de mercador ativa.")
        start_next_battle(session)
    else:
        raise ValueError("Ação desconhecida.")
    session.revision += 1
    session.touched = time.monotonic()


def start_next_battle(session):
    region = game_data.REGIONS[(session.victories // 5) % len(game_data.REGIONS)]
    candidates = [
        index for index, enemy in enumerate(game_data.DYNAMIC_ENCOUNTERS[:len(game_data.CREATURES)])
        if enemy["region"] == region and enemy["level"] <= session.level + 2
    ]
    if not candidates:
        candidates = [
            index for index, enemy in enumerate(game_data.DYNAMIC_ENCOUNTERS[:len(game_data.CREATURES)])
            if enemy["region"] == region
        ]
    if len(candidates) > 1 and session.enemy_index in candidates:
        candidates.remove(session.enemy_index)
    boss_candidates = [
        index for index, enemy in enumerate(game_data.DYNAMIC_ENCOUNTERS)
        if enemy["is_boss"] and enemy["level"] <= session.level + 3
    ]
    if session.victories >= 5 and boss_candidates and RNG.random() < 0.08:
        session.enemy_index = RNG.choice(boss_candidates)
    else:
        session.enemy_index = RNG.choice(candidates)
    enemy = encounter_stats(session)
    size = board_size_for_victories(session.victories)
    session.battle = replace(
        session.battle, board=game_rules.make_playable_board(RNG, size=size, with_wildcard=True), enemy_hp=enemy["hp"],
        enemy_max=enemy["hp"], shield=0, turn=0, statuses=(), board_refreshed=False
    )
    session.selected = None
    if session.battle.hp > 0:
        session.message = f'Novo encontro: {enemy["name"]}.'
    session.screen = "battle"
    session.shop_offers = ()


def _expire_sessions(now):
    for expired_token in list(SESSIONS):
        if now - SESSIONS[expired_token].touched > SESSION_SECONDS:
            del SESSIONS[expired_token]


def b40_action_response(path):
    request_path = urlsplit(path)
    try:
        if not request_path.query or len(request_path.query) > 512:
            raise ValueError
        pairs = parse_qsl(
            request_path.query, keep_blank_values=True, max_num_fields=7,
            strict_parsing=True, encoding="utf-8", errors="strict",
        )
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError
        action = fields.get("action", "")
        no_extra_actions = {"enable", "disable"}
        action_fields = {
            "inventory": set(),
            "skills": set(),
            "return": set(),
            "skill": set(),
            "equip_skill": {"skill"},
            "buy": {"item"},
            "equip_weapon": {"item"},
            "equip_relic": {"item"},
            "allocate": {"stat"},
            "next": set(),
            "continue": set(),
        }
        if action in no_extra_actions:
            allowed_extra = set()
        elif action in action_fields:
            allowed_extra = action_fields[action]
        else:
            raise ValueError
        required = {"token", "revision", "action"} | allowed_extra
        if set(fields) != required:
            raise ValueError
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", fields["token"]):
            raise ValueError
        if not re.fullmatch(r"[0-9]{1,20}", fields["revision"]):
            raise ValueError
        if "stat" in fields and not re.fullmatch(r"[0-4]", fields["stat"]):
            raise ValueError
        if "skill" in fields and not re.fullmatch(r"skill:[0-9]{1,3}:[0-9]{1,3}", fields["skill"]):
            raise ValueError
        if "item" in fields and not re.fullmatch(
            r"(?:weapon:[0-9]{1,3}:[0-9]{1,3}|relic:[0-9]{1,3})",
            fields["item"],
        ):
            raise ValueError
    except (ValueError, KeyError):
        return (
            400, page("<h1>Link de compatibilidade inválido.</h1>"),
            "text/html; charset=utf-8",
        )

    token = fields["token"]
    now = time.monotonic()
    with STATE_LOCK:
        _expire_sessions(now)
        session = SESSIONS.get(token)
        if session is None:
            return 410, start_page("A sessão expirou ou não existe."), "text/html; charset=utf-8"
        if int(fields["revision"]) != session.revision:
            return (
                409,
                session_page(
                    token, session,
                    "A partida já mudou. O link antigo não foi repetido.",
                ),
                "text/html; charset=utf-8",
            )
        session.touched = now
        if action == "enable":
            session.b40_mode = True
            session.message = "Modo B40 ativado. A partida atual foi preservada."
            session.revision += 1
            return 200, session_page(token, session), "text/html; charset=utf-8"
        if action == "disable":
            session.b40_mode = False
            session.message = "Modo B40 desativado."
            session.revision += 1
            return 200, session_page(token, session), "text/html; charset=utf-8"
        try:
            apply_action(session, {
                "action": action,
                "token": token,
                "revision": fields["revision"],
                **{key: fields[key] for key in allowed_extra},
            })
        except ValueError as error:
            return 400, session_page(token, session, str(error)), "text/html; charset=utf-8"
        return 200, session_page(token, session), "text/html; charset=utf-8"


def campaign_action_response(path):
    request_path = urlsplit(path)
    is_selection = request_path.path == "/board"
    if not is_selection and request_path.path != "/move":
        return 404, page("<h1>Página não encontrada.</h1>"), "text/html; charset=utf-8"
    try:
        if not request_path.query or len(request_path.query) > 512:
            raise ValueError
        pairs = parse_qsl(
            request_path.query, keep_blank_values=True, max_num_fields=6,
            strict_parsing=True, encoding="utf-8", errors="strict",
        )
        fields = dict(pairs)
        expected = {"token", "revision", "position"}
        if not is_selection:
            expected.add("direction")
        allowed = expected | ({"wildcard_choice"} if not is_selection else set())
        if (
            len(fields) != len(pairs)
            or set(fields) not in (expected, allowed)
            or not re.fullmatch(r"[A-Za-z0-9_-]{43}", fields.get("token", ""))
            or not re.fullmatch(r"[0-9]{1,20}", fields.get("revision", ""))
            or not re.fullmatch(r"[0-9]{1,2}", fields.get("position", ""))
        ):
            raise ValueError
        if not is_selection and (
            not re.fullmatch(r"(?:up|down|left|right)", fields["direction"])
            or (
                "wildcard_choice" in fields
                and fields["wildcard_choice"] not in game_rules.SYMBOLS
            )
        ):
            raise ValueError
    except (ValueError, KeyError):
        return (
            400, page("<h1>Link de ação inválido.</h1>"),
            "text/html; charset=utf-8",
        )

    token = fields["token"]
    position = int(fields["position"])
    now = time.monotonic()
    with STATE_LOCK:
        _expire_sessions(now)
        session = SESSIONS.get(token)
        if session is None:
            return (
                410, start_page("A sessão expirou ou não existe."),
                "text/html; charset=utf-8",
            )
        if int(fields["revision"]) != session.revision:
            return (
                409,
                session_page(
                    token, session,
                    "A partida já mudou. A ação antiga não foi repetida.",
                ),
                "text/html; charset=utf-8",
            )
        if (
            session.screen != "battle"
            or not 0 <= position < len(session.battle.board)
            or session.battle.hp <= 0 or session.battle.enemy_hp <= 0
        ):
            selected = session.selected
            if selected is not None and not 0 <= selected < len(session.battle.board):
                selected = None
            return (
                400,
                session_page(token, session, "Seleção inválida.", selected=selected),
                "text/html; charset=utf-8",
            )
        session.touched = now
        if is_selection:
            session.selected = position
            return (
                200, session_page(token, session, selected=position),
                "text/html; charset=utf-8",
            )

        if session.selected != position:
            return (
                409,
                session_page(
                    token, session,
                    "A peça selecionada mudou. Escolha novamente.",
                ),
                "text/html; charset=utf-8",
            )
        direction = fields["direction"]
        neighbor = game_rules.adjacent_position(
            position, direction, game_rules.board_size(session.battle.board),
        )
        if neighbor is None:
            return (
                400,
                session_page(
                    token, session, "Direção fora do tabuleiro.", selected=position,
                ),
                "text/html; charset=utf-8",
            )
        uses_wildcard = game_rules.SPECIAL_RUNE in (
            session.battle.board[position], session.battle.board[neighbor],
        )
        if uses_wildcard and "wildcard_choice" not in fields:
            return (
                400,
                session_page(
                    token, session, "Escolha a runa que o * representa.",
                    selected=position,
                ),
                "text/html; charset=utf-8",
            )
        if not uses_wildcard and "wildcard_choice" in fields:
            return (
                400,
                session_page(
                    token, session, "Esta troca não usa a runa coringa.",
                    selected=position,
                ),
                "text/html; charset=utf-8",
            )
        try:
            apply_action(session, {
                "action": "move",
                "position": str(position),
                "direction": direction,
                "wildcard_choice": fields.get("wildcard_choice", ""),
            })
        except ValueError as error:
            return (
                400,
                session_page(token, session, str(error), selected=position),
                "text/html; charset=utf-8",
            )
        selected = position if session.message.startswith("Combinação inválida") else None
        return (
            200, session_page(token, session, selected=selected),
            "text/html; charset=utf-8",
        )


def start_response(query):
    try:
        if not query or len(query) > 512:
            raise ValueError("Pedido de início inválido.")
        pairs = parse_qsl(
            query, keep_blank_values=True, max_num_fields=6,
            strict_parsing=True, encoding="utf-8", errors="strict",
        )
        if len(pairs) != 6 or len({key for key, _ in pairs}) != 6:
            raise ValueError("Pedido de início incompleto.")
        form = dict(pairs)
        if set(form) != {"class", *STATS}:
            raise ValueError("Pedido de início incompleto.")
        if not re.fullmatch(r"[0-9]{1,2}", form["class"]):
            raise ValueError("Classe inválida.")
        class_index = int(form["class"])
        if not 0 <= class_index < len(game_data.CLASSES):
            raise ValueError("Classe inválida.")
        if any(not re.fullmatch(r"[0-9]{1,3}", form[stat]) for stat in STATS):
            raise ValueError("Distribuição inválida.")
        distribution = tuple(int(form[stat]) for stat in STATS)
        if any(value < 0 for value in distribution):
            raise ValueError("Distribuição inválida.")
        points = gerar.class_points(game_data.CLASSES[class_index][0])
        if sum(distribution) != points:
            if sum(distribution) < points:
                raise ValueError(
                    f"Faltam {points - sum(distribution)} pontos. Distribua todos os pontos."
                )
            raise ValueError(
                f"A distribuição excede os pontos disponíveis em {sum(distribution) - points}."
            )
        if len(SESSIONS) >= MAX_SESSIONS:
            raise ValueError("Limite de sessões atingido; tente mais tarde.")
        session = new_session(class_index, distribution)
        token = secrets.token_urlsafe(32)
        SESSIONS[token] = session
        return 200, session_page(token, session), "text/html; charset=utf-8"
    except ValueError as error:
        message = str(error)
        try:
            class_index = int(dict(parse_qsl(query, keep_blank_values=True)).get("class", "-1"))
            if 0 <= class_index < len(game_data.CLASSES):
                values = []
                form = dict(parse_qsl(query, keep_blank_values=True))
                invalid = False
                for stat in STATS:
                    raw = form.get(stat, "")
                    if re.fullmatch(r"[0-9]{1,3}", raw):
                        values.append(int(raw))
                    else:
                        values.append(0)
                        invalid = True
                distribution = tuple(values)
                if invalid:
                    message = "A distribuição contém valores inválidos. Corrija os atributos."
                return 400, class_page(class_index, distribution, message), "text/html; charset=utf-8"
        except (ValueError, TypeError):
            pass
        return 400, start_page(message), "text/html; charset=utf-8"


def tutorial_response(query):
    try:
        pairs = parse_qsl(query, keep_blank_values=True, max_num_fields=9, strict_parsing=True)
        form = dict(pairs)
        required = {"class", "stage", "position", *STATS}
        if set(form) != required and set(form) != required | {"direction"}:
            raise ValueError("Pedido do tutorial inválido.")
        class_index = int(form["class"])
        stage = int(form["stage"])
        position = int(form["position"])
        if not 0 <= class_index < len(game_data.CLASSES):
            raise ValueError("Classe inválida.")
        if stage not in range(1, 7):
            raise ValueError("Etapa inválida.")
        if any(not re.fullmatch(r"[0-9]{1,3}", form[stat]) for stat in STATS):
            raise ValueError("Distribuição inválida.")
        distribution = tuple(int(form[stat]) for stat in STATS)
        if sum(distribution) != gerar.class_points(game_data.CLASSES[class_index][0]):
            raise ValueError("Distribuição do tutorial incompleta.")
        board = game_rules.make_board(
            game_rules.STAGE_RUNES[stage - 1], class_index * 100 + stage
        )[0]
        size = 4
        notice = ""
        if "direction" in form:
            direction = form["direction"]
            if not 0 <= position < size * size:
                raise ValueError("Peça inválida.")
            swapped, groups = game_rules.attempt_move(board, position, direction)
            if not groups:
                notice = "Combinação inválida. Nenhuma peça foi movida."
            elif stage == 6:
                return 200, tutorial_page(
                    class_index, distribution, stage, position, board,
                    "Combinação válida. Vitória alcançada.",
                ), "text/html; charset=utf-8"
            else:
                stage += 1
                board = game_rules.make_board(
                    game_rules.STAGE_RUNES[stage - 1], class_index * 100 + stage
                )[0]
                notice = "Combinação válida."
        name, _, weapon, base, _, _ = game_data.CLASSES[class_index]
        values = game_rules.calculate_stats(base, distribution)
        return 200, tutorial_page(
            class_index, distribution, stage, position if "position" in form else None,
            board, notice,
        ), "text/html; charset=utf-8"
    except (ValueError, KeyError):
        return 400, page("<h1>Etapa do tutorial inválida.</h1>"), "text/html; charset=utf-8"


def tutorial_page(class_index, distribution, stage, selected, board, notice=""):
    name, _, _, base, _, _ = game_data.CLASSES[class_index]
    rune = game_rules.STAGE_RUNES[stage - 1]
    values = game_rules.calculate_stats(base, distribution)
    message = f'<p class="notice">{escape(notice)}</p>' if notice else ""
    body = (
        f'<h1>Tutorial - {escape(name)}</h1>'
        f'<p>Etapa {stage}/6 - Runa {rune}</p>'
        f'<p>HP: {values["hp_max"]} | Escudo: {values["shield_power"]} | '
        f'Mana: {values["mana"] if "mana" in values else 0}%</p>{message}'
        '<p>Selecione uma peça:</p><table class="tabuleiro"><tbody>'
    )
    for row in range(4):
        body += "<tr>"
        for col in range(4):
            pos = row * 4 + col
            highlight = ' class="selected"' if pos == selected else ""
            query = urlencode({
                "class": class_index,
                **dict(zip(STATS, distribution)),
                "stage": stage,
                "position": pos,
            })
            body += (
                f'<td><a{highlight} href="/tutorial?{escape(query, quote=True)}">'
                f'{board[pos]}</a></td>'
            )
        body += "</tr>"
    body += "</tbody></table>"
    if selected is not None and 0 <= selected < 16:
        body += f'<p>Runa {board[selected]} - linha {selected // 4 + 1}, '
        body += f"coluna {selected % 4 + 1}</p>"
        body += '<div class="directions-pad">'
        body += '<div class="direction-row vertical-row"><span class="direction-empty"></span>'
        up = game_rules.adjacent_position(selected, "up")
        if up is None:
            body += '<span class="direction-disabled">-</span>'
        else:
            body += tutorial_direction_link(class_index, distribution, stage, selected, "up", "^")
        body += '<span class="direction-empty"></span></div>'
        body += '<div class="direction-row horizontal-row">'
        left = game_rules.adjacent_position(selected, "left")
        right = game_rules.adjacent_position(selected, "right")
        if left is None:
            body += '<span class="direction-disabled">-</span>'
        else:
            body += tutorial_direction_link(class_index, distribution, stage, selected, "left", "&lt;")
        body += '<span class="direction-empty"></span>'
        if right is None:
            body += '<span class="direction-disabled">-</span>'
        else:
            body += tutorial_direction_link(class_index, distribution, stage, selected, "right", "&gt;")
        body += "</div>"
        body += '<div class="direction-row vertical-row"><span class="direction-empty"></span>'
        down = game_rules.adjacent_position(selected, "down")
        if down is None:
            body += '<span class="direction-disabled">-</span>'
        else:
            body += tutorial_direction_link(class_index, distribution, stage, selected, "down", "v")
        body += '<span class="direction-empty"></span></div></div>'
    body += '<p><a href="/new-game">Nova partida</a></p>'
    return page(body)


def tutorial_direction_link(class_index, distribution, stage, position, direction, mark):
    query = urlencode({
        "class": class_index,
        **dict(zip(STATS, distribution)),
        "stage": stage,
        "position": position,
        "direction": direction,
    })
    return f'<a href="/tutorial?{escape(query, quote=True)}">{mark}</a>'


def get_response(path):
    request_path = urlsplit(path)
    if request_path.path == "/b40":
        return b40_action_response(path)
    if request_path.path == "/b40-status":
        return (
            200,
            page(
                '<h1>Diagnóstico de compatibilidade B40</h1>'
                '<p>Modo manual disponível nas telas da campanha.</p>'
                '<p>Ative o link "VERSÃO B40 / NAVEGADOR ANTIGO" dentro da batalha '
                'para trocar somente a navegação desta partida.</p>'
                '<p>O modo não recria a sessão, não altera classe, atributos, XP, '
                'HP, inventário ou equipamentos.</p>'
                '<p><a href="/b40-status">Atualizar diagnóstico</a> | '
                '<a href="/">Voltar ao menu</a></p>'
            ),
            "text/html; charset=utf-8",
        )
    if request_path.path in ("/board", "/move"):
        return campaign_action_response(path)
    if request_path.path == "/start":
        return start_response(request_path.query)
    if request_path.path == "/tutorial":
        return tutorial_response(request_path.query)
    if request_path.path == "/adjust-initial":
        return adjust_initial_response(request_path.query)
    if request_path.path == "/choose":
        try:
            fields = parse_qsl(
                request_path.query, keep_blank_values=True, max_num_fields=2,
                strict_parsing=True, errors="strict",
            )
            if (
                len(fields) != 1 or fields[0][0] != "class"
                or not re.fullmatch(r"[0-9]{1,3}", fields[0][1])
            ):
                raise ValueError
            class_index = int(fields[0][1])
            if not 0 <= class_index < len(game_data.CLASSES):
                raise ValueError
        except ValueError:
            return (
                400, start_page("Classe inválida; escolha uma classe da lista."),
                "text/html; charset=utf-8",
            )
        return 200, class_page(class_index), "text/html; charset=utf-8"
    path = request_path.path
    if path == "/health":
        return 200, "ok", "text/plain; charset=utf-8"
    if path == "/":
        return 200, menu_page(), "text/html; charset=utf-8"
    if path == "/new-game":
        return 200, start_page(), "text/html; charset=utf-8"
    if path == "/settings":
        return 200, settings_page(), "text/html; charset=utf-8"
    if path == "/music":
        return 200, music_page(), "text/html; charset=utf-8"
    if path in MEDIA_TYPES:
        asset_path, content_type = MEDIA_TYPES[path]
        return 200, (ROOT / asset_path).read_bytes(), content_type
    return 404, page("<h1>Página não encontrada.</h1>"), "text/html; charset=utf-8"


def adjust_initial_response(query):
    class_index = None
    distribution = None
    try:
        if not query or len(query) > 512:
            raise ValueError
        pairs = parse_qsl(
            query, keep_blank_values=True, max_num_fields=8,
            strict_parsing=True, errors="strict",
        )
        if len(pairs) != 8 or len({key for key, _ in pairs}) != 8:
            raise ValueError
        form = dict(pairs)
        if set(form) != {"class", *STATS, "stat", "delta"}:
            raise ValueError
        if not re.fullmatch(r"[0-9]{1,2}", form["class"]):
            raise ValueError
        class_index = int(form["class"])
        if not 0 <= class_index < len(game_data.CLASSES):
            raise ValueError
        if any(not re.fullmatch(r"[0-9]{1,3}", form[stat]) for stat in STATS):
            raise ValueError
        distribution = tuple(int(form[stat]) for stat in STATS)
        points = gerar.class_points(game_data.CLASSES[class_index][0])
        if form["stat"] not in STATS or form["delta"] not in ("-1", "1"):
            raise ValueError
        updated = list(distribution)
        updated[STATS.index(form["stat"])] += int(form["delta"])
        if (
            updated[STATS.index(form["stat"])] < 0
            or (form["delta"] == "1" and sum(updated) > points)
        ):
            raise ValueError
        return 200, class_page(class_index, tuple(updated)), "text/html; charset=utf-8"
    except ValueError:
        if class_index is not None and distribution is not None:
            return (
                400,
                class_page(
                    class_index, distribution,
                    "Não foi possível atualizar este atributo. Tente novamente; seus pontos foram preservados.",
                ),
                "text/html; charset=utf-8",
            )
        return (
            400,
            start_page("Não foi possível atualizar os atributos. Escolha novamente uma classe."),
            "text/html; charset=utf-8",
        )


def _parse_urlencoded(raw):
    raw = raw.strip(b"\r\n").rstrip(b"&")
    if not raw or not re.fullmatch(rb"[A-Za-z0-9._~%+&=:-]+", raw):
        raise ValueError("Formato de envio não reconhecido.")
    if re.search(rb"%(?![0-9A-Fa-f]{2})", raw):
        raise ValueError("Formato de envio não reconhecido.")
    try:
        pairs = parse_qsl(
            raw.decode("ascii"), keep_blank_values=True, max_num_fields=16,
            strict_parsing=True, encoding="utf-8", errors="strict",
        )
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError("Formulário incompleto ou com formato inválido.") from error
    form = {}
    for key, value in pairs:
        if key in form:
            raise ValueError("Campos duplicados.")
        form[key] = value
    return form


def _parse_text_form(raw):
    if b"\n" not in raw and b"\r" not in raw and b"&" in raw:
        return _parse_urlencoded(raw)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    if "\x00" in text:
        raise ValueError("Formato de envio não reconhecido.")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    while lines and not lines[-1]:
        lines.pop()
    if not lines:
        raise ValueError("Formulário vazio.")
    form = {}
    for line in lines:
        if "=" not in line:
            raise ValueError("Formulário incompleto ou com formato inválido.")
        key, value = line.split("=", 1)
        if not key or key in form:
            raise ValueError("Campos duplicados ou incompletos.")
        form[key] = value
        if len(form) > 16:
            raise ValueError("Formulário excede o limite de campos.")
    return form


def parse_form(raw, media_type="application/x-www-form-urlencoded"):
    trimmed = raw.strip(b"\r\n")
    if media_type == "text/plain":
        return _parse_text_form(trimmed)
    if media_type == "application/x-www-form-urlencoded":
        return _parse_urlencoded(raw)
    if media_type == "":
        if b"\n" in trimmed or b"\r" in trimmed:
            return _parse_text_form(trimmed)
        return _parse_urlencoded(raw)
    raise ValueError("Formato de envio não reconhecido.")


def validate_legacy_form(form):
    fields = LEGACY_FIELDS.get(form.get("action"))
    if fields is None:
        raise ValueError("Formulário incompleto ou ação não permitida.")
    required, optional = fields
    supplied = set(form) - {"action"}
    if not required <= supplied or supplied - required - optional:
        raise ValueError("Formulário incompleto ou com campos não permitidos.")
    for key in supplied:
        if not re.fullmatch(LEGACY_VALUE_PATTERNS[key], form[key], flags=re.ASCII):
            raise ValueError("Formulário contém valores inválidos.")


def _classify_body(media_type, raw):
    if media_type == "multipart/form-data":
        return "multipart"
    if media_type == "application/x-www-form-urlencoded":
        return "URL-encoded"
    if media_type == "text/plain":
        return "texto por linhas"
    if not media_type:
        if b"\n" in raw or b"\r" in raw:
            return "texto por linhas"
        if b"=" in raw:
            return "URL-encoded"
    return "desconhecido"


def _log_post_rejection(path, content_type, content_length, user_agent, body_type, error):
    route = urlsplit(path).path or "/"
    if not re.fullmatch(r"/[A-Za-z0-9/_-]{0,100}", route):
        route = "(rota inválida)"
    media_type = content_type.split(";", 1)[0].strip().lower()
    if not re.fullmatch(r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+", media_type):
        media_type = "(ausente ou inválido)"
    agent = re.sub(r"[^ -~]", "?", user_agent)[:160]
    safe_length = content_length[:20] if re.fullmatch(r"[0-9]{1,20}", content_length) else "(inválido)"
    LOGGER.warning(
        "POST rejeitado: rota=%s Content-Type=%s Content-Length=%s User-Agent=%s corpo=%s motivo=%s",
        route, media_type, safe_length, agent, body_type, error,
    )


def _log_get_rejection(path, user_agent):
    route = urlsplit(path).path
    agent = re.sub(r"[^ -~]", "?", user_agent)[:160]
    query_length = len(urlsplit(path).query.encode("utf-8"))
    LOGGER.warning(
        "GET rejeitado: rota=%s query-size=%d User-Agent=%s motivo=validação de atributo",
        route, query_length, agent,
    )


def _log_b40_request(path, user_agent, status, content_type="", content_length=""):
    route = urlsplit(path).path
    if route not in ("/b40", "/b40-status", "/board", "/move"):
        return
    try:
        pairs = parse_qsl(
            urlsplit(path).query, keep_blank_values=True, max_num_fields=8,
            strict_parsing=True,
        )
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError
    except ValueError:
        fields = {}
    action = fields.get("action", "") if route == "/b40" else {
        "/b40-status": "diagnostic",
        "/board": "select",
        "/move": "move",
    }.get(route, "")
    if not re.fullmatch(r"(?:diagnostic|enable|disable|inventory|skills|return|skill|equip_skill|buy|equip_weapon|equip_relic|allocate|next|continue)", action):
        if route not in ("/board", "/move") or action not in ("select", "move"):
            action = "(ausente ou inválido)"
    agent = re.sub(r"[^ -~]", "?", user_agent)[:160]
    media_type = content_type.split(";", 1)[0].strip().lower()
    if not re.fullmatch(r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+", media_type):
        media_type = "(ausente ou inválido)"
    safe_length = (
        content_length[:20]
        if re.fullmatch(r"[0-9]{1,20}", content_length) else "(ausente ou inválido)"
    )
    reason = "ok" if status < 400 else {
        400: "parâmetros inválidos",
        404: "rota inexistente",
        409: "revisão ou seleção desatualizada",
        410: "sessão expirada",
    }.get(status, "requisição rejeitada")
    LOGGER.info(
        "GET diagnóstico B40: rota=%s método=GET Content-Type=%s Content-Length=%s "
        "ação=%s status=%d motivo=%s User-Agent=%s",
        route, media_type, safe_length, action, status, reason, agent,
    )


def post_response(path, content_type, content_length, raw, user_agent=""):
    body_type = "desconhecido"
    try:
        media_type = content_type.split(";", 1)[0].strip().lower()
        body_type = _classify_body(media_type, raw)
        length = int(content_length)
        if not 0 < length <= MAX_BODY or length != len(raw):
            raise ValueError("Tamanho de pedido inválido.")
        if media_type not in ("application/x-www-form-urlencoded", "", "text/plain"):
            raise ValueError("Formato de envio não reconhecido.")
        if path != "/":
            return 404, page("<h1>Página não encontrada.</h1>"), "text/html; charset=utf-8"
        form = parse_form(raw, media_type)
        with STATE_LOCK:
            response = _process_post(form, media_type != "application/x-www-form-urlencoded")
        if response[0] == 400:
            _log_post_rejection(
                path, content_type, content_length, user_agent, body_type,
                "validação do formulário rejeitada",
            )
            if form.get("action") == "start" and (
                "<h1>Classe selecionada:" in response[1]
            ):
                response = (200, response[1], response[2])
            if "<h1>Nova jornada</h1>" in response[1]:
                response = (
                    response[0],
                    start_page(
                        "A classe enviada não pôde ser validada. Selecione novamente.",
                        _selected_class_from_raw(raw),
                    ),
                    response[2],
                )
        return response
    except ValueError as error:
        _log_post_rejection(path, content_type, content_length, user_agent, body_type, str(error))
        message = "Seu navegador enviou o formulário em um formato diferente. Tente CONTINUAR novamente."
        return 400, start_page(message, _selected_class_from_raw(raw)), "text/html; charset=utf-8"


def _process_post(form, legacy=False):
    token = ""
    session = None
    try:
        if legacy:
            validate_legacy_form(form)
        now = time.monotonic()
        for expired_token in list(SESSIONS):
            if now - SESSIONS[expired_token].touched > SESSION_SECONDS:
                del SESSIONS[expired_token]
        if form.get("action") == "choose":
            return 200, class_page(int(form.get("class", "-1"))), "text/html; charset=utf-8"
        if form.get("action") == "adjust_initial":
            class_index = int(form.get("class", "-1"))
            if not 0 <= class_index < len(game_data.CLASSES):
                raise ValueError("Classe inválida.")
            class_name = game_data.CLASSES[class_index][0]
            stats = ("FOR", "AGI", "VIG", "INT", "ESP")
            distribution = [
                int(form.get(stat, "-1")) for stat in stats
            ]
            if any(value < 0 for value in distribution):
                raise ValueError("A distribuição não pode conter valores negativos.")
            change = form.get("change", "").split(":")
            if len(change) != 2 or change[0] not in stats:
                raise ValueError("Atributo inválido.")
            stat_index = stats.index(change[0])
            delta = int(change[1])
            if delta not in (-1, 1):
                raise ValueError("Ajuste inválido.")
            distribution[stat_index] += delta
            if (
                distribution[stat_index] < 0
                or (delta == 1 and sum(distribution) > gerar.class_points(class_name))
            ):
                raise ValueError("A distribuição ultrapassa os pontos disponíveis.")
            return (
                200, class_page(class_index, tuple(distribution)),
                "text/html; charset=utf-8",
            )
        if form.get("action") == "start":
            class_index = int(form.get("class", "-1"))
            if not 0 <= class_index < len(game_data.CLASSES):
                raise ValueError("Classe inválida.")
            distribution = tuple(
                int(form.get(stat, "-1")) for stat in STATS
            )
            if any(value < 0 for value in distribution):
                raise ValueError("Distribuição inválida.")
            points = gerar.class_points(game_data.CLASSES[class_index][0])
            if sum(distribution) != points:
                if sum(distribution) < points:
                    raise ValueError(
                        f"Faltam {points - sum(distribution)} pontos. Distribua todos os pontos."
                    )
                raise ValueError(
                    f"A distribuição excede os pontos disponíveis em {sum(distribution) - points}."
                )
            session = new_session(class_index, distribution)
            token = secrets.token_urlsafe(32)
            SESSIONS[token] = session
        else:
            token = form.get("token", "")
            session = SESSIONS.get(token)
            if session is None:
                return 410, start_page("A sessão expirou ou não existe."), "text/html; charset=utf-8"
            if int(form.get("revision", "-1")) != session.revision:
                return 409, session_page(
                    token, session, "A partida já mudou. A ação antiga não foi repetida."
                ), "text/html; charset=utf-8"
            apply_action(session, form)
        return 200, session_page(token, session), "text/html; charset=utf-8"
    except (ValueError, UnicodeDecodeError) as error:
        message = str(error)
        if message.startswith("invalid literal for int()"):
            message = "Formulário incompleto ou com valores inválidos."
        if session is not None:
            return 400, session_page(token, session, message), "text/html; charset=utf-8"
        if form.get("action") in ("start", "adjust_initial"):
            try:
                class_index = int(form.get("class", "-1"))
            except ValueError:
                class_index = -1
            if 0 <= class_index < len(game_data.CLASSES):
                distribution, invalid = display_initial_distribution(form)
                if form.get("action") == "adjust_initial":
                    message = (
                        "Não foi possível atualizar este atributo. "
                        "Tente novamente; seus pontos foram preservados."
                    )
                elif invalid:
                    message = "Um valor de atributo era inválido. Os valores válidos foram preservados."
                else:
                    points = gerar.class_points(game_data.CLASSES[class_index][0])
                    total = sum(distribution)
                    if total > points:
                        message = f"A distribuição excede os pontos disponíveis em {total - points}."
                    else:
                        message = f"Faltam {points - total} pontos. Distribua todos os pontos."
                return 400, class_page(class_index, distribution, message), "text/html; charset=utf-8"
        return 400, start_page(message), "text/html; charset=utf-8"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format_string, *args):
        message = format_string % args
        message = re.sub(
            r'("(?:GET|POST|HEAD|PUT|DELETE|OPTIONS|PATCH)\s+[^?\s"]+)\?[^\s"]+',
            r"\1?[query redacted]",
            message,
        )
        LOGGER.info("%s", message)

    def respond(self, status, content, content_type="text/html; charset=utf-8"):
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", response_csp())
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        status, content, content_type = get_response(self.path)
        _log_b40_request(
            self.path, self.headers.get("User-Agent", ""), status,
            self.headers.get("Content-Type", ""),
            self.headers.get("Content-Length", ""),
        )
        if status == 400 and urlsplit(self.path).path == "/adjust-initial":
            _log_get_rejection(self.path, self.headers.get("User-Agent", ""))
        self.respond(status, content, content_type)

    def do_POST(self):
        token = ""
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if 0 < length <= MAX_BODY else b""
        except ValueError:
            length = 0
            raw = b""
        status, content, content_type = post_response(
            self.path, self.headers.get("Content-Type", ""),
            str(length), raw, self.headers.get("User-Agent", ""),
        )
        self.respond(status, content, content_type)


def response_csp():
    return (
        "default-src 'self'; script-src 'none'; style-src 'unsafe-inline'; "
        "img-src 'self' data:; media-src 'self'; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'"
    )


def application(environ, start_response):
    method = environ.get("REQUEST_METHOD", "GET").upper()
    path = environ.get("PATH_INFO", "/")
    if environ.get("QUERY_STRING"):
        path += "?" + environ["QUERY_STRING"]
    if method == "GET":
        status, content, content_type = get_response(path)
        _log_b40_request(
            path, environ.get("HTTP_USER_AGENT", ""), status,
            environ.get("CONTENT_TYPE", ""), environ.get("CONTENT_LENGTH", ""),
        )
        if status == 400 and urlsplit(path).path == "/adjust-initial":
            _log_get_rejection(path, environ.get("HTTP_USER_AGENT", ""))
    elif method == "POST":
        content_length = environ.get("CONTENT_LENGTH", "")
        try:
            length = int(content_length)
            raw = environ["wsgi.input"].read(length) if 0 < length <= MAX_BODY else b""
        except (ValueError, KeyError):
            content_length = "0"
            raw = b""
        status, content, content_type = post_response(
            path, environ.get("CONTENT_TYPE", ""), content_length, raw,
            environ.get("HTTP_USER_AGENT", ""),
        )
    else:
        status, content, content_type = (
            405, page("<h1>Método não permitido.</h1>"), "text/html; charset=utf-8"
        )
    data = content if isinstance(content, bytes) else content.encode("utf-8")
    start_response(
        f"{status} {HTTPStatus(status).phrase}",
        [
            ("Content-Type", content_type),
            ("Content-Length", str(len(data))),
            ("Cache-Control", "no-store, no-cache, max-age=0"),
            ("Pragma", "no-cache"),
            ("Referrer-Policy", "no-referrer"),
            ("X-Content-Type-Options", "nosniff"),
            ("Content-Security-Policy", response_csp()),
        ],
    )
    return [data]


def main():
    from waitress import serve

    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    print(f"RPG das Runas ouvindo em {host}:{port}")
    serve(application, host=host, port=port, threads=8)


if __name__ == "__main__":
    main()
