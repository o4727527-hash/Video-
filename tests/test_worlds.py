"""Tests for the 20+ low-poly worlds and 30+ reusable props."""

from __future__ import annotations

import unittest

from engine.world import list_props, list_worlds, load_world

REQUIRED_WORLDS = [
    "desert", "battlefield", "ocean_ship_deck", "castle", "pyramid_site",
    "medieval_village", "wwii_trench", "prison", "airport", "mountain",
    "snow", "jungle", "courtroom", "lab", "space_station",
    "train_station", "farm", "city_night", "palace", "mine",
]

REQUIRED_PROPS = [
    "tank", "plane", "horse", "cannon", "throne", "boat", "book", "map_table",
    "torch", "barrel", "crate", "tent", "flag", "tree_pine", "tree_palm",
    "rock_cluster", "well", "cart", "anvil", "gallows", "gurney", "microscope",
    "terminal", "satellite_dish", "wagon", "well_pump", "fence", "gate",
    "bridge", "statue",
]


class TestWorldsAndProps(unittest.TestCase):
    def test_minimum_counts_and_required_names(self) -> None:
        worlds = list_worlds()
        props = list_props()
        self.assertGreaterEqual(len(worlds), 20)
        self.assertGreaterEqual(len(props), 30)
        for w in REQUIRED_WORLDS:
            self.assertIn(w, worlds)
        for p in REQUIRED_PROPS:
            self.assertIn(p, props)

    def test_all_worlds_build_cleanly(self) -> None:
        for w in list_worlds():
            scene = load_world(w, seed=42)
            self.assertEqual(scene.name, w)
            self.assertIn("color", scene.ground)
            self.assertIn("top", scene.sky)
            self.assertIn("color", scene.fog)
            self.assertTrue(6 <= len(scene.prop_instances) <= 12, f"{w} prop count={len(scene.prop_instances)}")
            self.assertGreaterEqual(len(scene.flat_palette), 4)
            self.assertGreater(len(scene.ground_patches), 0)


if __name__ == "__main__":
    unittest.main()
