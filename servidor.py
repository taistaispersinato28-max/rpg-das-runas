#!/usr/bin/env python3
"""Protótipo local de combate com sessão temporária, sem JavaScript."""
from dataclasses import dataclass, replace
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import random
import secrets
import threading
import time
from urllib.parse import parse_qs

import game_data
import game_rules
import gerar

SESSION_SECONDS = 1800
MAX_SESSIONS = 100
MAX_BODY = 4096
SESSIONS = {}
STATE_LOCK = threading.RLock()
RNG = random.SystemRandom()


@dataclass
class Session:
    class_index: int
    distribution: tuple[int, ...]
    battle: game_rules.BattleState
    selected: int | None
    revision: int
    touched: float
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
    screen: str = "battle"
    return_screen: str = "battle"
    shop_offers: tuple[str, ...] = ()
    last_was_merchant: bool = False


WEAPON_TIERS = (
    ("", 0, 0),
    ("Reforçada", 1, 45),
    ("Rúnica", 2, 90),
)
WEAPONS = {
    f"weapon:{index}:{tier}": {
        "id": f"weapon:{index}:{tier}",
        "name": " ".join(part for part in (item[2], title) if part),
        "class_index": index,
        "power": 1 + item[3][0] // 4 + power_bonus,
        "price": 20 + (1 + item[3][0] // 4 + power_bonus) * 8 + tier_price,
    }
    for index, item in enumerate(game_data.CLASSES)
    for tier, (title, power_bonus, tier_price) in enumerate(WEAPON_TIERS)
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


def current_values(session):
    base = game_data.CLASSES[session.class_index][3]
    relic = RELICS.get(session.relic_id, {}).get("effect")
    weapon = WEAPONS.get(session.weapon_id)
    return game_rules.calculate_stats(
        base, session.distribution,
        weapon_power_override=weapon["power"] if weapon else None,
        relic_effect=relic,
    )


def xp_for_next_level(level):
    return 5 * level * (level + 3)


def encounter_stats(session):
    enemy = game_data.DYNAMIC_ENCOUNTERS[session.enemy_index]
    tier = session.victories // 3
    return {
        "name": enemy["name"],
        "hp": enemy["hp"] + tier * 3,
        "attack": enemy["attack"] + tier // 3,
        "xp": enemy["xp"] + tier * 2,
        "coins": enemy["coins"] + tier,
        "region": game_data.REGIONS[(session.victories // 5) % len(game_data.REGIONS)],
    }


def reward_victory(session):
    enemy = encounter_stats(session)
    session.xp += enemy["xp"]
    session.coins += enemy["coins"] + current_values(session)["coin_bonus"]
    session.victories += 1
    while session.xp >= xp_for_next_level(session.level):
        session.level += 1
        session.attribute_points += 2
    return f'Recompensa: {enemy["xp"]} XP e {enemy["coins"]} moedas.'


def new_session(class_index, distribution):
    if not 0 <= class_index < len(game_data.CLASSES):
        raise ValueError("Classe inválida.")
    name, _, _, base, _, _ = game_data.CLASSES[class_index]
    if (len(distribution) != 5 or any(not isinstance(value, int) or value < 0 for value in distribution)
            or sum(distribution) != gerar.class_points(name)):
        raise ValueError("Distribua exatamente os pontos disponíveis.")
    values = game_rules.calculate_stats(base, distribution)
    enemy_hp = game_data.DYNAMIC_ENCOUNTERS[0]["hp"]
    battle = game_rules.BattleState(
        board=game_rules.make_playable_board(RNG), hp=values["hp_max"],
        hp_max=values["hp_max"], enemy_hp=enemy_hp, enemy_max=enemy_hp,
        shield=0, mana=0,
    )
    session = Session(class_index, tuple(distribution), battle, None, 0, time.monotonic())
    session.weapon_id = f"weapon:{class_index}:0"
    session.inventory_weapons = [session.weapon_id]
    session.inventory_relics = []
    return session


def page(body):
    return ('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>RPG das Runas - experimento local</title>'
            '<link rel="icon" href="data:,">'
            '<style>body{font:16px sans-serif;max-width:480px;margin:auto;padding:8px;'
            'background:#0d1420;color:#efe7c8}a{color:#84d8cb}button,input,select{font:inherit}'
            'button{min-width:40px;min-height:36px}table{width:100%;table-layout:fixed;'
            'border-collapse:collapse;text-align:center}td{border:1px solid #697386}'
            'pre{font:12px monospace} .selected{outline:2px solid #fff3a6}'
            '.pad{text-align:center}.pad button,.pad span{display:inline-block;width:40px;'
            'min-height:36px}.notice{border:1px solid;padding:5px}</style></head>'
            f'<body>{body}</body></html>')


def start_page(message=""):
    options = "".join(
        f'<option value="{i}">{escape(item[0])} ({gerar.class_points(item[0])} pontos)</option>'
        for i, item in enumerate(game_data.CLASSES)
    )
    notice = f'<p class="notice">{escape(message)}</p>' if message else ""
    return page(
        '<h1>RPG das Runas</h1><p>Experimento local; a campanha completa ainda não está pronta.</p>'
        f'{notice}<form method="post" action="/">'
        '<input type="hidden" name="action" value="choose">'
        f'<label>Classe: <select name="class">{options}</select></label>'
        '<p><button type="submit">CONTINUAR</button></p></form>'
        '<p>Ao abandonar a sessão ela expira após 30 minutos. Não há salvamento permanente.</p>'
    )


def class_page(class_index):
    if not 0 <= class_index < len(game_data.CLASSES):
        raise ValueError("Classe inválida.")
    name, description, weapon, base, _, _ = game_data.CLASSES[class_index]
    points = gerar.class_points(name)
    stats = ("FOR", "AGI", "VIG", "INT", "ESP")
    fields = "".join(
        f'<label>{stat} (base {base[index]}): '
        f'<input type="number" name="{stat}" value="0" min="0" max="{points}"></label><br>'
        for index, stat in enumerate(stats)
    )
    return page(
        f'<h1>Classe selecionada: {escape(name)}</h1>'
        f'<p>{escape(description)}</p>{gerar.ascii_player(class_index, name)}'
        f'<p>Arma inicial: {escape(weapon)}. Pontos livres: {points}.</p>'
        '<p>Distribua todos os pontos disponíveis e inicie a batalha.</p>'
        '<form method="post" action="/">'
        '<input type="hidden" name="action" value="start">'
        f'<input type="hidden" name="class" value="{class_index}">'
        f'{fields}<p><button type="submit">COMEÇAR</button></p></form>'
        '<p><a href="/">Escolher outra classe</a></p>'
    )


def hidden(token, session, action):
    return (f'<input type="hidden" name="token" value="{token}">'
            f'<input type="hidden" name="revision" value="{session.revision}">'
            f'<input type="hidden" name="action" value="{action}">')


def battle_page(token, session, notice=""):
    name, _, weapon, base, _, _ = game_data.CLASSES[session.class_index]
    values = current_values(session)
    equipped = WEAPONS.get(session.weapon_id)
    weapon_name = equipped["name"] if equipped else weapon
    state = session.battle
    enemy = encounter_stats(session)
    text = notice or session.message
    message = f'<p class="notice">{escape(text)}</p>' if text else ""
    body = (
        f'<h1>Combate - {escape(name)}</h1>'
        f'<p>Vitórias: {session.victories} | Região: {escape(enemy["region"])}</p>'
        f'<p>{escape(enemy["name"])}: {state.enemy_hp}/{state.enemy_max} HP | '
        f'Ataque {enemy["attack"]}<br>'
        f'{escape(name)}: {state.hp}/{state.hp_max} HP | Escudo {state.shield} | Mana {state.mana}%<br>'
        f'Nível {session.level} | XP {session.xp}/{xp_for_next_level(session.level)} | '
        f'Moedas {session.coins}<br>'
        f'Arma: {escape(weapon_name)} | Dano A: {values["attack"]}<br>'
        '<form method="post" action="/">' + hidden(token, session, "inventory")
        + '<button type="submit">INVENTÁRIO</button></form>'
        'Habilidade experimental: Golpe de Mana</p>'
        f'{gerar.ascii_player(session.class_index, name)}'
        f'{gerar.ascii_enemy(session.enemy_index, enemy["name"])}'
        f'{message}'
    )
    if state.hp <= 0 or state.enemy_hp <= 0:
        result = "DERROTA" if state.hp <= 0 else "VITÓRIA"
        body += f'<h2>{result}</h2>'
        if state.hp > 0:
            body += ('<p><form method="post" action="/">'
                     + hidden(token, session, "inventory")
                     + '<button type="submit">INVENTÁRIO</button></form></p>')
            body += f'<p>Pontos de atributo disponíveis: {session.attribute_points}</p>'
            if session.attribute_points:
                body += ('<form method="post" action="/">' + hidden(token, session, "allocate")
                         + '<label>Atributo: <select name="stat">'
                         + ''.join(f'<option value="{i}">{stat}</option>' for i, stat in enumerate(
                             ("FOR", "AGI", "VIG", "INT", "ESP")
                         ))
                         + '</select></label><button type="submit">GASTAR 1 PONTO</button></form>')
            body += ('<form method="post" action="/">' + hidden(token, session, "next")
                     + '<button type="submit">PRÓXIMA BATALHA</button></form>')
        body += '<p><a href="/">Nova partida</a></p>'
        return page(body)
    body += '<p>Selecione uma peça:</p><form method="post" action="/">' + hidden(token, session, "select")
    body += '<table><tbody>'
    for row in range(4):
        body += '<tr>'
        for col in range(4):
            pos = row * 4 + col
            selected = ' class="selected"' if pos == session.selected else ""
            body += (f'<td><button type="submit" name="position" value="{pos}"{selected} '
                     f'aria-label="Runa {state.board[pos]}, linha {row + 1}, coluna {col + 1}">'
                     f'{state.board[pos]}</button></td>')
        body += '</tr>'
    body += '</tbody></table></form>'
    if session.selected is not None:
        pos = session.selected
        body += (f'<p>Runa {state.board[pos]} - linha {pos // 4 + 1}, coluna {pos % 4 + 1}</p>'
                 '<form method="post" action="/" class="pad">' + hidden(token, session, "move"))
        controls = {}
        for direction, mark in (("up", "^"), ("left", "&lt;"), ("right", "&gt;"), ("down", "v")):
            if game_rules.adjacent_position(pos, direction) is None:
                controls[direction] = '<span>-</span>'
            else:
                controls[direction] = f'<button name="direction" value="{direction}">{mark}</button>'
        body += (f'<div>{controls["up"]}</div><div>{controls["left"]}<span></span>'
                 f'{controls["right"]}</div><div>{controls["down"]}</div></form>')
    if state.mana == 100:
        body += ('<form method="post" action="/">' + hidden(token, session, "skill")
                 + '<button type="submit">USAR GOLPE DE MANA</button></form>')
    body += '<p>A, D, V e M: ataque, defesa, cura e mana. O coringa ainda não está ativo.</p>'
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
        )
        if not compatible:
            body += 'Incompatível com sua classe para equipar.</p>'
        elif item_id == session.weapon_id:
            body += 'Equipado.</p>'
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
            body += (
                '<form method="post" action="/">'
                + hidden(token, session, "equip_relic")
                + f'<input type="hidden" name="item" value="{item_id}">'
                + '<button type="submit">EQUIPAR</button></form></p>'
            )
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
        owner = (
            f'Classe: {game_data.CLASSES[item["class_index"]][0]}; poder: {item["power"]}'
            if item_id in WEAPONS else describe_effect(item["effect"])
        )
        owned = item_id in (session.inventory_weapons or []) + (session.inventory_relics or [])
        body += (
            f'<h2>{escape(item["name"])}</h2><p>{escape(owner)} | '
            f'Preço: {item["price"]} moedas.</p>'
        )
        if owned:
            body += '<p>Você já possui este item.</p>'
        elif session.coins < item["price"]:
            body += '<p>Saldo insuficiente.</p>'
        else:
            body += (
                '<form method="post" action="/">'
                + hidden(token, session, "buy")
                + f'<input type="hidden" name="item" value="{item_id}">'
                + '<button type="submit">COMPRAR</button></form>'
            )
    body += (
        '<form method="post" action="/">'
        + hidden(token, session, "inventory")
        + '<button type="submit">INVENTÁRIO</button></form>'
        '<form method="post" action="/">'
        + hidden(token, session, "continue")
        + '<button type="submit">CONTINUAR A AVENTURA</button></form>'
    )
    return page(body)


def session_page(token, session, notice=""):
    if session.screen == "inventory":
        return inventory_page(token, session, notice)
    if session.screen == "merchant":
        return merchant_page(token, session, notice)
    return battle_page(token, session, notice)


def apply_action(session, form):
    action = form.get("action", "")
    if action == "select":
        position = int(form.get("position", "-1"))
        if not 0 <= position < 16 or session.battle.hp <= 0 or session.battle.enemy_hp <= 0:
            raise ValueError("Seleção inválida.")
        session.selected = position
        session.message = ""
    elif action == "move":
        if session.selected is None:
            raise ValueError("Selecione uma peça primeiro.")
        values = current_values(session)
        before = session.battle
        state, cascades = game_rules.play_battle_move(
            before, session.selected, form.get("direction", ""),
            values, encounter_stats(session)["attack"], RNG,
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
            if state.enemy_hp == 0 and state.hp > 0:
                session.message += " " + reward_victory(session)
        else:
            session.message = "COMBINAÇÃO INVÁLIDA. Nenhuma peça foi movida. Tente outra direção."
    elif action == "skill":
        values = current_values(session)
        session.battle = game_rules.use_mana_skill(session.battle, values)
        session.message = "Golpe de Mana usado."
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
        session.weapon_id = item_id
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
    choices = [i for i in range(len(game_data.DYNAMIC_ENCOUNTERS)) if i != session.enemy_index]
    session.enemy_index = RNG.choice(choices)
    enemy = encounter_stats(session)
    session.battle = replace(
        session.battle, board=game_rules.make_playable_board(RNG), enemy_hp=enemy["hp"],
        enemy_max=enemy["hp"], shield=0, turn=0
    )
    session.selected = None
    if session.battle.hp > 0:
        session.message = f'Novo encontro: {enemy["name"]}.'
    session.screen = "battle"
    session.shop_offers = ()


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, content):
        data = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            self.respond(200, "ok")
            return
        if self.path != "/":
            self.respond(404, page("<h1>Página não encontrada.</h1>"))
            return
        self.respond(200, start_page())

    def do_POST(self):
        with STATE_LOCK:
            self.handle_post()

    def handle_post(self):
        if self.path != "/":
            self.respond(404, page("<h1>Página não encontrada.</h1>"))
            return
        token = ""
        session = None
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError("Tamanho de pedido inválido.")
            if self.headers.get_content_type() != "application/x-www-form-urlencoded":
                raise ValueError("Formato de formulário inválido.")
            raw = self.rfile.read(length).decode("utf-8")
            parsed = parse_qs(raw, keep_blank_values=True, max_num_fields=16)
            if any(len(values) != 1 for values in parsed.values()):
                raise ValueError("Campos duplicados.")
            form = {key: values[0] for key, values in parsed.items()}
            now = time.monotonic()
            for token in list(SESSIONS):
                if now - SESSIONS[token].touched > SESSION_SECONDS:
                    del SESSIONS[token]
            if form.get("action") == "choose":
                self.respond(200, class_page(int(form.get("class", "-1"))))
                return
            if form.get("action") == "start":
                if len(SESSIONS) >= MAX_SESSIONS:
                    self.respond(503, start_page("Limite de sessões atingido; tente mais tarde."))
                    return
                session = new_session(
                    int(form.get("class", "-1")),
                    tuple(int(form.get(name, "-1")) for name in ("FOR", "AGI", "VIG", "INT", "ESP")),
                )
                token = secrets.token_urlsafe(32)
                SESSIONS[token] = session
            else:
                token = form.get("token", "")
                session = SESSIONS.get(token)
                if session is None:
                    self.respond(410, start_page("A sessão expirou ou não existe."))
                    return
                if int(form.get("revision", "-1")) != session.revision:
                    self.respond(409, session_page(
                        token, session, "A partida já mudou. A ação antiga não foi repetida."
                    ))
                    return
                apply_action(session, form)
            self.respond(200, session_page(token, session))
        except (ValueError, UnicodeDecodeError) as error:
            if session is not None:
                self.respond(400, session_page(token, session, str(error)))
            else:
                self.respond(400, start_page(str(error)))


def main():
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    print(f"RPG das Runas ouvindo em {host}:{port} (Ctrl+C para encerrar)")
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
