"""GSI weapon detection tests (no game, no GPU)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crosshair_gpu import gsi  # noqa: E402


def _payload(weapon, health=100):
    return {
        "provider": {"name": "Counter-Strike: Global Offensive", "version": 14000},
        "map": {"name": "de_dust2", "phase": "live"},
        "player": {
            "steamid": "7656119", "name": "test",
            "state": {"health": health, "armor": 100},
            "weapons": {
                "weapon_0": {"name": weapon, "state": "active", "ammo_clip": 30},
                "weapon_1": {"name": "weapon_knife", "state": "holstered"},
            },
        },
    }


def test_rifle_is_mapped():
    gsi.handle_payload(_payload("weapon_ak47"))
    assert gsi.STATE.spray_id() == "ak47", gsi.STATE.weapon
    gsi.handle_payload(_payload("weapon_m4a1"))
    assert gsi.STATE.spray_id() == "m4a4"
    gsi.handle_payload(_payload("weapon_m4a1_silencer"))
    assert gsi.STATE.spray_id() == "m4a1s"


def test_smg_and_lmg_are_mapped():
    for gsi_name, wid in (("weapon_mp9", "mp9"), ("weapon_bizon", "bizon"),
                          ("weapon_p90", "p90"), ("weapon_cz75a", "cz75"),
                          ("weapon_m249", "m249"), ("weapon_negev", "negev")):
        gsi.handle_payload(_payload(gsi_name))
        assert gsi.STATE.spray_id() == wid, (gsi_name, gsi.STATE.spray_id())


def test_knife_grenade_bomb_have_no_pattern():
    for name in ("weapon_knife", "weapon_knife_karambit", "weapon_bayonet",
                 "weapon_hegrenade", "weapon_flashbang", "weapon_smokegrenade",
                 "weapon_molotov", "weapon_incgrenade", "weapon_decoy",
                 "weapon_c4", "weapon_taser"):
        gsi.handle_payload(_payload(name))
        assert gsi.STATE.spray_id() is None, name


def test_removed_weapons_have_no_pattern():
    # pistols / snipers / shotguns were deleted from the dataset
    for name in ("weapon_glock", "weapon_usp_silencer", "weapon_deagle",
                 "weapon_awp", "weapon_ssg08", "weapon_xm1014", "weapon_nova"):
        gsi.handle_payload(_payload(name))
        assert gsi.STATE.spray_id() is None, name


def test_stale_state_is_ignored():
    gsi.handle_payload(_payload("weapon_ak47"))
    gsi.STATE.updated -= 30.0          # pretend the last POST was 30 s ago
    assert gsi.STATE.spray_id() is None
    assert not gsi.STATE.fresh()


def test_config_can_be_written():
    folder = tempfile.mkdtemp(prefix="kl_gsi_")
    written = gsi.install_config(folder)
    assert written and os.path.isfile(written[0])
    with open(written[0], "r", encoding="utf-8") as fh:
        text = fh.read()
    assert "player_weapons" in text and "127.0.0.1" in text
    native = os.path.join(folder, gsi.CFG_NAME)
    assert os.path.isfile(native)
