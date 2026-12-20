import pytest

from pebble_cli import protocol as p


def hexs(data: bytes) -> str:
    return data.rstrip(b"\x00").hex(" ").upper()


def test_packet_is_64_bytes_with_header_and_len():
    pkt = p.light(True)
    assert len(pkt) == 64
    assert hexs(pkt) == "03 6A 3A 02 00 25 01"


def test_light_off_keeps_trailing_zero_arg():
    pkt = p.light(False)
    assert pkt[:7] == bytes.fromhex("036A3A02002500")


def test_slot_effect_and_activate():
    assert hexs(p.set_slot_effect(6, 0x03)) == "03 6A 3A 03 00 29 06 03"
    assert hexs(p.activate_slot(6)) == "03 6A 3A 02 00 2D 06"


def test_colors_are_ff_b_g_r_top_first():
    colors = [(0x11, 0x22, 0x33), (1, 2, 3), (0, 0, 0), (255, 0, 0), (0, 0, 255)]
    pkt = p.set_colors(6, colors)
    # len = cmd + slot + 01 01 + 5*4
    assert pkt[3] == 1 + 3 + 20
    assert pkt[5:9] == bytes([0x2B, 6, 0x01, 0x01])
    assert pkt[9:13] == bytes([0xFF, 0x33, 0x22, 0x11])
    assert pkt[13:17] == bytes([0xFF, 3, 2, 1])
    assert pkt[21:25] == bytes([0xFF, 0, 0, 255])
    assert pkt[25:29] == bytes([0xFF, 255, 0, 0])


def test_colors_need_one_or_five():
    with pytest.raises(ValueError):
        p.set_colors(6, [(0, 0, 0)] * 6)
    with pytest.raises(ValueError):
        p.set_colors(6, [(0, 0, 0)] * 2)


def test_single_colour_form_used_for_morph():
    # sent on the real speaker for Morph: 2B 06 01 01 FF 00 00 FF -> red
    assert hexs(p.set_colors(6, [(255, 0, 0)])) == "03 6A 3A 08 00 2B 06 01 01 FF 00 00 FF"


def test_speed_little_endian_and_range():
    assert hexs(p.set_speed(2, 1000)) == "03 6A 3A 05 00 2B 02 03 E8 03"
    with pytest.raises(ValueError):
        p.set_speed(2, 249)
    with pytest.raises(ValueError):
        p.set_speed(2, 6001)


@pytest.mark.parametrize("slot", [0, 7])
def test_slot_range(slot):
    with pytest.raises(ValueError):
        p.activate_slot(slot)


def test_queries():
    assert hexs(p.list_effects()) == "03 6A 3A 01 00 21"
    assert hexs(p.describe_effect(0x0B)) == "03 6A 3A 02 00 22 0B"


def test_brightness_matches_creative_app_capture():
    assert hexs(p.set_brightness(0x55)) == "03 6A 3A 02 00 27 55"
    assert p.set_brightness(0)[:7] == bytes.fromhex("036A3A02002700")
    with pytest.raises(ValueError):
        p.set_brightness(256)


def test_direction_matches_creative_app_capture():
    # captured: 03 6a 3a 05 00 2b 06 04 03 01
    assert hexs(p.set_direction(6, 3, 1)) == "03 6A 3A 05 00 2B 06 04 03 01"
    assert p.set_direction(6, 1)[:10] == bytes.fromhex("036A3A05002B06040100")
    with pytest.raises(ValueError):
        p.set_direction(6, 5)


def test_color2_matches_creative_app_capture():
    # captured: 03 6a 3a 08 00 2b 06 02 01 ff 1f 0b ff  (FF B G R)
    assert hexs(p.set_color2(6, (0xFF, 0x0B, 0x1F))) == "03 6A 3A 08 00 2B 06 02 01 FF 1F 0B FF"
