"""Tests du moteur Perudo (règles pures, sans réseau ni interface).

Lancement : python3 -m unittest tests.test_perudo -v
"""

import random
import unittest

from qchat.perudo import PerudoGame, count_face, is_legal_raise, min_raise


class TestRules(unittest.TestCase):
    def test_count_aces_wild(self):
        hands = {"a": [1, 3, 3], "b": [1, 5, 3]}
        # trois 3 (a:2, b:1) + deux 1 jokers = 5
        self.assertEqual(count_face(hands, 3, aces_wild=True), 5)
        self.assertEqual(count_face(hands, 3, aces_wild=False), 3)
        self.assertEqual(count_face(hands, 1), 2)      # on compte les 1 : pas de joker
        self.assertEqual(count_face(hands, 5, aces_wild=True), 3)   # un 5 + deux 1 jokers

    def test_legal_raise_basic(self):
        self.assertTrue(is_legal_raise((2, 3), (2, 4)))     # même quantité, valeur plus haute
        self.assertTrue(is_legal_raise((2, 3), (3, 2)))     # quantité plus haute
        self.assertFalse(is_legal_raise((2, 3), (2, 2)))    # valeur plus basse
        self.assertFalse(is_legal_raise((2, 3), (1, 6)))    # quantité plus basse

    def test_legal_raise_aces(self):
        # Vers les 1 : quantité >= ceil(q/2)
        self.assertTrue(is_legal_raise((4, 3), (2, 1)))
        self.assertFalse(is_legal_raise((4, 3), (1, 1)))
        # Depuis les 1 : quantité >= 2q+1
        self.assertTrue(is_legal_raise((2, 1), (5, 6)))
        self.assertFalse(is_legal_raise((2, 1), (4, 6)))
        # 1 vers 1 : strictement plus
        self.assertTrue(is_legal_raise((2, 1), (3, 1)))
        self.assertFalse(is_legal_raise((2, 1), (2, 1)))

    def test_min_raise(self):
        self.assertEqual(min_raise(None), (1, 2))
        self.assertEqual(min_raise((2, 3)), (2, 4))       # même quantité, valeur suivante
        self.assertEqual(min_raise((2, 6)), (3, 2))       # valeur max atteinte : on monte en quantité
        self.assertEqual(min_raise((2, 1)), (5, 2))       # retour depuis les 1


class TestGame(unittest.TestCase):
    def game(self, seed=1):
        return PerudoGame(["a", "b", "c"], names={"a": "A", "b": "B", "c": "C"},
                          rng=random.Random(seed))

    def test_setup(self):
        g = self.game()
        self.assertEqual(g.dice, {"a": 5, "b": 5, "c": 5})
        self.assertEqual(sum(len(g.hand(p)) for p in ["a", "b", "c"]), 15)
        self.assertEqual(g.turn, "a")
        self.assertEqual(g.phase, "bidding")

    def test_turn_order_and_illegal(self):
        g = self.game()
        self.assertFalse(g.do_bid("b", 2, 3))     # pas son tour
        self.assertTrue(g.do_bid("a", 2, 3))
        self.assertEqual(g.turn, "b")
        self.assertFalse(g.do_bid("b", 2, 2))     # enchère non supérieure
        self.assertTrue(g.do_bid("b", 2, 4))
        self.assertEqual(g.turn, "c")

    def test_dudo_resolves_and_removes_die(self):
        g = self.game()
        g.hands = {"a": [3, 3, 3, 3, 3], "b": [2, 2, 2, 2, 2], "c": [4, 4, 4, 4, 4]}
        g.do_bid("a", 2, 3)
        # b doute : il y a bien >= 2 trois (en fait 5) -> le douteur (b) perd un dé
        out = g.do_dudo("b")
        self.assertEqual(out["loser"], "b")
        self.assertEqual(g.dice["b"], 4)
        self.assertEqual(g.phase, "reveal")

    def test_dudo_catches_bluff(self):
        g = self.game()
        g.hands = {"a": [6, 6, 6, 6, 6], "b": [2, 2, 2, 2, 2], "c": [4, 4, 4, 4, 4]}
        g.do_bid("a", 5, 3)        # bluff : aucun 3, aucun 1
        out = g.do_dudo("b")
        self.assertEqual(out["loser"], "a")        # l'enchérisseur perd
        self.assertEqual(out["actual"], 0)

    def test_calza_exact_gains(self):
        g = self.game()
        g.dice["b"] = 4            # le diseur de Calza peut regagner (sous le max 5)
        g.hands = {"a": [3, 3, 3, 5], "b": [2, 2, 2, 2], "c": [4, 4, 4, 4, 4]}
        g.do_bid("a", 3, 3)        # exactement trois 3 (aucun 1 en jeu)
        out = g.do_calza("b")
        self.assertEqual(out["actual"], 3)
        self.assertEqual(out["gained"], "b")
        self.assertEqual(g.dice["b"], 5)

    def test_elimination_and_winner(self):
        g = self.game()
        g.dice = {"a": 1, "b": 1, "c": 0}
        g.start_round(first="a")
        g.hands = {"a": [6], "b": [2], "c": []}
        g.do_bid("a", 3, 3)        # bluff
        out = g.do_dudo("b")
        self.assertEqual(out["loser"], "a")
        self.assertEqual(out["eliminated"], "a")
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winner, "b")

    def test_next_round_starter_is_loser(self):
        g = self.game()
        g.hands = {"a": [3, 3, 3, 3, 3], "b": [2, 2, 2, 2, 2], "c": [4, 4, 4, 4, 4]}
        g.do_bid("a", 2, 3)
        g.do_dudo("b")             # b perd
        self.assertTrue(g.next_round())
        self.assertEqual(g.turn, "b")
        self.assertEqual(g.phase, "bidding")

    def test_lives_mode_loses_life_not_die(self):
        g = PerudoGame(["a", "b", "c"], mode="lives", lives=2, start_dice=5,
                       rng=random.Random(3))
        g.hands = {"a": [6, 6, 6, 6, 6], "b": [2, 2, 2, 2, 2], "c": [4, 4, 4, 4, 4]}
        g.do_bid("a", 5, 3)        # bluff
        out = g.do_dudo("b")
        self.assertEqual(out["loser"], "a")
        self.assertEqual(g.dice["a"], 5)           # on garde ses dés
        self.assertEqual(g.lives["a"], 1)          # mais on perd une vie
        self.assertIsNone(out["eliminated"])

    def test_lives_mode_elimination_at_zero(self):
        g = PerudoGame(["a", "b"], mode="lives", lives=1, start_dice=3, rng=random.Random(4))
        g.hands = {"a": [6, 6, 6], "b": [2, 2, 2]}
        g.do_bid("a", 3, 3)        # bluff
        out = g.do_dudo("b")
        self.assertEqual(out["loser"], "a")
        self.assertEqual(g.lives["a"], 0)
        self.assertEqual(g.dice["a"], 0)           # plus de vie -> éliminé
        self.assertEqual(out["eliminated"], "a")
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winner, "b")

    def test_lives_mode_public_state(self):
        g = PerudoGame(["a", "b"], mode="lives", lives=3, rng=random.Random(5))
        st = g.public_state()
        self.assertEqual(st["mode"], "lives")
        self.assertEqual(st["max_lives"], 3)
        self.assertEqual(st["players"][0]["lives"], 3)

    def test_full_random_game_terminates(self):
        rng = random.Random(42)
        g = PerudoGame(["a", "b", "c", "d"], rng=rng)
        for _ in range(2000):
            if g.phase == "over":
                break
            if g.phase == "reveal":
                g.next_round()
                continue
            pid = g.turn
            # stratégie aléatoire : parfois douter, sinon enchère minimale légale
            if g.bid is not None and rng.random() < 0.3:
                g.do_dudo(pid)
            else:
                q, f = (g.bid[0], g.bid[1]) if g.bid else (0, 0)
                from qchat.perudo import min_raise
                nq, nf = min_raise(g.bid)
                if not g.do_bid(pid, nq, nf):
                    g.do_dudo(pid)
        self.assertEqual(g.phase, "over")
        self.assertIsNotNone(g.winner)


if __name__ == "__main__":
    unittest.main()
