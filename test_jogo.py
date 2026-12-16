import http.client
import random
import re
import threading
import unittest
from http.server import HTTPServer
from urllib.parse import urlencode
from unittest.mock import patch

import game_data
import game_rules as rules
import servidor


class PredictableRng:
    def __init__(self, seed=3, chance=0.9):
        self.rng = random.Random(seed)
        self.chance = chance

    def random(self):
        return self.chance

    def choice(self, values):
        return self.rng.choice(values)

    def sample(self, values, count):
        return self.rng.sample(values, count)


class Match3Tests(unittest.TestCase):
    def test_new_boards_have_varied_moves_without_initial_matches(self):
        rng = random.Random(145)
        for _ in range(100):
            board = rules.make_playable_board(rng)
            moves = rules.matching_moves(board)
            self.assertFalse(rules.match_groups(board))
            self.assertEqual(set(board), set(rules.SYMBOLS))
            self.assertGreaterEqual(len(moves), 3)
            self.assertGreaterEqual(len({g[0] for move in moves for g in move[3]}), 2)

    def test_invalid_moves_leave_board_and_combat_unchanged(self):
        board, _, _, _, _ = rules.make_board("M", 5)
        state = rules.BattleState(board, 20, 26, 15, 15, 0, 0)
        values = rules.calculate_stats(game_data.CLASSES[0][3], (6, 0, 0, 0, 0))
        for position in range(16):
            for direction in rules.MOVE_DELTAS:
                neighbor = rules.adjacent_position(position, direction)
                expected_neighbors = sum(
                    rules.adjacent_position(position, d) is not None for d in rules.MOVE_DELTAS
                )
                row, col = divmod(position, 4)
                self.assertEqual(expected_neighbors, 4 - (row in (0, 3)) - (col in (0, 3)))
                if neighbor is None:
                    continue
                _, groups = rules.attempt_move(board, position, direction)
                if not groups:
                    result, cascades = rules.play_battle_move(
                        state, position, direction, values, 2, random.Random(0)
                    )
                    self.assertIs(result, state)
                    self.assertFalse(cascades)
                    self.assertEqual(board, state.board)

    def test_resolution_gravity_and_cascades_are_deterministic(self):
        board, left, right, _, _ = rules.make_board("M", 5)
        direction = "right" if right == left + 1 else "down"
        found_cascade = False
        for seed in range(30):
            result, cascades = rules.resolve_board_move(board, left, direction, random.Random(seed))
            self.assertEqual(len(result), 16)
            self.assertFalse(rules.match_groups(result))
            self.assertEqual(
                (result, cascades),
                rules.resolve_board_move(board, left, direction, random.Random(seed)),
            )
            swapped, groups = rules.attempt_move(board, left, direction)
            self.assertEqual(cascades[0], tuple((rune, tuple(pos)) for rune, pos in groups))
            self.assertNotEqual(swapped, board)
            if len(cascades) == 1:
                removed = {pos for _, positions in cascades[0] for pos in positions}
                for col in range(4):
                    remaining = [
                        swapped[row * 4 + col] for row in range(4)
                        if row * 4 + col not in removed
                    ]
                    self.assertEqual(
                        [result[row * 4 + col] for row in range(4)][4 - len(remaining):],
                        remaining,
                    )
            found_cascade |= len(cascades) > 1
        self.assertTrue(found_cascade)

    def test_valid_move_has_one_enemy_response_and_skill_requires_mana(self):
        board, left, right, _, _ = rules.make_board("M", 5)
        direction = "right" if right == left + 1 else "down"
        values = rules.calculate_stats(game_data.CLASSES[0][3], (6, 0, 0, 0, 0))
        state = rules.BattleState(board, 26, 26, 100, 100, 0, 0)
        result, cascades = rules.play_battle_move(state, left, direction, values, 2, random.Random(1))
        self.assertTrue(cascades)
        self.assertEqual(result.turn, 1)
        self.assertGreaterEqual(result.hp, state.hp - 2)
        self.assertLessEqual(result.hp, state.hp_max)
        with self.assertRaises(ValueError):
            rules.use_mana_skill(state, values)
        charged = rules.replace(state, mana=100)
        used = rules.use_mana_skill(charged, values)
        self.assertEqual(used.mana, 0)
        self.assertEqual(used.enemy_hp, 100 - values["special_damage"])
        self.assertEqual(used.turn, state.turn)

    def test_defense_healing_mana_and_victory_order(self):
        board = rules.make_playable_board(random.Random(9))
        values = rules.calculate_stats(game_data.CLASSES[0][3], (6, 0, 0, 0, 0))
        state = rules.BattleState(board, 10, 26, 5, 5, 0, 90)
        cascades = (
            (("D", (0, 1, 2)), ("V", (4, 5, 6)), ("M", (8, 9, 10))),
            (("A", (0, 1, 2)),),
        )
        with patch.object(rules, "resolve_board_move", return_value=(board, cascades)):
            result, _ = rules.play_battle_move(state, 0, "right", values, 100, random.Random(1))
        self.assertEqual(result.enemy_hp, 0)
        self.assertEqual(result.hp, min(26, 10 + values["healing"]))
        self.assertEqual(result.mana, 100)
        self.assertEqual(result.shield, 0)

    def test_shield_absorbs_only_one_response(self):
        board = rules.make_playable_board(random.Random(19))
        values = rules.calculate_stats(game_data.CLASSES[0][3], (6, 0, 0, 0, 0))
        state = rules.BattleState(board, 26, 26, 100, 100, 0, 0)
        cascades = ((("D", (0, 1, 2)),),)
        with patch.object(rules, "resolve_board_move", return_value=(board, cascades)):
            result, _ = rules.play_battle_move(state, 0, "right", values, 10, random.Random(1))
        self.assertEqual(result.hp, 26 - max(0, 10 - values["stats"][1] // 7 - values["shield_power"]))
        self.assertEqual(result.shield, 0)

    def test_relic_defense_reduces_enemy_damage(self):
        board = rules.make_playable_board(random.Random(27))
        values = rules.calculate_stats(
            game_data.CLASSES[0][3], (6, 0, 0, 0, 0), relic_effect={"defense": 2}
        )
        state = rules.BattleState(board, 26, 26, 100, 100, 0, 0)
        cascades = ((("M", (0, 1, 2)),),)
        with patch.object(rules, "resolve_board_move", return_value=(board, cascades)):
            result, _ = rules.play_battle_move(state, 0, "right", values, 10, random.Random(1))
        self.assertEqual(result.hp, 26 - max(0, 10 - values["stats"][1] // 7 - 2))


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def setUp(self):
        servidor.SESSIONS.clear()
        self.conn = http.client.HTTPConnection(*self.server.server_address, timeout=10)

    def tearDown(self):
        self.conn.close()

    def post(self, data):
        self.conn.request("POST", "/", urlencode(data), {"Content-Type": "application/x-www-form-urlencoded"})
        response = self.conn.getresponse()
        return response.status, response.read().decode()

    def test_health_endpoint(self):
        self.conn.request("GET", "/health")
        response = self.conn.getresponse()
        self.assertEqual(response.status, 200)
        self.assertEqual(response.read(), b"ok")

    def test_session_and_stale_submission(self):
        board = rules.make_board("M", 5)[0]
        with patch.object(rules, "make_playable_board", return_value=board):
            status, html = self.post({
                "action": "start", "class": "0", "FOR": "6", "AGI": "0",
                "VIG": "0", "INT": "0", "ESP": "0",
            })
        self.assertEqual(status, 200)
        self.assertNotIn("<script", html)
        token = re.search(r'name="token" value="([^"]+)"', html).group(1)
        session = servidor.SESSIONS[token]
        before = session.battle
        position, direction = next(
            (position, direction) for position in range(16) for direction in rules.MOVE_DELTAS
            if rules.adjacent_position(position, direction) is not None
            and not rules.attempt_move(before.board, position, direction)[1]
        )
        status, _ = self.post({"action": "select", "position": position, "token": token, "revision": 0})
        self.assertEqual(status, 200)
        self.assertEqual(session.battle, before)
        status, _ = self.post({"action": "select", "position": 1, "token": token, "revision": 0})
        self.assertEqual(status, 409)
        self.assertEqual(session.selected, position)
        self.assertEqual(session.battle, before)
        status, html = self.post({
            "action": "move", "direction": direction, "token": token, "revision": 1,
        })
        self.assertEqual(status, 200)
        self.assertIn("COMBINAÇÃO INVÁLIDA", html)
        self.assertEqual(session.battle, before)
        session.touched -= servidor.SESSION_SECONDS + 1
        status, _ = self.post({
            "action": "select", "position": 1, "token": token, "revision": session.revision
        })
        self.assertEqual(status, 410)

    def test_invalid_allocation_is_rejected(self):
        status, _ = self.post({
            "action": "start", "class": "0", "FOR": "7", "AGI": "0",
            "VIG": "0", "INT": "0", "ESP": "0",
        })
        self.assertEqual(status, 400)
        self.assertFalse(servidor.SESSIONS)

    def test_selecting_class_displays_its_details_before_start(self):
        status, html = self.post({"action": "choose", "class": "0"})
        self.assertEqual(status, 200)
        self.assertIn("Classe selecionada: Agricultor", html)
        self.assertIn("Enxada de Carvalho", html)
        self.assertIn("FOR (base 6)", html)
        self.assertIn("Pontos livres: 6", html)
        self.assertFalse(servidor.SESSIONS)

    def test_equipment_and_relic_catalogs_have_live_effects(self):
        self.assertEqual(len(servidor.WEAPONS), 150)
        self.assertEqual(len(servidor.RELICS), 50)
        for class_index in range(50):
            items = [
                item for item in servidor.WEAPONS.values()
                if item["class_index"] == class_index
            ]
            self.assertEqual(len(items), 3)
            self.assertEqual(len({item["name"] for item in items}), 3)
            self.assertEqual(len({item["power"] for item in items}), 3)
        effect_types = {next(iter(item["effect"])) for item in servidor.RELICS.values()}
        self.assertEqual(
            effect_types,
            {"attack", "hp", "shield", "healing", "mana", "defense", "coins", "special"},
        )
        self.assertTrue(all(len(item["effect"]) == 1 for item in servidor.RELICS.values()))

    def test_encounters_scale_rewards_and_regions_over_time(self):
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        first = servidor.encounter_stats(session)
        session.victories = 3
        after_three = servidor.encounter_stats(session)
        self.assertEqual(after_three["hp"], first["hp"] + 3)
        self.assertEqual(after_three["xp"], first["xp"] + 2)
        session.victories = 5
        after_five = servidor.encounter_stats(session)
        self.assertNotEqual(after_five["region"], first["region"])
        session.victories = 9
        after_nine = servidor.encounter_stats(session)
        self.assertEqual(after_nine["attack"], first["attack"] + 1)

    def test_move_updates_session_and_old_form_cannot_repeat_it(self):
        board, left, right, _, _ = rules.make_board("M", 5)
        with patch.object(rules, "make_playable_board", return_value=board):
            status, html = self.post({
                "action": "start", "class": "0", "FOR": "6", "AGI": "0",
                "VIG": "0", "INT": "0", "ESP": "0",
            })
        self.assertEqual(status, 200)
        token = re.search(r'name="token" value="([^"]+)"', html).group(1)
        status, _ = self.post({"action": "select", "position": left, "token": token, "revision": 0})
        self.assertEqual(status, 200)
        action = {
            "action": "move", "direction": "right" if right == left + 1 else "down",
            "token": token, "revision": 1,
        }
        with patch.object(servidor, "RNG", random.Random(2)):
            status, html = self.post(action)
        self.assertEqual(status, 200)
        self.assertIn("Combinação válida", html)
        session = servidor.SESSIONS[token]
        after = session.battle
        self.assertEqual(after.turn, 1)
        self.assertNotEqual(after.board, board)
        status, _ = self.post(action)
        self.assertEqual(status, 409)
        self.assertEqual(session.battle, after)

    def test_victory_rewards_once_and_next_battle_keeps_progress(self):
        board, left, right, _, _ = rules.make_board("A", 2)
        with patch.object(rules, "make_playable_board", return_value=board):
            status, html = self.post({
                "action": "start", "class": "0", "FOR": "6", "AGI": "0",
                "VIG": "0", "INT": "0", "ESP": "0",
            })
        self.assertEqual(status, 200)
        token = re.search(r'name="token" value="([^"]+)"', html).group(1)
        session = servidor.SESSIONS[token]
        session.battle = rules.replace(session.battle, enemy_hp=1)
        session.xp = 10
        self.assertEqual(
            self.post({"action": "select", "position": left, "token": token, "revision": 0})[0], 200
        )
        action = {
            "action": "move", "direction": "right" if right == left + 1 else "down",
            "token": token, "revision": 1,
        }
        with patch.object(servidor, "RNG", random.Random(2)):
            status, html = self.post(action)
        self.assertEqual(status, 200)
        self.assertIn("VITÓRIA", html)
        self.assertEqual((session.xp, session.coins, session.level, session.attribute_points), (20, 4, 2, 2))
        self.assertEqual(self.post(action)[0], 409)
        self.assertEqual((session.xp, session.coins, session.victories), (20, 4, 1))
        old_hp = session.battle.hp
        status, _ = self.post({"action": "allocate", "stat": "2", "token": token, "revision": 2})
        self.assertEqual(status, 200)
        self.assertEqual(session.attribute_points, 1)
        self.assertEqual(session.battle.hp, old_hp + 2)
        with patch.object(servidor, "RNG", PredictableRng(3)):
            status, html = self.post({"action": "next", "token": token, "revision": 3})
        self.assertEqual(status, 200)
        self.assertIn("Novo encontro", html)
        self.assertNotEqual(session.enemy_index, 0)
        self.assertEqual((session.xp, session.coins, session.level, session.attribute_points), (20, 4, 2, 1))
        self.assertEqual(session.battle.hp, old_hp + 2)
        self.assertGreater(session.battle.enemy_hp, 0)

    def test_merchant_purchase_inventory_and_real_equipment_effects(self):
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        token = "test-token"
        session.coins = 200
        session.screen = "merchant"
        session.shop_offers = ("weapon:1:0", "relic:0", "weapon:0:1")
        servidor.SESSIONS[token] = session
        weapon_price = servidor.WEAPONS["weapon:1:0"]["price"]
        relic_price = servidor.RELICS["relic:0"]["price"]
        status, _ = self.post({
            "action": "buy", "item": "weapon:1:0", "token": token, "revision": 0,
        })
        self.assertEqual(status, 200)
        self.assertIn("weapon:1:0", session.inventory_weapons)
        self.assertEqual(session.coins, 200 - weapon_price)
        status, html = self.post({
            "action": "equip_weapon", "item": "weapon:1:0", "token": token, "revision": 1,
        })
        self.assertEqual(status, 400)
        self.assertIn("não é compatível", html)
        self.assertEqual(session.weapon_id, "weapon:0:0")
        status, _ = self.post({
            "action": "buy", "item": "relic:0", "token": token, "revision": 1,
        })
        self.assertEqual(status, 200)
        self.assertIn("relic:0", session.inventory_relics)
        self.assertEqual(session.coins, 200 - weapon_price - relic_price)
        before_attack = servidor.current_values(session)["attack"]
        before_hp_max = session.battle.hp_max
        status, html = self.post({
            "action": "equip_relic", "item": "relic:0", "token": token, "revision": 2,
        })
        self.assertEqual(status, 200)
        self.assertEqual(servidor.current_values(session)["attack"], before_attack + 1)
        self.assertEqual(session.battle.hp_max, before_hp_max)
        self.assertEqual(session.relic_id, "relic:0")
        self.assertIn("Anel da Brasa", html)
        weapon_upgrade = "weapon:0:1"
        upgrade_price = servidor.WEAPONS[weapon_upgrade]["price"]
        status, _ = self.post({
            "action": "buy", "item": weapon_upgrade, "token": token, "revision": 3,
        })
        self.assertEqual(status, 200)
        attack_before_weapon = servidor.current_values(session)["attack"]
        status, html = self.post({
            "action": "equip_weapon", "item": weapon_upgrade, "token": token, "revision": 4,
        })
        self.assertEqual(status, 200)
        self.assertEqual(servidor.current_values(session)["attack"], attack_before_weapon + 1)
        self.assertEqual(session.weapon_id, weapon_upgrade)
        self.assertIn("Reforçada", html)
        self.assertEqual(session.coins, 200 - weapon_price - relic_price - upgrade_price)
        self.assertEqual(self.post({
            "action": "buy", "item": "relic:0", "token": token, "revision": 4,
        })[0], 409)

    def test_merchant_appears_at_most_once_in_a_row_and_offers_real_items(self):
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        session.battle = rules.replace(session.battle, enemy_hp=0)
        token = "test-token"
        servidor.SESSIONS[token] = session
        with patch.object(servidor, "RNG", PredictableRng(2, chance=0.1)):
            status, html = self.post({"action": "next", "token": token, "revision": 0})
        self.assertEqual(status, 200)
        self.assertIn("Mercador itinerante", html)
        self.assertEqual(len(session.shop_offers), 3)
        self.assertTrue(set(session.shop_offers) <= set(servidor.WEAPONS) | set(servidor.RELICS))
        self.assertEqual(sum(item.startswith("weapon:") for item in session.shop_offers), 2)
        self.assertEqual(sum(item.startswith("relic:") for item in session.shop_offers), 1)
        status, _ = self.post({"action": "continue", "token": token, "revision": 1})
        self.assertEqual(status, 200)
        self.assertEqual(session.screen, "battle")
        self.assertTrue(session.last_was_merchant)


if __name__ == "__main__":
    unittest.main()
